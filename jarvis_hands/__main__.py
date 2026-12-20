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


def emit(**fields):
    print(json.dumps(dict(v=3, **fields), allow_nan=False), flush=True)


def watch_pipe():
    # A host owns this worker. Even a blocked camera read cannot outlive its pipe.
    while os.read(0, 1):
        pass
    os._exit(0)


def run(args):
    from .vision import camera, cv2, detect, detector, model_file
    if args.command == "setup":
        print(model_file(download=True))
        with detector():
            print("Hand detector ready")
        return
    if args.command == "demo":
        from .desk import main as desktop
        return desktop(["--camera",str(args.camera)])
    from .desk_camera import Mirror
    control = Session(Mirror.load(args.base/f"desk-direction-{args.camera}.json"),args.gain,args.pinch)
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
    parser.add_argument("command", choices=("setup", "demo", "stream"), nargs="?", default="demo")
    parser.add_argument("--camera", type=int)
    parser.add_argument("--width", type=int, choices=(1280, 1920), default=1280)
    parser.add_argument("--pinch", type=float, default=.32)
    parser.add_argument("--gain", type=float, default=1.)
    parser.add_argument("--parent-pipe", action="store_true", help="Exit when stdin closes")
    args = parser.parse_args()
    args.base = Path(os.environ.get("LOCALAPPDATA") or Path.home()/".cache")/"JARVIS"
    if args.camera is None:
        try:
            args.camera = int((args.base/"camera.txt").read_text().strip())
        except (OSError,ValueError):
            args.camera = 0
    if not 0<=args.camera<=31 or not .2<=args.gain<=3 or not .15<=args.pinch<=.6:
        parser.error("Invalid camera, gain or pinch")
    if args.command == "stream" and args.parent_pipe:
        threading.Thread(target=watch_pipe, daemon=True).start()
    try:
        run(args)
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        if args.command == "stream":
            emit(error=str(exc)[:300])
        print(f"JARVIS: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
