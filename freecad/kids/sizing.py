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

from freecad.kids import bbox, letters, outline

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
_OUTLINE = "outline:"
_TEXT = "text:size"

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
    # Radius1 is the polar (z) radius; Radius3 = 0 means "same as Radius2",
    # which begin() writes out so the y handle has something to scale.
    "Part::Ellipsoid": (Handle("length", "Length", _X, ("Radius2",)),
                        Handle("width", "Width", _Y, ("Radius3",)),
                        Handle("height", "Height", _Z, ("Radius1",))),
    # A drawn outline lifted up (freecad.kids.outline). "outline:x" scales the
    # outline's corners along x instead of a parameter.
    "Part::Extrusion": (Handle("length", "Length", _X, (_OUTLINE + "x",)),
                        Handle("width", "Width", _Y, (_OUTLINE + "y",)),
                        Handle("height", "Height", _Z, ("LengthFwd",))),
    # The same outline spun about its own y axis (stood up by the Placement):
    # x is out from the axis, so stretching it widens the whole round shape.
    "Part::Revolution": (Handle("width", "Width", _X, (_OUTLINE + "x",)),
                         Handle("height", "Height", _Y, (_OUTLINE + "y",))),
}


#: Words (freecad.kids.letters): one Size, the letters' height, which makes
#: them bigger all over (they are redrawn at the new size), and the lift.
TEXT_HANDLES = (Handle("size", "Size", _Y, (_TEXT,)),
                Handle("height", "Height", _Z, ("LengthFwd",)))


@dataclass(frozen=True)
class Setting:
    """One more number a shape offers besides its sizes: a cone's top, a
    tower's sides, how far round a cylinder or ring goes."""
    key: str
    label: str
    unit: str         # "mm", "°" or "" (a count)
    prop: str         # the native property behind it
    factor: float     # shown value = property * factor (a radius shows as a diameter)
    minimum: float
    maximum: float
    whole: bool = False


SETTINGS = {
    "Part::Cone": (Setting("top", "Top", "mm", "Radius2", 2.0, 0.0, 1000.0),),
    "Part::Prism": (Setting("sides", "Sides", "", "Polygon", 1.0, 3, 12, whole=True),),
    "Part::Cylinder": (Setting("angle", "Angle", "°", "Angle", 1.0, 10.0, 360.0),),
    "Part::Torus": (Setting("angle", "Angle", "°", "Angle3", 1.0, 10.0, 360.0),),
    "Part::Extrusion": (Setting("round", "Round", "mm", _OUTLINE + "round", 1.0, 0.0, 1000.0),),
    "Part::Revolution": (Setting("round", "Round", "mm", _OUTLINE + "round", 1.0, 0.0, 1000.0),
                         Setting("gap", "Gap", "mm", _OUTLINE + "gap", 1.0, 0.0, 1000.0),
                         Setting("angle", "Angle", "°", "Angle", 1.0, 10.0, 360.0)),
}

_UNIT = {_X: FreeCAD.Vector(1, 0, 0), _Y: FreeCAD.Vector(0, 1, 0), _Z: FreeCAD.Vector(0, 0, 1)}


def _param(obj, name):
    if name == _TEXT:
        return letters.size_of(obj)
    if name.startswith(_OUTLINE):
        return outline.editable(obj)
    value = getattr(obj, name)
    return value.Value if hasattr(value, "Value") else float(value)


#: Decimal places kept in a size or position written from a measurement. A
#: shape's tight box is measured to about 1e-7 mm on curved faces (letters),
#: so a typed 6 would otherwise be stored as 5.9999996; a nanometre is far
#: below what a box shows (0.01) or a printer makes.
KEEP_DECIMALS = 6


def clean(value):
    """A measured length without its measuring noise (and never -0)."""
    return round(value, KEEP_DECIMALS) + 0.0


def _clean_vector(v):
    return FreeCAD.Vector(clean(v.x), clean(v.y), clean(v.z))


def _set_param(obj, name, start, factor):
    if name == _TEXT:
        letters.set_size(obj, clean(start * factor))
    elif name.startswith(_OUTLINE):
        outline.write(outline.sketch_of(obj), outline.scaled(start, name[len(_OUTLINE):], factor))
    else:
        setattr(obj, name, clean(start * factor))


def handles_for(obj):
    """The size handles a shape offers; empty if it cannot be resized here."""
    type_id = getattr(obj, "TypeId", None)
    if letters.is_text(obj):
        return TEXT_HANDLES
    if type_id in outline.DRAWN and outline.editable(obj) is None:
        return ()       # someone else's extrusion, or an outline reshaped in Sketcher
    return HANDLES.get(type_id, ())


def can_resize(obj):
    return bool(handles_for(obj))


def settings_for(obj):
    """The extra numbers a shape offers (may be empty)."""
    type_id = getattr(obj, "TypeId", None)
    if type_id in outline.DRAWN and outline.editable(obj) is None:
        return ()
    return SETTINGS.get(type_id, ())


