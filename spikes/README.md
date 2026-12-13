# Spikes

Throwaway experiments that answer one question each. Nothing here is imported
by the addon.

## The question: can a child drag handles on a shape in A2?

Plan risk: *"pivy draggers too coarse for comfortable direct manipulation"*.
The fallback, if handles cannot work, is the stock transform plus numeric entry.

Both spikes attach four Tinkercad-style handles to the selected shape and
drive its ordinary parameters live:

| Handle | Drives | Snap |
|---|---|---|
| MOVE | `Placement.Base` x, y | 1 mm (Shift: 5 mm in v2) |
| HEIGHT | `Height` | 1 mm |
| SIZE | `Length` / `Width` (or `Radius`) | 1 mm |
| TURN | rotation about vertical, around the centre | 15° |

## v1 `dragger_spike.FCMacro`: Coin draggers. Verdict: unusable in 26.3

Uses `SoTranslate2Dragger`, `SoTranslate1Dragger`, `SoScale2Dragger` and
`SoRotateDiscDragger`.

Hands-on result (2026-12-13): **the handles cannot be grabbed by hand.** Also,
the height arrow rendered behind the box.

Why, from probes on 26.3:

- **A real press does reach the dragger.** Coin picks it and `isActive` becomes
  true. But a Coin dragger only starts (fires its start callbacks and moves)
  after the mouse has moved about 8 px, and **while the button is held the
  drag motion never reaches it**. This happened under every navigation style,
  and with `setRedirectToSceneGraph(True)`. Moves without a button held do reach
  the scene. FreeCAD's navigation code (main branch) offers held-button motion to
  the scene graph. In 26.3 it still does not arrive at a grabbing dragger. That
  is the root cause, not a limit of synthetic input, as first assumed.
- **Fed straight into Coin** (an `SoHandleEventAction` per event), the same
  draggers drag fine. So the draggers and callbacks work; FreeCAD's event
  hand-off is what fails.
- **Drawing order.** As the first child of the scene graph, so that events reach
  them first, the handles also *draw* first, and the shape paints over them.
  `SoDepthBuffer.test = False` does not help with that. `SoAnnotation` (draws
  last) does.
- **Clicks go to the nearest thing under the cursor.** A handle drawn on top of
  the shape but behind it in depth cannot be grabbed there: the click selects
  the shape's edge. So handles must stay clear of the shape on screen.
- What still holds: callbacks with snapping work; a live recompute per step is
  about 1.5 ms; the shape stays a valid native `Part::Box`.

## v2 `handles_spike.FCMacro`: self-driven handles. Verdict: works (automated); feel unconfirmed

No Coin draggers. Instead:

- **Handles are plain Coin shapes under an `SoAnnotation`:** drawn last, so
  they are always on top. Blue disc = MOVE, green arrow = HEIGHT, orange cube =
  SIZE, purple ring = TURN.
- **A Qt event filter on the 3D view's GL widget** catches press, move and
  release over a handle and consumes them, so navigation and selection never
  see a handle drag. Presses elsewhere pass through untouched.
- **Hit test in screen pixels:** a press within 1.25 × the handle radius of
  its centre grabs it. The handles sit clear of the shape and are held at a
  fixed on-screen size (60 px across), whatever the zoom.
- **The cursor is mapped to the ground plane** with the shelf's ray maths
  (`placement.ray_to_ground`). For HEIGHT it is mapped to the nearest point
  on the vertical line through the shape.
- **One drag is one undo step** (a document transaction). Esc during a drag
  cancels it.

Established automatically (26.3, Qt mouse events through the filter,
Blender navigation):

- Hover highlights each of the four handles.
- MOVE +10 mm → exactly +10 mm.
- HEIGHT +7 → 27 mm.
- SIZE with Shift snaps to 25 × 25 mm.
- A 40° sweep on TURN gives 45° (15° snap).
- Camera unchanged; selection kept.
- Four drags → four undo steps named "Kids handle: …"; one undo reverts the turn.
- A press on empty space is not consumed.
- The shape stays a valid `Part::Box`.
- Recompute is at most 2.4 ms per step.
- After zooming out the handles stay roughly fixed in size (24 px radius
  against 30 targeted; the scale is taken at the shape's mid-height).

Known spike limits:

- Handles rescale on hover and wheel, not on every camera change (orbit).
- SIZE grows from the far corner only.
- TURN uses a ring of balls in place of a torus.
- Wedge and Prism shapes get MOVE, HEIGHT and TURN but not a meaningful SIZE.

### Try it

1. Start FreeCAD 26.3 normally, switch to **Kids**, place a Box from the shelf
   and click it.
2. In the Python console paste:

   ```python
   exec(open(r"E:\Users\jashreve\git\freecad-kids\spikes\handles_spike.FCMacro", encoding="utf-8").read())
   ```

3. Drag the handles. The live number shows in the status bar, bottom left.
   Paste the line again to remove them.

Questions:

- Does each handle grab on the first try?
- Does the shape follow the cursor?
- 1 mm snapping or 5 mm (hold Shift to feel 5 mm)?
- Are the handles a comfortable size, and are any hard to find?
- Does anything feel broken afterwards: undo (Ctrl+Z), selection, orbiting
  with the middle button?

## v3 (same file, current): axis arrows, three rings, snap setting

Changes made after the v2 hands-on (grab good, Ctrl+Z works, handle size
reasonable; size "bounced"; no Z move or X/Y turn; make snapping a setting):

- MOVE became three axis arrows (X/Y/Z) plus dragging the shape's body on the
  ground.
- TURN became three rings.
- SIZE uses a white corner cube (length × width) and a white top cube (height).
- Snapping is a status-bar setting (mm and degrees), stored under
  `BaseApp/Preferences/Mod/Kids` (`SnapMM`, `SnapDeg`).
- The size bounce is fixed: the handle scale is frozen for the whole drag.

Automated (26.3, Qt events):

- All 8 handles hover-highlight, and the body drag registers.
- Move X/Y/Z → exactly +10 mm each; body slide → +10 mm.
- With 2 mm snap: height 26 mm, size 24 × 24 mm.
- A 40° sweep on each ring → 45° about exactly that axis.
- Camera and selection unchanged; one undo step per drag; ≤ 2.1 ms per
  recompute.

### Decision (2026-12-13, user)

- **Move and rotate:** FreeCAD's standard transform (`Std_TransformManip`, what
  `Kids_Move` already opens) works fine. Kids mode only needs a way to
  **show and hide its numbers panel**.
- **Scaling:** only scaling needs the fresh interface. A2 builds **size handles
  only**, on the v2/v3 technique (SoAnnotation drawing + Qt event filter + ray
  maths), with snapping as a setting.
- Eight handles at once are too busy anyway: the rings dominate the view.
