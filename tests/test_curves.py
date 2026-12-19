"""Draw & Lift, A3b: curved sides, rounded corners, and spinning an outline.

Every outline must stay a fully constrained Sketcher sketch with exactly the
geometry asked for, and a spun one a native Part::Revolution standing on the
floor, both still working with resize and mirror.
"""
import math

import FreeCAD
import pytest

from freecad.kids import bbox, mirror, outline, placement, sizing, tiers
from freecad.kids.outline import Outline

SQUARE = [(0, 0), (30, 0), (30, 20), (0, 20)]


def _drawing(doc, ol, at=(5, 5)):
    lifted = outline.make(doc, [(x + at[0], y + at[1]) for x, y in ol.corners])
    outline.reshape(lifted, Outline(outline.points(lifted.Base), ol.bulges, ol.rounds))
    return lifted


def _face_area(lifted):
    return lifted.Shape.Volume / lifted.LengthFwd.Value


# -- the outline's geometry ----------------------------------------------------------

def test_rounded_corners_are_exact_and_fully_constrained(doc):
    lifted = _drawing(doc, Outline(SQUARE, rounds=[4] * 4))
    sk = lifted.Base
    assert sk.FullyConstrained and sk.solve() == 0
    assert _face_area(lifted) == pytest.approx(600 - (4 - math.pi) * 16, rel=1e-9)
    assert bbox.tight(lifted.Shape).XLength == pytest.approx(30)
    assert sum(1 for g in sk.Geometry if type(g).__name__ == "ArcOfCircle") == 4
    assert lifted.Shape.isValid()


def test_a_curved_side_is_an_exact_arc_and_fully_constrained(doc):
    # The top side (corner 2 -> 3) bulges out by 5 mm.
    lifted = _drawing(doc, Outline(SQUARE, bulges=[0, 0, 5, 0]))
    assert lifted.Base.FullyConstrained
    chord, s = 30.0, 5.0
    r = (chord * chord / 4 + s * s) / (2 * s)
    half = math.asin(chord / 2 / r)
    segment = r * r * (2 * half - math.sin(2 * half)) / 2
    assert _face_area(lifted) == pytest.approx(600 + segment, rel=1e-9)
    assert bbox.tight(lifted.Shape).YLength == pytest.approx(25)


def test_a_side_curved_inwards_takes_area_away(doc):
    lifted = _drawing(doc, Outline(SQUARE, bulges=[-4, 0, 0, 0]))
    assert lifted.Base.FullyConstrained
    assert _face_area(lifted) < 600


def test_a_rounding_too_big_for_its_corner_fits_itself_in(doc):
    lifted = _drawing(doc, Outline(SQUARE, rounds=[50] * 4))
    assert lifted.Shape.isValid() and lifted.Base.FullyConstrained
    assert bbox.tight(lifted.Shape).YLength == pytest.approx(20)


def test_a_curve_that_would_cross_the_outline_is_refused():
    thin = Outline([(0, 0), (40, 0), (40, 4), (0, 4)], bulges=[-6, 0, 0, 0])   # bottom into top
    assert "cross" in outline.outline_problem(thin)
    assert outline.outline_problem(Outline(SQUARE, bulges=[3, 3, 3, 3])) is None


def test_the_outline_reads_back_exactly(doc):
    ol = Outline(SQUARE, bulges=[0, 4, 0, 0], rounds=[3, 0, 0, 2])
    lifted = _drawing(doc, ol)
    back = outline.editable(lifted)
    assert back.bulges == pytest.approx(ol.bulges) and back.rounds == pytest.approx(ol.rounds)


def test_an_outline_reshaped_in_sketcher_is_left_to_sketcher(doc):
    lifted = _drawing(doc, Outline(SQUARE, rounds=[3] * 4))
    sk = lifted.Base
    i = next(n for n, c in enumerate(sk.Constraints) if c.Type == "DistanceX" and c.Value > 20)
    sk.setDatum(i, FreeCAD.Units.Quantity("45 mm"))
    doc.recompute()
    assert outline.editable(lifted) is None
    assert sizing.handles_for(lifted) == () and sizing.settings_for(lifted) == ()
    assert tiers.classify(lifted) == tiers.NATIVE        # still moved like any shape


