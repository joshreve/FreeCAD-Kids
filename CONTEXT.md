# CONTEXT — freecad-kids

Reload context for this repo. Everything here was **verified against an installed
FreeCAD**, not assumed. Shared plan: `../workspaces/freecad-mods-PLAN.md`.

## The one idea

**Kids mode is an interface, not a file format.** One invariant carries the whole
design:

> Kids mode emits **only standard FreeCAD object types**. Child-specific state
> rides along as hidden dynamic properties and `Document.Meta`. No custom object
> types, ever.

## Verified facts — do not re-derive

Probed on FreeCAD 1.1.1 (build `0108fd4b4`, 2026-04-14), then **re-verified on
26.3.0** (build 20261203, Python 3.13.18, PySide6 6.11.3, OCCT 8.0.2) with no gate
changes: see `docs/ENVIRONMENT.md`. 26.3 is installed at `E:\Program Files\FreeCAD 26.3`.
Re-run `tools/probe_env.py` on each release; it self-checks against the 26.3 baseline.

| Finding | Result |
|---|---|
| Dynamic property on `Part::Box`, reopened with **no addon importable** | Survives; still `Part::Box`, `Up-to-date`, fully parametric |
| `Document.Meta` string dict, same conditions | Survives verbatim |
| `Part::FeaturePython` + proxy, same conditions | `Proxy` → `None`; shape preserved; **silently frozen, non-parametric, no warning** |
| Child cuts a hole through a parent's `PartDesign::Pad` | Valid, 1 solid, 8000 → 7598 mm³ |
| …child then resizes the hole | Recomputes, 6769 mm³, valid |
| …**parent then changes `Pad.Length` 8 → 20** | Recomputes, 16921 mm³, valid, `Pad` `Up-to-date` |
| A `PartDesign::Body` drags in | **nine** origin/datum objects + sketch + pad |
| pivy draggers available | `SoHandleBoxDragger`, `SoScale2Dragger`, `SoRotateDiscDragger`, `SoJackDragger`, `SoDragPointDragger` |

**The `FeaturePython` row is why `KidsShape` was dropped.** It does not break
loudly — it degrades into a dead lump that still *looks* editable. That is worse
than failing. An earlier draft of the plan proposed it; the probe killed it.

## Layout

```
freecad/kids/
  doc.py        Document.Meta, level resolution, the teacher ceiling.
                The ONLY module that knows about modes.
  roles.py      KidsRole {Solid, Hole}; group() compiles to real
                Part::MultiFuse / Part::Cut trees.
  tiers.py      Classifies every object: NATIVE / FOREIGN / SCAFFOLDING.
                Scaffolding suppression is a hard requirement, not polish.
  modes.py      Open-time mode: kids files open in kids mode; File > Open in
                kids / FreeCAD mode; live Kids mode / FreeCAD mode switch.
                (Decision: doc.open_action, GUI-free.)
  printing.py   Export for printing: 3MF a part per colour, or STL (GUI-free).
                printui.py: the Print button, bed check, save dialog.
  lessons.py    Lessons (data, build, copy to start, what to show) and reading files unopened.
                tools/make_lessons.py writes resources/lessons/*.FCStd.
  ruler.py      The ruler: two clicks, the distance (and across/deep/up).
  gallery.py    The start gallery (New...): fresh, open, lessons, recent.
  walkthrough.py First-run look round kids mode (Kids > Show me around).
  style.py      The big-icon look: Kids toolbar, shelf, action bar only.
  settings.py   The Kids page in Edit > Preferences (level ceiling, open
                kids files in kids mode).
  shell.py      UI takeover. HIGHEST-RISK FILE IN THE PROJECT.
  catalog.py    The shelf's shapes (primitives and ready-made outlines).
                placement.py: resting them on the ground.
  sizing.py     Resize maths: pull a side by d, the far side moves d; shape
                settings (Top, Sides, Angle); centre position. GUI-free.
  bbox.py       Tight bounding boxes. Use it, not BoundBox / optimalBoundingBox.
  mirror.py     Mirror by Placement only (each primitive's own symmetry plane).
  align.py      Line shapes up on the selection's edge or centre (GUI-free).
  outline.py    Draw & Lift document side: constrained sketch + Part::Extrusion.
  draw.py       Draw & Lift GUI: click corners on the floor (Draw tile),
                then a Lift / Spin chooser beside the closed outline.
  spinline.py   Spin: two clicks draw the line an outline spins round.
  outline_edit.py  Dots to drag a drawing's corners and bend its sides.
  letters.py    Words: font outlines in a Block-constrained sketch, lifted.
  blocks.py     Blocks document side: 10 mm boxes, fused; ray -> cell maths.
  blocktool.py  Blocks GUI: click to add and stack, right-click to take away.
  resize.py     The 3D arrow size handles (Coin drawing + Qt event filter).
  colours.py    The named colour palette.
  build.py      Hole / Group / Ungroup / Duplicate for bar and toolbar (GUI side).
  joints.py     Level 4 document side: stock Assembly joints, clusters, pieces.
  joinpick.py   Level 4 Join: click a face of the shape that moves, then where it goes.
  jointdrag.py  Level 4: drag a joined part (turn / slide / tilt); Move keeps a toy together.
  workplane.py  Floor grid layout (size, spacing, lines). GUI-free.
  grid.py       Draws the floor grid in every 3D view while Kids is on.
  actionbar.py  The floating Move / Resize / Colour / Done bar beside the selection.
                Grip (drag dots) and _inside are shared with draw's chooser.
  shelf.py      The Shapes dock (scrolls; Draw and Blocks tiles last).
  commands.py   Thin GUI wrappers. No behaviour.
  init_gui.py   Workbench registration; classname must match package.xml.
```

## Levels

| Level | Mode | Emits | Graduates into | Phase |
|---|---|---|---|---|
| 1 | Blocks | `Part::MultiFuse` over boxes on a lattice | Part | A3d |
| 2 | **Shapes** | Part primitives; booleans | Part | A1, A2 |
| 3 | Draw & Lift | real `Sketcher::SketchObject` + extrusion / revolution | Sketcher | A3a-c |
| 4 | Build | `Assembly::AssemblyObject` + stock joints | Assembly | A6, shipped in 0.2.0 (Print apart after) |

*Since 2026-12-17 (user decision) the picker offers Blocks and Shapes only:
Draw & Lift is part of Shapes. Files stamped level 3 still open, shown as
Shapes. Since 2026-12-19 it offers Build (level 4) too.*

Each level is anchored to a real workbench so outgrowing it is an upgrade, not a
dead end. **Not one mode per workbench** — most workbenches have no child
analogue, several collapse into one concept, and Makers Empire itself consolidated
from six modules to three.

### Output contract

Standard types make a file *real*; the workbench anchor makes it *idiomatic* —
the tree a user of that workbench would recognise as hand-made. Two rules:

- **No kid-shaped residue in the tree.** `KidsRole` is hidden (`setEditorMode(…, 2)`),
  never a visible structural device.
- **Level 3 emits properly constrained sketches.** A child never sees a
  constraint, but an underconstrained sketch is exactly what makes a file feel
  machine-generated to a real Sketcher user.

A level is done when its output is indistinguishable from hand-built work — not
when a child can use it.

## Rules

1. Never add a custom document object type.
2. `freecad/kids/__init__.py` and anything it imports must not touch `FreeCADGui`.
3. `shell.py` restores from a **record of what it hid**, never by
   reconstruction. The record is kept in user parameters
   (`BaseApp/Preferences/Mod/Kids/ShellRecord`), not in a file, so a FreeCAD
   started with `-u` cannot consume the real session's record. Escape hatch:
   `from freecad.kids.shell import restore_from_disk; restore_from_disk()`
4. Hide scaffolding by type. It is most of what makes a real file terrifying.
5. **Never close, reload or replace a document while it has `Touched` objects.**
   Kids documents are native-only, so 26.3 recomputes them in the background, and
   `closeDocument` mid-recompute hangs FreeCAD. See `docs/ENVIRONMENT.md`.
6. Accessibility floor: targets ≥ 44 px, 125–200% scaling, no colour-only state.

## Tests

`.venv-263/Scripts/python -m pytest tests -q` (26.3, primary) and
`.venv/Scripts/python -m pytest tests -q` (1.1.1) — **625 passing on both** (2026-12-20). CI also runs them on Linux against conda-forge's FreeCAD (see Release). The two
interchangeability suites are the contract; they were written before the feature
code and must stay green.

`tests/conftest.py` needs `os.add_dll_directory(FREECAD_BIN)` on Windows, and
`run_isolated` runs the reader in a **separate process** so the addon's own
classes cannot satisfy an import a stranger's FreeCAD could not.

## Next

The 26.3 gate is cleared. Both repos are junctioned into
`%APPDATA%\FreeCAD\v26-3\Mod` (junctions, so no elevation needed). Both
workbenches register and activate on 26.3 with no errors in the log.

**`shell.py` takeover, fixed and verified in the 26.3 GUI.** The first GUI load
showed the old snapshot design was wrong. These facts, measured on 26.3, now
shape it (see its docstring):

- `Activated()` runs after the Kids toolbars are shown; `Deactivated()` runs
  after the *next* workbench's toolbars are shown.
