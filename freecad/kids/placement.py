"""Putting a shelf shape into the document.

"Nothing floats and nothing is lost": a placed shape rests on the ground
(its lowest point at z = 0), centred on where the child clicked, snapped to the
grid. Clicked onto a shape, it stands on that shape instead: on the surface
at the spot clicked, raised clear of anything it would cut into (a side
clicked puts it on top). With nowhere to click, as from the keyboard or the
menu, it goes in the next free spot beside what is already there, never
inside it.

The placement is an ordinary ``Placement``: no constraints, no attachment, no
hidden state. No FreeCADGui here.
"""
import FreeCAD

from freecad.kids import bbox, roles, tiers
from freecad.kids import doc as kdoc

#: Placement snaps to whole millimetres in A1. A2's visible grid makes it coarser.
GRID = 1.0
#: Space left between a new shape and its neighbour.
GAP = 5.0


def snap(value, grid=GRID):
    return round(value / grid) * grid if grid else value


def ray_to_ground(origin, direction, ground_z=0.0):
    """Where a view ray meets the ground plane, or None if it never does.

    ``origin`` and ``direction`` are (x, y, z). The hit must lie ahead of the
    origin, so a camera looking at the sky does not place shapes behind it.
    """
    dz = direction[2]
    if abs(dz) < 1e-9:
        return None
    t = (ground_z - origin[2]) / dz
    if t < 0:
        return None
    return (origin[0] + t * direction[0], origin[1] + t * direction[1], ground_z)


def free_spot(doc, footprint, gap=GAP, exclude=()):
    """Centre (x, y) for a footprint (dx, dy) clear of every visible solid.

    Shapes line up along +X on the ground, starting at the origin.
    """
    xmax = None
    for obj in tiers.visible(doc):
        if obj in exclude:
            continue
        box = obj.Shape.BoundBox
        if not box.isValid():
            continue
        xmax = box.XMax if xmax is None else max(xmax, box.XMax)
    if xmax is None:
        return (0.0, 0.0)
    return (snap(xmax + gap + footprint[0] / 2), 0.0)


def rest_on_ground(obj, at, grid=GRID):
    """Move obj so its lowest point is on the ground, centred on at=(x, y)."""
    box = bbox.tight(obj.Shape)   # the quick box pads curves and is lopsided on an egg
    cx, cy = snap(at[0], grid), snap(at[1], grid)
    shift = FreeCAD.Vector(cx - (box.XMin + box.XMax) / 2, cy - (box.YMin + box.YMax) / 2,
                           -box.ZMin)
    placement = obj.Placement
    placement.Base = placement.Base + shift
    obj.Placement = placement


#: Shapes sharing less than this much space (mm^3) only touch.
OVERLAP = 1e-3
#: How closely a shape put on another settles onto it (mm).
SETTLE = 1e-3


def _cuts_into(obj, others):
    """True if obj shares space with any of ``others``."""
    box = obj.Shape.BoundBox
    for other in others:
        if not box.intersect(other.Shape.BoundBox):
            continue
        try:
            if obj.Shape.common(other.Shape).Volume > OVERLAP:
                return True
        except Exception:
            continue
    return False


def _lift(obj, dz):
    p = obj.Placement
    p.Base = p.Base + FreeCAD.Vector(0, 0, dz)
    obj.Placement = p


def solids_around(doc, obj):
    """The visible solids a new shape must not cut into: not itself, not holes
    (a hole is a ghost until grouped)."""
    out = []
    for other in tiers.visible(doc):
        if other is obj or roles.role_of(other) == roles.HOLE:
            continue
        shape = getattr(other, "Shape", None)
        if shape is not None and not shape.isNull() and shape.Solids:
            out.append(other)
    return out


def rest_on(obj, at, others, grid=GRID):
    """Stand obj on a shape: centred on (x, y) of ``at`` (x, y, z), a point on
    a shape's surface, its lowest point at that z; then, if it cuts into any
    of ``others``, raised just clear of them."""
    rest_on_ground(obj, at[:2], grid)
    _lift(obj, at[2])
    if not _cuts_into(obj, others):
        return
    near = [o for o in others if o.Shape.BoundBox.intersect(obj.Shape.BoundBox)]
    top = max(o.Shape.BoundBox.ZMax for o in near)
    low, high = 0.0, top - bbox.tight(obj.Shape).ZMin   # cuts in .. clear of all
    while high - low > SETTLE:
        mid = (low + high) / 2
        _lift(obj, mid)
        if _cuts_into(obj, near):
            low = mid
        else:
            high = mid
        _lift(obj, -mid)
    _lift(obj, high)