# -- resize and settings -------------------------------------------------------------------

@pytest.mark.parametrize("key", ["length", "width"])
def test_a_curved_rounded_drawing_resizes_exactly(doc, key):
    lifted = _drawing(doc, Outline(SQUARE, bulges=[0, 6, 0, 0], rounds=[0, 0, 0, 4]))
    p = lifted.Placement
    p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 25)
    lifted.Placement = p
    doc.recompute()
    handle = next(h for h in sizing.handles_for(lifted) if h.key == key)
    assert sizing.set_length(lifted, handle, 52.5) == pytest.approx(52.5, abs=1e-6)
    assert lifted.Base.FullyConstrained
    assert bbox.tight(lifted.Shape).ZMin == pytest.approx(0.0, abs=1e-6)


def test_the_round_setting_rounds_every_straight_corner(doc):
    lifted = _drawing(doc, Outline(SQUARE))
    centre = bbox.tight(lifted.Shape).Center
    st = next(s for s in sizing.settings_for(lifted) if s.key == "round")
    assert sizing.set_setting(lifted, st, 5) == pytest.approx(5)
    assert _face_area(lifted) == pytest.approx(600 - (4 - math.pi) * 25, rel=1e-9)
    assert bbox.tight(lifted.Shape).Center.x == pytest.approx(centre.x)     # did not jump
    assert sizing.set_setting(lifted, st, 0) == pytest.approx(0)
    assert _face_area(lifted) == pytest.approx(600, rel=1e-9)


# -- mirror -----------------------------------------------------------------------------

def _same(a, b):
    import Part
    assert a.Volume == pytest.approx(b.Volume, rel=1e-7)
    for x, y in ((a, b), (b, a)):
        nodes, _ = x.copy().tessellate(x.BoundBox.DiagonalLength / 3)
        surface = Part.Compound(y.Faces)
        pts = [v.Point for v in x.Vertexes] + list(nodes)
        assert max(surface.distToShape(Part.Vertex(p))[0] for p in pts) < 1e-5


@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_a_curved_drawing_mirrors_exactly(doc, axis):
    lifted = _drawing(doc, Outline(SQUARE, bulges=[0, 6, 0, 0], rounds=[0, 0, 0, 4]))
    p = lifted.Placement
    p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(1, 2, 3), 35)
    lifted.Placement = p
    doc.recompute()
    want = lifted.Shape.mirror(mirror.middle_of([lifted]), {"x": FreeCAD.Vector(1, 0, 0),
                               "y": FreeCAD.Vector(0, 1, 0), "z": FreeCAD.Vector(0, 0, 1)}[axis])
    mirror.mirror([lifted], axis)
    _same(lifted.Shape, want)
    assert lifted.Base.FullyConstrained


# -- spinning -----------------------------------------------------------------------------

VASE = [(0, 0), (12, 0), (16, 10), (9, 24), (11, 30), (0, 30)]


def test_spinning_stands_the_outline_up_round_its_left_edge(doc):
    lifted = outline.make(doc, [(x + 40, y + 10) for x, y in VASE])
    centre = bbox.tight(lifted.Shape).Center
    spun = outline.spin(lifted)
    assert spun.TypeId == "Part::Revolution" and not hasattr(spun, "Proxy")
    assert doc.getObject("Drawing") is None                       # replaced, not kept
    assert spun.Source.FullyConstrained and outline.is_spun(spun)
    assert spun.Shape.isValid() and len(spun.Shape.Solids) == 1
    box = bbox.tight(spun.Shape)
    assert box.ZMin == pytest.approx(0.0, abs=1e-6)
    assert box.ZLength == pytest.approx(30)                       # the outline's height
    assert box.XLength == pytest.approx(32) and box.YLength == pytest.approx(32)   # 2 x 16
    assert (box.Center.x, box.Center.y) == pytest.approx((centre.x, centre.y))
    assert tiers.classify(spun) == tiers.NATIVE and tiers.visible(doc) == [spun]