def _value(prop):
    return prop.Value if hasattr(prop, "Value") else float(prop)


_OUTLINE_SETTINGS = {
    _OUTLINE + "round": (outline.get_round, outline.set_round),
    _OUTLINE + "gap": (outline.gap, outline.set_gap),
}


def get_setting(obj, setting):
    if setting.prop in _OUTLINE_SETTINGS:
        return _OUTLINE_SETTINGS[setting.prop][0](obj) * setting.factor
    return _value(getattr(obj, setting.prop)) * setting.factor


def set_setting(obj, setting, value):
    """Set one extra number, kept in range; the shape stays on the floor.

    Returns the value actually set.
    """
    value = min(setting.maximum, max(setting.minimum, float(value)))
    if setting.whole:
        value = round(value)
    raw = value / setting.factor
    if obj.TypeId == "Part::Cone" and setting.prop == "Radius2":
        # OCCT makes no cone with equal radii (that is a cylinder), nor with both 0.
        bottom = obj.Radius1.Value
        if abs(raw - bottom) < 0.01:
            raw = bottom + 0.01 if raw >= bottom else bottom - 0.01
        if bottom < 0.01 and raw < 0.01:
            raw = 0.01
    zmin = bbox.tight(obj.Shape).ZMin
    if setting.prop in _OUTLINE_SETTINGS:
        _OUTLINE_SETTINGS[setting.prop][1](obj, raw)
    else:
        setattr(obj, setting.prop, int(raw) if setting.whole else raw)
    obj.Document.recompute()
    _keep_on(obj, zmin)
    return get_setting(obj, setting)


def centre(obj):
    """Middle of the shape's tight bounding box, in world coordinates.

    One reference point for every shape, whatever its own origin is (a Box's
    corner, a Cylinder's bottom middle, a Ball's centre).
    """
    return bbox.tight(obj.Shape).Center


def set_centre(obj, axis, value):
    """Move the shape so its centre is at ``value`` along world ``axis``."""
    delta = float(value) - getattr(centre(obj), axis)
    placement = obj.Placement
    placement.Base = _clean_vector(placement.Base + _UNIT[axis] * delta)
    obj.Placement = placement
    obj.Document.recompute()
    return getattr(centre(obj), axis)


def angles(obj):
    """How far the shape is turned about the world x, y and z axes, in degrees.

    FreeCAD's yaw / pitch / roll: turn about z, then y, then x.
    """
    yaw, pitch, roll = obj.Placement.Rotation.toEuler()
    return {"x": roll, "y": pitch, "z": yaw}


def set_angle(obj, axis, degrees):
    """Set one turn angle. The shape turns about its own middle, and a shape
    resting on the floor is still resting on it afterwards.

    Returns the angle as FreeCAD now reports it.
    """
    turn = angles(obj)
    turn[axis] = float(degrees)
    rotation = FreeCAD.Rotation(turn["z"], turn["y"], turn["x"])
    middle = bbox.local(obj.Shape).Center            # a point of the shape itself
    pivot = obj.Placement.multVec(middle)
    on_floor = abs(bbox.tight(obj.Shape).ZMin) < 1e-6
    obj.Placement = FreeCAD.Placement(pivot - rotation.multVec(middle), rotation)
    obj.Document.recompute()
    if on_floor:
        _keep_on(obj, 0.0)
    return angles(obj)[axis]


def _keep_on(obj, zmin):
    drop = bbox.tight(obj.Shape).ZMin - zmin
    if abs(drop) > 1e-9:
        placement = obj.Placement
        placement.Base = _clean_vector(placement.Base - FreeCAD.Vector(0, 0, drop))
        obj.Placement = placement
        obj.Document.recompute()


def local_box(obj):
    """The shape's bounding box in its own frame (before its Placement)."""
    return bbox.local(obj.Shape)


def _span(box, axis):
    return {_X: (box.XMin, box.XMax), _Y: (box.YMin, box.YMax), _Z: (box.ZMin, box.ZMax)}[axis]