- A toolbar of an inactive workbench has its toggle action hidden too. That is
  the "FreeCAD offers this toolbar" signal restore uses.
- **Leaving a workbench saves toolbar and dock visibility to
  `BaseApp/MainWindow/{Toolbars,DockWindows}` before `Deactivated()`, then
  re-applies it.** Left alone, the takeover becomes the user's saved preference:
  toolbars re-hide, and docks stay hidden on every later start. Closing FreeCAD
  in kids mode does the same.
- Dock titles changed case ("Report View"); match docks by `objectName`.

So: record only what was hidden, plus both parameter groups. On restore, write
the parameters back first, then re-show only toolbars FreeCAD still offers.
`init_gui` repairs at startup (deferred to the event loop) if the last session
closed in kids mode. Verified in the GUI: an exact PartDesign → Kids → Blend →
PartDesign round trip, and exit-in-kids → restart-in-PartDesign. Unit tests:
`tests/test_shell.py` (11).

GUI test runs must use `-u`/`-s` scratch configs: FreeCAD writes `user.cfg` even on
`os._exit`.

### A1 status: functionally complete, verified in the 26.3 GUI

- `catalog.py`: the 8 level-2 shapes (Box, Cylinder, Ball, Cone, Ring, Roof,
  Pyramid, Prism; later Cup, Egg), all **native** Part primitives at Tinkercad's 20 mm. Roof
  and Pyramid are `Part::Wedge`s stood up by a Placement rotation. `Part::Tube`
  is excluded because it is a Python feature. `tiers.PRIMITIVES` derives from
  the catalog.
- `placement.py`: rests a shape on the ground (lowest point z = 0), centred on
  the click and snapped to 1 mm, or in the next free spot along +X. Also has
  the ray-to-ground maths. GUI-free.
- `shelf.py`: a right-hand dock of 96 px tiles. One click arms a tile, then a
  click on the ground places the shape; clicking the armed tile again (or Enter)
  places it beside the others; Esc cancels. Armed state shows as a pressed
  tile, an arrow in the label and hint text, never colour alone. It replaces
  the old Kids Shapes toolbar.
- `Kids_Move` wraps the stock `Std_TransformManip`. In A2 the user kept it.
- Verified in the GUI with a synthetic mouse click on the 3D view, a holed box
  via Solid/Hole and Group (valid `Part::Cut`), Esc, Move, and a clean restore.
- Contract test: `tests/test_shelf_contract.py` reopens all 8 shapes in an
  addon-free FreeCAD as native, `Up-to-date` and still parametric.

Known follow-ups: ~~the Python console and Report view stay visible in kids
mode~~ hidden since A3 (2026-12-15), through the same record and restore as
the tree; verified: PartDesign -> Kids -> PartDesign exact, exit-in-kids ->
restart exact, on the scratch profile and a fresh one. Placement always lands on the
ground, even when the click hits an existing shape (drop-to-plane; done
2026-12-20, see "Put down on a shape" below).

### A2: direct manipulation, first cut built

The dragger risk is settled; see `spikes/README.md`. **Coin `SoDragger`s cannot
be dragged by hand in 26.3:** the press activates them, but held-button motion
never reaches them. Self-driven handles work: Coin shapes under an
`SoAnnotation`, plus a Qt event filter on the GL widget. The user's hands-on
verdict and decisions (2026-12-13):

- Move and rotate use FreeCAD's **standard transform tool**. Kids only adds a
  way to show or hide its numbers panel.
- **Resizing** gets the fresh interface: white handles on the sides.
- Actions sit **next to the shape**, with a **Done**: `actionbar.py`.
- Snapping is a **setting** (`BaseApp/Preferences/Mod/Kids/SnapMM`, default
  1 mm). `ShowNumbers` is remembered too.

Built and verified in the 26.3 GUI with Qt events:

- Select a shape → the bar appears 16 px right of it, offering Move and Resize.
- Resize: a Box length +6 → 26 mm, with the near side kept; height +4 → 24 mm;
  one undo step per drag. Snap choice on the bar.
