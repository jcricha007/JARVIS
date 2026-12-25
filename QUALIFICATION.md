# Desktop qualification

Run these checks on the target Windows PC with the Brio 101, in normal desk lighting. Close other webcam apps. Use the same checkout throughout the test. The candidate installs separately from the normal Python environment and uses the same local camera preferences. No design files are needed.

## 1. Guided check

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Desktop.ps1
```

Choose the Brio in Settings if necessary. Show only the left index. It should brake immediately. Use C if the hands are swapped and M if motion is backwards. Practice a right-hand pan, then lower both hands. Leave controls on and the view unlocked. Press N to start.

Follow each prompt and lower both hands completely between trials. With no hands visible for 0.65 seconds the next prompt appears. You have seven seconds per prompt. The first moving gesture, swipe step or brake scores the trial. The test checks the direction of zoom, assembly spacing and swipes. Other gestures score by action type. Verify the actual movement visually. After 20 general prompts and 20 left-hand swipes close the window to print the summary.

The script saves a timestamped desktop-*.json report in `%LOCALAPPDATA%\JARVIS`. A partial run saves the trials completed so far. Review warnings, trial order and missed actions. A complete run only means all trials or the requested duration finished. Rerun if controls were disabled, tracking was interrupted or the camera was locked. Switching cameras starts a new check. The script returns a failure on setup, dependency, test, startup or report errors. It leaves acceptance of measured results to the operator.

## 2. Manual interaction checks

- Brake while panning. Reposition the right hand and release the brake. Check for a stationary view until the next intentional motion. Lock with a left fist, remove both hands and return. Verify that the camera remains fixed.
- Turn the assembly with two fists in both compressed and exploded states. Test horizontal movement, push-pull, pitch and roll. Check the explosion percentage and selected row stay fixed. Lose one hand mid-turn and verify no unexpected orbit.
- Swipe left and right. Confirm each stroke advances one row and the return stroke does not advance another. Move a fastener set and one bolt separately with the left palm open. Check that dropping the palm stops the edit. Test undo, redo, focus, isolate and restore.
- Disable controls and move both hands. Verify no motion. Check that toggling the preview, changing sensitivity and restarting preserve preferences.
- Unplug and reconnect the camera outside a scored run. Verify recovery without a jump, then quit and confirm another camera app can take ownership.

## 3. Idle and stability checks

Run each separately from the same checkout. Omit -SkipInstall after changing candidate builds.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Desktop.ps1 -Mode idle -SkipInstall
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Desktop.ps1 -Mode soak -SkipInstall
```

For idle, work normally at the desk for ten minutes without deliberately gesturing. For soak, keep the window open for an hour and exercise both one- and two-hand gestures throughout. Each timer starts on the first received frame. Close the window when the check finishes. Monitor memory, responsiveness and unexpected motion during the hour.

| Measure | Candidate target |
| --- | --- |
| Capture and tracking | 30 fps requested, at least 28 processed fps |
| Frame processing | p95 below 75 ms |
| General gestures | At least 19 of 20 correct |
| Selection | At least 19 of 20 correct with no duplicate steps on return |
| Brake | Stop within 100 ms of the physical signal |
| Idle | Zero unintended activations in ten minutes |
| Stability | 60 minutes without a crash, hang, camera error or unexplained gap over 500 ms |
| Data integrity | No design changes from navigation or display-only assembly edits |

Frame timing starts when the camera read returns and ends after processing and any requested movement repaint. It excludes camera exposure, driver buffering and monitor scanout. The maximum detected brake frame time measures software processing. To check the physical brake target independently, film the hand and display together with a high-frame-rate camera and count frames from the raised index to the last motion. Review idle events manually for wrong signals or missed movement. Use a separate host acceptance test for design integrity once a host exists.

## 4. Standalone Windows build

Follow the build instructions in [README](README.md). Install as a regular user, verify offline startup and run the Start menu desktop check with the Brio. Verify the worker starts from the installed folder and the camera is available after exit. Uninstall and check the app and shortcuts are removed. User profiles and reports remain in LocalAppData.

## Optional offline video replay

With permission from everyone in a local clip, run the following in the candidate environment. Use raw camera orientation. Replay mirrors each frame for inference and uses default controls. It summarizes mode counts and inference time. It cannot measure physical latency or classify intended actions without manual review.

```powershell
$python = "$env:LOCALAPPDATA\JARVIS\candidate\venv\Scripts\python.exe"
& $python -I -m jarvis_hands replay --video .\sample.avi --consent
```

The desktop check saves timings, counts and outcomes only. No video or landmarks are included in the report.
