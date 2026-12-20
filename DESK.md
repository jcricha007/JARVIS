# JARVIS Desk 0.6 trial

This opt-in webcam demo explores camera and assembly controls. The standard demo and stream protocol are unchanged. This trial has no connection to your CAD files.

## Run on Windows

Close the original demo. From the trial checkout, use the existing JARVIS environment. For a first installation run setup.ps1 with -InstallOnly first.

```powershell
& "$env:LOCALAPPDATA\JARVIS\venv\Scripts\python.exe" -m jarvis_hands.desk
```

The trial reads your saved camera index. Add --camera 1 to override it. Adjust the camera so both hands fit while your elbows rest on the desk. Use small movements. The mirrored preview shows the detected hand sides and poses.

## Assign your hands

Desk opens setup automatically for a new camera index or a profile from 0.4. Press **C** anytime to start over, or launch with `--calibrate` to reopen setup even for a saved profile. The model stays still throughout setup.

1. Show either hand by itself, palm toward the camera. A green dot means you can capture it. Desk freezes the picture automatically after about 0.2 seconds of consistent detection. Press **Space** or click **Capture hand** to freeze it immediately.
2. Click **Left** or **Right**, or press **L** or **R**, according to the hand you raised. You can lower it before choosing.
3. Keep both hands out of view until prompted. Show the other hand, then confirm its label. If Desk sees the same hand twice, face your other palm squarely toward the lens.
4. Check the live labels. Move right and press **M** if the preview moves left. This flips horizontal motion without changing the hand labels. Use **C** to redo incorrect assignments.
5. Click **Save and continue** or press **Enter**, then lower both hands before starting a gesture. **Esc** cancels setup and keeps the previous settings.

If the frame stays live, check the message beside the preview. An amber dot during capture means the frame is ineligible. Show only one palm, check that you are using the other hand for the second step, and check the tracking rate and delay under the preview. Desk can use the last good frame during a brief dropout. It rejects frames more than 750 ms old for setup. The 200 ms motion cutoff still applies during normal use.

Desk saves only the hand and mirror settings per camera index, with no photos or video. In the model view, **M** flips horizontal motion and **H** swaps hand labels. These changes persist only after setup has been completed for that camera.

## Camera performance

Desk requests 1280 × 720 at 30 fps and Windows MJPG, then tracks a 640-pixel-wide frame. Capture, inference and drawing run concurrently, retaining only the latest sample at each stage. The two counters show measured input and displayed tracking rates, averaged over up to 30 intervals. Camera rate can vary with lighting and the device. If capture is close to 30 but tracking falls behind, check CPU load.

## Basic controls

Relax your hands or lower them out of frame to stop. Start a new pose briefly before moving. Each new motion starts from the current position. Most gestures allow 75 ms for you to form the pose. Zoom uses the first finger gap as a reference. Reposition while relaxed to get another stroke.

| Intent | Gesture |
| --- | --- |
| Pan | Point with the right index only, thumb tucked. Move the fingertip in any direction. |
| Turn and tilt | Right loose fist. Drag horizontally or vertically. |
| Roll | Twist the same fist like a knob. |
| Zoom | Open a right thumb-index pinch to zoom in. Close the gap to zoom out. Keep at least one other finger extended to distinguish a pinch from a fist. |
| Lock or unlock camera | Hold a left fist for half a second. Relax between toggles. |
| Select | Point with your left index. Sweep left or right about 6% of the camera width within 0.4 seconds. The progress indicator follows the swipe. Briefly pause at the end or relax before repeating. |
| Explode or reassemble | With the camera unlocked, pinch on both hands and change their separation. |
| Move selected target | Show your open left palm, then drag with the right index finger. |
| Rotate selected target | Keep the left palm open and drag or twist the right fist. |

The left fist immediately stops movement. Holding it toggles the camera lock. The lock freezes view motion and global separation, while still allowing deliberate selection and two-hand edits. For a full stop, relax both hands. After losing the left hand during an edit, relax the right hand before attempting a camera gesture.

The highlighted row is the active target. Full assembly moves every part. Cover assembly includes the plate, hub and fastener set. Moving the fastener set moves its four bolts together. A single bolt moves about its own center. Translation lies in the current screen plane. Changing the view lets you reposition from another angle. Separation and all poses are display-only. The trial does not solve mates, enforce collisions or save changes.

Z undoes a continuous manipulation. R restores the initial scene. Space toggles the camera lock. Q quits and releases the camera.

## Desk check

Spread the coupling. Frame a bolt and lock the camera. Swipe to Fastener set, show the left palm, then lift the entire set with your right index finger. Relax the hand. Swipe to Bolt 1 and shift just that bolt. Turn it with the right fist while the left palm remains open. Undo twice and check the view framing and adjacent bolts. Finally drop the left hand mid-drag and verify that the camera stays still.
