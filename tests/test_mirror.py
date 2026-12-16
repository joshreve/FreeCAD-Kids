"""Mirror: the flipped shape must be exactly OCCT's mirror image, made only by
changing Placements of native primitives."""
import pytest

import FreeCAD
from freecad.kids import bbox, catalog, mirror, placement, roles, tiers

_N = {"x": FreeCAD.Vector(1, 0, 0), "y": FreeCAD.Vector(0, 1, 0), "z": FreeCAD.Vector(0, 0, 1)}


def _on_surface(shape, other, tol):
    """Every node of a coarse mesh of ``shape`` lies on ``other``'s surface.
    (Mesh nodes, since a round face's parameter square reaches outside it.)"""
    import Part
    nodes, _ = shape.copy().tessellate(shape.BoundBox.DiagonalLength / 3)
    surface = Part.Compound(other.Faces)
    points = [v.Point for v in shape.Vertexes] + list(nodes)
    return max(surface.distToShape(Part.Vertex(p))[0] for p in points) <= tol


def _same(a, b):
    """Two solids occupy the same space. Checked on their surfaces both ways,
    not with a boolean: OCCT's common() is unreliable on ellipsoids (an exact
    egg mirror measured 32 % off)."""
    assert a.Volume == pytest.approx(b.Volume, rel=1e-6)
    assert _on_surface(a, b, 1e-6) and _on_surface(b, a, 1e-6)


def _expected(objects, axis):
    centre = mirror.middle_of(objects)
    return [o.Shape.mirror(centre, _N[axis]) for o in objects]


def _turn(obj, axis, degrees, lift=0.0):
    p = obj.Placement
    p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(*axis), degrees).multiply(p.Rotation)
    p.Base = p.Base + FreeCAD.Vector(3, -2, lift)
    obj.Placement = p
    obj.Document.recompute()


@pytest.mark.parametrize("key", [s.key for s in catalog.SHAPES if not s.text])  # words: not offered
@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_every_shelf_shape_mirrors_exactly_when_turned(doc, key, axis):
    obj = placement.create(doc, catalog.BY_KEY[key], at=(0, 0))
    _turn(obj, (1, 2, 3), 35, lift=4)
    want = _expected([obj], axis)
    mirror.mirror([obj], axis)
    _same(obj.Shape, want[0])
    assert obj.TypeId == catalog.BY_KEY[key].type_id and not hasattr(obj, "Proxy")


@pytest.mark.parametrize(("key", "prop", "angle"), [
    ("Cylinder", "Angle", 180), ("Cylinder", "Angle", 120), ("Ring", "Angle3", 200),
    ("Cone", "Angle", 250)])
@pytest.mark.parametrize("axis", ["x", "y"])
def test_part_swept_shapes_flip_to_the_other_side(doc, key, prop, angle, axis):
    obj = placement.create(doc, catalog.BY_KEY[key], at=(0, 0))
    setattr(obj, prop, angle)
    doc.recompute()
    _turn(obj, (0, 0, 1), 20)
    want = _expected([obj], axis)
    mirror.mirror([obj], axis)
    _same(obj.Shape, want[0])


def test_a_moved_group_mirrors_exactly_and_stays_a_group(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    box.Length = 40
    hole = placement.create(doc, catalog.BY_KEY["Cylinder"], at=(12, 4))   # off-centre
    hole.Radius = 4
    roles.ensure_role(hole, roles.HOLE)
    roof = placement.create(doc, catalog.BY_KEY["Roof"], at=(-10, 0))
    doc.recompute()
    group = roles.group(doc, [box, roof, hole])
    _turn(group, (0, 0, 1), 30, lift=5)
    want = _expected([group], "x")
    mirror.mirror([group], "x")
    _same(group.Shape, want[0])
    assert group.TypeId == "Part::Cut" and tiers.classify(group) == tiers.NATIVE
    assert roles.role_of(hole) == roles.HOLE


def test_several_shapes_flip_as_one_arrangement(doc):
    a = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    b = placement.create(doc, catalog.BY_KEY["Cone"], at=(40, 10))
    want = _expected([a, b], "x")
    mirror.mirror([a, b], "x")
    _same(a.Shape, want[0])
    _same(b.Shape, want[1])
    assert bbox.tight(b.Shape).XMax == pytest.approx(10.0)   # swapped ends


def test_upside_down_keeps_a_shape_on_the_floor(doc):
    cone = placement.create(doc, catalog.BY_KEY["Cone"], at=(0, 0))
    mirror.mirror([cone], "z")
    box = bbox.tight(cone.Shape)
    assert box.ZMin == pytest.approx(0.0, abs=1e-6)
    assert cone.Shape.Area > 0 and placement.on_floor(cone)


def test_mirroring_twice_gives_the_shape_back(doc):
    roof = placement.create(doc, catalog.BY_KEY["Roof"], at=(5, 5))
    _turn(roof, (1, 0, 1), 20)
    before = roof.Shape.copy()
    mirror.mirror([roof], "y")
    mirror.mirror([roof], "y")
    _same(roof.Shape, before)


def test_a_shape_with_no_plane_of_symmetry_is_refused_unchanged(doc):
    wedge = doc.addObject("Part::Wedge", "Lopsided")
    wedge.X2min, wedge.X2max = 1, 3            # leans in x
    wedge.Z2min, wedge.Z2max = 2, 9            # and in z
    wedge.Ymax = 10
    doc.recompute()
    assert not mirror.can_mirror(wedge)
    before = FreeCAD.Placement(wedge.Placement)
    with pytest.raises(ValueError):
        mirror.mirror([wedge], "x")
    assert wedge.Placement.isSame(before, 1e-12)
