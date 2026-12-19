import argparse
from dataclasses import asdict
import json
import os
import sys
import threading
import time

from .gestures import Controller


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
    demo = None
    if args.command == "demo":
        from .demo import Demo
        demo = Demo()
    control = Controller(args.pinch, args.gain)
    paused = False
    name = "JARVIS"
    with detector() as engine:
        cap = camera(args.camera, args.width)
        try:
            prev, stamp, fps = time.monotonic(), -1, 0
            while True:
                ok, frame = cap.read()
                now = time.monotonic()
                if not ok or frame is None:
                    raise RuntimeError("Camera disconnected or returned no image.")
                stamp = max(stamp+1, int(now*1000))
                frame = cv2.flip(frame, 1)
                hands, points = detect(engine, frame, stamp)
                motion = control.update([], now) if paused else control.update(hands, now)
                if demo is None:
                    emit(t=now, **asdict(motion))
                    continue
                fps = .85*fps + .15/max(.001, now-prev)
                prev = now
                demo.move(motion)
                image = demo.render(frame, points, "paused" if paused else motion.mode, fps, hands)
                cv2.imshow(name, image)
                key = cv2.waitKey(1) & 255
                if key in (27, ord("q")) or cv2.getWindowProperty(name, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if key == 32:
                    paused = not paused
                    control.reset()
                if key == ord("r"):
                    demo.reset()
                    control.reset()
        finally:
            cap.release()
            if demo:
                cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description="Local hand navigation")
    parser.add_argument("command", choices=("setup", "demo", "stream"), nargs="?", default="demo")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, choices=(1280, 1920), default=1280)
    parser.add_argument("--pinch", type=float, default=.32)
    parser.add_argument("--gain", type=float, default=1.)
    parser.add_argument("--parent-pipe", action="store_true", help="Exit when stdin closes")
    args = parser.parse_args()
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