def axis_vector(handle):
    """The handle's direction in the shape's own frame."""
    return FreeCAD.Vector(_UNIT[handle.axis])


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
    if obj.TypeId == "Part::Ellipsoid" and obj.Radius3.Value == 0:
        obj.Radius3 = obj.Radius2.Value      # write out "same as Radius2"
        obj.Document.recompute()
    return Start(
        params={p: _param(obj, p) for p in handle.params},
        placement=FreeCAD.Placement(obj.Placement),
        box=local_box(obj),
        zmin=bbox.tight(obj.Shape).ZMin,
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
        _set_param(obj, name, value, factor)
    _keep_torus_valid(obj)
    new_low = low * factor
    if any(n.startswith(_OUTLINE) for n in handle.params):
        # A drawn outline's curves and roundings do not stretch exactly with
        # its corners (a circle cannot be squashed): find the stretch that
        # gives exactly the length asked for.
        _solve_stretch(obj, handle, start, factor, new)
        new_low = _span(local_box(obj), handle.axis)[0]

    # Put the near side back where it was.
    shift_local = _UNIT[handle.axis] * (low - new_low)
    placement = FreeCAD.Placement(start.placement)
    placement.Base = _clean_vector(
        start.placement.Base + start.placement.Rotation.multVec(shift_local))
    obj.Placement = placement
    obj.Document.recompute()

    # Never into or off the floor: the lowest point stays where it was.
    _keep_on(obj, start.zmin)
    return new


def _solve_stretch(obj, handle, start, factor, target, tol=1e-7):
    """Set the outline's stretch so its length along the handle is ``target``.
    The length grows with the stretch, so: secant steps, kept inside a
    bracket, falling back to halving it."""
    def length_at(f):
        for name, value in start.params.items():
            _set_param(obj, name, value, f)
        obj.Document.recompute()
        lo, hi = _span(local_box(obj), handle.axis)
        return hi - lo

    f0, l0 = 1.0, length(obj, handle) if factor == 1.0 else None
    f1, l1 = factor, length_at(factor)
    if l0 is None:
        f0, l0 = f1, l1
    lo_f = hi_f = None                           # a bracket round the answer
    for f, val in ((f0, l0), (f1, l1)):
        if val < target:
            lo_f = f if lo_f is None else max(lo_f, f)
        else:
            hi_f = f if hi_f is None else min(hi_f, f)
    for _ in range(40):
        if abs(l1 - target) < tol:
            return
        if l1 < target:
            lo_f = f1 if lo_f is None else max(lo_f, f1)
        else:
            hi_f = f1 if hi_f is None else min(hi_f, f1)
        if abs(l1 - l0) > 1e-12 and f1 != f0:
            f2 = f1 + (target - l1) * (f1 - f0) / (l1 - l0)
        else:
            f2 = f1 * target / l1
        if lo_f is not None and hi_f is not None and not (lo_f < f2 < hi_f):
            f2 = (lo_f + hi_f) / 2
        elif f2 <= 0:
            f2 = f1 / 2
        f0, l0 = f1, l1
        f1, l1 = f2, length_at(f2)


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


# -- keeping the shape: every size together ----------------------------------------

def begin_even(obj):
    """Start for an even scale: every parameter any handle spans, once."""
    names = []
    for h in handles_for(obj):
        for p in h.params:
            key = _OUTLINE if p.startswith(_OUTLINE) else p   # one outline, scaled whole
            if key not in names:
                names.append(key)
    if obj.TypeId == "Part::Ellipsoid" and obj.Radius3.Value == 0:
        obj.Radius3 = obj.Radius2.Value
        obj.Document.recompute()
    return Start(
        params={p: (outline.editable(obj) if p == _OUTLINE else _param(obj, p)) for p in names},
        placement=FreeCAD.Placement(obj.Placement),
        box=local_box(obj),
        zmin=bbox.tight(obj.Shape).ZMin,
    )


def _scale_even(obj, start, factor):
    for name, value in start.params.items():
        if name == _OUTLINE:
            outline.write(outline.sketch_of(obj), outline.uniform(value, factor))
        else:
            _set_param(obj, name, value, factor)
    _keep_torus_valid(obj)
    obj.Document.recompute()


def scale_even(obj, handle, start, pull, step=1.0):
    """Like resize, but the whole shape grows or shrinks by the same amount
    every way, keeping its look. The side opposite the handle stays put, the
    shape stays centred the other ways and stays on the floor. Returns the
    new length along the handle (snapped to ``step``)."""
    low, high = _span(start.box, handle.axis)
    old = high - low
    smallest = min(b - a for a, b in (_span(start.box, ax) for ax in (_X, _Y, _Z))
                   if b - a > 1e-9)
    new = max(MIN_SIZE * old / smallest, _snap(old + pull, step))
    _scale_even(obj, start, new / old)
    box = local_box(obj)
    shift = FreeCAD.Vector()
    for ax in (_X, _Y, _Z):
        a0, b0 = _span(start.box, ax)
        a1, b1 = _span(box, ax)
        if ax == handle.axis:
            setattr(shift, ax, a0 - a1)                       # near side stays
        else:
            setattr(shift, ax, (a0 + b0) / 2 - (a1 + b1) / 2)   # centred
    placement = FreeCAD.Placement(start.placement)
    placement.Base = _clean_vector(start.placement.Base + start.placement.Rotation.multVec(shift))
    obj.Placement = placement
    obj.Document.recompute()
    _keep_on(obj, start.zmin)
    return length(obj, handle)


def set_length_even(obj, handle, value):
    """Make the shape exactly ``value`` mm along the handle, every other size
    scaled with it. Returns the length reached."""
    start = begin_even(obj)
    low, high = _span(start.box, handle.axis)
    return scale_even(obj, handle, start, float(value) - (high - low), step=0)


def _keep_torus_valid(obj):
    """A ring's tube may not be fatter than the ring itself."""
    if obj.TypeId == "Part::Torus" and obj.Radius2.Value > obj.Radius1.Value * 0.9:
        obj.Radius2 = obj.Radius1.Value * 0.9
