"""Opt-in desktop checks. Store timings and outcomes, never images or landmarks."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
import time
import numpy as np
from .settings import config_dir,atomic

TASKS=(
    ("pan","Move your right index sideways"),
    ("zoom_in","Open a right pinch with your other fingers extended"),
    ("orbit","Move a right fist sideways"),
    ("brake","Raise your left index to brake"),
    ("explode","Spread upright prayer hands"),
    ("rotate","Grip with two fists and turn them"),
    ("move","Open your left palm and drag with the right index"),
    ("turn","Open your left palm and twist a right fist"),
    ("compress","Bring upright palms closer"),
    ("rotate","Tilt the line between your two fists"),
)
SECOND=tuple(("zoom_out","Close a right pinch with your other fingers extended")
             if mode=="zoom_in" else (mode,hint) for mode,hint in TASKS)
TRIALS=TASKS+SECOND+(("next","Swipe two left fingers to the right"),
                ("previous","Swipe two left fingers to the left"))*10


def movement(action):
    if action.step:
        return "next" if action.step>0 else "previous"
    if action.name=="separate" and action.x:
        return "explode" if action.x>0 else "compress"
    if action.name=="zoom" and action.y:
        return "zoom_in" if action.y>0 else "zoom_out"
    if action.name=="brake" or action.x or action.y or action.twist:
        return action.name
    return None


class Qualification:
    def __init__(self,camera,mode="guided",output=None):
        self.camera=camera
        self.mode=mode
        self.output=Path(output) if output else config_dir()/"desktop-check.json"
        self.started=None
        self.last=None
        self.times=[]
        self.rates=[]
        self.counts=Counter()
        self.trials=[]
        self.failures=0
        self.phase="ready" if mode=="guided" else mode
        self.last_motion=None
        self.unintended=0
        self.first=None
        self.gaps=0
        self.brakes=[]
        self.locked_frames=0
        self.hand_frames=0

    def begin(self):
        if self.phase=="ready":
            self.phase="clear"
            self.clear_since=None

    def prompt(self):
        if self.phase=="ready":
            return "Desktop check   /   Verify the camera and hand labels, then press N to begin."
        if self.phase=="done":
            return "Check complete   /   Close to save the report."
        if self.mode!="guided":
            return f"{self.mode.upper()}   /   {self.elapsed:.0f} s    •    {self.unintended} idle activations"
        if self.phase=="clear":
            return "Lower both hands before the next check."
        return f"{len(self.trials)+1} / {len(TRIALS)}     {TRIALS[len(self.trials)][1]}"

    @property
    def elapsed(self):
        return 0 if self.started is None else self.last-self.started

    def record(self,stamp,a,age,hands,rate=0.,locked=False):
        if self.phase in ("done","ready"):
            return
        if self.started is None:
            self.started=stamp
        if self.last is not None and stamp-self.last>.5:
            self.gaps+=1
        self.last=stamp
        self.times.append(age)
        if rate>0:
            self.rates.append(rate)
        self.counts[a.name]+=1
        self.locked_frames+=int(locked)
        self.hand_frames+=int(hands>0)
        event=movement(a)
        if a.name=="brake":
            self.brakes.append(age)
        if self.mode=="idle":
            if event and event!=self.last_motion:
                self.unintended+=1
            self.last_motion=event
        if self.mode!="guided":
            if self.elapsed >= (600 if self.mode=="idle" else 3600):
                self.phase="done"
                self.finish()
            return
        if self.phase=="clear":
            if hands:
                self.clear_since=None
            elif self.clear_since is None:
                self.clear_since=stamp
            elif stamp-self.clear_since>=.65:
                self.first=stamp
                self.phase="task"
            return
        if event or stamp-self.first>=7:
            expected=TRIALS[len(self.trials)][0]
            self.trials.append(dict(expected=expected,observed=event,correct=expected==event))
            self.phase="done" if len(self.trials)==len(TRIALS) else "clear"
            self.clear_since=None
            self.finish()

    def report(self):
        def score(swipe):
            group=[t["correct"] for t in self.trials if (t["expected"] in ("next","previous"))==swipe]
            return sum(group)/len(group) if group else None
        warnings=[]
        if self.phase!="done":
            warnings.append("incomplete")
        if self.gaps or self.failures:
            warnings.append("camera interruption")
        if self.counts["disabled"] or self.locked_frames:
            warnings.append("controls disabled or view locked")
        if self.mode in ("guided","soak") and not self.hand_frames:
            warnings.append("no hand input")
        return dict(version="0.1.0-rc1",mode=self.mode,platform=sys.platform,camera=self.camera,
                    date=datetime.now().astimezone().isoformat(),complete=self.phase=="done",
                    seconds=round(self.elapsed,2),frames=len(self.times),gaps_over_500ms=self.gaps,
                    warnings=warnings,hand_frames=self.hand_frames,locked_frames=self.locked_frames,
                    camera_errors=self.failures,camera_fps=float(np.median(self.rates)) if self.rates else None,
                    tracking_fps=round((len(self.times)-1)/self.elapsed,2) if self.elapsed else None,
                    p95_processing_ms=round(float(np.percentile(self.times,95)),2) if self.times else None,
                    max_detected_brake_frame_ms=round(max(self.brakes),2) if self.brakes else None,
                    intentional_accuracy=score(False),swipe_accuracy=score(True),
                    idle_activations=self.unintended if self.mode=="idle" else None,
                    modes=dict(self.counts),trials=self.trials)

    def finish(self):
        atomic(self.output,json.dumps(self.report(),indent=2,allow_nan=False))


def replay(path):
    """Replay a local video for which the operator has permission."""
    import cv2
    from .vision import detector,detect
    from .session import Session
    from .desk_scene import Scene
    cap=cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError("Cannot open local video")
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not 0<fps<1000:
            raise ValueError("Video requires a valid frame rate")
        scene=Scene()
        session=Session()
        counts=Counter()
        i=0
        times=[]
        with detector() as engine:
            while True:
                ok,frame=cap.read()
                if not ok:
                    break
                start=time.monotonic()
                h,w=frame.shape[:2]
                if w>640:
                    frame=cv2.resize(frame,(640,round(640*h/w)))
                hands,_=detect(engine,cv2.flip(frame,1),round(i*1000/fps))
                a=session.update(hands,i/fps,scale=scene.scale)
                scene.apply(a)
                counts[a.name]+=1
                times.append(1000*(time.monotonic()-start))
                i+=1
        if not i:
            raise ValueError("No readable frames")
        return dict(source="offline replay",frames=i,modes=dict(counts),
                    p95_inference_and_control_ms=round(float(np.percentile(times,95)),2))
    finally:
        cap.release()
