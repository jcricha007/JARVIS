# JARVIS Desk 0.1.0-rc1

Use the [Windows instructions](README.md) to launch Desk. Frame both hands comfortably with your elbows supported. Lower both hands briefly after connecting. A small gap between your fingers and the edge of the image helps tracking.

## Reverse controls

Desk opens directly on the model. Point with just your left index finger. You should see **Braked**. If it pans instead, click **Reverse controls** or press **C** to swap the left and right hand assignments. **H** also works. If your right index pans left when you move right, click **Mirror** or press **M**. This flips horizontal motion, rotation direction, the preview and swipe direction while keeping the hand assignments.

Both switches show their current state and are saved independently per camera. Existing hand and mirror preferences carry over. Relax your hands after changing a switch. Old launch commands with `--calibrate` still open the model directly.

## Brake and select

Raise just your left index to stop motion immediately. While **Braked** is visible, reposition your right hand or change from one gesture to another. Lower your left hand to resume from the new position. A short delay covers brief tracking gaps. The next movement starts a separate undo step. The brake preserves the selected part and the camera lock.

To select a part, extend the **left index and middle fingers together**, with the ring and little fingers curled. Sweep both fingertips horizontally about 5% of the preview width in under half a second. Swipe right for the next row and left for the previous row. Watch the swipe percentage under Tracking. One stroke advances one row. Return promptly to center and pause briefly, or lower your hand before repeating. Curl your middle finger to brake and cancel an unfinished swipe.

## Exploded view

Unlock the camera and bring your palms together in front of your chest, fingers up and palms facing each other. Leave a small gap if the camera sees only one hand. Keep your hands at about the same height. When a green line connects the two palm markers and **Explode** appears, move your hands apart horizontally to explode the assembly. Bring them back together to compress it.

Lower both hands to keep the current spacing. You can start with your palms apart to compress later. Each stroke starts at the current exploded percentage, so joining your palms never resets the view. If tracking briefly loses a hand, spacing pauses and resumes from the newly detected distance. The right pinch still controls zoom.

## Rotate the whole assembly

Hold two loose fists apart as though gripping the sides of the object. Wait for the amber line and **Rotate assembly**. The whole model turns about its current center, even with a bolt selected or the camera locked. The highlighted selection, camera position and explosion level stay fixed.

| Motion | Result |
| --- | --- |
| Push one fist toward the webcam and pull the other toward you | Turn the assembly left or right. Moving both fists sideways also works. |
| Raise or lower both fists together | Tilt the assembly up or down. |
| Raise one fist and lower the other | Roll the assembly like a steering wheel. |

Push-pull uses changes in relative palm size to estimate depth. If your wrists turn or tracking is noisy, use the sideways motion. Moving your fists farther apart leaves assembly spacing unchanged. Switch to upright prayer hands to adjust spacing.

Open both fists to finish the turn. Grip again to continue from the current orientation. A brief loss of one fist pauses motion, and tracking resumes from a fresh reference. If one fist stays closed, release it before switching to a single-hand control. The left index still brakes immediately. Press **Z** to undo a turn.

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
| Rotate whole assembly | Hold two loose fists apart. Turn, tilt or roll as described above. |
| Lock or unlock camera | Hold a left fist by itself for half a second. Relax between toggles. |
| Brake | Hold up only the left index. Lower the hand to resume. |
| Select | Swipe the left index and middle fingers together. Left selects the previous part and right selects the next. |
| Explode or reassemble | Hold upright palms facing each other. Spread to explode and close to compress. |
| Move selected target | Show your open left palm, then drag with the right index finger. |
| Rotate selected target | Keep the left palm open and drag or twist the right fist. |

Hold a left fist for half a second to toggle the persistent camera lock. The lock freezes view motion and global separation, while still allowing deliberate selection and two-hand edits. For a full stop, relax both hands. After losing the left hand during an edit, relax the right hand before attempting a camera gesture.

The highlighted row is the active target. Full assembly moves every part. Cover assembly includes the plate, hub and fastener set. Moving the fastener set moves its four bolts together. A single bolt moves about its own center. Translation lies in the current screen plane. Changing the view lets you reposition from another angle. Separation and all poses are display-only. Desk does not solve mates, enforce collisions or save changes.

## Keyboard and workspace

| Control | Effect |
| --- | --- |
| D | Disable or enable all gesture controls. The preview and manual buttons remain available. |
| Space | Toggle camera lock. Deliberate two-hand edits and selection remain available. |
| P | Toggle precision for small adjustments. |
| F / G / I | Fit the assembly, focus the selected node or toggle isolation. |
| Z / Y | Undo or redo one continuous stroke. Ctrl+Z and Ctrl+Y also work. |
| R | Reset the practice scene and clear its undo history. |
| C or H / M | Swap hands or reverse horizontal motion independently. |
| Tab | Switch to a compact always-on-top tracking panel or expand Desk again. |
| N | Begin the guided check when launched in qualification mode. |
| Q or Esc | Quit and release the camera. |

Click a row to select it, click a cube face for a standard view or double-click the viewport to fit. **Iso** chooses the isometric camera. **Isolate selection** limits visibility. **Restore assembly** returns the parts to their original poses, compresses them and exits isolation. Undo can reverse this command. Compact mode still controls the practice scene.

Settings saves the camera index, appearance, skeleton, preview, pinch threshold and motion sensitivities locally. Hand labels show the estimated side. Side confidence measures handedness only. If the camera stalls, motion stops and Desk retries. Check USB, Windows camera permissions, shutter and competing apps, then use **Reconnect camera**. Lower both hands before resuming.

## Desk check

Use the prayer gesture to compress the coupling. Grip it with both fists and turn it. Open your hands, spread the coupling and repeat the turn. Check that the explosion percentage stays fixed during each turn. Frame a bolt and lock the camera. Swipe with two left fingers to Fastener set, show the left palm, then lift the entire set with your right index finger. Relax the hand. Swipe to Bolt 1 and shift just that bolt. Turn it with the right fist while the left palm remains open. Undo twice and check the view framing and adjacent bolts. Finally drop the left hand mid-drag and verify that the camera stays still.
