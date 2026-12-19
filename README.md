# JARVIS

Trying to be like Tony Stark

JARVIS Hands turns a local webcam into orbit, pan and zoom controls for a 3D viewport. It ships a practice scene and a versioned process interface. Each application owns its camera transform. The worker sends no keyboard, mouse or CAD editing commands.

## First run on Windows

Use Git and 64-bit Python 3.12. Open the privacy shutter and close any other camera app. From PowerShell in an empty working directory run

```powershell
git clone https://github.com/jcricha007/JARVIS.git
Set-Location .\JARVIS
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

Setup creates a dedicated environment in `%LOCALAPPDATA%\JARVIS\venv`, installs the package and retrieves [Google's Hand Landmarker model](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) once with a pinned SHA-256. The demo starts at a requested 1280 × 720, 30 fps. Confirm the preview shows the correct camera. Try `-Camera 1` on setup if needed. Setup saves the index in `%LOCALAPPDATA%\JARVIS\camera.txt`. Use `-Python C:\path\to\python.exe` to choose the interpreter when creating the environment.

1. Center the webcam above your screen and angle it down until both hands fit. Keep your fingertips visible and your hands apart.
2. Show an open hand until **Ready**. Touch thumb to index finger, hold briefly, then move the pinch to orbit.
3. Pinch with both hands. Translate together to pan or change their separation to zoom. Open both hands before returning to one-hand control.
4. Use **R** to recenter, **Space** to pause motion and **Q** to quit. Quit before opening a host application. Pause keeps the camera preview running.

To repeat without setup, run

```powershell
$jarvis = Join-Path $env:LOCALAPPDATA 'JARVIS'
& "$jarvis\venv\Scripts\python.exe" -I -m jarvis_hands demo --camera (Get-Content "$jarvis\camera.txt")
```

Try `--width 1920` for more detail, `--gain 0.7` for slower motion or `--pinch 0.4` if your pinch rarely registers. Adjust lighting and framing first. Tracking loss, abrupt position jumps and long frame gaps require a fresh open gesture. A single RGB camera cannot measure absolute hand depth. Crossing or obscuring hands can interrupt control. The application processes frames in memory on the local machine and does not record video.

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
{"v":1,"t":123.45,"mode":"pan_zoom","dx":0.01,"dy":-0.02,"zoom":1.04}
```

- `t` is capture time in local Python monotonic seconds. Never apply a backlog after a slow render.
- `release`, `ready` and `hold` produce no movement. Show a prompt to open hands on release.
- `orbit` gives incremental mirrored x-right and y-down displacement in image widths. Start with 180 degrees per image width.
- `pan_zoom` uses the same units for translation. Multiply view magnification by zoom. A value above one moves closer.
- Each axis is capped at ±0.08 per frame. Zoom lies between exp(-0.18) and exp(0.18). Reject nonfinite or unfamiliar packets.

For in-process use, pass a list of `jarvis_hands.Hand(x, y, gap)` measurements and monotonic seconds to `Controller.update`. Gap is thumb-to-index distance divided by palm width. Start each session with a new controller. Other trackers can supply the same measurements.

## Development

Run `python -m pip install .`, `python -m jarvis_hands setup` and `python -m unittest discover -s tests -v`. The model smoke test uses a blank frame. Validate real gesture accuracy, latency and camera selection at the target desk. After updates rerun setup to refresh the installed copy.
