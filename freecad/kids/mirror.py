"""Mirror shapes: flip them left-right, front-back or upside down.

A mirror image cannot be a Placement (a Placement only moves and turns), and
kids mode keeps to native objects with ordinary Placements: no Part::Mirroring
wrapper, no negative scale. The way round it: every shelf primitive is
symmetric about some plane of its own (a box about its middle, a cylinder or
cone about the plane through the middle of its sweep, a roof about the plane
through its ridge). Reflecting the shape across that plane first changes
nothing, so

    world mirror  =  world mirror  .  Placement  .  own mirror

is a mirror followed by a mirror: a plain move-and-turn, which a Placement
can hold. Each primitive gets that new Placement and stays fully editable.
A group is mirrored by doing this to every primitive inside it, allowing for
the groups' own Placements on the way down.

The own planes come from each type's parameters (``own_symmetry``). A drawn
outline (freecad.kids.outline) has none, so its outline is flipped across its
own middle instead: the same "own mirror", done to the geometry. Testing
for symmetry geometrically was tried and dropped: OCCT booleans are unreliable
on ellipsoids, and point checks took seconds per egg. No FreeCADGui here.
"""
import math

import FreeCAD

from freecad.kids import bbox, outline

AXES = "xyz"
_TOL = 1e-9

#: Shapes swept round z from 0 to their angle property: mirror across the
#: upright plane through the middle of the sweep.
_SWEPT = {
    "Part::Cylinder": "Angle",
    "Part::Cone": "Angle",
    "Part::Sphere": "Angle3",
    "Part::Ellipsoid": "Angle3",
    "Part::Torus": "Angle3",
}


def _reflection(axis_index, at):
    """Matrix of the mirror across the plane {axis = at}."""
    m = FreeCAD.Matrix()
    if axis_index == 0:
        m.A11, m.A14 = -1.0, 2.0 * at
    elif axis_index == 1:
        m.A22, m.A24 = -1.0, 2.0 * at
    else:
        m.A33, m.A34 = -1.0, 2.0 * at
    return m


def _upright_reflection(degrees):
    """Matrix of the mirror across the upright plane through the z axis at
    ``degrees`` from x."""
    t = math.radians(2.0 * degrees)
    m = FreeCAD.Matrix()
    m.A11, m.A12 = math.cos(t), math.sin(t)
    m.A21, m.A22 = math.sin(t), -math.cos(t)
    return m


def _spin_reflection(degrees):
    """Mirror across the plane through a spun shape's axis (its own y) and the
    middle of its sweep. The sweep turns the outline (in the xy plane, x out
    from the axis) about +y, so the middle of it points along
    (cos h, 0, -sin h) for h = half the angle."""
    h = math.radians(degrees / 2.0)
    nx, nz = math.sin(h), math.cos(h)        # normal of that plane
    m = FreeCAD.Matrix()
    m.A11, m.A13 = 1 - 2 * nx * nx, -2 * nx * nz
    m.A31, m.A33 = -2 * nx * nz, 1 - 2 * nz * nz
    return m


def _value(obj, prop):
    v = getattr(obj, prop)
    return getattr(v, "Value", v)


def own_symmetry(obj):
    """A mirror (Matrix, in the shape's own frame) that leaves it unchanged,
    or None if kids mode knows none. A drawing is not symmetric in general,
    but its outline can be flipped to match: see ``mirror``."""
    t = obj.TypeId
    if outline.is_lifted(obj):
        if outline.editable(obj) is None:
            return None
        return _reflection(0, outline.middle_x(obj))
    if outline.is_spun(obj):
        return _spin_reflection(_value(obj, "Angle"))
    if t in _SWEPT:
        return _upright_reflection(_value(obj, _SWEPT[t]) / 2.0)
    if t == "Part::Box":
        return _reflection(0, _value(obj, "Length") / 2.0)
    if t == "Part::Prism":
        if all(abs(_value(obj, p)) < _TOL for p in ("FirstAngle", "SecondAngle")
               if hasattr(obj, p)):
            return _reflection(2, _value(obj, "Height") / 2.0)
        return None
    if t == "Part::Wedge":
        w = {p: _value(obj, p) for p in ("Xmin", "Xmax", "X2min", "X2max",
                                          "Zmin", "Zmax", "Z2min", "Z2max")}
        if abs(w["Xmin"] + w["Xmax"] - w["X2min"] - w["X2max"]) < _TOL:
            return _reflection(0, (w["Xmin"] + w["Xmax"]) / 2.0)
        if abs(w["Zmin"] + w["Zmax"] - w["Z2min"] - w["Z2max"]) < _TOL:
            return _reflection(2, (w["Zmin"] + w["Zmax"]) / 2.0)
        return None
    return None


def _leaves(obj, above=None):
    """(primitive, Placement of everything above it) for each primitive in obj."""
    above = above if above is not None else FreeCAD.Placement()
    if obj.TypeId == "Part::Cut":
        children = [c for c in (obj.Base, obj.Tool) if c is not None]
    elif obj.TypeId == "Part::MultiFuse":
        children = list(obj.Shapes)
    else:
        yield obj, above
        return
    inner = above.multiply(obj.Placement)
    for child in children:
        yield from _leaves(child, inner)


def can_mirror(obj):
    """True if every primitive in obj has a plane of symmetry to use."""
    return all(own_symmetry(leaf) is not None for leaf, _ in _leaves(obj))


def middle_of(objects):
    """Centre of the objects' combined tight box: what a mirror flips about."""
    box = FreeCAD.BoundBox()
    for obj in objects:
        box.add(bbox.tight(obj.Shape))
    return box.Center


def mirror(objects, axis, about=None):
    """Flip the objects across the plane at right angles to ``axis`` ("x", "y"
    or "z") through ``about`` (default: their combined middle), so several
    shapes flip as one arrangement. Only Placements change.

    Raises ValueError, changing nothing, if a primitive has no plane of
    symmetry. The caller owns the transaction.
    """
    i = AXES.index(axis)
    about = middle_of(objects) if about is None else about
    world = _reflection(i, about[i])
    plan = []
    for obj in objects:
        for leaf, above in _leaves(obj):
            own = own_symmetry(leaf)
            if own is None:
                raise ValueError("%s cannot be mirrored" % leaf.Label)
            # above . new = world . above . old . own
            m = above.inverse().toMatrix()
            m = m.multiply(world)
            m = m.multiply(above.toMatrix())
            m = m.multiply(leaf.Placement.toMatrix())
            m = m.multiply(own)
            plan.append((leaf, FreeCAD.Placement(m)))
    for leaf, placement in plan:
        if outline.is_lifted(leaf):
            outline.flip(leaf)        # the own mirror, done to the outline itself
        leaf.Placement = placement
    if objects:
        objects[0].Document.recompute()
