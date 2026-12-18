"""Resizing by pulling a side: the maths behind the resize handles.

Each handle must move the side it sits on by exactly the pull, leave the
opposite side where it was, keep the shape on the floor, and leave an
ordinary native primitive behind.
"""
import pytest

import FreeCAD
from freecad.kids import bbox, catalog, placement, sizing, tiers


def _handles(shape):
    return sizing.TEXT_HANDLES if shape.text else sizing.HANDLES[shape.type_id]


CASES = [(shape, handle) for shape in catalog.SHAPES for handle in _handles(shape)]


def _ids(case):
    return "%s-%s" % (case[0].key, case[1].key)


def _world_span(obj, handle):
    """Extent of the shape along the handle's world direction.

    Shelf shapes are only ever stood up by 90 degrees, so every handle pulls
    along a world axis, and a tight bounding box measures it exactly.
    """
    d = sizing.axis_direction(obj, handle)
    box = bbox.tight(obj.Shape)
    spans = {"x": (box.XMin, box.XMax), "y": (box.YMin, box.YMax), "z": (box.ZMin, box.ZMax)}
    axis = max("xyz", key=lambda a: abs(getattr(d, a)))
    assert abs(getattr(d, axis)) == pytest.approx(1.0)
    low, high = spans[axis]
    return (low, high) if getattr(d, axis) > 0 else (-high, -low)


def test_every_shelf_shape_can_be_resized():
    for shape in catalog.SHAPES:
        assert sizing.HANDLES.get(shape.type_id), shape.key


@pytest.mark.parametrize("case", CASES, ids=_ids)
def test_pulling_a_side_moves_only_that_side(doc, case):
    shape, handle = case
    obj = placement.create(doc, catalog.BY_KEY[shape.key], at=(0, 0))
    near0, far0 = _world_span(obj, handle)
    start = sizing.begin(obj, handle)
    new = sizing.resize(obj, handle, start, pull=6.0, step=1.0)
    near1, far1 = _world_span(obj, handle)
    assert new == pytest.approx(sizing.length(obj, handle), abs=1e-6)
    # The new length snaps to whole mm (a star starts at 19.02 mm wide).
    assert far1 - near1 == pytest.approx(round(far0 - near0 + 6.0), abs=1e-6)
    # The near side stays put, unless the floor rule had to lift a round shape.
    if sizing.axis_direction(obj, handle).z < 0.5:
        assert near1 == pytest.approx(near0, abs=0.05)


@pytest.mark.parametrize("case", CASES, ids=_ids)
def test_resizing_keeps_the_shape_on_the_floor_and_native(doc, case):
    shape, handle = case
    obj = placement.create(doc, catalog.BY_KEY[shape.key], at=(10, 10))
    start = sizing.begin(obj, handle)
    sizing.resize(obj, handle, start, pull=7.0)
    assert bbox.tight(obj.Shape).ZMin == pytest.approx(0.0, abs=1e-6)
    assert obj.TypeId == shape.type_id
    assert obj.Shape.isValid()
    assert len(obj.Shape.Solids) == (len(shape.text["text"]) if shape.text else 1)
    assert tiers.classify(obj) == tiers.NATIVE
    assert not hasattr(obj, "Proxy")


def test_new_length_snaps_to_the_grid(doc):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    handle = sizing.HANDLES["Part::Box"][0]
    start = sizing.begin(obj, handle)
    assert sizing.resize(obj, handle, start, pull=4.6, step=1.0) == 25.0
    assert obj.Length.Value == pytest.approx(25.0)
    assert sizing.resize(obj, handle, start, pull=4.6, step=2.0) == 24.0
    assert sizing.resize(obj, handle, start, pull=4.6, step=0) == pytest.approx(24.6)


def test_a_drag_measures_from_its_start_and_never_drifts(doc):
    obj = placement.create(doc, catalog.BY_KEY["Cylinder"], at=(0, 0))
    handle = sizing.HANDLES["Part::Cylinder"][0]
    start = sizing.begin(obj, handle)
    for pull in (1, 3, 8, 2, 5):         # a wobbly drag ending at +5
        sizing.resize(obj, handle, start, pull=pull)
    assert obj.Radius.Value == pytest.approx(12.5)


