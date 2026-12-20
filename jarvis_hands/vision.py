"""The only module responsible for camera access and hand inference."""
from hashlib import sha256
import os
from pathlib import Path
import tempfile
import sys
from urllib.request import urlopen

import cv2
import mediapipe as mp

from .gestures import Hand

URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
       "hand_landmarker/float16/1/hand_landmarker.task")
DIGEST = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"


def model_file(download=False):
    if getattr(sys,"frozen",False):
        bundled=Path(sys._MEIPASS)/"models"/"hand-v1.task"
        if bundled.is_file() and sha256(bundled.read_bytes()).hexdigest()==DIGEST:
            return bundled
        raise RuntimeError("Bundled hand model failed validation. Reinstall JARVIS.")
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "JARVIS"
    path = folder / "hand-v1.task"
    if path.is_file() and sha256(path.read_bytes()).hexdigest() == DIGEST:
        return path
    if not download:
        raise RuntimeError("Model missing or damaged. Run setup.ps1 or jarvis-hands setup.")
    with urlopen(URL, timeout=45) as response:
        data = response.read(10_000_000)
    if sha256(data).hexdigest() != DIGEST:
        raise RuntimeError("Unexpected model checksum. Download discarded.")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, path)
    return path


def detector():
    vision = mp.tasks.vision
    return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=model_file().read_bytes()),
        running_mode=vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=.6, min_hand_presence_confidence=.6,
        min_tracking_confidence=.55))


def hand_side(labels):
    if not labels:
        return ""
    label = labels[0]
    for name in (label.category_name, label.display_name):
        side = (name or "").strip().capitalize()
        if side in ("Left","Right"):
            return side
    # The pinned hand-v1 classifier exposes these IDs even without text.
    return {0: "Right", 1: "Left"}.get(label.index, "")


def detect(engine, frame, timestamp_ms):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = engine.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                              data=rgb), timestamp_ms)
    height, width = frame.shape[:2]
    try:
        hands = [Hand.measure(points, width/height, world, hand_side(labels),
                              labels[0].score if labels else 0.)
                 for points, world, labels in zip(result.hand_landmarks,
                                                  result.hand_world_landmarks, result.handedness)]
    except ValueError:
        hands = []
    return hands, result.hand_landmarks


def camera(index, width, *, mjpg=False):
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
    if not cap.isOpened() and os.name == "nt":
        cap.release()
        cap = cv2.VideoCapture(index, cv2.CAP_MSMF)
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(f"Can't open camera {index}. Check camera permissions, "
                           "close other camera apps or try another index.")
    if mjpg and os.name == "nt":
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, width*9//16)
    cap.set(cv2.CAP_PROP_FPS, 30)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap
