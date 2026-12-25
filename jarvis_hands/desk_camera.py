"""Low-latency camera loop and saved controls for each camera."""
from collections import deque
from dataclasses import dataclass, replace
import json
import os
import tempfile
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
        def flip(tip):
            return (1-tip[0],tip[1]) if tip else None
        return replace(h, x=1-h.x, angle=(-h.angle) % 360 - 180, side=side,
                       index=flip(h.index), middle=flip(h.middle),
                       landmarks=tuple(flip(pt) for pt in h.landmarks))

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": 2, "reflect": self.reflect, "swap": self.swap}
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode="w",encoding="ascii") as f:
            json.dump(data,f)
        try:
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(Path(path).read_text(encoding="ascii"))
            if type(data) is list and len(data)==2 and all(type(v) is bool for v in data):
                return cls(*data)
            if (isinstance(data,dict) and data.get("version")==2 and
                    all(type(data.get(k)) is bool for k in ("reflect","swap"))):
                return cls(data["reflect"],data["swap"])
        except (OSError,ValueError):
            pass
        return None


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