def test_shrinking_stops_at_the_minimum_size(doc):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    handle = sizing.HANDLES["Part::Box"][2]
    start = sizing.begin(obj, handle)
    assert sizing.resize(obj, handle, start, pull=-50) == sizing.MIN_SIZE
    assert obj.Shape.isValid()


def test_a_turned_box_stretches_along_its_own_side(doc):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    obj.Placement = FreeCAD.Placement(obj.Placement.Base,
                                      FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 30))
    doc.recompute()
    handle = sizing.HANDLES["Part::Box"][0]
    before = sizing.anchor(obj, handle)
    start = sizing.begin(obj, handle)
    sizing.resize(obj, handle, start, pull=10)
    after = sizing.anchor(obj, handle)
    moved = after - before
    assert moved.Length == pytest.approx(10.0, abs=1e-6)
    assert moved.normalize().dot(sizing.axis_direction(obj, handle)) == pytest.approx(1.0)


def test_pyramid_keeps_its_apex_centred(doc):
    obj = placement.create(doc, catalog.BY_KEY["Pyramid"], at=(0, 0))
    width = sizing.HANDLES["Part::Wedge"][0]
    start = sizing.begin(obj, width)
    sizing.resize(obj, width, start, pull=10)
    box = obj.Shape.BoundBox
    apex = max(obj.Shape.Vertexes, key=lambda v: v.Point.z).Point
    assert apex.x == pytest.approx((box.XMin + box.XMax) / 2, abs=1e-6)


def test_ring_tube_never_outgrows_the_ring(doc):
    obj = placement.create(doc, catalog.BY_KEY["Ring"], at=(0, 0))
    thick = sizing.HANDLES["Part::Torus"][1]
    start = sizing.begin(obj, thick)
    sizing.resize(obj, thick, start, pull=40)
    assert obj.Radius2.Value <= obj.Radius1.Value * 0.9 + 1e-9
    assert obj.Shape.isValid()


def test_shapes_without_handles_are_left_alone(doc):
    obj = doc.addObject("Part::Feature", "Imported")
    assert not sizing.can_resize(obj)


@pytest.mark.parametrize("case", CASES, ids=_ids)
def test_typing_a_size_sets_it_exactly(doc, case):
    shape, handle = case
    obj = placement.create(doc, catalog.BY_KEY[shape.key], at=(5, 5))
    near0, _far0 = _world_span(obj, handle)
    assert sizing.set_length(obj, handle, 13.3) == pytest.approx(13.3)
    near1, far1 = _world_span(obj, handle)
    assert far1 - near1 == pytest.approx(13.3, abs=0.05)
    assert sizing.length(obj, handle) == pytest.approx(13.3, abs=1e-6)
    assert bbox.tight(obj.Shape).ZMin == pytest.approx(0.0, abs=1e-6)
    if sizing.axis_direction(obj, handle).z < 0.5:
        assert near1 == pytest.approx(near0, abs=0.05)


def test_typed_size_is_not_snapped_but_respects_the_minimum(doc):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    handle = sizing.HANDLES["Part::Box"][0]
    assert sizing.set_length(obj, handle, "12.7") == pytest.approx(12.7)
    assert sizing.set_length(obj, handle, 0.2) == pytest.approx(sizing.MIN_SIZE)


def test_a_typed_ring_thickness_stops_at_the_ring_limit(doc):
    obj = placement.create(doc, catalog.BY_KEY["Ring"], at=(0, 0))
    size, thickness = sizing.HANDLES["Part::Torus"]
    got = sizing.set_length(obj, thickness, 500)
    assert got < sizing.length(obj, size)
    assert got == pytest.approx(sizing.length(obj, thickness))
    assert obj.Shape.isValid()


def _setting(type_id, key):
    return next(s for s in sizing.SETTINGS[type_id] if s.key == key)


