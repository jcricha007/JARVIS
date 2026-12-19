# JARVIS

Trying to be like Tony Stark

JARVIS Hands 0.3 turns a local webcam into navigation, locking and exploded-view controls for a 3D viewport. It ships a practice scene and a versioned process interface. Each application owns its camera transform. The worker sends no keyboard, mouse or CAD editing commands.

## First run on Windows

Use Git and 64-bit Python 3.12. Open the privacy shutter and close any other camera app. From PowerShell in an empty working directory run

```powershell
git clone https://github.com/jcricha007/JARVIS.git
Set-Location .\JARVIS
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

Setup creates a dedicated environment in `%LOCALAPPDATA%\JARVIS\venv`, installs the package and retrieves [Google's Hand Landmarker model](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) once with a pinned SHA-256. The demo starts at a requested 1280 × 720, 30 fps. Confirm the preview shows the correct camera. Try `-Camera 1` on setup if needed. Setup saves the index in `%LOCALAPPDATA%\JARVIS\camera.txt`. Use `-Python C:\path\to\python.exe` to choose the interpreter when creating the environment.

## Controls

Frame both hands with room to move. The first frame sets a reference. There is no activation sequence. The active control lights up in the demo.

| Motion | Result |
| --- | --- |
| One hand, thumb and index touching, open the gap | Zoom in |
| One hand, thumb and index apart, close the gap | Zoom out |
| Right index only, thumb tucked, move the fingertip | Pan in any direction |
| Thumb, index and middle extended, twist the forearm | Roll about the viewing axis |
| Left index only, thumb tucked, even while using the right hand | Lock or resume hand controls |
| Two open hands, spread or bring together | Explode or reassemble |
| Two loose fists, move both to the side or up and down | Turn or tilt, keeping part spacing fixed |
| Two loose fists, raise one while lowering the other | Roll without changing part spacing |
| Only the pinky raised on each hand | Lock or resume hand controls |

### Hold a view

Show the left index or both pinkies until **View locked** appears. Motion stops on the first detected frame. The lock engages after 160 ms and persists through tracking loss. Lower the signal for at least 300 ms. Show either lock signal again until **Release to resume** appears, then lower it. The next gesture begins with a new reference. The lock applies to gesture input in this session. Mouse controls and explicit reset remain available.

### Inspect an assembly

Spread open hands to separate the six fasteners. Close both hands into loose fists, as if grabbing the assembly on opposite sides. Move together to turn it or twist like a steering wheel. Open both hands to return to separation control. Keep them apart and avoid crossing. The camera tracks projected grip movement and twist. It cannot measure physical depth directly. A short pause during grip changes prevents unintended separation.

### Troubleshooting

The preview shows estimated handedness and extended fingers (T thumb, I index, M middle, R ring, P pinky). Look for `Right -I---` when panning and `TIM--` for roll. For zoom, extend the thumb away from the palm and curl the middle finger. Use an oblique angle if fingers overlap. Roll works without pointing directly into the lens. Lower your hand to reposition without undoing a zoom. Use **R** to reset the demo and its lock, **Space** to pause motion and **Q** to release the camera. Gaps longer than 350 ms reset the reference while retaining the lock.

## Update an existing Windows installation

Close the old demo first. Run these commands from the JARVIS checkout. Setup remembers your last camera index.

```powershell
git pull --ff-only origin main
if ($LASTEXITCODE -eq 0) {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
}
```

To repeat without setup, run

```powershell
$jarvis = Join-Path $env:LOCALAPPDATA 'JARVIS'
& "$jarvis\venv\Scripts\python.exe" -I -m jarvis_hands demo --camera (Get-Content "$jarvis\camera.txt")
```

Try `--width 1920` for more detail, `--gain 0.7` for slower motion or `--pinch 0.4` to treat a slightly wider starting gap as a pinch. Adjust lighting and framing first. Tracking loss, abrupt position jumps and long frame gaps reset the motion reference. A single RGB camera cannot measure absolute hand depth. Crossing or obscuring hands can interrupt control. The application processes frames in memory on the local machine and does not record video.

## Integrate another viewport

Start the installed worker as a child process. One worker owns one camera. No network port or additional packages are required in the host. In Python for Windows, use

```python
import os, subprocess
from pathlib import Path

root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS"
index = int((root / "camera.txt").read_text().strip())
worker = subprocess.Popen(
    [str(root / "venv/Scripts/python.exe"), "-I", "-m", "jarvis_hands",
     "stream", "--camera", str(index), "--parent-pipe"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    creationflags=subprocess.CREATE_NO_WINDOW,
)
```

Drain stdout off the UI thread. Each line is one JSON document. Keep stderr separate. Close stdin to stop the worker, wait for exit and release the handle. Only apply recent packets to the active foreground viewport on its UI thread. Discard old input on focus changes and stop the worker on hide or close. A terminal error packet contains `v` and `error`. Treat EOF as a stop.

```json
{"v":3,"t":123.45,"mode":"pan","dx":0.01,"dy":-0.02,"zoom":1.0,"roll":0.0,"spread":0.0,"yaw":0.0,"pitch":0.0}
```

Version 3 adds view locking and two-hand rotation. Update consumers before launching the new worker.

- `t` is capture time in local Python monotonic seconds. Discard stale frames.
- `idle`, `hold`, `locked` and `resume` stop movement. A stationary hand may report an active mode with zero movement.
- `zoom` multiplies view magnification by zoom, from exp(-0.65) to exp(0.65).
- `pan` adds mirrored x-right and y-down image-width deltas, limited to ±0.10 per frame.
- `roll` adds signed degrees clockwise as seen by the user, limited to ±30 per frame.
- `rotate` applies yaw, pitch and roll in screen space. Each is limited to ±20 degrees per frame. Keep the view center, scale and assembly offsets fixed.
- `assembly` adds spread, limited to ±0.35, to a display-only explosion fraction clamped to [0, 1]. Ignore it for single parts. Restore original positions when closing. Do not update design or export coordinates.

Reject nonfinite or unfamiliar packets. A new mode starts at zero motion. Never mix simultaneous controls.

For in-process use, convert each tracked hand with `Hand.measure(image_landmarks, width/height, world_landmarks, handedness_label)`. Feed the list and monotonic seconds to `Controller.update` once per frame. For an alternative sensor supply the corresponding normalized palm position, gap, three-finger pose, knuckle angle, side (Left or Right), finger mask and index tip in `Hand`. Use mirrored coordinates with horizontal and vertical distances expressed in image widths.

## Development

Run `python -m pip install .`, `python -m jarvis_hands setup` and `python -m unittest discover -s tests -v`. The model smoke test uses a blank frame. Validate real gesture accuracy, latency and camera selection at the target desk. After updates rerun setup to refresh the installed copy.
