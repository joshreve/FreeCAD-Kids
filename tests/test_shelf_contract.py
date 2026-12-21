"""Level 2's shelf: every shape it places is a real, native Part primitive.

The output contract for the Shapes level. A shape from the shelf must be
indistinguishable from one made in the Part workbench: native type, ordinary
parameters, an ordinary Placement, and still parametric when opened by a
FreeCAD that has never seen this addon.
"""
import os

import pytest

from freecad.kids import bbox, catalog, placement, roles, tiers

LEVEL2 = catalog.shapes_for_level(2)
ICONS = os.path.join(os.path.dirname(catalog.__file__), "resources", "icons")


def test_level_2_offers_sixteen_shapes_with_unique_keys():
    assert len(LEVEL2) == 16                  # 10 primitives, 5 ready-made outlines, letters
    assert len({s.key for s in LEVEL2}) == 16


@pytest.mark.parametrize("shape", catalog.SHAPES, ids=lambda s: s.key)
def test_every_shape_has_an_icon(shape):
    assert os.path.isfile(os.path.join(ICONS, shape.icon))


def test_no_shelf_shape_is_a_python_feature():
    for shape in catalog.SHAPES:
        assert "Python" not in shape.type_id


@pytest.mark.parametrize("shape", LEVEL2, ids=lambda s: s.key)
def test_shape_rests_on_the_ground_where_it_was_clicked(doc, shape):
    obj = placement.create(doc, shape, at=(30.4, -12.6))
    assert obj.TypeId == shape.type_id
    assert obj.Shape.isValid()
    assert len(obj.Shape.Solids) == (len(shape.text["text"]) if shape.text else 1)
    box = bbox.tight(obj.Shape)   # the quick box is lopsided on an egg
    assert box.ZMin == pytest.approx(0.0, abs=1e-6)
    # Centred on the click, snapped to whole millimetres.
    assert (box.XMin + box.XMax) / 2 == pytest.approx(30.0, abs=1e-6)
    assert (box.YMin + box.YMax) / 2 == pytest.approx(-13.0, abs=1e-6)
    assert roles.role_of(obj) == roles.SOLID
    assert tiers.classify(obj) == tiers.NATIVE


def test_pyramid_and_roof_point_at_the_sky(doc):
    for key in ("Pyramid", "Roof"):
        obj = placement.create(doc, catalog.BY_KEY[key], at=(0, 0))
        box = obj.Shape.BoundBox
        top = [v for v in obj.Shape.Vertexes if v.Point.z == pytest.approx(box.ZMax)]
        # A pyramid has one apex, a roof one ridge: fewer top vertices than a box's four.
        assert len(top) < 4, key


def test_without_a_click_shapes_line_up_without_overlapping(doc):
    placed = [placement.create(doc, catalog.BY_KEY[k]) for k in ("Box", "Ball", "Ring")]
    boxes = [o.Shape.BoundBox for o in placed]
    for a, b in zip(boxes, boxes[1:], strict=False):
        assert not a.intersect(b)
        assert b.XMin - a.XMax == pytest.approx(placement.GAP, abs=1.0)
    for box in boxes:
        assert box.ZMin == pytest.approx(0.0, abs=1e-6)


def test_placing_stamps_the_document_as_level_2(doc):
    from freecad.kids import doc as kdoc
    placement.create(doc, catalog.BY_KEY["Box"])
    assert kdoc.level_of(doc) == 2


@pytest.mark.parametrize("origin, direction, expected", [
    ((0, 0, 10), (0, 0, -1), (0, 0, 0)),          # straight down
    ((0, -10, 10), (0, 1, -1), (0, 0, 0)),        # looking down at 45 degrees
    ((5, 5, 10), (0, 0, 1), None),                # looking at the sky
    ((0, 0, 10), (1, 0, 0), None),                # parallel to the ground
])
def test_ray_to_ground(origin, direction, expected):
    hit = placement.ray_to_ground(origin, direction)
    if expected is None:
        assert hit is None
    else:
        assert hit == pytest.approx(expected)


