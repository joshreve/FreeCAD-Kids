"""Line shapes up: left edges, centres or right edges (and the same front to
back and bottom to top).

Shapes line up with the edge or centre of the whole selection's box, the rule
children know from other building tools. Only positions change: every shape
slides straight along one axis, keeps its turn and size, and a group moves as
a whole. Measured with the tight box (bbox.tight), so curved shapes line up
on their real outline. No FreeCADGui here.
"""
import FreeCAD

from freecad.kids import bbox

AXES = "xyz"
WHERE = ("min", "mid", "max")

#: What each choice is called, per axis: (min, mid, max).
NAMES = {
    "x": ("Left edges", "Centres", "Right edges"),
    "y": ("Fronts", "Centres", "Backs"),
    "z": ("Bottoms", "Middles", "Tops"),
}


def _span(box, i):
    return ((box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))[i]


def _point(lo, hi, where):
    return {"min": lo, "mid": (lo + hi) / 2.0, "max": hi}[where]


def shifts(objects, axis, where):
    """How far each object moves along ``axis`` to line up, in order."""
    i = AXES.index(axis)
    boxes = [bbox.tight(o.Shape) for o in objects]
    whole = FreeCAD.BoundBox()
    for b in boxes:
        whole.add(b)
    target = _point(*_span(whole, i), where)
    return [target - _point(*_span(b, i), where) for b in boxes]


def lined_up(objects, axis, where, tol=1e-6):
    """True if the objects are already lined up that way."""
    return all(abs(d) <= tol for d in shifts(objects, axis, where))


def align(objects, axis, where):
    """Slide the objects along ``axis`` so their ``where`` ("min", "mid" or
    "max") lines up with the selection's. Returns the objects that moved.
    The caller owns the transaction."""
    if len(objects) < 2:
        return []
    i = AXES.index(axis)
    moved = []
    for obj, d in zip(objects, shifts(objects, axis, where), strict=True):
        if abs(d) <= 1e-9:
            continue
        step = FreeCAD.Vector()
        step[i] = d
        p = obj.Placement
        p.Base = p.Base + step
        obj.Placement = p
        moved.append(obj)
    if moved:
        objects[0].Document.recompute()
    return moved
