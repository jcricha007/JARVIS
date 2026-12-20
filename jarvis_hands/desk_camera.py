"""Low-latency camera loop and saved, per-device mirror calibration."""
from collections import deque
from dataclasses import dataclass, replace
import json
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic

import cv2


@dataclass(frozen=True)
class Mirror:
    reflect: bool = False
    swap: bool = False

    def hand(self, h):
        side = {"Left":"Right", "Right":"Left"}.get(h.side, h.side) if self.swap else h.side
        if not self.reflect:
            return replace(h, side=side) if self.swap else h
        tip = (1-h.index[0], h.index[1]) if h.index else None
        return replace(h, x=1-h.x, angle=(-h.angle) % 360 - 180, side=side, index=tip)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([self.reflect,self.swap]),encoding="ascii")

    @classmethod
    def load(cls, path):
        try:
            values = json.loads(Path(path).read_text(encoding="ascii"))
            if type(values) is list and len(values)==2 and all(type(v) is bool for v in values):
                return cls(*values)
        except (OSError, ValueError):
            pass
        return None


class Calibrate:
    """User moves only the physical right hand to their right."""
    def __init__(self):
        self.track = deque(maxlen=50)

    def observe(self, hands, now):
        q = self.track
        if len(hands)!=1 or hands[0].side not in ("Left","Right"):
            q.clear()
            return None
        h = hands[0]
        if q and (now-q[-1][0]>.18 or abs(h.x-q[-1][1])>.18):
            q.clear()
        q.append((now,h.x,h.y,h.side))
        if len(q)<6 or now-q[0][0]<.15:
            return None
        dx = h.x-q[0][1]
        if abs(dx)<.11 or abs(h.y-q[0][2])>abs(dx):
            return None
        votes = sum(v[3]=="Left" for v in q)/len(q)
        if .25<votes<.75:
            return None
        return Mirror(dx<0, votes>=.75)


class Rate:
    def __init__(self):
        self.samples = deque(maxlen=31)

    def tick(self, now):
        self.samples.append(now)
        elapsed = now-self.samples[0]
        return (len(self.samples)-1)/elapsed if elapsed>0 else 0.


def latest(slot, item):
    try:
        slot.put_nowait(item)
    except Full:
        try:
            slot.get_nowait()
        except Empty:
            pass
        slot.put_nowait(item)


class Pipeline:
    """One buffered sample per stage. Only the main thread touches the GUI."""
    def __init__(self, cap, engine, detect):
        self.cap, self.engine, self.detect = cap, engine, detect
        self.frames, self.results = Queue(1), Queue(1)
        self.stop = Event()
        self.capture = Thread(target=self._capture,daemon=True)
        self.tracking = Thread(target=self._track,daemon=True)

    def _capture(self):
        rate = Rate()
        try:
            while not self.stop.is_set():
                ok, frame = self.cap.read()
                now = monotonic()
                if not ok or frame is None:
                    raise RuntimeError("No camera image. Close other camera apps or reconnect the camera.")
                latest(self.frames,(frame,now,rate.tick(now)))
        except Exception as exc:
            latest(self.frames,exc)
        finally:
            self.cap.release()

    def _track(self):
        stamp = -1
        try:
            while not self.stop.is_set():
                try:
                    item = self.frames.get(timeout=.1)
                except Empty:
                    continue
                if isinstance(item,Exception):
                    raise item
                frame, now, rate = item
                stamp = max(stamp+1,int(now*1000))
                # Feed MediaPipe selfie-oriented frames. Apply the desk-specific
                # correction afterwards to both landmarks and the small preview.
                h,w = frame.shape[:2]
                if w>640:
                    frame = cv2.resize(frame,(640,round(h*640/w)))
                frame = cv2.flip(frame,1)
                hands,_ = self.detect(self.engine,frame,stamp)
                latest(self.results,(frame,hands,now,rate))
        except Exception as exc:
            latest(self.results,exc)

    def __enter__(self):
        self.capture.start()
        self.tracking.start()
        return self

    def __exit__(self,*args):
        self.stop.set()
        self.tracking.join()
        self.capture.join(timeout=1.)
