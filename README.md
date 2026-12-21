# Kids — a children's interface to FreeCAD

[![CI](https://github.com/joshreve/FreeCAD-Kids/actions/workflows/ci.yml/badge.svg)](https://github.com/joshreve/FreeCAD-Kids/actions/workflows/ci.yml)

A simplified interface in the spirit of [Tinkercad](https://www.tinkercad.com) and
[Makers Empire](https://www.makersempire.com), built as an ordinary FreeCAD addon.

## The one idea that matters

**Kids mode is an interface, not a file format.** Every document it writes is built
from standard FreeCAD object types, with child-specific state carried as hidden
dynamic properties and `Document.Meta`. So:

- a child's file opens in stock FreeCAD on a machine with no addon installed, and
  is still fully parametric;
- a parent's PartDesign file opens in kids mode, and the child can cut holes
  through it;
- edits flow both ways without either side breaking the other's history.

That last point is tested, not asserted: a child cuts a hole through a parent's
`Pad`, the child resizes the hole, then the parent changes `Pad.Length`, and both
histories still recompute valid.

## Levels

Each level is anchored to a real workbench, so outgrowing one is an upgrade rather
than a dead end — you open *the same file* in the grown-up tool.

| Level | Mode | Emits | Graduates into |
|---|---|---|---|
| 1 | Blocks | `Part::MultiFuse` over boxes on a lattice | Part |
| 2 | Shapes | Part primitives, booleans | Part |
| 3 | Draw & Lift | `Sketcher::SketchObject` + extrusion | Sketcher |
| 4 | Build | `App::Part` + Assembly joints | Assembly |

All four ship: the level picker offers Blocks, Shapes (Draw & Lift is part of
Shapes) and Build. Build is Shapes plus joining shapes so they move: Stick,
Hinge, Slide and Ball, made as ordinary Assembly joints. Level is stored per
document and capped per user by a ceiling, so a teacher can pin a class to one
level without touching files.

## What a child sees in someone else's file

| Tier | Examples | Child can |
|---|---|---|
| Native | kids-authored shapes | Everything |
| Foreign solid | PartDesign body, imported STEP | Move, group, boolean — not reshape |
| Scaffolding | origins, datum planes, body sketches | Nothing; hidden |

## Installing

Needs FreeCAD 1.1 or newer. Until Kids is in FreeCAD's addon catalogue, add it to
the Addon Manager by hand: **Edit > Preferences > Addon Manager > Custom
repositories**, URL `https://github.com/joshreve/FreeCAD-Kids`, branch `main`.
Then install **Kids** from **Tools > Addon manager** and restart FreeCAD. Zips for
installing by hand are on the [Releases](https://github.com/joshreve/FreeCAD-Kids/releases)
page.

[docs/INSTALL.md](docs/INSTALL.md) has the details: both ways of installing,
checking it works, setting a computer up for a child, and uninstalling.
Maintainers: [docs/RELEASE.md](docs/RELEASE.md).

## Setting a computer up for a child

- **Edit > Preferences > General > Preference packs > Kids > Apply** starts
  FreeCAD in kids mode, in millimetres, with TinkerCAD-style mouse navigation,
  autosave every 5 minutes, and no log window popping up. FreeCAD backs up
  the settings it replaces first.
- **Edit > Preferences > Kids** sets the highest level a child can use and
  whether kids files switch FreeCAD into kids mode when opened. It is a
  default, not a lock: the menus stay reachable in kids mode.
- **Kids mode** (beside the workbench selector) and **FreeCAD mode** (end of
  the Kids toolbar) switch over the same open files.

## Status

Version 0.2.0. Every level works end to end: Blocks; a shelf of primitives, ready-made
outlines and letters; Draw & Lift with curves and spinning; Build, where
shapes are joined (Stick, Hinge, Slide, Ball) and a moving part is dragged
round or along with the solver live. Every shape can be moved, resized,
coloured, made a hole, grouped, duplicated, aligned, mirrored and dropped to
the floor; a joined toy moves, drops and lines up as one. Files open in the
right mode, and the interchangeability contract is implemented and under
test. Print lays a joined toy out apart on the bed, one piece per part that
moves (stuck parts stay together, a piece standing on its rim is laid on its
side), to put together after printing.

## Development

```bash
python -m venv --system-site-packages .venv   # from FreeCAD's own interpreter
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest tests -q
```

Clone `https://github.com/joshreve/FreeCAD-Kids`, then link it into FreeCAD's `Mod` folder for a live edit loop. Each FreeCAD
version has its own (`v26-3`, `v1-1`, ...); a junction needs no admin rights:

```powershell
New-Item -ItemType Junction -Path "$env:APPDATA\FreeCAD\v26-3\Mod\freecad-kids" `
  -Target "<path to your clone>\freecad-kids"
```

Test GUI changes with a scratch profile (`FreeCAD.exe -u <copy of user.cfg>
-s <copy of system.cfg>`), so your own settings are never written.

If the interface ever gets stuck, paste this into the Python console:

```python
from freecad.kids.shell import restore_from_disk; restore_from_disk()
```

## License

Copyright (C) 2026 Shreve.

freecad-kids is free software: you can redistribute it and/or modify it under the
terms of the GNU Lesser General Public License as published by the Free Software
Foundation, either version 2.1 of the License, or (at your option) any later
version (LGPL-2.1-or-later, matching FreeCAD). It is distributed in the hope that
it will be useful, but WITHOUT ANY WARRANTY; see [LICENSE](LICENSE) for the full
text.