def test_a_gap_makes_a_ring_and_lifting_brings_the_drawing_back(doc):
    lifted = outline.make(doc, [(0, 0), (6, 0), (6, 6), (0, 6)])
    spun = outline.spin(lifted)
    solid = spun.Shape.Volume
    st = next(s for s in sizing.settings_for(spun) if s.key == "gap")
    assert sizing.set_setting(spun, st, 10) == pytest.approx(10)
    assert spun.Shape.Volume == pytest.approx(36 * 2 * math.pi * 13, rel=1e-9)   # Pappus
    assert spun.Shape.Volume > solid
    back = outline.lift(spun)
    assert back.TypeId == "Part::Extrusion" and back.Base.FullyConstrained
    assert bbox.tight(back.Shape).ZMin == pytest.approx(0.0, abs=1e-6)


def test_an_oval_ring(doc):
    """A2's deferred oval ring: a rounded outline spun with a gap."""
    lifted = outline.make(doc, [(0, 0), (8, 0), (8, 14), (0, 14)])
    outline.set_round(lifted, 4)
    spun = outline.spin(lifted)
    st = next(s for s in sizing.settings_for(spun) if s.key == "gap")
    sizing.set_setting(spun, st, 12)
    assert spun.Shape.isValid() and len(spun.Shape.Solids) == 1
    box = bbox.tight(spun.Shape)
    assert box.XLength == pytest.approx(2 * (12 + 8)) and box.ZLength == pytest.approx(14)
    assert spun.Source.FullyConstrained


# Spin lines the child draws: (a, b) on the floor, in world mm.
SQUARE6 = [(20, 20), (26, 20), (26, 26), (20, 26)]


@pytest.mark.parametrize("a, b", [((15, 0), (15, 40)), ((15, 40), (15, 0)),     # left, both ways
                                  ((31, 0), (31, 40)), ((31, 40), (31, 0)),     # right
                                  ((0, 15), (40, 15)), ((0, 31), (40, 31))])   # front, back
def test_a_drawn_spin_line_beside_the_outline_makes_a_ring(doc, a, b):
    spun = outline.make_spun(doc, SQUARE6, a, b)
    assert spun.TypeId == "Part::Revolution" and spun.Source.FullyConstrained
    assert spun.Shape.isValid() and len(spun.Shape.Solids) == 1
    assert spun.Shape.Volume == pytest.approx(36 * 2 * math.pi * 8, rel=1e-9)   # Pappus: 5 + 3
    assert outline.gap(spun) == pytest.approx(5)
    box = bbox.tight(spun.Shape)
    assert box.ZMin == pytest.approx(0, abs=1e-6) and box.ZLength == pytest.approx(6)
    assert (box.Center.x, box.Center.y) == pytest.approx((23, 23))   # where it was drawn


def test_a_spin_line_along_a_slanted_side(doc):
    """A triangle spun round its long side: two cones base to base."""
    spun = outline.make_spun(doc, [(0, 0), (10, 0), (0, 10)], (10, 0), (0, 10))
    d = (10 / math.sqrt(2)) / 3                    # the centroid's distance from that side
    assert spun.Shape.isValid() and len(spun.Shape.Solids) == 1
    assert spun.Shape.Volume == pytest.approx(2 * math.pi * d * 50, rel=1e-9)
    assert outline.gap(spun) == pytest.approx(0, abs=1e-9)
    assert bbox.tight(spun.Shape).ZLength == pytest.approx(10 * math.sqrt(2))


