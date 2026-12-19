"""Align: shapes line up exactly on the selection's edge or centre, moving
only along the chosen axis."""
import FreeCAD
import pytest

from freecad.kids import align, bbox, catalog, placement, roles

_SPAN = {"x": ("XMin", "XMax"), "y": ("YMin", "YMax"), "z": ("ZMin", "ZMax")}


def _three(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    box.Length = 40
    egg = placement.create(doc, catalog.BY_KEY["Egg"], at=(60, 25))
    cone = placement.create(doc, catalog.BY_KEY["Cone"], at=(-30, -15))
    p = cone.Placement                         # lifted and turned
    p.Base = p.Base + FreeCAD.Vector(0, 0, 12)
    p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(1, 1, 0), 40).multiply(p.Rotation)
    cone.Placement = p
    doc.recompute()
    return [box, egg, cone]


def _value(obj, axis, where):
    b = bbox.tight(obj.Shape)
    lo, hi = (getattr(b, k) for k in _SPAN[axis])
    return {"min": lo, "mid": (lo + hi) / 2, "max": hi}[where]


@pytest.mark.parametrize("axis", ["x", "y", "z"])
@pytest.mark.parametrize("where", ["min", "mid", "max"])
def test_shapes_line_up_on_the_selection_and_move_only_that_way(doc, axis, where):
    objects = _three(doc)
    whole = FreeCAD.BoundBox()
    for o in objects:
        whole.add(bbox.tight(o.Shape))
    lo, hi = (getattr(whole, k) for k in _SPAN[axis])
    target = {"min": lo, "mid": (lo + hi) / 2, "max": hi}[where]
    before = [(FreeCAD.Placement(o.Placement), bbox.tight(o.Shape)) for o in objects]
    align.align(objects, axis, where)
    for o, (p, b) in zip(objects, before, strict=True):
        assert _value(o, axis, where) == pytest.approx(target, abs=1e-6)
        assert o.Placement.Rotation.isSame(p.Rotation, 1e-12)
        after = bbox.tight(o.Shape)
        for other in "xyz".replace(axis, ""):
            for k in _SPAN[other]:
                assert getattr(after, k) == pytest.approx(getattr(b, k), abs=1e-6)
    assert align.lined_up(objects, axis, where)


def test_aligning_again_moves_nothing(doc):
    objects = _three(doc)
    align.align(objects, "x", "max")
    assert align.align(objects, "x", "max") == []


def test_a_group_moves_as_a_whole(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    hole = placement.create(doc, catalog.BY_KEY["Cylinder"], at=(0, 0))
    hole.Radius = 3
    roles.ensure_role(hole, roles.HOLE)
    doc.recompute()
    group = roles.group(doc, [box, hole])
    ball = placement.create(doc, catalog.BY_KEY["Ball"], at=(50, 30))
    parts = [FreeCAD.Placement(box.Placement), FreeCAD.Placement(hole.Placement)]
    align.align([group, ball], "y", "min")
    assert _value(group, "y", "min") == pytest.approx(_value(ball, "y", "min"))
    assert box.Placement.isSame(parts[0], 1e-12) and hole.Placement.isSame(parts[1], 1e-12)


def test_one_shape_is_left_alone(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(5, 5))
    assert align.align([box], "x", "min") == []
