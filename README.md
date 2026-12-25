# JARVIS

JARVIS Desk 0.1.0-rc1 turns webcam gestures into 3D viewport controls. Practice on the included coupling, inspect subassemblies and turn the entire model while it is exploded. The desktop and the local worker share the same gesture engine. All practice transforms are temporary. JARVIS has no CAD file writer, mouse injection or keyboard injection.

**Release status** — Candidate for Windows evaluation. The Brio 101, the Windows installer and the long-duration checks still need native verification. No host application is required.

## Test the candidate on Windows

Use x64 Python 3.12 and a checkout of the candidate branch. Open the camera shutter and close any other webcam application. From PowerShell at the repository root run

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Desktop.ps1
```

The script installs this checkout into a dedicated candidate environment, verifies the detector, runs local tests, checks Qt startup and opens the guided test. If the wrong camera opens, use Settings or add `-Camera 1`. Check that your left index shows **Braked**. Use **C** to reverse hand assignments and **M** to mirror motion. Press **N** when ready. See [Desktop qualification](QUALIFICATION.md) for scoring, idle and stability tests.

For ordinary practice after this test run

```powershell
& "$env:LOCALAPPDATA\JARVIS\candidate\venv\Scripts\python.exe" -I -m jarvis_hands.desk
```

For a regular installation, `setup.ps1` installs or updates the regular worker in `%LOCALAPPDATA%\JARVIS\venv` and launches Desk. Pass `-InstallOnly` to skip launch. Use `-Python C:\path\to\python.exe` when creating an environment with a specific interpreter. Rerun setup after changing the checkout. The candidate has a separate Python environment. Both installations share camera settings, logs and the verified [Hand Landmarker model](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) in `%LOCALAPPDATA%\JARVIS`.

## Navigation and integration

- [Gesture and keyboard guide](DESK.md) covers braking, locking, selecting, manipulating parts and camera recovery.
- [Host API](HOST.md) describes the protocol 4 process adapter and per-viewport capabilities. The command line retains protocol 3 by default for older consumers.
- The Python distribution is `jarvis-hands 0.4.0rc1`, following package 0.3.0. The desktop product and worker protocol have independent versions.
- Live frames stay in memory. Reports contain outcomes and timings. The app keeps local rotating diagnostics in `events.log`. Hiding the preview or disabling gestures leaves capture running. Close the app to release the camera.

## Build a standalone Windows candidate

From a clean checkout on Windows x64 with the Python 3.12 launcher and Inno Setup 6.3 or later installed, run

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\windows\Build.ps1
```

The script uses a repository-local .venv, builds the Qt desktop and console worker, verifies the bundled model, runs the GUI startup check and compiles a per-user installer in dist. Pass `-PortableOnly` to skip Inno Setup and keep the entire dist\JARVIS folder together. Pass `-InnoCompiler` to select ISCC.exe. Build outputs are unsigned. Run a clean install, offline start, hardware check and uninstall before distribution.

## Development

Use `python -m pip install .`, `python -m jarvis_hands setup` and `python -m unittest discover -s tests -v`. The suite includes real inference on blank frames when the model is installed. The guided test measures performance at the target desk.