def test_a_curved_outline_spins_round_a_line_on_its_far_side(doc):
    lifted = outline.make(doc, SQUARE6)
    ol = outline.editable(lifted)
    ol.bulges = [0, 2, 0, 0]                       # the side x = 6 bulges outward
    outline.reshape(lifted, ol)
    assert outline.axis_problem(outline.editable(lifted), (7, 0), (7, 1))   # cuts the bulge
    spun = outline.spin(lifted, axis=((9, 0), (9, 1)))     # 1 mm past the bulge's tip
    assert spun.Shape.isValid() and len(spun.Shape.Solids) == 1
    assert spun.Source.FullyConstrained
    assert outline.gap(spun) == pytest.approx(1, abs=1e-6)


@pytest.mark.parametrize("a, b", [((23, 0), (23, 40)),          # straight through
                                  ((20, 20), (26, 26)),         # corner to corner
                                  ((23, 23), (23.5, 23.5))])    # too short
def test_a_spin_line_through_the_outline_is_refused(doc, a, b):
    with pytest.raises(ValueError):
        outline.make_spun(doc, SQUARE6, a, b)
    assert doc.Objects == []
    lifted = outline.make(doc, SQUARE6)
    own = tuple(outline.own_point(lifted, FreeCAD.Vector(x, y, 0)) for x, y in (a, b))
    assert outline.axis_problem(outline.editable(lifted), *own)
    with pytest.raises(ValueError):
        outline.spin(lifted, axis=own)


def test_a_moved_and_turned_drawing_spins_round_the_line_drawn_by_it(doc):
    lifted = outline.make(doc, SQUARE6)
    p = lifted.Placement
    lifted.Placement = FreeCAD.Placement(p.Base + FreeCAD.Vector(30, 0, 0),
                                         FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 90))
    doc.recompute()
    box = bbox.tight(lifted.Shape)                 # 6 x 6, turned
    a, b = (box.XMax + 4, 0), (box.XMax + 4, 1)    # 4 mm to its right, on the floor
    own = tuple(outline.own_point(lifted, FreeCAD.Vector(x, y, 0)) for x, y in (a, b))
    spun = outline.spin(lifted, axis=own)
    assert spun.Shape.Volume == pytest.approx(36 * 2 * math.pi * 7, rel=1e-9)


@pytest.mark.parametrize("key", ["width", "height"])
def test_a_spun_shape_resizes_exactly(doc, key):
    spun = outline.spin(outline.make(doc, VASE))
    handle = next(h for h in sizing.handles_for(spun) if h.key == key)
    assert sizing.set_length(spun, handle, 44.0) == pytest.approx(44.0, abs=1e-6)
    assert bbox.tight(spun.Shape).ZMin == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("angle", [360, 200, 90])
@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_a_spun_shape_mirrors_exactly(doc, angle, axis):
    spun = outline.spin(outline.make(doc, VASE), angle=angle)
    p = spun.Placement
    p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 30).multiply(p.Rotation)
    spun.Placement = p
    doc.recompute()
    want = spun.Shape.mirror(mirror.middle_of([spun]), {"x": FreeCAD.Vector(1, 0, 0),
                             "y": FreeCAD.Vector(0, 1, 0), "z": FreeCAD.Vector(0, 0, 1)}[axis])
    mirror.mirror([spun], axis)
    _same(spun.Shape, want)


def test_a_spun_copy_brings_its_own_outline(doc):
    spun = outline.spin(outline.make(doc, VASE))
    copy = placement.duplicate(doc, spun)
    assert copy.Source is not spun.Source
    assert (spun.Source, copy.Source) in list(placement.pairs(spun, copy))


# -- the file, without the addon --------------------------------------------------------

READER = r'''
import sys
import FreeCAD
d = FreeCAD.openDocument(sys.argv[1])
for o in d.Objects:
    print("OBJ", o.Name, o.TypeId, "|".join(o.State) or "-", int(hasattr(o, "Proxy")))
for o in d.Objects:
    if o.TypeId == "Sketcher::SketchObject":
        print("SK", o.Name, int(o.FullyConstrained), len(o.Geometry))
        r = [n for n, c in enumerate(o.Constraints) if c.Type == "Radius"][0]
        o.setDatum(r, FreeCAD.Units.Quantity("%g mm" % (o.Constraints[r].Value * 0.8)))
d.recompute()
for o in d.Objects:
    print("RE", o.Name, "|".join(o.State) or "-", int(o.Shape.isValid()))
'''


