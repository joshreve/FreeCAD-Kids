"""Blocks: build out of cubes on a lattice. GUI-free.

A build is ordinary FreeCAD, and what a person would make by hand:

- one block is a 10 mm ``Part::Box``;
- two or more are a ``Part::MultiFuse`` (Refine on, so it looks like one
  solid) over 10 mm boxes, each moved by whole blocks and never turned.

The build's own Placement is its frame: Move, Turn, Align, Mirror, Duplicate
and Hole work on it unchanged, and blocks keep stacking square to it. A
single block's frame is its own Placement; when a second block goes on, a
fuse takes that Placement over and the first block sits at (0, 0, 0) inside
it. Taking blocks away until one is left puts the plain box back.

Cells are whole-block steps (i, j, k) in the build's frame: cell (i, j, k)
fills [i, i + 1] x [j, j + 1] x [k, k + 1] blocks. Nothing here opens a
transaction or touches the GUI.
"""
import math

import FreeCAD
from freecad.kids import doc as kdoc
from freecad.kids import roles

#: A block's side in mm: the floor grid's strong lines are this far apart.
SIZE = 10.0
ONE = "Block"
MANY = "Blocks"

TAKEN = "There's a block there already."
UNDER = "Blocks can't go under the floor."

_TOL = 1e-6
_SIDES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def _is_cube(obj):
    if getattr(obj, "TypeId", None) != "Part::Box":
        return False
    return all(abs(float(getattr(obj, p)) - SIZE) < 1e-9 for p in ("Length", "Width", "Height"))


def _step(value):
    q = value / SIZE
    r = round(q)
    return int(r) if abs(q - r) < 1e-6 else None


def _cell_of(placement):
    if placement.Rotation.Angle > 1e-9:
        return None
    cell = tuple(_step(v) for v in (placement.Base.x, placement.Base.y, placement.Base.z))
    return None if None in cell else cell


def cells(obj):
    """{cell: box} for a block build, in the build's own frame; None if it isn't one."""
    if _is_cube(obj):
        return {(0, 0, 0): obj}
    if getattr(obj, "TypeId", None) != "Part::MultiFuse":
        return None
    shapes = list(obj.Shapes)
    if len(shapes) < 2:
        return None
    found = {}
    for child in shapes:
        if not _is_cube(child) or roles.role_of(child) != roles.SOLID:
            return None
        cell = _cell_of(child.Placement)
        if cell is None or cell in found:
            return None
        found[cell] = child
    return found


def is_blocks(obj):
    return cells(obj) is not None


def cube_placement(frame, cell):
    """Where a cell's block sits in the world, for a build whose Placement is frame."""
    local = FreeCAD.Placement(FreeCAD.Vector(*cell) * SIZE, FreeCAD.Rotation())
    return frame.multiply(local)


def _corners(frame, cell):
    i, j, k = cell
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                yield frame.multVec(FreeCAD.Vector(i + dx, j + dy, k + dz) * SIZE)


def under_floor(frame, cell):
    return min(p.z for p in _corners(frame, cell)) < -_TOL


def problem(obj, cell):
    """Why a block can't go in this cell of obj's build, or None."""
    found = cells(obj) or {}
    if cell in found:
        return TAKEN
    if under_floor(obj.Placement, cell):
        return UNDER
    return None


def touches(obj, cell):
    """True if a block in this cell would share a side with obj's build."""
    found = cells(obj) or {}
    return any(tuple(c + s for c, s in zip(cell, side, strict=True)) in found
               for side in _SIDES)


def _new_cube(doc, cell):
    box = doc.addObject("Part::Box", ONE)
    box.Label = ONE
    box.Length = box.Width = box.Height = SIZE
    box.Placement = FreeCAD.Placement(FreeCAD.Vector(*cell) * SIZE, FreeCAD.Rotation())
    roles.ensure_role(box, roles.SOLID)
    return box


def start(doc, cell):
    """A new build: one block in this world cell, standing on the floor or above it."""
    if under_floor(FreeCAD.Placement(), cell):
        raise ValueError(UNDER)
    box = _new_cube(doc, cell)
    if kdoc.level_of(doc) is None:
        kdoc.set_level(doc, kdoc.DEFAULT_LEVEL)
    doc.recompute()
    return box


def add(obj, cell):
    """Put a block in obj's build. Returns the build, which may be a new object.

    A single block becomes a fuse of two; the fuse takes over its Placement,
    Label and role.
    """
    reason = problem(obj, cell)
    if reason:
        raise ValueError(reason)
    doc = obj.Document
    new = _new_cube(doc, cell)
    if obj.TypeId == "Part::Box":
        fuse = doc.addObject("Part::MultiFuse", MANY)
        fuse.Label = MANY if obj.Label in (ONE, "") or obj.Label.startswith(ONE) else obj.Label
        fuse.Placement = obj.Placement
        fuse.Refine = True
        roles.ensure_role(fuse, roles.role_of(obj))
        obj.Placement = FreeCAD.Placement()
        roles.ensure_role(obj, roles.SOLID)
        fuse.Shapes = [obj, new]
        obj = fuse
    else:
        obj.Shapes = list(obj.Shapes) + [new]
    doc.recompute()
    return obj


