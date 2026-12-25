# Embedding JARVIS

The viewport owns selection, undo, camera transforms and display geometry. Keep CAD files, solver coordinates and exports untouched. Run a single local worker for the foreground viewport. Only the worker needs camera dependencies. The host adapter uses the Python standard library and can be imported from the wheel installed with `--no-deps`.

```python
from jarvis_hands.host import Client

client = Client(features={"navigation", "explosion", "selection", "parts", "assembly"})

# On an explicit user enable, pass the actual foreground viewport object.
client.focus(viewport)

# Poll every 16–33 ms on the UI thread, passing the current foreground object.
for action in client.poll(active_viewport):
    viewport.apply_input(action)  # implement the mapping below in your host

# On blur, modal dialogs, competing mouse drags, hide, disable or close
client.close()
```

Use a stable viewport object. Passing a different object to poll stops the worker. Call focus again only when it is appropriate to re-enable. Catch OSError, ValueError and RuntimeError, show the error, clear the current gesture and offer an explicit retry. An adapter defaults to navigation only. Omit unsupported features. A host that lacks assembly transforms should omit assembly. The packaged worker can be selected with `executable=path_to_jarvis_worker_exe`.

## Protocol 4

Run `python -I -m jarvis_hands stream --protocol 4 --features navigation,selection --parent-pipe` in the installed JARVIS environment. An open stdin pipe represents ownership. Closing it ends the process. Without explicit protocol selection the command retains v3 compatibility for existing consumers. The v3 projection has camera-level rotation only and drops unsupported part edits.

Each stdout line is one JSON object. Process frame packets in ascending sequence order. Use a bounded queue, never a single overwritten slot for selection steps. Discard packets older than 200 ms, suppress pending motion on brake and clear all pending events on error or loss of focus. A terminal error includes v, kind=error and error text. Reject malformed or incompatible data. See `host.validate` for bounds.

```json
{"v":4,"kind":"frame","seq":31,"t":109.24,"mode":"chosen","locked":false,"step":1,"x":0,"y":0,"twist":0}
```

Time t uses local monotonic seconds at capture. X points right and Y down in corrected image widths. Twist is clockwise in degrees. Each event represents a delta. The first frame of a new continuous gesture has zero delta. Store one undo record per stroke. Retain the current stroke through gap and end it on rest, brake or lost. The locked flag freezes navigation and separation. Explicit assembly and part manipulations remain available while locked.

| Feature | Mode | Host interpretation |
| --- | --- | --- |
| navigation | pan | Translate view by x,y scaled to viewport |
| navigation | orbit | Screen-space yaw 4.6x and pitch −4.6y radians, plus twist |
| navigation | zoom | Multiply scale by exp(4y) and clamp to host limits |
| explosion | separate | Add 2.6x to explosion fraction clamped to [0,1] |
| assembly | rotate | Apply the orbit angles to the full assembly around its current center. Keep selection, spacing, camera and child transforms fixed |
| selection | choose, chosen | Move by step rows once per nonzero step in a stable visible ordering |
| parts | move, turn | Translate in view plane or rotate selected node about its pivot, preserving child offsets |
| Always | rest, brake, locking, locked, disabled, release, lost, gap, palms, unclear | Zero motion. Expose status to the user |

To reproduce Desk's compound rotation, accumulate the three angular components from the grip start and apply the composed rotation to the original root pose. The v4 worker uses a neutral view scale. A host can apply its own view-dependent sensitivity. Camera pixels and raw landmarks never cross this interface.