def test_curved_and_spun_drawings_reopen_editable_without_the_addon(doc, run_isolated, tmp_path):
    _drawing(doc, Outline(SQUARE, bulges=[0, 5, 0, 0], rounds=[3, 0, 0, 0]))
    vase = outline.make(doc, [(x + 60, y) for x, y in VASE])
    outline.set_round(vase, 2)
    outline.spin(vase)
    path = tmp_path / "curves.FCStd"
    doc.saveAs(str(path))
    lines = run_isolated(READER, path).strip().splitlines()
    objs = [ln.split(" ") for ln in lines if ln.startswith("OBJ ")]
    assert {o[2] for o in objs} == {"Sketcher::SketchObject", "Part::Extrusion", "Part::Revolution"}
    assert all(o[3] == "Up-to-date" and o[4] == "0" for o in objs)
    sketches = [ln.split(" ") for ln in lines if ln.startswith("SK ")]
    assert len(sketches) == 2 and all(s[2] == "1" for s in sketches)
    for re in (ln.split(" ") for ln in lines if ln.startswith("RE ")):
        assert re[2] == "Up-to-date" and re[3] == "1", re


# -- the maths behind dragging a side -------------------------------------------------------

def test_a_side_dot_sits_on_the_curve_and_dragging_it_sets_the_bulge(doc):
    ol = Outline(SQUARE, bulges=[0, 0, 5, 0])
    top = outline.pieces(ol)[2]
    mx, my = outline.side_middle(ol, 2)
    assert (mx, my) == pytest.approx((15, 25))                       # the top of the arc
    assert math.hypot(mx - top.centre[0], my - top.centre[1]) == pytest.approx(top.radius)
    assert outline.bulge_through(ol, 2, (15, 27.2), 1.0) == pytest.approx(7)   # outward, snapped
    assert outline.bulge_through(ol, 2, (15, 16.0), 1.0) == pytest.approx(-4)  # inward
    assert outline.bulge_through(ol, 2, (15, 20.3), 1.0) == 0.0                # back straight


# -- the ready-made outlines on the shelf (A3c) ------------------------------------------------

PRESETS = [s for s in __import__("freecad.kids.catalog", fromlist=["SHAPES"]).SHAPES if s.outline]


@pytest.mark.parametrize("shape", PRESETS, ids=lambda s: s.key)
def test_every_ready_made_outline_is_a_full_drawing(doc, shape):
    obj = placement.create(doc, shape, at=(0, 0))
    assert obj.TypeId == shape.type_id and obj.Label == shape.label
    assert outline.sketch_of(obj).FullyConstrained
    assert outline.editable(obj) is not None
    assert obj.Shape.isValid() and len(obj.Shape.Solids) == 1
    assert sizing.can_resize(obj) and mirror.can_mirror(obj)
    box = bbox.tight(obj.Shape)
    assert max(box.XLength, box.YLength) == pytest.approx(20.0)


def test_the_tube_is_twenty_across_with_a_hole_through(doc):
    from freecad.kids import catalog
    tube = placement.create(doc, catalog.BY_KEY["Tube"], at=(0, 0))
    assert tube.Shape.Volume == pytest.approx(math.pi * (10 ** 2 - 7 ** 2) * 20, rel=1e-9)
    assert outline.gap(tube) == pytest.approx(7)
    centre = bbox.tight(tube.Shape).Center
    assert not tube.Shape.isInside(FreeCAD.Vector(centre.x, centre.y, 10), 1e-6, True)


def test_the_star_has_ten_corners_and_the_heart_two_curves(doc):
    from freecad.kids import catalog
    star = placement.create(doc, catalog.BY_KEY["Star"], at=(0, 0))
    heart = placement.create(doc, catalog.BY_KEY["Heart"], at=(40, 0))
    assert len(outline.editable(star).corners) == 10
    assert sum(1 for b in outline.editable(heart).bulges if b) == 2
