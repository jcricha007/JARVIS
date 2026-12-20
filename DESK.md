# JARVIS Desk trial

This opt-in webcam demo explores camera and assembly controls. The standard demo and stream protocol are unchanged. This trial has no connection to your CAD files.

## Run on Windows

Close the original demo. From the trial checkout, use the existing JARVIS environment. For a first installation run setup.ps1 with -InstallOnly first.

```powershell
& "$env:LOCALAPPDATA\JARVIS\venv\Scripts\python.exe" -m jarvis_hands.desk
```

The trial reads your saved camera index. Add --camera 1 to override it. Adjust the camera so both hands fit while your elbows rest on the desk. Use small movements. The mirrored preview shows the detected hand sides and poses.

## Basic controls

Relax your hands or lower them out of frame to stop. Start a new pose briefly before moving. Each new motion starts from the current position. The first 100 ms let you form the gesture. Reposition while relaxed to get another stroke.

| Intent | Gesture |
| --- | --- |
| Pan | Right thumb and index pinch, other fingers relaxed and extended. Move across the image. |
| Turn and tilt | Right loose fist. Drag horizontally or vertically. |
| Roll | Twist the same fist like a knob. |
| Zoom | Right index only. Move the hand up for closer or down for farther. |
| Lock or unlock camera | Hold a left fist for half a second. Relax between toggles. |
| Select | Point with your left index. Sweep left or right about 8% of the camera width. Relax before the next step. |
| Explode or reassemble | With the camera unlocked, pinch on both hands and change their separation. |
| Move selected target | Show your open left palm, then use the right pinch and drag. |
| Rotate selected target | Keep the left palm open and drag or twist the right fist. |

The left fist immediately stops movement. Holding it toggles the camera lock. The lock freezes view motion and global separation, while still allowing deliberate selection and two-hand edits. For a full stop, relax both hands. After losing the left hand during an edit, relax the right hand before attempting a camera gesture.

The highlighted row is the active target. Full assembly moves every part. Cover assembly includes the plate, hub and fastener set. Moving the fastener set moves its four bolts together. A single bolt moves about its own center. Translation lies in the current screen plane. Changing the view lets you reposition from another angle. Separation and all poses are display-only. The trial does not solve mates, enforce collisions or save changes.

Z undoes a continuous manipulation. R restores the initial scene. Space toggles the camera lock. Q quits and releases the camera.

## Desk check

Spread the coupling. Frame a bolt and lock the camera. Swipe to Fastener set, show the left palm, then lift the entire set with a right pinch. Release the pinch. Swipe to Bolt 1 and shift just that bolt. Turn it with the right fist while the left palm remains open. Undo twice and check the view framing and adjacent bolts. Finally drop the left hand mid-drag and verify that the camera stays still.
