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
  shell.py      UI takeover. HIGHEST-RISK FILE IN THE PROJECT.
  commands.py   Thin GUI wrappers. No behaviour.
  init_gui.py   Workbench registration; classname must match package.xml.
```

## Levels

| Level | Mode | Emits | Graduates into | Phase |
|---|---|---|---|---|
| 1 | Blocks | `Part::MultiFuse` over boxes on a lattice | Part | A3 |
| 2 | **Shapes** | Part primitives; booleans | Part | **A1, current** |
| 3 | Draw & Lift | real `Sketcher::SketchObject` + extrusion | Sketcher | A4 |
| 4 | Build | `App::Part` + Assembly joints | Assembly | unscheduled |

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
3. `shell.py` restores from a **snapshot**, never by reconstruction, and persists
   it to disk so a crash is recoverable. Escape hatch:
   `from freecad.kids.shell import restore_from_disk; restore_from_disk()`
4. Hide scaffolding by type. It is most of what makes a real file terrifying.
5. **Never close, reload or replace a document while it has `Touched` objects.**
   Kids documents are native-only, so 26.3 recomputes them in the background, and
   `closeDocument` mid-recompute hangs FreeCAD. See `docs/ENVIRONMENT.md`.
6. Accessibility floor: targets ≥ 44 px, 125–200% scaling, no colour-only state.

## Tests

`.venv-263/Scripts/python -m pytest tests -q` (26.3, primary) and
`.venv/Scripts/python -m pytest tests -q` (1.1.1) — **45 passing on both.** The two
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
  Pyramid, Hexagon), all **native** Part primitives at Tinkercad's 20 mm. Roof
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
- `Kids_Move` wraps the stock `Std_TransformManip`, per the plan; A2 replaces it.
- Verified in the GUI with a synthetic mouse click on the 3D view, a holed box
  via Solid/Hole and Group (valid `Part::Cut`), Esc, Move, and a clean restore.
- Contract test: `tests/test_shelf_contract.py` reopens all 8 shapes in an
  addon-free FreeCAD as native, `Up-to-date` and still parametric.

Known follow-ups: the Python console and Report view stay visible in kids mode
and take a third of the screen (A3's shell work). Placement always lands on the
ground, even when the click hits an existing shape; dropping onto a surface is
A2. The plan's open risk still stands: **spike the pivy draggers before
committing to A2.**

Next: a throwaway pivy dragger spike, then A2 (gizmos, workplane grid, snap,
drop-to-plane). Comfort of direct manipulation is the open risk.