READER = r'''
import sys
import FreeCAD
d = FreeCAD.openDocument(sys.argv[1])
solids = [o for o in d.Objects if o.TypeId != "Sketcher::SketchObject"]
for o in solids:
    print("OBJ", o.Name, o.TypeId, "|".join(o.State) or "-", getattr(o, "KidsRole", "-"),
          round(o.Shape.Volume, 3), int(hasattr(o, "Proxy")))
for o in d.Objects:
    if o.TypeId == "Sketcher::SketchObject":
        print("SK", o.Name, "|".join(o.State) or "-", int(o.FullyConstrained))
# Still parametric in a stranger's FreeCAD: drive each object's first parameter
# (a spun outline: its sketch's x dimensions, pushing it further out).
first = {"Part::Box": "Height", "Part::Cylinder": "Height", "Part::Sphere": "Radius",
         "Part::Cone": "Height", "Part::Torus": "Radius1", "Part::Wedge": "Ymax",
         "Part::Prism": "Height", "Part::Ellipsoid": "Radius1", "Part::Extrusion": "LengthFwd"}
for o in solids:
    if o.TypeId == "Part::Revolution":
        sk = o.Source
        for n, c in enumerate(sk.Constraints):
            if c.Type == "DistanceX":
                sk.setDatum(n, FreeCAD.Units.Quantity("%g mm" % (c.Value * 1.5)))
        continue
    p = first[o.TypeId]
    setattr(o, p, getattr(o, p).Value * 1.5)
d.recompute()
for o in solids:
    print("RE", o.Name, "|".join(o.State) or "-", round(o.Shape.Volume, 3), int(o.Shape.isValid()))
'''


def test_every_shelf_shape_reopens_native_and_parametric_without_the_addon(
    doc, run_isolated, tmp_path
):
    made = {placement.create(doc, s).Name: s for s in LEVEL2}
    volumes = {name: doc.getObject(name).Shape.Volume for name in made}
    path = tmp_path / "shelf.FCStd"
    doc.saveAs(str(path))

    lines = run_isolated(READER, path).strip().splitlines()
    objs = {p[1]: p for p in (ln.split(" ") for ln in lines if ln.startswith("OBJ "))}
    re = {p[1]: p for p in (ln.split(" ") for ln in lines if ln.startswith("RE "))}

    assert set(objs) == set(made)
    sketches = [ln.split(" ") for ln in lines if ln.startswith("SK ")]
    assert len(sketches) == sum(1 for s in made.values() if s.outline or s.text)
    assert all(sk[2] == "Up-to-date" and sk[3] == "1" for sk in sketches)
    for name, shape in made.items():
        _, _, type_id, state, role, volume, has_proxy = objs[name]
        assert type_id == shape.type_id
        assert state == "Up-to-date"   # no Touched, no Error
        assert role == "Solid"
        assert has_proxy == "0"        # not a Python feature
        assert float(volume) == pytest.approx(volumes[name], rel=1e-6)
        _, _, state, new_volume, valid = re[name]
        assert state == "Up-to-date" and valid == "1"
        assert float(new_volume) > float(volume)


# --- clicked onto a shape ------------------------------------------------------

def _overlap(a, b):
    return a.Shape.common(b.Shape).Volume


@pytest.mark.parametrize("shape", LEVEL2, ids=lambda s: s.key)
def test_a_shape_clicked_onto_a_box_top_stands_on_it(doc, shape):
    base = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))      # 20 mm, centred
    obj = placement.create(doc, shape, at=(3.2, -1.8, 20.0))
    box = bbox.tight(obj.Shape)
    assert box.ZMin == pytest.approx(20.0, abs=2 * placement.SETTLE)
    assert (box.XMin + box.XMax) / 2 == pytest.approx(3.0, abs=1e-6)
    assert (box.YMin + box.YMax) / 2 == pytest.approx(-2.0, abs=1e-6)
    assert _overlap(obj, base) < placement.OVERLAP


def test_a_box_on_a_ball_settles_onto_it_without_cutting_in(doc):
    ball = placement.create(doc, catalog.BY_KEY["Ball"], at=(0, 0))
    r = ball.Shape.BoundBox.XLength / 2
    # A point on the ball off its top: the box's corners would cut in there.
    import math
    side = r * math.sin(math.radians(30))
    height = r + r * math.cos(math.radians(30))
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(side, 0, height))
    assert _overlap(obj, ball) < placement.OVERLAP
    assert obj.Shape.distToShape(ball.Shape)[0] < 2 * placement.SETTLE      # touching


def test_a_side_clicked_puts_the_new_shape_on_top(doc):
    base = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(10.0, 0, 10.0))   # the +x side
    assert bbox.tight(obj.Shape).ZMin == pytest.approx(20.0, abs=2 * placement.SETTLE)
    assert _overlap(obj, base) < placement.OVERLAP


def test_a_taller_shape_under_it_lifts_it_clear(doc):
    placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    tower = placement.create(doc, catalog.BY_KEY["Box"], at=(15, 0))
    tower.Height = 40
    doc.recompute()
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(4.0, 0, 20.0))   # half over the tower
    assert bbox.tight(obj.Shape).ZMin == pytest.approx(40.0, abs=2 * placement.SETTLE)


def test_a_hole_does_not_hold_a_shape_up(doc):
    from freecad.kids import build
    base = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    hole = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    hole.Placement.Base.z = 10
    doc.recompute()
    build.set_hole([hole], True)
    obj = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0, 20.0))
    assert bbox.tight(obj.Shape).ZMin == pytest.approx(20.0, abs=2 * placement.SETTLE)
    assert _overlap(obj, base) < placement.OVERLAP
