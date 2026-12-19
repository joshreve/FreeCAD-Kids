"""Building with shapes: duplicate, group, ungroup.

Copies must be ordinary native objects with the same roles, and ungrouping a
group that was moved must leave its parts where the group showed them.
"""
import FreeCAD
import pytest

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


def test_drop_puts_a_lifted_turned_shape_on_the_floor_and_moves_only_z(doc):
    egg = placement.create(doc, catalog.BY_KEY["Egg"], at=(10, 20))
    moved = egg.Placement
    moved.Base = moved.Base + FreeCAD.Vector(0, 0, 37.5)
    moved.Rotation = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 90)
    egg.Placement = moved
    doc.recompute()
    before = bbox.tight(egg.Shape)
    turn = egg.Placement.Rotation
    assert not placement.on_floor(egg)
    assert placement.drop(egg) is True
    after = bbox.tight(egg.Shape)
    assert after.ZMin == pytest.approx(0.0, abs=1e-6)
    assert (after.XMin, after.YMin) == pytest.approx((before.XMin, before.YMin))
    assert egg.Placement.Rotation.isSame(turn, 1e-9)
    assert placement.on_floor(egg)


def test_drop_brings_a_sunk_shape_up(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    moved = box.Placement
    moved.Base.z = -8
    box.Placement = moved
    doc.recompute()
    assert bbox.tight(box.Shape).ZMin == pytest.approx(-8)
    assert placement.drop(box) is True
    assert bbox.tight(box.Shape).ZMin == pytest.approx(0.0, abs=1e-6)


def test_drop_leaves_a_shape_already_on_the_floor_alone(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    before = FreeCAD.Placement(box.Placement)
    assert placement.drop(box) is False
    assert box.Placement.isSame(before, 1e-12)


def test_drop_puts_a_lifted_group_down_whole(doc):
    group, box, hole = _holed_box(doc)
    moved = group.Placement
    moved.Base = FreeCAD.Vector(0, 0, 15)
    group.Placement = moved
    doc.recompute()
    assert placement.drop(group) is True
    assert bbox.tight(group.Shape).ZMin == pytest.approx(0.0, abs=1e-6)
    assert box.Placement.Base.z == pytest.approx(0.0, abs=1e-6)   # parts untouched


def test_drop_is_exact_on_a_turned_egg_even_after_it_was_drawn(doc):
    """Drawing a shape gives it a mesh; the floor must not be measured on that."""
    import math
    egg = placement.create(doc, catalog.BY_KEY["Egg"], at=(0, 0))
    moved = egg.Placement
    moved.Base = moved.Base + FreeCAD.Vector(0, 0, 25)
    moved.Rotation = FreeCAD.Rotation(FreeCAD.Vector(1, 2, 3), 50)
    egg.Placement = moved
    doc.recompute()
    egg.Shape.tessellate(0.5)                       # what the 3D view does
    assert placement.drop(egg) is True
    m = egg.Placement.Rotation.toMatrix()
    r1, r2, r3 = egg.Radius1.Value, egg.Radius2.Value, egg.Radius3.Value
    reach = math.sqrt((m.A31 * r2) ** 2 + (m.A32 * r3) ** 2 + (m.A33 * r1) ** 2)
    assert egg.Placement.Base.z - reach == pytest.approx(0.0, abs=1e-5)
