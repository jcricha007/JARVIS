"""Low-latency camera loop and saved, per-device mirror calibration."""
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
        tip = (1-h.index[0], h.index[1]) if h.index else None
        return replace(h, x=1-h.x, angle=(-h.angle) % 360 - 180, side=side, index=tip)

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
    def load(cls, path, *, legacy=False):
        try:
            data = json.loads(Path(path).read_text(encoding="ascii"))
            if legacy and type(data) is list and len(data)==2 and all(type(v) is bool for v in data):
                return cls(*data)
            if (isinstance(data,dict) and data.get("version")==2 and
                    all(type(data.get(k)) is bool for k in ("reflect","swap"))):
                return cls(data["reflect"],data["swap"])
        except (OSError,ValueError):
            pass
        return None


class Calibrate:
    """Two explicit assignments. Keep the active settings intact until Save."""
    MAX_AGE = .75
    MAX_GAP = .45
    HOLD = .20

    def __init__(self, previous=None):
        self.reflect = previous.reflect if previous else False
        self.bindings = {}
        self.stage = "capture"
        self.track = deque(maxlen=120)
        self.candidate = None
        self.snapshot = None
        self.progress = 0.
        self.message = ""
        self.empty_since = None
        self.previous_time = None

    @property
    def remaining(self):
        return next((s for s in ("Left","Right") if s not in self.bindings.values()),None)

    @property
    def preview(self):
        return Mirror(self.reflect,self.bindings.get("Left")=="Right")

    def _reset_track(self):
        self.track.clear()
        self.snapshot = None
        self.progress = 0.

    @property
    def can_capture(self):
        return self.stage == "capture" and self.snapshot is not None

    def freeze(self, now):
        """Use the same single-hand sample for both the picture and its label."""
        if not self.can_capture:
            return False
        stamp, _, hand = self.snapshot
        if not 0 <= now-stamp <= self.MAX_AGE:
            self._reset_track()
            self.message = "Waiting for a recent frame"
            return False
        self.candidate = hand.side
        self.stage = "assign"
        self.message = ""
        return True

    def observe(self, hands, now, frame=None, *, received=None):
        if self.stage in ("review","assign"):
            return
        if received is None:
            received = now
        if not 0 <= received-now <= self.MAX_AGE:
            self._reset_track()
            self.empty_since = None
            self.message = "Video delayed. Waiting for a fresh frame."
            return
        if self.previous_time is not None and not 0 < now-self.previous_time <= self.MAX_AGE:
            self._reset_track()
            self.empty_since = None
        self.previous_time = now
        if self.stage == "clear":
            if hands:
                self.empty_since = None
            elif self.empty_since is None:
                self.empty_since = now
            elif now-self.empty_since >= .28:
                self.stage = "capture"
                self.message = ""
            return

        q = self.track
        if q and (now-q[-1][0] > self.MAX_GAP or (not hands and received-q[-1][0] > self.MAX_AGE)):
            self._reset_track()
        if not hands:
            self.message = "Briefly lost hand" if q else "No hand detected. Move closer."
            return
        if len(hands) != 1:
            self._reset_track()
            self.message = "Show only one hand"
            return
        hand = hands[0]
        if hand.side not in ("Left","Right"):
            self._reset_track()
            self.message = "Side unclear. Face palm toward lens."
            return
        if hand.side in self.bindings:
            self._reset_track()
            self.message = "Same hand detected. Try the other."
            return

        # Camera frames are owned by the pipeline and never reused. Keep just
        # one for manual capture, including across a brief tracking dropout.
        self.snapshot = (now,frame,hand)
        q.append((now,hand.side))
        while now-q[0][0] > 1.0:
            q.popleft()
        # Translation does not change handedness. Require several agreeing
        # readings, but don't restart the hold when a palm moves in the frame.
        votes = sum(side == hand.side for _,side in q)
        self.progress = min(1., (now-q[0][0])/self.HOLD, votes/3)
        self.message = "Hand detected. Capturing..."
        if self.progress >= 1.:
            if votes*3 >= len(q)*2:
                self.freeze(received)
            else:
                self.message = "Side fluctuating. Check your palm."

    def assign(self, physical):
        if (self.stage!="assign" or physical not in ("Left","Right") or
                physical in self.bindings.values()):
            return False
        self.bindings[self.candidate] = physical
        self.stage = "review" if len(self.bindings)==2 else "clear"
        self.candidate = None
        self._reset_track()
        self.message = ""
        return True

    def save(self,path):
        if self.stage != "review" or len(self.bindings)!=2:
            raise ValueError("Both hands must be assigned first")
        result = self.preview
        result.save(path)
        return result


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
