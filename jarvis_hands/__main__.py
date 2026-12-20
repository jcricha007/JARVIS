import argparse
from dataclasses import asdict
import json
import os
import sys
import threading
import time

from pathlib import Path
from .session import Session
from .worker import legacy
from .host import FEATURES, packet, validate


def emit(**fields):
    print(json.dumps({"v":3, **fields}, allow_nan=False), flush=True)


def watch_pipe():
    # A host owns this worker. Even a blocked camera read cannot outlive its pipe.
    while os.read(0, 1):
        pass
    os._exit(0)


def run(args):
    from .vision import camera, cv2, detect, detector, model_file
    if args.command=="replay":
        from .qualification import replay
        if not args.video or not args.video.is_file() or not args.consent:
            raise ValueError("Use --video with a local file and --consent for authorized footage.")
        print(json.dumps(replay(args.video)))
        return
    if args.command == "setup":
        print(model_file(download=True))
        with detector():
            print("Hand detector ready")
        return
    if args.command == "demo":
        from .desk import main as desktop
        return desktop(["--camera",str(args.camera)])
    from .settings import Profile
    profile=Profile.load(args.camera)
    control = Session(profile.direction,args.gain,args.pinch or profile.pinch)
    control.gains=profile.gains
    if args.protocol==4:
        from .capture import CameraFeed
        from queue import Empty
        feed=CameraFeed(args.camera,args.width,retry=False)
        control.reset()
        try:
            seq=0
            while True:
                try:
                    sample=feed.samples.get(timeout=20 if seq==0 else 3)
                except Empty:
                    raise RuntimeError("Camera timeout") from None
                if isinstance(sample,Exception):
                    raise sample
                _,hands,now,_=sample
                action=control.update(hands,now,time.monotonic())
                data=packet(action,now,seq,control.controls.locked,args.features)
                validate(data,args.features)
                emit(**data)
                seq+=1
        finally:
            feed.close()
        return
    with detector() as engine:
        cap = camera(args.camera,args.width,mjpg=True)
        try:
            stamp = -1
            while True:
                ok, frame = cap.read()
                now = time.monotonic()
                if not ok or frame is None:
                    raise RuntimeError("Camera disconnected or returned no image.")
                stamp = max(stamp+1,int(now*1000))
                h,w = frame.shape[:2]
                if w>640:
                    frame=cv2.resize(frame,(640,round(640*h/w)))
                hands,_=detect(engine,cv2.flip(frame,1),stamp)
                action=control.update(hands,now,time.monotonic())
                emit(t=now,**asdict(legacy(action,control.controls.locked)))
        finally:
            cap.release()


def main():
    parser = argparse.ArgumentParser(description="Local hand navigation")
    parser.add_argument("command", choices=("setup", "demo", "stream","replay"), nargs="?", default="demo")
    parser.add_argument("--video",type=Path)
    parser.add_argument("--consent",action="store_true")
    parser.add_argument("--camera", type=int)
    parser.add_argument("--width", type=int, choices=(1280, 1920), default=1280)
    parser.add_argument("--protocol", type=int,choices=(3,4),default=3)
    parser.add_argument("--features", default=",".join(sorted(FEATURES)))
    parser.add_argument("--pinch", type=float)
    parser.add_argument("--gain", type=float, default=1.)
    parser.add_argument("--parent-pipe", action="store_true", help="Exit when stdin closes")
    args = parser.parse_args()
    args.base = Path(os.environ.get("LOCALAPPDATA") or Path.home()/".cache")/"JARVIS"
    if args.camera is None:
        try:
            args.camera = int((args.base/"camera.txt").read_text().strip())
        except (OSError,ValueError):
            args.camera = 0
    args.features=frozenset(args.features.split(","))
    if not args.features<=FEATURES:
        parser.error("Unsupported capabilities")
    if not 0<=args.camera<=31 or not .2<=args.gain<=3 or (args.pinch is not None and not .15<=args.pinch<=.6):
        parser.error("Invalid camera, gain or pinch")
    if args.command == "stream" and args.parent_pipe:
        threading.Thread(target=watch_pipe, daemon=True).start()
    try:
        run(args)
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        if args.command == "stream":
            if args.protocol==4:
                emit(v=4,kind="error",error=str(exc)[:300])
            else:
                emit(error=str(exc)[:300])
        print(f"JARVIS: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
