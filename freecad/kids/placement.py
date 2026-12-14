"""Putting a shelf shape into the document.

"Nothing floats and nothing is lost": a placed shape rests on the ground
(its lowest point at z = 0), centred on where the child clicked, snapped to the
grid. With nowhere to click, as from the keyboard or the menu, it goes in the
next free spot beside what is already there, never inside it.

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


def create(doc, shape, at=None, grid=GRID):
    """Add a shelf shape to doc as a native primitive. Returns the new object.

    ``at`` is the (x, y) the child clicked; None means the next free spot.
    The caller owns the transaction.
    """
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
    if kdoc.level_of(doc) is None:
        kdoc.set_level(doc, kdoc.DEFAULT_LEVEL)
    doc.recompute()

    if at is None:
        box = bbox.tight(obj.Shape)
        at = free_spot(doc, (box.XLength, box.YLength), exclude=(obj,))
    rest_on_ground(obj, at, grid)
    doc.recompute()
    return obj
