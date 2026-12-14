"""Resizing a shelf shape by pulling one of its sides.

No FreeCADGui here: the resize handles (freecad.kids.resize) drive this, and
the tests run it headless.

One rule covers every shelf shape. Each handle sits on the far side of the
shape along one of its own axes. Pulling it by ``d`` makes the shape that
much longer along that axis while the opposite side stays put. Done by
scaling the parameters that span that axis by ``f = (E + d) / E``. Every
shelf primitive is built linearly from its own origin, so its geometry along
the axis scales by exactly ``f``. Then the shape is shifted back so its near
side has not moved.

Two more rules:
- The **new length** snaps to the grid, so a child reads "25 mm", not 24.73.
- The shape **never sinks into or lifts off the floor**: its lowest point
  stays where it was. This matters for round shapes, which grow about their
  centre.

The shape stays the same native primitive with ordinary parameters.
"""
from dataclasses import dataclass

import FreeCAD

MIN_SIZE = 1.0      # mm: no side may shrink below this


@dataclass(frozen=True)
class Handle:
    key: str          # stable id
    label: str        # what a child reads while dragging
    axis: str         # "x", "y" or "z", in the shape's own frame
    params: tuple     # parameters that span this axis, scaled together


_X, _Y, _Z = "x", "y", "z"
_WEDGE_X = ("Xmin", "Xmax", "X2min", "X2max")
_WEDGE_Z = ("Zmin", "Zmax", "Z2min", "Z2max")

#: Handles per native type. A Part::Wedge is built along its own +Y; the
#: shelf stands it up, so its Y handle is the one that points at the sky.
HANDLES = {
    "Part::Box": (Handle("length", "Length", _X, ("Length",)),
                  Handle("width", "Width", _Y, ("Width",)),
                  Handle("height", "Height", _Z, ("Height",))),
    "Part::Cylinder": (Handle("width", "Width", _X, ("Radius",)),
                       Handle("height", "Height", _Z, ("Height",))),
    "Part::Sphere": (Handle("size", "Size", _X, ("Radius",)),),
    "Part::Cone": (Handle("width", "Width", _X, ("Radius1", "Radius2")),
                   Handle("height", "Height", _Z, ("Height",))),
    "Part::Torus": (Handle("size", "Size", _X, ("Radius1", "Radius2")),
                    Handle("thickness", "Thickness", _Z, ("Radius2",))),
    "Part::Prism": (Handle("width", "Width", _X, ("Circumradius",)),
                    Handle("height", "Height", _Z, ("Height",))),
    "Part::Wedge": (Handle("width", "Width", _X, _WEDGE_X),
                    Handle("height", "Height", _Y, ("Ymin", "Ymax")),
                    Handle("depth", "Depth", _Z, _WEDGE_Z)),
}

_UNIT = {_X: FreeCAD.Vector(1, 0, 0), _Y: FreeCAD.Vector(0, 1, 0), _Z: FreeCAD.Vector(0, 0, 1)}


def handles_for(obj):
    """The size handles a shape offers; empty if it cannot be resized here."""
    return HANDLES.get(getattr(obj, "TypeId", None), ())


def can_resize(obj):
    return bool(handles_for(obj))


def local_box(obj):
    """The shape's bounding box in its own frame (before its Placement)."""
    shape = obj.Shape.copy()
    shape.Placement = FreeCAD.Placement()
    # Tight box: the quick BoundBox pads curved faces (a 25 mm ring reads 27).
    return shape.optimalBoundingBox()


def _span(box, axis):
    return {_X: (box.XMin, box.XMax), _Y: (box.YMin, box.YMax), _Z: (box.ZMin, box.ZMax)}[axis]


def axis_direction(obj, handle):
    """The world direction a handle pulls in."""
    return obj.Placement.Rotation.multVec(_UNIT[handle.axis])


def anchor(obj, handle):
    """World point where the handle sits: the middle of the shape's far side."""
    box = local_box(obj)
    centre = FreeCAD.Vector((box.XMin + box.XMax) / 2, (box.YMin + box.YMax) / 2,
                            (box.ZMin + box.ZMax) / 2)
    _, high = _span(box, handle.axis)
    setattr(centre, handle.axis, high)
    return obj.Placement.multVec(centre)


def length(obj, handle):
    low, high = _span(local_box(obj), handle.axis)
    return high - low


@dataclass
class Start:
    """Everything a drag measures against. Taken once, when the drag begins."""
    params: dict
    placement: object
    box: object
    zmin: float


def begin(obj, handle):
    return Start(
        params={p: getattr(obj, p).Value if hasattr(getattr(obj, p), "Value")
                else float(getattr(obj, p)) for p in handle.params},
        placement=FreeCAD.Placement(obj.Placement),
        box=local_box(obj),
        zmin=obj.Shape.optimalBoundingBox().ZMin,
    )


def _snap(value, step):
    return round(value / step) * step if step and step > 0 else value


def resize(obj, handle, start, pull, step=1.0):
    """Make the shape ``pull`` mm longer along the handle (shorter if negative).

    Measured from ``start`` every time, so a long drag never drifts. Returns
    the new length along the handle, which snaps to ``step``.
    """
    low, high = _span(start.box, handle.axis)
    old = high - low
    new = max(MIN_SIZE, _snap(old + pull, step))
    factor = new / old
    for name, value in start.params.items():
        setattr(obj, name, value * factor)
    _keep_torus_valid(obj)

    # Geometry along the axis scaled about the shape's own origin: put the
    # near side back where it was.
    shift_local = _UNIT[handle.axis] * (low - low * factor)
    placement = FreeCAD.Placement(start.placement)
    placement.Base = start.placement.Base + start.placement.Rotation.multVec(shift_local)
    obj.Placement = placement
    obj.Document.recompute()

    # Never into or off the floor: the lowest point stays where it was.
    drop = obj.Shape.optimalBoundingBox().ZMin - start.zmin
    if abs(drop) > 1e-9:
        placement = obj.Placement
        placement.Base = placement.Base - FreeCAD.Vector(0, 0, drop)
        obj.Placement = placement
        obj.Document.recompute()
    return new


def set_length(obj, handle, value):
    """Make the shape exactly ``value`` mm long along the handle, as if pulled.

    The near side stays put and the shape stays on the floor, like a drag.
    Typed sizes are exact: no snapping. Returns the length actually reached,
    which a shape's own limits (a ring's tube) can make smaller.
    """
    start = begin(obj, handle)
    low, high = _span(start.box, handle.axis)
    resize(obj, handle, start, float(value) - (high - low), step=0)
    return length(obj, handle)


def _keep_torus_valid(obj):
    """A ring's tube may not be fatter than the ring itself."""
    if obj.TypeId == "Part::Torus" and obj.Radius2.Value > obj.Radius1.Value * 0.9:
        obj.Radius2 = obj.Radius1.Value * 0.9
