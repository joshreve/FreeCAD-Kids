# Spikes

Throwaway experiments that answer one question each. Nothing here is imported
by the addon.

## `dragger_spike.FCMacro`: are pivy draggers comfortable enough for A2?

Plan risk: *"pivy draggers too coarse for comfortable direct manipulation"*.
The fallback, if they are, is the stock transform plus numeric entry.

The macro attaches four Tinkercad-style handles to the selected shape and
drives its ordinary parameters live:

| Handle | Dragger | Drives | Snap |
|---|---|---|---|
| MOVE | `SoTranslate2Dragger`, flat on the ground beside the shape | `Placement.Base` x, y | 1 mm |
| HEIGHT | `SoTranslate1Dragger`, arrow up from the top face | `Height` | 1 mm |
| SIZE | `SoScale2Dragger` at the base | `Length` / `Width` (or `Radius`) | 1 mm |
| TURN | `SoRotateDiscDragger`, disc on the ground | rotation about vertical, around the centre | 15° |

### Established automatically (FreeCAD 26.3, 2026-12-12)

- All four draggers build, render and sit on the right anchors. A
  `SoDepthBuffer` with `test = False` draws them over the shape, so none hide
  inside it.
- **Callbacks work with snapping.** SIZE ×1.27 × 1.5 gives 25 × 30 mm, and TURN
  37° snaps to 30°. Use `addValueChangedCallback`: motion callbacks do not fire
  for field changes. pivy passes `(userdata, dragger)`, so use
  `lambda *_args, n=name: ...`.
- **Live updates are cheap.** A recompute per drag step takes about 1.5 ms for a
  primitive, far below a frame.
- **The shape stays native.** After every manipulation it is still a valid
  `Part::Box` with ordinary parameters and Placement.
- **Insert the gizmo as the scene graph's first child.** Coin stops at the first
  node that handles an event, and FreeCAD's selection node otherwise takes a
  press as "clicked on nothing".
- **Handles are world-sized,** so their screen size follows the zoom: about
  300 px across at fit-all on a 20 mm box, tiny when zoomed far out. Production
  needs a camera sensor to keep them a constant pixel size, ≥ 44 px.
- `getCameraNode()` needs `from pivy import coin` first, or it raises "No SWIG
  wrapped library loaded".

### Not established: real dragging

Synthetic Qt mouse drags did not reach the draggers, and they did not reach
FreeCAD's own `Std_TransformManip` dragger either. So that is a limit of
synthetic input (Coin saw the press but no moves), not evidence against the
draggers. A press at the MOVE handle's exact centre also picks nothing: grab
its arrows.

**This needs a person.** It is also the spike's real question: how it *feels*.

### Try it

1. Start FreeCAD 26.3 normally, switch to the **Kids** workbench, and place a
   Box or Cylinder from the shelf.
2. Click the shape to select it.
3. In the Python console (it stays visible in kids mode), paste:

   ```python
   exec(open(r"E:\Users\jashreve\git\freecad-kids\spikes\dragger_spike.FCMacro", encoding="utf-8").read())
   ```

4. Drag each handle. The live number shows in the status bar, bottom left.
   Paste the same line again to remove the handles.

Questions to answer:

- Does each handle grab on the first try, or does the view rotate or select
  instead? Note which navigation style is set (bottom right, e.g. "Blender").
- Is the motion predictable: does the shape follow the cursor 1:1?
- Is 1 mm snapping too fine for a child? Would 5 mm feel better?
- Are the handles big enough at a normal zoom, and too big when zoomed in?
- Does anything feel broken afterwards: undo, selection, the next click?

Undo is not wired in the spike: each drag is not yet one transaction.