@pytest.mark.parametrize("key", ["Cone", "Cup"])
def test_a_cone_top_can_be_any_width(doc, key):
    obj = placement.create(doc, catalog.BY_KEY[key], at=(0, 0))
    top = _setting("Part::Cone", "top")
    bottom = obj.Radius1.Value * 2
    for want in (30.0, 0.0, bottom, 4.0):
        got = sizing.set_setting(obj, top, want)
        assert got == pytest.approx(want, abs=0.03)
        assert obj.Shape.isValid() and len(obj.Shape.Solids) == 1
        assert bbox.tight(obj.Shape).ZMin == pytest.approx(0.0, abs=1e-6)
    assert obj.TypeId == "Part::Cone" and not hasattr(obj, "Proxy")


def test_a_tower_can_have_three_to_twelve_sides(doc):
    obj = placement.create(doc, catalog.BY_KEY["Prism"], at=(0, 0))
    sides = _setting("Part::Prism", "sides")
    for want, expect in ((3, 3), (8, 8), (4.6, 5), (2, 3), (20, 12)):
        assert sizing.set_setting(obj, sides, want) == expect
        assert obj.Polygon == expect
        assert len(obj.Shape.Faces) == expect + 2
        assert bbox.tight(obj.Shape).ZMin == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("key,type_id", [("Cylinder", "Part::Cylinder"), ("Ring", "Part::Torus")])
def test_part_of_a_turn_makes_a_half_pipe_or_an_arch(doc, key, type_id):
    obj = placement.create(doc, catalog.BY_KEY[key], at=(0, 0))
    full = obj.Shape.Volume
    angle = _setting(type_id, "angle")
    assert sizing.set_setting(obj, angle, 180) == pytest.approx(180)
    assert obj.Shape.Volume == pytest.approx(full / 2, rel=1e-6)
    assert obj.Shape.isValid() and len(obj.Shape.Solids) == 1
    assert sizing.set_setting(obj, angle, 0) == pytest.approx(10)   # never a sliver of nothing
    assert bbox.tight(obj.Shape).ZMin == pytest.approx(0.0, abs=1e-6)
    assert tiers.classify(obj) == tiers.NATIVE


def test_shapes_without_settings_offer_none(doc):
    for key in ("Box", "Ball", "Roof", "Pyramid", "Egg"):
        obj = placement.create(doc, catalog.BY_KEY[key], at=(0, 0))
        assert sizing.settings_for(obj) == ()


@pytest.mark.parametrize("shape", catalog.SHAPES, ids=lambda s: s.key)
def test_position_is_the_centre_for_every_shape(doc, shape):
    obj = placement.create(doc, catalog.BY_KEY[shape.key], at=(0, 0))
    c = sizing.centre(obj)
    box = bbox.tight(obj.Shape)
    assert c.x == pytest.approx(0.0, abs=1e-6) and c.y == pytest.approx(0.0, abs=1e-6)
    assert c.z == pytest.approx(box.ZLength / 2, abs=1e-6)
    assert sizing.set_centre(obj, "x", 15) == pytest.approx(15)
    assert sizing.set_centre(obj, "y", -7.5) == pytest.approx(-7.5)
    assert sizing.set_centre(obj, "z", c.z + 10) == pytest.approx(c.z + 10)
    moved = bbox.tight(obj.Shape)
    assert moved.ZMin == pytest.approx(10.0, abs=1e-6)       # lifted, not resized
    assert moved.XLength == pytest.approx(box.XLength, abs=1e-6)


def test_an_egg_from_stock_freecad_can_be_widened(doc):
    obj = doc.addObject("Part::Ellipsoid", "E")      # Radius3 = 0: "same as Radius2"
    obj.Radius1, obj.Radius2 = 12, 8
    doc.recompute()
    width = sizing.HANDLES["Part::Ellipsoid"][1]
    assert sizing.set_length(obj, width, 30) == pytest.approx(30)
    assert obj.Radius3.Value == pytest.approx(15)
    assert obj.Radius2.Value == pytest.approx(8)


@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_typing_an_angle_turns_the_shape_about_its_middle(doc, axis):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(10, 0))
    obj.Length = 30
    doc.recompute()
    before = bbox.tight(obj.Shape)
    assert sizing.set_angle(obj, axis, 30) == pytest.approx(30)
    after = bbox.tight(obj.Shape)
    assert sizing.angles(obj)[axis] == pytest.approx(30)
    assert after.Center.x == pytest.approx(before.Center.x, abs=1e-6)
    assert after.Center.y == pytest.approx(before.Center.y, abs=1e-6)
    assert after.ZMin == pytest.approx(0.0, abs=1e-6)   # was on the floor, still is
    assert obj.Shape.Volume == pytest.approx(30 * 20 * 20)