- Sizes on the bar: one box per handle ("Length [26] mm"), live during a drag.
  Click a box (it selects all), type, Enter → exactly that size, unsnapped,
  near side kept, one undo step (`sizing.set_length`). Esc puts the number
  back; Done applies a typed-but-not-Entered value; Delete/Backspace edit the
  box, not the document; undo shows in the boxes (the 100 ms tick re-reads).
  Focus returns to the viewer (the GL widget's focus proxy).
- Move: the bar switches to Numbers and Done. The Tasks panel stays hidden
  until Numbers is on. FreeCAD re-shows it about 0.2 s after its tool closes,
  so the bar keeps hiding it for a second.
- Deselect → the bar hides. Leaving Kids → the bar is removed.

`tests/test_sizing.py` (64) covers every shelf shape's handles: the far side
moves exactly the pull, the near side stays, the shape stays on the floor and
native, snapping, no drift, a minimum size, turned boxes, the pyramid apex, and
ring validity, and typed sizes (exact, minimum, ring limit), settings, the
centre position, and a stock-FreeCAD egg (Radius3 = 0).

**Bounding boxes: use `bbox.tight()` / `bbox.local()`.** The quick `BoundBox`
pads curves (a 25 mm ring reads 27) and is lopsided on an ellipsoid (an egg at
x = 0 reads -16 .. 8). Plain `optimalBoundingBox()` measures the **display
mesh** once a shape has been drawn: up to 0.08 mm off on a turned egg in the
GUI, exact in headless tests (which is how it hid). `optimalBoundingBox(False)`
ignores the mesh and is exact (1e-7 mm on 100 random turns). `bbox` always
passes False; it also carries the own-frame box out per axis where it can.
But not exact on a **B-spline surface** (the egg's): it comes up short at
some sizes, never long (Radius2 6.5 read 12.94 long, 6.65 read 13.24; 26.3,
measured 2026-12-17; the 100 turns were all one size). So `bbox` widens the
box by each B-spline face's true extremes: sample 17x17 in (u, v), climb from
the best sample by halving steps to 1e-9 of the range; a trimmed face (not
all edges seams or poles) only accepts points `isPartOfDomain`. Measured: a
whole egg about 9 ms more per measure (a drag step 18 ms headless, was 9), a
cut egg 150 ms. `tests/test_bbox.py` checks eggs against the exact box
(per axis, the length of that row of R * radii).

**Typed numbers are stored as typed (2026-12-17).** Resize scales a
property by typed / measured length, so measuring noise reached the
property (letters Height 6 stored 5.9999996). `sizing.clean` rounds what is
written from a measurement (sizes, letter size, placement shifts in
resize, set_centre and _keep_on) to `KEEP_DECIMALS` = 6.

**Second A2 round (user feedback 2026-12-13):**
- Resize handles are 3D arrows (shaft + cone), FreeCAD's axis colours by world
  direction, yellow while grabbed; hit test is distance to the arrow on screen.
- Move: X / Y / Z boxes give the shape's **centre** (tight box) for every
  shape. A typed move reopens Std_TransformManip, or its gizmo stays behind.
- Colour: 12 named colours (tooltips; the current one shows pressed). Sets
  `ViewObject.ShapeColor`; one undo step ("Colour Box"), undo verified.
- Shape settings on the Resize bar: Cone **Top** (diameter; Radius2, nudged off
  equal-to-bottom, which OCCT rejects), Prism **Sides** 3–12 (shelf tile renamed Hexagon → Polygon Prism → Prism, key `Prism`), Cylinder and
  Torus **Angle** 10–360° (half pipe, arch).
- Shelf: **Cup** (a Part::Cone wider at the top) and **Egg** (Part::Ellipsoid,
  Length/Width/Height handles). Oval ring deferred: no native type.
- GUI probe (scratch config): all of the above, plus undo names "Change
  Sides", "Change Angle", "Move Box", "Colour Box", "Resize Egg".

**Third A2 round (2026-12-14):**
- Bar, one shape: Move, Resize (only if resizable), Colour, Hole (checkable,
  pressed = hole; a hole shows 70 % see-through), Duplicate, Ungroup (groups).
  Several shapes: Hole, Duplicate, Group. The bar sits beside their union.
- Move bar adds Turn X / Y / Z (FreeCAD yaw/pitch/roll as z/y/x). A turn
  pivots on the shape's own middle; a shape on the floor stays on it.
- Duplicate = `copyObject(obj, True)` set its width + 5 mm to the right;
  colour, transparency and visibility are copied part by part (`pairs`).
- Group takes its first solid's colour, is labelled "Group", hides its parts.
- **Fixed:** Ungroup after moving a group put the parts back where they were
  before the move (the group's Placement applies on top of its parts). Now
  `roles.ungroup` hands the Placement down.
- `bbox.tight` is exact per axis wherever the turn keeps a world axis on a
  shape axis (a turned holed box read 10.04 for its centre height; now 10).
- GUI probe: all of the above; undo "Hole", "Group", "Duplicate", "Move
  Group", "Turn Group", "Ungroup".

**Workplane grid (2026-12-14):** Coin lines just under z = 0 in every 3D
view (searched by node name "KidsGrid"; pivy wrappers can't be compared with
==, so a view's grid is found with `root.findChild(node)`). Unpickable, so
clicks reach shapes. Fine lines follow `SnapMM` (at least 1 mm, dropped past
250 per direction), strong every 10 mm, X red / Y green axes. Plate 200 mm,
growing in 50 mm steps to keep 20 mm beyond the build. A 500 ms timer keeps it
current and adds it to new views. Grid button (checkable `Kids_Grid`, pref
`ShowGrid`). Shelf click-to-place now snaps to `SnapMM` too. Nothing goes
into the document. GUI probe: layout follows snap and growth, bare-floor pick
returns None, toggle off/on, second document, gone after leaving Kids.

**Drop to floor (2026-12-15):** `placement.drop` moves a shape straight
down (or up, if sunk) until its lowest point is at z = 0; x, y and the turn
are kept; a group drops whole. `build.drop` makes one "Drop to floor" step,
or none if everything is already down. The bar shows **Drop** only while a
selected shape is off the floor; the timer re-checks when a shape's quick box
changes, so it reappears after undo or a move in FreeCAD's tool. Also the
`Kids_Drop` toolbar/menu command. GUI probe: lifted turned egg, sunk box +
lifted cylinder together, undo, toolbar command, no empty undo step. The probe
caught the display-mesh bbox error above.

**Mirror (2026-12-15):** no Part::Mirroring, no negative scale. Each
primitive is symmetric about a plane of its own (from its parameters: the
middle of a swept shape's angle, a box's middle, a prism's mid-height, a
balanced wedge's ridge), so world mirror . Placement . own mirror is a proper
move-and-turn: a new Placement, everything stays editable. Groups: every
primitive inside, allowing for the group Placements above it. Several
shapes flip as one arrangement about their joint middle. An unbalanced wedge
(not on the shelf) is refused unchanged. Bar **Mirror** opens a menu: Flip
left-right / front-back / upside down; also `Kids_Mirror` (menu at the
cursor). Undo "Flip left-right" etc. Geometric symmetry tests were tried and
dropped: OCCT `common()` is unreliable on ellipsoids (an exact egg mirror read
32 % off) and point classification took ~20 s per egg and failed on a torus.
Tests compare with OCCT's `Shape.mirror` by surface distance both ways.
GUI probe: turned roof (vertices match), two shapes swap ends, a holed group
upside down from the toolbar, undo.

**Align (2026-12-15):** two or more shapes; they line up with the whole
selection's tight box (min / centre / max per axis), each sliding along that
axis only, groups as a whole. Bar **Align** opens a 3 x 3 panel (rows
left-right, front-back tilted, up-down standing; pictures drawn in code by
`_align_icon`); also `Kids_Align` at the cursor. Undo "Align right edges",
"Align centres front-back", "Align tops"; already lined up: no step. Lining
up tops can lift shapes; Drop then offers itself. GUI probe: all nine
choices listed, right edges and tops exact, toolbar command, undo.

Open in A2: the user's hands-on test of the bar and handles;
FreeCAD's transform snapping (0.1 mm default) could follow
`SnapMM`.


## A3 — new ways to create objects (reordered 2026-12-15)

The plan was reordered: A3 is creation types (A3a outlines, A3b curves and
spin, A3c outline shapes on the shelf, A3d Blocks); the shell and mode work
moved to A4. Exception taken first: the Python console and Report view are
hidden in kids mode (commit 2af7336).

**A3a Draw & Lift, outlines (2026-12-15).** `outline.make` builds a
`Sketcher::SketchObject` (one line per side, Coincident corners, DistanceX /
DistanceY of each corner from the origin: `FullyConstrained`) and a
`Part::Extrusion` (DirMode Normal, Solid) of it, role Solid. Rules: the
sketch Placement stays identity and corners are stored from the outline's own
min corner; the extrusion carries the Placement (it applies on top, measured).
So Move/Turn/Align/Drop/Duplicate work unchanged. Resize: handles
`outline:x` / `outline:y` scale the corners (rebuilt with `set_points`),
Height is `LengthFwd`; an extrusion of anything else gets no handles. Mirror:
the outline is flipped across its own middle as the "own mirror". tiers:
`LIFTED = ("Part::Extrusion",)`; the consumed sketch is scaffolding.
`placement.pairs` includes the outline, so a copy's sketch stays hidden.
GUI (`draw.py`): Draw tile under the shapes. Left clicks put corners (snapped
to `SnapMM`), consumed so nothing gets selected; other buttons, wheel and
moves pass through, so the view can be turned while drawing. Only the line
following the mouse turns red where a corner can't go ("Lines can't
cross."); the first corner turns green when clicking it would finish. Enter
finishes, Backspace / right click take a corner back, Esc stops. Finishing
is one undo step "Draw shape", then Resize starts (Length / Width / Height).
Gotcha: a QObject event filter can fire during `__init__` (setCursor), so
set state before installing it. Contract test: a saved drawing reopens in an
addon-free FreeCAD up to date, fully constrained, and a Sketcher-style
setDatum plus a new height recompute cleanly. GUI probe: refused crossing
corner, Backspace, closing hover, exact L-shape, typed height and length,
Mirror keeps the sketch fully constrained, undo names.

**A3b curves and spinning (2026-12-15).** An outline is corners + a bulge per
side (sagitta mm, + outward for the anticlockwise outline; an arc with a
Radius) + a rounding per corner (Sketcher's fillet: Tangent endpoint joins,
Radius, the corner kept as a construction point PointOnObject both sides and
pinned by DistanceX/Y). Rounding only between two straight sides, fitted to
at most 49 % of each side. Still `FullyConstrained`. The outline is kept as
JSON in a hidden string property `KidsOutline` on the sketch and trusted
only while the sketch's vertices still match it: reshape it in Sketcher and
kids mode stops offering outline handles/settings (Move still works).
Resize stretches corners; curves and roundings don't stretch linearly, so
`sizing.resize` measures and corrects (<= 4 passes) and puts the near side
back from the measured box (A3c replaced the passes with a solver, below). Spin: `outline.spin` replaces the extrusion with
a `Part::Revolution` (Source = the same sketch, Axis +y through the origin,
Placement `STAND_UP` = 90 deg about x), centred where the drawing was, on
the floor; `outline.lift` goes back. *Since 2026-12-18 the child draws the
spin line (see "Spin round a drawn line" below); the left edge is now only
the default for the shelf's ready-made rings.*
Settings: Round (both), Gap and Angle (spun). Mirror of a spun shape
reflects across the plane through its axis and the middle of its sweep. An
oval ring is a rounded outline spun with a gap. GUI: bar **Outline** mode
(`outline_edit.OutlineHandles`: yellow corner dots, blue side-middle dots,
dragged in the outline's own plane - on top of a lifted drawing, standing up
through a spun one; each drag rebuilds from the drag's starting state, one
undo step "Change outline"; a crossing or a spun outline crossing its axis is
refused and the tip says why), **Spin** / **Lift** buttons (colour kept, one
step). Gotchas: importing FreeCAD in a plain script removes an earlier
`import math` from its namespace; a GUI probe must pump events between
clicking a number box and typing, or the text lands beside the old number.

**A3c outline shapes on the shelf (2026-12-15).** Star, Heart, Arrow,
Rounded Box (Extrusions) and Tube (a Revolution with a gap) are catalog
entries with an `outline` spec (corners, bulges, rounds, height, size, and
gap for a spun one). `placement.create` hands them to `outline.preset`,
which scales the outline uniformly, then `reshape`s it so its measured
extents are exactly `size` (20 mm), and spins it if the spec has a gap. They
are ordinary drawings afterwards: outline handles, Round / Gap / Angle,
Spin / Lift, Mirror all apply. The sketch is named `<Key>Outline`
("Outline" for a hand drawing); `add_shape` hides it after placing.
Resize of an outline parameter now uses `sizing._solve_stretch` (secant in a
bracket, bisection fallback, 40 iterations, 1e-7) because the Heart's curved
sides did not reach the asked length in 4 correction passes. The shelf
tiles are in a `QScrollArea`: 15 tiles plus Draw no longer fit a laptop
screen. GUI probe: each preset 20 mm on the floor, sketch hidden, undo names
"Add Star" ... "Add Tube"; shelf scrolls to the Draw tile.

**A3d Blocks (2026-12-15).** One block is a 10 mm `Part::Box`; two or more
are a `Part::MultiFuse` (Refine on) over 10 mm boxes moved by whole blocks,
never turned. A MultiFuse of one shape is Invalid (measured), so the second
block wraps the box in a fuse that takes over its Placement and role, and
taking blocks away down to one unwraps it back to the plain box. The build's
Placement is its frame: cells (i, j, k) are whole blocks in it, so a moved
or turned build still stacks square to itself, and Move/Turn/Mirror/Hole/
Duplicate/Ungroup need nothing new. A build is recognised by structure
(`blocks.cells`), no marker property: a 10 mm box counts as one block.
Clicks are read by slab maths on the ray against each cell
(`blocks.target`), not by picking, so the clicked side comes straight out
and refined faces don't matter. The floor: a block touching any build joins
it (the current one first), anywhere else it starts a new build on the
world lattice; below the floor is refused. GUI: **Blocks** tile beside Draw
(`blocktool.BlockTool`, the DrawTool event-filter pattern); a yellow outline
cube shows where the next block goes, red where refused; right-click a block
takes it away; one undo step per block ("Add block", "Take block away"), and
the tool survives Ctrl+Z (it re-checks its build). The build is not selected
while building (the selection green hides its colour) and is selected when
the tool stops; pressing Blocks with a build selected goes on with it. The
level-1 Blocks-only shelf is A4 (shell and modes). A 100-block fuse
recomputes in about 0.3 s. GUI probe: floor block, join, colour kept through
the wrap, stack, right-click removal, far click starts a new build, undo
then build again, Esc selects, resume.

**A3c letters (2026-12-16).** Draft's ShapeString is a Python feature, so
words are drawn once by FreeCAD's own font reader (`Part.makeWireString`, C++)
into a `Sketcher::SketchObject`: line segments and B-splines, each held by
Sketcher's **Block** constraint, so the sketch is `FullyConstrained` (what
Sketcher's own Block tool gives), then lifted by a `Part::Extrusion` (one
solid per letter part, in one compound). The text, letter size and font file
name are JSON in the hidden `KidsText` on the sketch, trusted only while the
sketch holds exactly Block-constrained curves; the file needs no font to
reopen. Font search: addon `resources/fonts`, the FreeCAD bundle's
matplotlib DejaVu Sans Bold (found on 26.3), then OS fonts. Shelf tile
**Letters** ("ABC", 10 mm, lifted 3 mm). Resize offers Size (the y extent;
redraws the letters at size x factor, an exact scale about their corner)
and Height, plus a **Words** text box on the bar (one undo step "Change
letters"; the Label follows the words unless renamed; an empty entry is
refused and the bar's tip says why until the next typed value). Mirror is not
offered (words would read backwards; `own_symmetry` is None since the
sketch has no KidsOutline), nor Outline/Spin. Gotcha: import `Part` inside
the function, or ruff's import sort puts it above `FreeCAD`. A typed Height
of 6 landed at 5.9999996 (tight-box noise; now stored as 6, see typed
numbers above); the box shows 6. GUI probe: tile, sketch hidden, fields Words/Size/Height, words
typed, empty refused, size 20, undo back to "ABC".

## A4 — the shell, modes and polish

**Open-time mode switching (2026-12-16).** `doc.open_action(doc, in_kids,
ceiling, prefer_kids, override)` decides, GUI-free: a kids file (Meta
`KidsLevel`) opens in kids mode at its level capped by the ceiling; anything
else keeps the current mode (a child in kids mode who opens a regular file
stays and composes with it; a regular user is never pulled in by a file that
is not a kids file). `doc.shown_level` is the level the shelf shows. GUI
(`modes.py`, started from init_gui): an App document observer hears
`slotCreatedDocument` and decides on the next event-loop turn, because 26.3
gives Python no finished-restore slot (measured: start/finish restore slots
never fire; created fires before Meta is read). File menu, every workbench,
through `addWorkbenchManipulator`: **Open in kids mode…** / **Open in
FreeCAD mode…**, one-off overrides (format: `{"insert": cmd, "menuItem":
"Std_Open", "after": ""}`; `"append"` is not a key). Leaving kids mode goes
to the last other workbench (MainWindow's `workbenchActivated` signal),
else `AutoloadModule`, else Part. Settings in `Mod/Kids`:
`OpenKidsFilesInKids` (default true), `LevelCeiling` (0 = none; set on the
Kids preferences page). Gotcha: `FreeCADGui.open(path)` does nothing
when called from Python (measured), so `open_in` uses `FreeCAD.openDocument`.
GUI probes: kids file from Part switches in; regular file in kids stays;
both overrides, already-open and fresh; new blank document changes nothing;
FreeCAD started with a kids file on the command line comes up in kids mode
with the shelf.

**Live mode switching (2026-12-16).** `modes.switch_to_kids` /
`switch_to_freecad`: commands **Kids mode** (appended to the "Workbench"
toolbar beside the selector, via the manipulator's `modifyToolBars`) and
**FreeCAD mode** (last on the Kids Build toolbar and the Kids menu); both in
View after Workbench, each greyed when it is the current mode. Same open
documents, nothing reloaded: selection, camera, undo history kept; the
action bar picks the selection up; a Draw or Blocks tool in progress is
stopped on the way out (shelf.hide disarms). Leaving goes to the last other
workbench. `slotActivateDocument` refreshes the shelf's level for the
document in front (kids mode only; a tab change never switches modes).

**Shell bug found and fixed on the way (pre-existing).** On a fresh profile
FreeCAD re-applies the saved toolbar visibility a moment after kids mode
activates, so File/Edit/View/Workbench/Structure/Help came back. The old
scratch profile hid this (those toolbars were saved hidden there). Fix:
`shell.activate` also sets each hidden toolbar's preference to False and the
Kids toolbar's to True; restore writes the recorded preferences back, as
before. Dock preferences are keyed differently (`Std_ComboView` vs the
"Model" objectName) and are left alone. Verified on fresh profiles: kids
mode shows only Kids Build and stays so; leaving restores all; quitting in
kids mode then restarting comes back clean. Probe shell changes on a brand-new
`-u` profile, not only the long-lived scratch one.

**Level ceiling settings screen (2026-12-16).** `settings.KidsPreferences`, a
Python preference page (`form`, `loadSettings`, `saveSettings`) registered
from init_gui with `FreeCADGui.addPreferencePage(cls, "Kids")`; the group
icon is `preferences-kids.svg`, found through `addIconPath(ICONS)` (FreeCAD
looks up `preferences-<group lowercased>`). Fields: **Highest level**
(`doc.ceiling_choices()`: No limit and levels 1-3 from `doc.LEVEL_NAMES`;
level 4 does not ship, so is not offered) and **Open kids files in kids
mode**. `modes.set_ceiling` refreshes the shelf at once in kids mode. Not a
lock: kids mode keeps the menu bar, so anyone can reach the page. The
ceiling caps the shelf's level (see level-specific shelves below).
Reset (2026-12-17): Reset Page / Reset Group remove the parameters of the
widgets carrying `prefEntry` / `prefPath` dynamic properties, then build the
page again (measured: the old page lingers hidden, the new one shows the
defaults). The page's plain Qt widgets carry them (`settings._bind`), so
Reset reaches LevelCeiling, OpenKidsFilesInKids and BedWidth/Depth/Height
and nothing else: `ShellRecord` and `SnapMM` in the same group survive
(measured). `saveSettings` always calls `set_ceiling`, since after a Reset
the parameter is already gone and the shelf would not otherwise follow. Probe (fresh profile): page and
icon listed, choices, save, cancel leaves values, a level-3 file opened
from Part with the setting off stays in Part, ceiling 1 caps the shelf in
kids mode and lifting it shows level 3 at once.

**Level-specific shelves (2026-12-16).** Cumulative: level 1 Blocks is the
Blocks tile alone; level 2 Shapes adds every catalog shape (Shape.level, the
first level showing it; `catalog.shapes_for_level` is `s.level <= level`);
level 3 Draw & Lift adds Draw (`catalog.TOOL_LEVELS`, `tools_for_level`).
The dock title is the level's name. A picker at the top of the shelf (one
button a level, `doc.picker_levels(ceiling)`; hidden when only one level is
allowed) picks the level: a kids document is re-stamped; a document not yet
stamped (new, or a regular file) shows the shelf's last pick (`shelf._picked`,
passed to `shown_level(..., default=)`), and the first thing made in it
stamps it with that level (`doc.stamp`, only if unstamped), via `level=`
on `placement.create`, `blocks.start`, `commands.add_shape`, `BlockTool`
and `DrawTool`. Draw now stamps too (it did not before: a drawing-only file
was saved as a regular file). Gotchas: `deleteLater` tiles are still painted
until the event loop deletes them, so set_level removes and hides them first;
"&" in button text and dock titles is a mnemonic, so it is doubled; the scroll
area does not pass its contents' width to the dock, so it has a minimum
width of two tiles (a narrow dock clipped the second column).
A level pick is not an undo step: 26.3 drops a transaction that only
changes `Document.Meta` (measured; `test_picking_a_level_is_not_an_undo_step`
fails if that changes), so the picker is how a pick is taken back. Re-stamping
does mark the file modified (measured in the GUI), so the level is saved.

**Draw & Lift joins Shapes (2026-12-17, user decision).** A picker choice
that only added the Draw tile made no sense, so the shelf has two levels:
Blocks and Shapes, Shapes with Draw and the Outline / Spin / Lift actions.
`doc.LEVEL_NAMES` is {1, 2}, `DRAW_LEVEL` 2, `TOP_LEVEL` 2. `LEVELS` keeps 3
(and 4) so files stamped 3 still open, shown as Shapes (`shown_level` and
`resolve_open_mode` cap at TOP_LEVEL); the file keeps its stamp. The vase
lesson is level 2 (file rebuilt). Notes below that say level 3 / Draw &
Lift are history.

**Size references (2026-12-17, user request).** `reference.py`: a see-through
(Transparency 50) real-size thing to build beside, from the shelf's **Size
reference** tile (every level). Kinds: Banana (197 mm along its curve, a
loft of circles on a 140 mm arc), Apple (80 x 74, a revolved B-spline),
30 cm ruler (310 x 30 x 2, half-cm marks), Die (16 mm, rounded, pips sum to
7), Toy brick 2 x 4 (31.8 x 15.8 x 9.6 + 1.7 studs; "toy brick", not the
trademark); added the same day: Coin (24.26 x 1.75, a US quarter, rimmed),
Bank card (ISO 7810: 85.60 x 53.98 x 0.76, 3.18 corners), AA battery (50.5
long with its + end, 14.5 across, lying down). A plain `Part::Feature` with a hidden `KidsReference` string,
labelled "Size reference: Banana": opens without the addon. Selected alone,
the bar offers Move, Drop and a "Banana ▾" button whose menu (kinds with
sizes) switches it (`build.switch_reference`, one undo step, keeps its
centre and floor; the last kind is remembered as `ReferenceKind`). It is not
part of the model: `reference.without` drops it from a selection of several
(the bar's `_selection`, build's hole/group/mirror/align/duplicate,
`commands.model_selection` for the toolbar) and `printing.printable` skips
it. GUI probe: tiles, bar, menu, switch + undo name, mixed selection,
toolbar greyed, print excludes it.

**Report view stays down in kids mode (2026-12-17).** FreeCAD shows the
Report view on a warning or error when OutputWindow's
`checkShowReportViewOnWarning` / `...OnError` are on (unset = off on 26.3:
a fresh profile does not pop up; measured with them on). It shows it by
triggering the dock's toggle action, the same as View > Panels, so an event
filter cannot tell it from a grown-up's choice (tried, measured). Instead the
shell records the OutputWindow group with the toolbar/dock preferences
(`_PARAM_GROUPS["output"]`), turns both off on activate, and restore puts the
group back exactly (crash record included). Probe: on in Part pops up; in
kids mode a warning and an error do not; View > Panels still opens it; back
in Part they are on again.

**Action bar per level (2026-12-17).** The action bar and the Build toolbar
are per level too, cumulative like the shelf (`catalog.ACTION_LEVELS`,
`actions_for_level`): level 1 Move, Colour, Duplicate, Drop; level 2 adds
Resize, Hole, Group, Ungroup, Align, Mirror; level 3 adds Outline, Spin, Lift
(so a level-2 Star resizes but its outline is a Draw & Lift thing).
`shelf.show()` calls `commands.show_for_level` (hides the commands' QActions,
found by objectName = command name, shared by toolbar and menu; measured) and
re-syncs the bar. Build commands' IsActive also check `commands.offered`.
The walkthrough has level-1 words for the action bar step and shows the Group
step from level 2.

**Big-icon stylesheet (2026-12-16).** `style.py` styles only kids-owned
widgets: the Kids Build toolbar (40 px icons, text under, 44 px targets, set
on that toolbar in Activated), the shelf body (`#KidsShelfBody`) and the
action bar (`#KidsActionBar`). FreeCAD's own chrome and the app stylesheet
are never touched, so there is nothing to restore and a crash cannot leave
FreeCAD restyled. FreeCAD did not reset the toolbar's icon size across a
round trip to Part (measured). Theme gotchas, measured with FreeCAD Dark:
the theme colours through its qss, not the palette, so `palette(button)` is
light under light text (tile backgrounds are left transparent); the theme's
rule dims text-under-icon labels, so tiles (property `kidsTile`) take
`palette(window-text)`, while the picker's buttons must not. The action bar
carries its own dark-glass colours: under the light theme its white labels
sat on light buttons (pre-existing). Bug found on the way: on a long-used
profile `FreeCADGui.activeWorkbench()` raises AssertionError at startup
instead of returning None, so `modes.start` failed and open-time modes and
the switch commands never registered; `modes.active_workbench()` catches it.

**Theme colours (2026-12-17).** Under FreeCAD Dark the palette stays light
(#f0f0f0) while the stylesheet draws #323232 with white text; a widget's
palette after `ensurePolished()` does carry the stylesheet's colours where
the theme styles it (main window: #323232 / #ffffff; a plain child widget:
#f0f0f0, measured). So `style.themed_window(w)` / `themed_text(w)` read them:
the shelf's scroll area and tile widget are transparent over the body, tiles'
labels take the hint label's themed colour (`Shelf.match_theme`, on show);
the gallery (was white title on a light panel under Dark) and walkthrough
card take the main window's. Probed light and dark: shelf, gallery, card.

**Preference pack (2026-12-16).** `Kids/Kids.cfg` at the repo root, declared
as a `<preferencepack>` in package.xml (FreeCAD reads
`<addon>/<name>/<name>.cfg`; measured: listed in Preferences > General >
Preference packs and applied by its Apply button, no prompt). Sets
`General/AutoloadModule=KidsWorkbench`, `Units/UserSchema=0` (mm),
`View/NavigationStyle=Gui::TinkerCADNavigationStyle`, autosave on every 5
min, and the `OutputWindow/checkShowReportViewOn*` popups off. Nothing is
applied unless a user chooses it. Blocks verified under TinkerCAD navigation
(right-click still takes a block away; no menu, no orbit). Two bugs found
by starting FreeCAD straight into kids mode, both pre-existing: (1) the
takeover ran before the main window was shown, when `isVisible()` is false
for everything, so nothing was hidden; `_hide_chrome` uses
`isVisibleTo(window)`; (2) FreeCAD passes through `NoneWorkbench` (empty, no
toolbars) before the start workbench, and leaving kids mode went back to
it; `modes` never remembers it.

**First-run walkthrough (2026-12-16; A4 complete).** `walkthrough.py`: the
first time kids mode starts (`WalkthroughSeen` false in `Mod/Kids`, checked
600 ms after Activated), a card steps through the screen, outlining each
part with a ring frame: welcome, shelf, level picker (only if shown), the 3D
view (action bar), Kids toolbar (group and holes), undo, FreeCAD mode.
Steps are data (`STEPS`, `steps_for(level, picker_shown)`), with level-1
words for the shelf. Finishing or Skip marks it seen; leaving kids mode
closes it without marking. **Show me around** (Kids menu) shows it again.
The card is a frame over the main window, not a dialog. Gotchas, measured:
Esc as a QShortcut was ambiguous with the shelf's own Esc shortcut, so
neither fired: keys go through an application event filter while the card
is up (ShortcutOverride accepted, the action on KeyPress); a word-wrapped
label's height was undercounted by adjustSize and the layout, cutting the
third line, so the text is measured with QFontMetrics at the label's real
width (card width less margins, the 2 px border, and slack). Shown on a
fresh profile and on FreeCAD starting straight into kids mode.


## A5 — making things real

**Export for printing (2026-12-16).** `printing.py` (GUI-free; colours are
passed in as a function, since they live in the view): prints the visible
top-level solids (`tiers.visible`), never a loose hole. Centred on the bed,
standing on it; `fit_scale` gives the shrink for a print bigger than the bed
(the document never changes). 3MF: shapes grouped by palette colour name in
document order, one part per colour, a later colour cut out of earlier ones
where they overlap; written by hand because FreeCAD 26.3's 3MF export writes
no colour (measured): `basematerials` with each colour, a mesh object per
colour (`pid`/`pindex`), and one object of `components` as the single build
item. STL: one fused solid. `printui.py`: the **Print** button on the Kids
toolbar; bed size on the Kids preferences page (`BedWidth/Depth/Height`,
default 220 x 220 x 250). Slicers, measured with the files written here:
OrcaSlicer `--info` loads one object with a part per colour, in place on the
bed, manifold; PrusaSlicer loaded each component as its own object (kept in
place). Since 2026-12-17 the 3MF is one object of one mesh, each triangle
carrying its colour (`pid`/`p1`), plus `Metadata/Slic3r_PE_model.config`
(PrusaSlicer's own: each part's triangle range `firstid`/`lastid`, name,
`extruder` 1, 2, ...). Measured: PrusaSlicer `--info` one object, 2 parts,
and its re-saved 3MF keeps the names and extruders; OrcaSlicer `--info` one
object, 2 parts (from the config's ranges: the mesh is one). Components plus
the config (tried) still made separate objects in PrusaSlicer. OrcaSlicer's
`--export-3mf` crashes from the command line, so what it does with the
extruders is not measured. Bambu Studio is out of scope (user decision 2026-12-17: open-source slicers are the target).

**Start gallery and lessons (2026-12-16; the car, level 4, in A6f).** `lessons.py`: three lessons, one
per level (tower: four blocks; house: a box with a roof sized through the
real Resize handles; vase: empty, level 3). `build` makes each through the
kids API; `tools/make_lessons.py` saves them to `resources/lessons` (rerun
after changing `build`; a test opens each shipped file in both FreeCADs).
Files carry only `Meta['KidsLesson']`; the steps stay in code. Starting one
copies it to `Documents/FreeCAD Kids/<title>.FCStd` (never overwriting:
"... 2"), opens it in kids mode, then turns the view isometric and fits it
(the files are made headless, so they carry no view). The shelf shows a
lesson document's steps with Back/Next (step per document name). Files are
read unopened from the zip: `Document.xml` Meta and Label, and
`thumbnails/Thumbnail.png`. `gallery.py`: shown 400 ms after kids mode starts
with nothing open, when the last document closes (`slotDeletedDocument`), and
from **New...** (first on the Kids toolbar); a document appearing closes it;
the first-run walkthrough waits for it (`gallery.will_show`). Gotchas,
measured: `saveAs` renames the document after the file; FreeCAD's recent
list cannot be added to from Python (no API; `FreeCADGui.open` does nothing
from a macro), so kids mode keeps its own `KidsRecent` (opened or saved kids
files, `slotFinishSaveDocument`), shown before FreeCAD's MRU entries.

**Ruler (2026-12-16; A5 complete).** `ruler.py`: **Ruler** on the Kids
toolbar; click two points, each on the shape surface under the mouse
(`view.getObjectInfo`) or else the floor; an orange line (SoAnnotation,
unpickable) and a label over the view: "45 mm (across 40, up 20)"
(`distance_text`, GUI-free and tested: parts under 0.05 mm dropped, tenths
under 10 mm). The line follows the mouse while choosing the second point; a
third click starts again; Esc or Ruler again stops. Nothing in the document
changes (no objects, no undo step: measured). One tool at a time: the
shelf's `disarm` stops the ruler and starting the ruler disarms the shelf.
Probe gotcha: on a fresh profile the first-run walkthrough's key filter
takes Esc first while its card is up (by design), so mark it seen in probes.

## Since A5 — user testing (2026-12-18)

**Spin round a drawn line.** User feedback: spinning round the outline's
left edge was not useful; the child must be able to draw the axis. Now:

- Closing an outline (first corner or Enter) no longer lifts it. A small
  chooser floats beside it (`draw.Chooser`): **Lift** (Enter, L) or
  **Spin** (S). Backspace / right click opens the outline again; Esc stops.
  Nothing is in the document until one is picked (one undo step "Draw shape").
- Spin starts `spinline.SpinLine`: click the start and end of the spin
  line (snapped to the world grid when the outline lies flat). The dashed
  blue line is drawn right across the outline, red where it would cut
  through it with the reason in the hint ("The spin line can't go through
  the shape..."). Along a side or beside it is fine. Backspace / right
  click takes the first point back, then returns to the chooser.
- The bar's **Spin** on a lifted drawing uses the same tool (bar mode
  `SPINNING`: tip shows the hint, Snap, Done stops). Clicks land on the
  drawing's own outline plane (its Placement; `outline.own_point`), so a
  moved or turned drawing works. Undo step "Spin".
- Document side, GUI-free: `outline.axis_problem(ol, a, b)` (too short, or
  polyline points on both sides past 1e-6 mm); `outline.about_axis` rewrites
  the outline in the line's frame (x = distance from it, y = along a->b),
  mirroring a shape on the line's other side (spins into the same solid)
  and reversing it to stay anticlockwise (bulge per side moves with its side,
  as in `flipped`). So the stored spun outline is still "x from the axis",
  and Gap, Angle, Lift, Outline editing and Mirror work unchanged. The axis
  direction a->b is up once stood. `outline.make_spun(doc, pts, a, b)`.
  `build.spin(obj, axis=None)` refuses a bad line (no step). Tests in
  `test_curves.py`: rings by Pappus with lines on all four sides and both
  directions, a slanted side (double cone), a curved outline, refusals, and
  a moved and turned drawing.

**Grip on the floating bars.** User feedback: the bar is sometimes in the
way. Both the action bar and the Lift/Spin chooser start with a grip of
dots (`actionbar.Grip`); dragging it moves the bar and leaves the selection
alone (the press lands on the grip, never the 3D view). The offset is kept
from the bar's spot *as shown* (after keeping it in the view), so a drag
works at once even where that spot was pulled in from off-screen, and while
dragging it is trimmed at the view's edge so dragging back responds at once.
The bar keeps the offset (still following the shape) until another shape is
selected. Probe gotcha: `QTest.mouseMove(widget, pos)` takes pos relative to
the widget, which moves while dragged; give it `mapFromGlobal` of fixed
screen points or the drag measures 3x.

GUI probe (26.3, scratch config): chooser beside the outline, grip moves it
1:1, Backspace/Enter/S, a line through the vase refused (red, hint, nothing
made), right click takes the point back, a line along the straight side
spins it (one step "Draw shape", Resize starts), bar grip moves the bar
with the selection kept, back from the edge at once; bar Spin on a lifted
square round a line 4 mm beside it (Pappus volume, undo "Spin").

**Bar: two rows, icons only, Keep shape, Cancel (later 2026-12-18).**
User asks; measured with a box selected in the probe:

- *Two rows, judged:* the width came from a running tool sharing one row
  with the actions (Resize with labels: actions + Snap + three boxes +
  Done). Now `ActionBar` has `actions_row` (the verbs) over `tools_row`
  (tip, Numbers, Keep shape, Snap, the boxes, Done/Cancel). A running tool
  hides the actions, so the empty top row is hidden too (`fit`) and Resize
  is one row (762 x 58 px). Wrapping the idle actions into two rows was not
  done: icons only answers that more compactly.
- *Icons only:* `«` / `»` at the bar's right end (`BarIconsOnly`, kept).
  `compact_button` drops the name of a button with an icon and puts it in
  the tooltip ("Hole: A hole cuts..."); buttons with no icon (Done, Numbers)
  keep their words. Idle box bar 732 -> 423 px. The Draw chooser follows it
  (and now takes the bar's stylesheet: its object name had no rule).
  Gotcha: the rows are widgets of their own, so `adjustSize` used stale
  size hints and the bar did not shrink; `ActionBar.fit()` activates every
  inner layout first. Use `fit()`, never `adjustSize()`, on the bar.
- *Keep shape* (Resize only, `KeepShape`, kept): every arrow drag and typed
  size scales the whole shape evenly. `sizing.begin_even` takes every
  parameter any handle spans once (an outline whole, via
  `outline.uniform`, exact for curves); `scale_even` keeps the side
  opposite the handle, centres the other ways, stays on the floor, and
  stops when the smallest side would go under `MIN_SIZE`. Undo step
  "Scale <label>". Tests: every shelf shape x handle keeps its proportions
  (sizes x f, volume x f^3), typed exact, the minimum, a drawn ring (gap
  scales too).
- *Cancel:* Done reads Cancel while a spin line is being drawn.

**Decided, not to do:** the shelf will not grow to fit its longest label
(it could take over the work area); if a label ever elides, shrink the
label to fit the shelf instead. No more size references for now. The
OrcaSlicer extruder check is on hold while the user tests.

## A6 — Build, level 4 (planned 2026-12-19)

User decisions (2026-12-19): **its own level** in the picker (Blocks, Shapes,
Build; Build is Shapes plus joining, the ceiling can stop a class at Shapes);
joints **Stick** (Fixed), **Hinge** (Revolute), **Slide** (Slider) and **Ball**;
moving parts are **dragged**, solver live, plus a typed angle/distance; **Print
lays joined parts out apart**, each piece on the bed.

**Decided, not to do (2026-12-20):** FreeCAD mode keeps FreeCAD's own joint
names (Fixed, Revolute, Slider, Ball); it does not show the kids' Stick,
Hinge, Slide. A child who goes on to FreeCAD mode can work out the mapping;
one who can't would not use FreeCAD's joints well anyway.

**Probed (2026-12-19, headless, 26.3.0 and 1.1.1, same results):**
- `doc.addObject("Assembly::AssemblyObject")` is an `App::Part` (origin +
  datums inside), `asm.newObject("Assembly::JointGroup", "Joints")`; joints are
  `App::FeaturePython` in it with `JointObject.Joint(obj, JointTypes.index(...))`
  or `JointObject.GroundedJoint(obj, part)`. Types: Fixed, Revolute,
  Cylindrical, Slider, Ball, Distance, Parallel, Perpendicular, Angle,
  RackPinion, Screw, Gears, Belt. FreeCAD's own tests put `Part::Box` straight
  in the assembly, so kids shapes need no Body or container of their own.
- `joint.Proxy.setJointConnectors(joint, [[objA, [sub, sub]], [objB, [sub, sub]]])`
  places B: a Fixed joint face-to-face puts B's face centre on A's, facing it
  (a MultiFuse group's bottom onto a box's top: z 5.0 = 5.0). Revolute joint
  props include Angle, AngleMin, Distance, Offset1, Offset2.
- `asm.solve()` returns 0; every object valid. Saved and reopened in a fresh
  process: the joints' proxies come back as the stock `GroundedJoint` / `Joint`
  and it solves again.
- `asm.addObject(group)` pulls a MultiFuse's hidden operands into the
  assembly too: they must not count as loose parts (solver or kids).
- An assembly *has* a Shape (its contents), so `tiers` would have taken it
  for one foreign solid and hidden the child's shapes: `tiers.CONTAINER_TYPES`
  (assembly, joint group) are scaffolding and never hide what is inside.
  Joints and grounds have no Shape: scaffolding already.

**Steps:**
- **A6a — document side, GUI-free (`joints.py`).** *(Done 2026-12-19; see
  below.)* Level 4 in `LEVEL_NAMES`,
  ceiling, picker; joint actions in `ACTION_LEVELS`. The Assembly is made on
  the first join (levels 1-3 files unchanged), and the joined shapes move in.
  `join(a, face_a, b, face_b, kind)`: b moves to a; one grounded part per
  connected cluster; `unjoin`; a part's joints go with it when it is deleted,
  holed or grouped. Output contract + interchange tests both ways, both
  FreeCADs, reopened in a separate process.
- **A6b — joining GUI.** *(Done 2026-12-19; see below.)* Bar buttons per
  kind; click a face on one shape, then a face on the other; it snaps on (one
  undo step). Joint markers; Unstick.
- **A6c — moving.** *(Done 2026-12-19; the typed angle/distance too, after
  0.2.0; see below.)* Drag a hinged part round its axis, a sliding one along
  its line, a ball part about its centre; Move moves a whole stuck cluster;
  typed angle/distance on the bar.
- **A6d — other tools with joints.** *(Done 2026-12-19; see below.)*
  Resize, Hole, Group/Ungroup, Duplicate, Mirror, Align, Drop, delete: keep
  or drop joints soundly.
- **A6e — Print apart.** Each rigid piece (stuck parts together) laid out
  flat on the bed, colours kept. *(Done 2026-12-20; see below.)*
- **A6f — lesson (a car with turning wheels), tour, docs, release 0.2.0.**
  *(Done 2026-12-19; see below.)*

**A6a done (2026-12-19).** `joints.py`: `join(a, face_a, b, face_b, kind,
direction=None)` raises `JoinError` with a child's reason (same shape, not
solid, a hole, already joined, two assemblies, won't fit); `unjoin`,
`forget(obj)` (before delete / hole / group); `cluster`, `piece`, `parts`,
`parts_of`, `kind_of`, `joints_of`, `grounds_of`. One kids assembly per
document (`kids_assembly`), marked by a hidden `KidsAssembly` bool; it
dissolves on the last unjoin (by name: deleting the assembly deletes its
origin too) and a shape left joined to nothing leaves it. Facts found:

- **The faces a child picks must touch, and Assembly does not promise it.**
  It lines up the faces' own frames; a flat face's frame points either way
  (a box's bottom works, a cylinder's top joined to a top face sinks into
  it). `join` checks the outward normals after solving; if they face the
  same way it turns the moving side over itself (about the first frame's
  x, through its origin) and sets `Offset2 = flip * offset`. Only setting
  the offset does nothing: half a turn away is a dead point for the solver.
- **Slide**: `Offset1 = Offset2 = Rz(theta) * Ry(90)` puts the slide axis in
  the face at angle theta in the first frame: the car keeps its seat and a
  push keeps only its part along the direction (measured at 0, 90, 45 deg
  on a turned track).
- A hinged part turned about its axis by hand stays turned on `solve()`; a
  ball part keeps any tilt, and when pulled off comes back to its socket in
  some orientation (not necessarily the one it had).
- `asm.solve()` after joining a second, already grounded cluster is fine
  (a ground only means "does not move while solving"), but kids drops the
  moving cluster's ground anyway: one ground per cluster.
- **The stranger's FreeCAD was not a stranger.** `run_isolated` imported
  FreeCAD with the user's profile, whose `Mod` has the kids junction, and
  FreeCAD loads addons at import: `freecad.kids` *was* importable in every
  interchange reader. It now runs with `FREECAD_USER_HOME` set to an empty
  folder (the user's settings are not touched either); every interchange
  test still passes, so nothing had depended on it.
- `doc.shipping(level, ceiling)`: a level shows as the highest that ships
  at or below it, so a level 3 file (old Draw & Lift) still shows as
  Shapes now that the top level is 4. The picker offers Blocks, Shapes,
  Build; at Build the shelf and bar are Shapes' until A6b adds the joins.

**A6b done (2026-12-19).** The bar's top row gains **Join** (one solid,
non-hole shape selected) and **Unjoin** (any selected shape that is joined;
`build.unjoin` = `joints.forget` each, one step). Join puts **Stick, Hinge,
Slide, Ball** on the second row (exclusive, the last kind used is kept),
with the hint line and **Cancel**, rather than four more buttons on the top
row. `joinpick.JoinPicker`: click a face of the shape that **moves**, then a
face of the one it **goes on** (`build.join(mover, ..., target, ...)` calls
`joints.join(target, ..., mover, ...)`); Slide asks a third click, a
straight edge of any shape, for its direction. Refusals come back as the
hint (`refuse`) and the pick starts again. `joints.why_not(obj)` is the
one-shape check (not solid, a hole). Facts found (26.3 and 1.1.1 alike):

- `view.getObjectInfo(coin_pos)` names the **leaf** shape and its element
  (`Object: Box, Component: Face6`, `ParentObject: Assembly`) for a part
  inside the assembly; `Selection.getSelection()` resolves to the part too
  (`getSelectionEx("", 0)` shows `Assembly` / `Box.Face6`).
- **Act on the release, not the press.** The picker ended on the press and
  the release went to FreeCAD, which selected what was under the mouse: the
  new joint's marker, so the bar vanished. Joining now acts on the release.
  (The spin line acts on the press, but its release over the floor changes
  nothing: probed with real events, the spun shape stays selected.)
- Joints and grounds get the stock view providers when a GUI is up
  (`joints.dress`, as the Assembly commands do): the joint frame marker and
  a red padlock on the part that stays still are the joint markers; no
  kids-own labels for now. The picker ignores clicks on those markers.
- GUI probes on 1.1.1 load the addon from the repository (it is junctioned
  into the 26.3 profile only): `sys.path`, `freecad.__path__.append`, import
  `freecad.kids.init_gui`, all in the probe macro.

**A6c done (2026-12-19), but typed angle/distance.** `joints.drive(obj)`:
walking from the dragged part towards its cluster's grounded part (a BFS
tree from the ground), the first Hinge, Slide or Ball joint; a Stick passes
the drag on (dragging a door handle turns the door); None for the grounded
part, a part stuck all the way down, or a loop back to the ground.
`Drive.parts` = the side of that joint away from the ground. `Drive.frame()`
= anchor's global placement * the anchor side's `Placement1/2`, which
already include the offsets (the stock `findPlacement` multiplies by
`Offset1/2`): a hinge turns about its z, a slide runs along its z, a ball's
centre is its origin. `joints.Motion` measures every step from the drag's
start (`turn(deg)`, `slide(mm)`, `tilt(Rotation)`), solves, keeps the last
good spot if the solver refuses; one transaction per drag. Long slides off
the end of the track solve fine on both versions (no limits set).
`jointdrag.JointDrag` (owned by the action bar, acting only at level 4,
idle, with no shelf tool running): open hand over a movable part, press and
drag (4 px) to move, a still click just selects, Esc puts it back. Hinge:
the mouse's point on the plane through the axis, signed angle (mouse height
when the plane is edge-on); slide: `ViewMaths.along_line`; ball: the
mouse's point on the plane through the centre facing the camera,
`Rotation(v0, v1)`. Whole degrees, 5 with Snap on; Snap steps for slides.
`jointdrag.Follower` (a document observer during Move on a joined part)
moves the rest of the cluster by the same placement delta inside the same
transaction: a typed X moved the whole toy in one undo step (probed). The
move tool's own drags are assumed to run inside its "Transform" command.

- **The stock markers are drawn on top and block picks.** On 1.1.1's
  smaller probe window the track's red padlock lay over the car, and the
  press picked `GroundedJoint001`: no drag. `joinpick.pick(view, pos)` walks
  `view.getObjectsInfo` past joints and grounds to the first shape; both the
  join picker and the drag use it.

**A6d done (2026-12-19).** What each tool does to joined shapes (rules in
`joints.py`, "other tools"; applied in `build`, so the bar and the toolbar
both follow them):

- **Resize keeps joints, with nothing to do**: a joint's `execute` recomputes
  its frames from the faces, and recomputing the assembly solves it (a door
  on a box made taller rides up on the top face).
- **Hole, Group, Ungroup, Spin, Lift drop the shape's joints** first, in
  the same step (`joints.forget`): the result can't be joined or is a new
  shape.
- **Delete, any route**: FreeCAD's own Delete already removes a deleted
  part's joints (the Assembly view provider; GUI only, one "Delete" step, no
  dialog), but leaves the kids assembly untidy (a padlock on a lone part,
  lone parts inside, an empty assembly). `joints.Keeper`, a document
  observer started with kids mode (`actionbar.start`), notes deletions and
  in **`slotBeforeCloseTransaction`** runs `joints.repair(doc)` (broken
  joints and grounds out, `_tidy`, solve, dress): changes made there land
  in the same undo step (probed on both versions, GUI and headless).
- **Drop and Align move whole toys**: `joints.toys(objects)` groups joined
  shapes by cluster; `placement.on_floor_all/drop_all` use the toy's lowest
  point (a door up on its base doesn't offer Drop); Align moves the selected
  shapes, then `joints.carry(doc, before)` moves the rest of each toy by its
  one moved part's delta (several moved parts of one toy: the solver
  decides).
- **Mirror is not offered for joined shapes.** A mirrored part keeps its
  faces' names, so the joint puts it straight back; mirroring a whole toy
  solves, but its hinges swing to other angles (mirroring changes the face
  frames' handedness). Unjoin, flip, join again.
- Duplicate was already right: the copy lands outside the assembly,
  unjoined.

**Typed angle/distance (2026-12-19, after 0.2.0; finishes A6c).** With one
shape selected at level 4 whose drag is a Hinge or Slide (`joints.drive`),
the idle bar shows a box after Unjoin: **Turn** (degrees) or **Slide** (mm),
counted from where it was joined (0 = as joined: the joint's two frames meet
there, flipped joins included). `Drive.moving_frame`, `Drive.position()`
(-180 to 180 for a hinge; None for a Ball, which stays drag-only) and
`joints.set_position(d, value)` (shortest turn; False and nothing changes if
the solver cannot fit it). Typing is one undo step named like the drag
("Turn", "Slide"); the box follows drags and undo from the idle tick. Not
shown on the grounded part or a loose shape. GUI probe, both versions: car
lesson Wheel 1 typed 90 (one "Turn" step, centred, still selected), Esc
leaves it, a drag updates it live, two undos back to 0; a slide typed -15
moves 15 mm along x (one "Slide" step).

**Redrawn shapes keep their joints (2026-12-20, after 0.2.0; finishes A6d).**
New words on joined Letters, or Resize on joined Letters or a drawing (also
Round, Gap), broke the joint on both versions: kids mode writes the sketch
again from scratch, so every face of the solid gets a new name, the joint's
reference turns to `?Face14`, the joint is invalid and the other part stops
following (writing the same words back does not mend it). Resize on a box
was fine (its faces keep their names). Fix: `letters.write` and
`outline.write` end with `joints.after_redraw(sketch)`: when a solid made
from that sketch is joined, recompute and `repair`, which now first
**rehooks** a broken joint (`_rehook`) before it takes it out. The old face
is found from the joint's own frame, which keeps its last value: face frame
= `Placement` times `Offset` inverse (a slide's turn, a flipped join's half
turn); new face = the flat face whose plane axis is that frame's z, facing
the other part (outward normals opposite; a top and a bottom share an axis;
not for a Ball, which may be tilted), nearest the old centre. Face numbers
are not used: 1.1 and 26.3 number a redrawn word's faces differently. A
hinge or slide keeps how far it had turned or slid (`_where` before, then
`set_position` after the solve: re-pointed, the solver swung a hinged word
7 degrees). No match: the joint goes, as before. Live during a resize drag;
undo and redo bring both back. GUI probe, both versions: Words ABC -> HELLO
(one "Change letters" step), size handle dragged 10 -> 20 mm, the box stays
on the first letter, hinge at 0, nothing invalid.

**A6e done (2026-12-20): Print apart.** `printing.pieces(objects)`: shapes
joined by Stick, or touching, are one piece, but two parts of one toy (same
`joints.cluster`) never join by touching (a wheel touches its axle and turns
on it); every piece with no joined part is gathered into one piece kept as it
stands, so a model with no joints is one piece and prints exactly as before.
`arranged(objects, bed)` gives each object's shape where it prints: a joined
piece with no flat face at its bottom is turned onto its biggest flat face
(`lay_flat`; ties within 1%: the one facing most down), each piece stands at
z = 0, in rows across the bed width (deepest first, `GAP` 5 mm); `parts`,
`write_stl` and the fit check use it (the scale fits the layout, gaps
included). `apart(objects)` counts the solids that land on the bed (0 with no
joints); the saved message says "It prints in N pieces, laid out apart: put
them together after." The STL filter now reads "STL, one colour". The car
lesson prints as the car (body and axles), Wheel 1 laid on its side and the
three loose wheels as they stand: 5 pieces in a row. Not done: no pegs or
clearance are added; a hinge printed apart is two pieces a grown-up joins.
GUI probe (both versions): Print on the car lesson saves 3MF and STL.

**Put down on a shape (2026-12-20, after 0.2.0).** A shelf shape clicked
onto a shape stands on it instead of on the floor under it. `shelf.shape_hit`
asks the view (`getObjectInfo`) for the point clicked on a solid (a shape in
a joined toy is resolved from the assembly through its SubName), else the
ground as before. `placement.create(..., at=(x, y, z))` ->
`rest_on(obj, at, solids_around(doc, obj))`: centred on (x, y), snapped as
before, its lowest point at z; if it then shares space (> `OVERLAP`) with
any visible solid (holes don't count), it is raised just clear: a binary
search between the clicked height and the top of what it overlaps, to
`SETTLE` (1e-3 mm). So a side clicked puts it on top, a box on a ball settles
where its corners touch, a taller shape under its footprint lifts it over.
Not snapped in z. The armed hint says "on the ground or on a shape". GUI
probe, both versions: a cylinder clicked on a box top stands at z 20 (one
"Add Cylinder" step), on the floor at 0, a ball clicked on the box's side
rises over the cylinder to 40, a box clicked on the car lesson's car stands
on it (z 19); nothing invalid.

**A6f done (2026-12-19).** The **Car with wheels** lesson (level 4, `car.svg`):
`lessons.build_car` makes, through the kids API, a box grouped with two axles
(`Car`), and four wheels (`Wheel 1-4`: a cylinder with two opposite notches
cut, so turning shows; opposite, so the flat side's middle stays the hinge
point), Wheel 1 hinged on the front axle end. Six steps: drag that wheel,
Join + Hinge a loose one (flat top, then an axle end), right-drag to turn
round for the far side, Move the car (the wheels come), colour. The gallery
offers only the lessons at or under the ceiling (`lessons.offered`); four
tiles fill its row. The tour adds **Make it move** at level 4, and its picker
step names Build when the picker offers it (`steps_for(..., offered)`).
`tools/release.py` now also tracks and bumps `__version__` and
`doc.APP_VERSION` (five places). Found and fixed by GUI-probing the lesson
on both FreeCADs:

- **1.1 opens a headless-saved file with an assembly all hidden** (the
  assembly and everything in it; 26.3 shows it). Lesson files are made
  headless, so `gallery._look_at_it` shows `lessons.to_show(doc)` (the
  child's shapes, not group operands; the assembly, joints and grounds).
- **Such a file's joints come back with a view Proxy of 0**: `dress` took that
  as dressed, and the joint failed ("'int' object has no attribute
  'redrawJointPlacements'"). `dress` now redresses any proxy without
  `attach`, and calls `attach` itself if setting the Proxy did not (1.1 does
  not; 26.3 does). `_look_at_it` dresses a lesson as it opens.
- **26.3's GroundedJoint makes its part's Placement read-only**
  (`setReadOnly`; 1.1 does not), and FreeCAD's Transform tool then closes at
  once: Move did nothing on a toy's grounded part (the car). `joints.unlock`
  lifts it for the move, **before** `Std_TransformManip` starts, and
  `_end_follow` locks it again if the part is still grounded.
- **1.1 picks the edge of a small face** (an axle end, 6 mm across, from the
  lesson's view) before the face: `joinpick.pick(view, pos, element)` takes
  the first Face (Edge for Slide's third click) of the nearest shape along
  the ray, never a shape behind it.

GUI probe (both versions, scratch profiles): the gallery shows four lessons;
the car opens at Build on step 1; the wheel shows the open hand and turns
(one "Turn" step); a loose wheel joins by real clicks (one "Join" step) onto
the axle end, centred; Move on the car carries every joined wheel ("Move
Car"); no invalid objects. Print (headless) makes the car one piece in
place. On 1.1 the main window grab shows noise where the 3D view is: judge
1.1 probes by numbers, not screenshots.

## Release

- Public at **https://github.com/joshreve/FreeCAD-Kids** (`origin`, `main`), created 2026-12-18.
  GitHub's initial commit (a GPL-3.0 LICENSE) was merged with `-s ours`: the project is
  LGPL-2.1-or-later, and `LICENSE` is now the full text (copied from FreeCAD's Addon Manager,
  `Resources/licenses/LGPL-2.1-or-later.txt`), with the copyright notice in the README.
- Users install from the Addon Manager (Custom repositories, branch `main`) or a release zip:
  `docs/INSTALL.md`. Steps for a release: `docs/RELEASE.md`; `tools/release.py check|bump|zip`.
  `.gitattributes` export-ignore keeps tests/tools/notes out of zips.
- CI: the original `freecad/freecad:weekly-builds` container does not exist; the test job now uses
  conda-forge FreeCAD via `mamba-org/setup-micromamba`, with `FREECAD_BIN=$CONDA_PREFIX/lib`. ruff is
  pinned (0.17.7): an unpinned newer ruff failed lint with no code change.
- `tools/ci_linux.sh` runs CI's checks in WSL (Ubuntu-24.04) on the working tree; the user runs it (auto mode
  blocks the download and install it needs). Keep its ruff pin in step with ci.yml. First run
  2026-12-18: conda-forge FreeCAD 26.3.0, lint pass, 534 passed in 46 s.
- `gh` is not installed here: GitHub releases are made in the web UI. CI results can be read
  without auth from `api.github.com/repos/joshreve/FreeCAD-Kids/actions/runs`.