def create(doc, shape, at=None, grid=GRID, level=None):
    """Add a shelf shape to doc as a native primitive. Returns the new object.

    ``at`` is the (x, y) the child clicked on the ground, or (x, y, z), the
    point clicked on a shape, to stand it on that shape; None means the next
    free spot. The caller owns the transaction.
    """
    if shape.text is not None:
        from freecad.kids import letters
        t = shape.text
        obj = letters.make(doc, t["text"], t.get("size", letters.SIZE),
                           t.get("height", letters.LIFT), shape.key)
    elif shape.outline is not None:
        from freecad.kids import outline
        obj = outline.preset(doc, shape.outline, shape.key, shape.label)
    else:
        obj = doc.addObject(shape.type_id, shape.key)
        obj.Label = shape.label
    for name, value in shape.params.items():
        setattr(obj, name, value)
    if shape.rotation:
        axis, degrees = shape.rotation
        obj.Placement = FreeCAD.Placement(
            FreeCAD.Vector(), FreeCAD.Rotation(FreeCAD.Vector(*axis), degrees)
        )
    roles.ensure_role(obj, roles.SOLID)
    kdoc.stamp(doc, level or kdoc.DEFAULT_LEVEL)
    doc.recompute()

    if at is None:
        box = bbox.tight(obj.Shape)
        at = free_spot(doc, (box.XLength, box.YLength), exclude=(obj,))
    if len(at) == 3:
        rest_on(obj, at, solids_around(doc, obj), grid)
    else:
        rest_on_ground(obj, at, grid)
    doc.recompute()
    return obj


#: Closer than this to the floor counts as on it (mm).
ON_FLOOR = 1e-6


def on_floor(obj):
    """True when the shape's lowest point is on the floor (z = 0)."""
    return abs(bbox.tight(obj.Shape).ZMin) <= ON_FLOOR


def drop(obj):
    """Move obj straight up or down so its lowest point is on the floor.

    Only z changes: the shape keeps where it is across the floor and how it
    is turned. A shape sunk into the floor comes up. Returns True if it moved.
    The caller owns the transaction.
    """
    zmin = bbox.tight(obj.Shape).ZMin
    if abs(zmin) <= ON_FLOOR:
        return False
    moved = obj.Placement
    moved.Base = moved.Base + FreeCAD.Vector(0, 0, -zmin)
    obj.Placement = moved
    obj.Document.recompute()
    return True


def _lowest(objects):
    return min(bbox.tight(o.Shape).ZMin for o in objects)


def on_floor_all(objects):
    """True when the lowest point of the shapes together is on the floor:
    a toy of joined parts stands on its lowest part."""
    return abs(_lowest(objects)) <= ON_FLOOR


def drop_all(objects):
    """Move the shapes straight up or down together, so the lowest point of
    them all is on the floor. Returns True if they moved. The caller owns the
    transaction."""
    zmin = _lowest(objects)
    if abs(zmin) <= ON_FLOOR:
        return False
    for obj in objects:
        moved = obj.Placement
        moved.Base = moved.Base + FreeCAD.Vector(0, 0, -zmin)
        obj.Placement = moved
    objects[0].Document.recompute()
    return True


def duplicate(doc, obj, gap=GAP):
    """Copy a shape, or a whole group with its parts, and set the copy beside it.

    The copy is an ordinary ``copyObject``: native types, the same parameters
    and roles. It goes ``gap`` mm to the right (+x) of the original, on the
    same floor. The caller owns the transaction. Returns the copy.
    """
    copy = doc.copyObject(obj, True)
    width = bbox.tight(obj.Shape).XLength
    moved = copy.Placement
    moved.Base = moved.Base + FreeCAD.Vector(width + gap, 0, 0)
    copy.Placement = moved
    doc.recompute()
    return copy


def pairs(original, copy):
    """(original, copy) for an object and every part under it, in step.

    Walks the boolean tree kids mode builds (Part::Cut, Part::MultiFuse, and a
    drawing's outline under its Part::Extrusion), so
    view settings such as colour can follow the copy.
    """
    yield original, copy
    if original.TypeId == "Part::Cut" and copy.TypeId == "Part::Cut":
        for a, b in ((original.Base, copy.Base), (original.Tool, copy.Tool)):
            if a is not None and b is not None:
                yield from pairs(a, b)
    elif original.TypeId == "Part::MultiFuse" and copy.TypeId == "Part::MultiFuse":
        for a, b in zip(original.Shapes, copy.Shapes, strict=False):
            yield from pairs(a, b)
    elif original.TypeId == copy.TypeId and original.TypeId in ("Part::Extrusion",
                                                                 "Part::Revolution"):
        prop = "Base" if original.TypeId == "Part::Extrusion" else "Source"
        a, b = getattr(original, prop, None), getattr(copy, prop, None)
        if a is not None and b is not None and a is not b:
            yield a, b                # the outline: keeps it hidden in the copy