def test_angles_combine_and_a_lifted_shape_turns_in_the_air(doc):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    sizing.set_centre(obj, "z", 50)
    sizing.set_angle(obj, "z", 45)
    sizing.set_angle(obj, "x", 20)
    a = sizing.angles(obj)
    assert (a["x"], a["y"], a["z"]) == pytest.approx((20, 0, 45))
    assert bbox.tight(obj.Shape).Center.z == pytest.approx(50, abs=1e-6)
    assert sizing.set_angle(obj, "x", 0) == pytest.approx(0)
    assert sizing.set_angle(obj, "z", 0) == pytest.approx(0, abs=1e-9)
    assert obj.Placement.Rotation.isIdentity(1e-9)


# -- keeping the shape: every size together --------------------------------------------

def _sizes(obj):
    box = bbox.tight(obj.Shape)
    return box.XLength, box.YLength, box.ZLength


@pytest.mark.parametrize("case", CASES, ids=_ids)
def test_keeping_the_shape_scales_every_size_together(doc, case):
    shape, handle = case
    obj = placement.create(doc, catalog.BY_KEY[shape.key], at=(10, 10))
    sizes0, vol0 = _sizes(obj), obj.Shape.Volume
    centre0 = bbox.tight(obj.Shape).Center
    old = sizing.length(obj, handle)
    new = sizing.scale_even(obj, handle, sizing.begin_even(obj), pull=old * 0.5, step=0)
    f = new / old
    assert f == pytest.approx(1.5, abs=1e-6)
    for a, b in zip(sizes0, _sizes(obj), strict=True):
        assert b == pytest.approx(a * f, rel=1e-4, abs=1e-4)
    assert obj.Shape.Volume == pytest.approx(vol0 * f ** 3, rel=1e-3)
    box = bbox.tight(obj.Shape)
    assert box.ZMin == pytest.approx(0.0, abs=1e-6)
    assert obj.TypeId == shape.type_id and obj.Shape.isValid()
    # Centred the other ways across the floor.
    d = sizing.axis_direction(obj, handle)
    for ax in "xy":
        if abs(getattr(d, ax)) < 0.5:
            assert getattr(box.Center, ax) == pytest.approx(getattr(centre0, ax), abs=1e-3)


def test_typing_a_size_with_the_shape_kept_is_exact_and_unsnapped(doc):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    obj.Length, obj.Width, obj.Height = 20, 10, 5
    doc.recompute()
    h = next(h for h in sizing.HANDLES["Part::Box"] if h.key == "length")
    got = sizing.set_length_even(obj, h, 33.3)
    assert got == pytest.approx(33.3)
    assert (obj.Length.Value, obj.Width.Value, obj.Height.Value) == pytest.approx(
        (33.3, 16.65, 8.325))


def test_keeping_the_shape_never_shrinks_a_side_below_the_minimum(doc):
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    obj.Length, obj.Width, obj.Height = 40, 20, 4
    doc.recompute()
    h = sizing.HANDLES["Part::Box"][0]
    sizing.scale_even(obj, h, sizing.begin_even(obj), pull=-39.5)
    assert min(_sizes(obj)) == pytest.approx(sizing.MIN_SIZE, abs=1e-6)


def test_a_drawn_ring_keeps_its_shape(doc):
    from freecad.kids import outline
    spun = outline.make_spun(doc, [(20, 20), (26, 20), (26, 26), (20, 26)], (15, 0), (15, 40))
    vol0, gap0 = spun.Shape.Volume, outline.gap(spun)
    h = sizing.HANDLES["Part::Revolution"][1]
    sizing.set_length_even(spun, h, 12)
    assert spun.Shape.Volume == pytest.approx(vol0 * 8, rel=1e-9)
    assert outline.gap(spun) == pytest.approx(gap0 * 2)
    assert spun.Source.FullyConstrained
