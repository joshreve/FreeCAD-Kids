"""Building with shapes: duplicate, group, ungroup.

Copies must be ordinary native objects with the same roles, and ungrouping a
group that was moved must leave its parts where the group showed them.
"""
import pytest

import FreeCAD
from freecad.kids import bbox, catalog, placement, roles, tiers


def _holed_box(doc, at=(0, 0)):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=at)
    hole = placement.create(doc, catalog.BY_KEY["Cylinder"], at=at)
    roles.ensure_role(hole, roles.HOLE)
    return roles.group(doc, [box, hole]), box, hole


def test_duplicate_puts_a_native_copy_beside_the_original(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    box.Length = 30
    doc.recompute()
    copy = placement.duplicate(doc, box)
    a, b = bbox.tight(box.Shape), bbox.tight(copy.Shape)
    assert copy is not box and copy.TypeId == "Part::Box"
    assert copy.Length.Value == pytest.approx(30)
    assert b.XMin == pytest.approx(a.XMax + placement.GAP)
    assert b.YMin == pytest.approx(a.YMin) and b.ZMin == pytest.approx(0.0, abs=1e-6)
    assert roles.role_of(copy) == roles.SOLID
    assert tiers.classify(copy) == tiers.NATIVE and not hasattr(copy, "Proxy")


def test_a_duplicated_hole_is_still_a_hole(doc):
    hole = placement.create(doc, catalog.BY_KEY["Ball"], at=(0, 0))
    roles.ensure_role(hole, roles.HOLE)
    assert roles.role_of(placement.duplicate(doc, hole)) == roles.HOLE


def test_duplicating_a_group_copies_its_parts_and_leaves_the_original(doc):
    group, box, hole = _holed_box(doc)
    volume = group.Shape.Volume
    copy = placement.duplicate(doc, group)
    assert copy.TypeId == "Part::Cut"
    assert copy.Base is not box and copy.Tool is not hole
    assert roles.role_of(copy.Tool) == roles.HOLE
    assert copy.Shape.Volume == pytest.approx(volume)
    assert group.Base is box and group.Tool is hole
    assert bbox.tight(group.Shape).XMin == pytest.approx(-10)
    pairs = list(placement.pairs(group, copy))
    assert [(a.Name, b.Name) for a, b in pairs][1:] == [
        (box.Name, copy.Base.Name), (hole.Name, copy.Tool.Name)]


def test_ungrouping_a_moved_group_keeps_its_parts_where_they_were_shown(doc):
    group, box, hole = _holed_box(doc)
    moved = group.Placement
    moved.Base = FreeCAD.Vector(30, 5, 0)
    moved.Rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 90)
    group.Placement = moved
    doc.recompute()
    shown = bbox.tight(group.Shape)
    parts = roles.ungroup(doc, group)
    assert {p.Name for p in parts} == {box.Name, hole.Name}
    now = bbox.tight(box.Shape)
    for attr in ("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax"):
        assert getattr(now, attr) == pytest.approx(getattr(shown, attr), abs=1e-6)
    assert bbox.tight(hole.Shape).Center.x == pytest.approx(shown.Center.x, abs=1e-6)


def test_ungrouping_an_unmoved_group_changes_no_placement(doc):
    group, box, hole = _holed_box(doc, at=(12, 3))
    before = (FreeCAD.Placement(box.Placement), FreeCAD.Placement(hole.Placement))
    roles.ungroup(doc, group)
    assert box.Placement.isSame(before[0], 1e-9) and hole.Placement.isSame(before[1], 1e-9)


def test_a_spun_group_keeps_an_exact_height(doc):
    group, _box, _hole = _holed_box(doc)
    turned = group.Placement
    turned.Rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 45)
    group.Placement = turned
    doc.recompute()
    box = bbox.tight(group.Shape)
    assert (box.ZMin, box.ZMax) == pytest.approx((0.0, 20.0), abs=1e-9)
    assert box.XLength == pytest.approx(20 * 2 ** 0.5, abs=0.1)