def remove(obj, cell):
    """Take the block in this cell away. Returns the build, or None when none is left.

    A fuse left with one block gives way to that plain box, which takes over
    the fuse's Placement and role.
    """
    found = cells(obj)
    if not found or cell not in found:
        return obj
    doc = obj.Document
    if obj.TypeId == "Part::Box":
        doc.removeObject(obj.Name)
        doc.recompute()
        return None
    gone = found.pop(cell)
    obj.Shapes = [b for b in obj.Shapes if b is not gone]
    doc.removeObject(gone.Name)
    if len(found) == 1:
        (last,) = found.values()
        last.Placement = obj.Placement.multiply(last.Placement)
        roles.ensure_role(last, roles.role_of(obj))
        name = obj.Name
        obj.Shapes = []
        doc.removeObject(name)
        obj = last
    doc.recompute()
    return obj


# -- what a click means --------------------------------------------------------------


def hit(obj, origin, direction):
    """The nearest block a ray meets: (distance, cell, outward side) or None.

    ``origin`` and ``direction`` are world vectors (direction a unit vector),
    the side is the unit step (dx, dy, dz) out of the face the ray went in by.
    Plain slab maths in the build's frame: no picking, no tessellation.
    """
    found = cells(obj)
    if not found:
        return None
    inverse = obj.Placement.inverse()
    o = inverse.multVec(origin)
    d = inverse.Rotation.multVec(direction)
    o, d = (o.x, o.y, o.z), (d.x, d.y, d.z)
    best = None
    for cell in found:
        near, far, axis, sign = -math.inf, math.inf, None, 0
        for a in range(3):
            lo, hi = cell[a] * SIZE, (cell[a] + 1) * SIZE
            if abs(d[a]) < 1e-12:
                if not lo <= o[a] <= hi:
                    break
                continue
            t1, t2 = (lo - o[a]) / d[a], (hi - o[a]) / d[a]
            if t1 > t2:
                t1, t2 = t2, t1
            if t1 > near:
                near, axis, sign = t1, a, (-1 if d[a] > 0 else 1)
            far = min(far, t2)
        else:
            if (axis is not None and 0 <= near <= far
                    and (best is None or near < best[0])):
                side = [0, 0, 0]
                side[axis] = sign
                best = (near, cell, tuple(side))
    return best


def floor_cell(frame, point):
    """The cell just above a floor point, in a build's frame (identity: the world)."""
    p = frame.inverse().multVec(point + FreeCAD.Vector(0, 0, 1e-3))
    return tuple(int(math.floor(v / SIZE)) for v in (p.x, p.y, p.z))


def neighbour(cell, side):
    return tuple(c + s for c, s in zip(cell, side, strict=True))


class Target:
    """What clicking would do.

    ``build`` the build it acts on (None: a new one), ``add`` the cell a left
    click fills, ``hit`` the block under the mouse (what a right click takes
    away), ``reason`` why ``add`` can't be filled.
    """

    def __init__(self, build=None, add=None, hit=None, reason=None):
        self.build, self.add, self.hit, self.reason = build, add, hit, reason

    def __repr__(self):
        name = self.build.Name if self.build is not None else None
        return "Target(%s, add=%s, hit=%s, reason=%r)" % (name, self.add, self.hit, self.reason)


def target(builds, origin, direction, current=None):
    """Read a click's ray: stack on the block it meets first, or else the floor.

    On the floor, a block that would touch a build joins it (the current
    build first); anywhere else it starts a new build on the world lattice. Returns a
    Target, or None when the ray meets neither a block nor the floor.
    """
    best = None
    for build in builds:
        found = hit(build, origin, direction)
        if found is not None and (best is None or found[0] < best[1][0]):
            best = (build, found)
    floor_t = None
    if abs(direction.z) > 1e-9:
        t = -origin.z / direction.z
        if t >= 0:
            floor_t = t
    if best is not None and (floor_t is None or best[1][0] <= floor_t + 1e-6):
        build, (_t, cell, side) = best
        add = neighbour(cell, side)
        return Target(build, add, cell, problem(build, add))
    if floor_t is None:
        return None
    point = origin + direction * floor_t
    first = [current] if current is not None and is_blocks(current) else []
    for build in first + [b for b in builds if b is not current]:
        cell = floor_cell(build.Placement, point)
        if touches(build, cell):
            return Target(build, cell, None, problem(build, cell))
    cell = floor_cell(FreeCAD.Placement(), point)
    return Target(None, cell, None, None)
