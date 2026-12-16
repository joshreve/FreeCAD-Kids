"""Draw & Lift: an outline drawn on the floor, lifted into a solid.

The output contract for the Draw & Lift level: a fully constrained Sketcher
sketch plus a Part::Extrusion, both native, editable in Sketcher by someone
who has never seen this addon. And a lifted shape must work with everything
the Shapes level offers: resize, move, mirror, align, drop, duplicate, group.
"""
import pytest

import FreeCAD
from freecad.kids import align, bbox, catalog, mirror, outline, placement, roles, sizing, tiers

L_SHAPE = [(10, 5), (40, 5), (40, 15), (20, 15), (20, 35), (10, 35)]     # 30 x 30, not symmetric


# -- checking an outline ---------------------------------------------------------

def test_a_good_outline_has_no_problem():
    assert outline.problem(L_SHAPE) is None
    assert outline.problem([(0, 0), (10, 0), (0, 10)]) is None


@pytest.mark.parametrize(("pts", "says"), [
    ([(0, 0), (10, 0)], "at least 3"),
    ([(0, 0), (10, 0), (0, 0.1)], "at least 3"),                 # a repeat, tidied away
    ([(0, 0), (10, 10), (10, 0), (0, 10)], "cross"),             # a bow tie
    ([(0, 0), (10, 0), (20, 0.05)], "thin"),
])
def test_a_bad_outline_says_why(pts, says):
    assert says in outline.problem(pts)


def test_a_corner_that_would_cross_is_refused_while_drawing():
    drawn = [(0, 0), (20, 0), (20, 20)]
    assert outline.can_add(drawn, (10, 30)) is None
    assert "cross" in outline.can_add(drawn, (10, -5))
    assert "already" in outline.can_add(drawn, (20, 20.1))


def test_tidy_drops_repeats_and_a_closing_repeat():
    assert outline.tidy([(0, 0), (0, 0.2), (10, 0), (10, 10), (0, 0.1)]) == [
        (0, 0), (10, 0), (10, 10)]


# -- what goes into the file -------------------------------------------------------

def test_lifting_makes_a_constrained_sketch_and_a_native_extrusion(doc):
    lifted = outline.make(doc, L_SHAPE)
    sketch = lifted.Base
    assert lifted.TypeId == "Part::Extrusion" and not hasattr(lifted, "Proxy")
    assert sketch.TypeId == "Sketcher::SketchObject" and not hasattr(sketch, "Proxy")
    assert sketch.FullyConstrained and sketch.solve() == 0
    assert sketch.Placement.isIdentity()
    assert lifted.Shape.isValid() and len(lifted.Shape.Solids) == 1
    assert lifted.Shape.Volume == pytest.approx(500 * outline.LIFT)    # 30x10 + 10x20
    box = bbox.tight(lifted.Shape)
    assert (box.XMin, box.YMin, box.ZMin) == pytest.approx((10, 5, 0))
    assert (box.XMax, box.YMax, box.ZMax) == pytest.approx((40, 35, outline.LIFT))
    assert roles.role_of(lifted) == roles.SOLID
    assert tiers.classify(lifted) == tiers.NATIVE
    assert tiers.classify(sketch) == tiers.SCAFFOLDING
    assert tiers.visible(doc) == [lifted]


def test_a_clockwise_outline_lifts_the_same(doc):
    lifted = outline.make(doc, list(reversed(L_SHAPE)))
    assert outline.area(outline.points(lifted.Base)) > 0
    assert lifted.Shape.Volume == pytest.approx(500 * outline.LIFT)


def test_a_bad_outline_changes_nothing(doc):
    with pytest.raises(ValueError):
        outline.make(doc, [(0, 0), (10, 10), (10, 0), (0, 10)])
    assert doc.Objects == []


# -- resize ------------------------------------------------------------------------

@pytest.mark.parametrize(("key", "value"), [("length", 45.0), ("width", 12.5), ("height", 22.0)])
def test_a_turned_drawing_resizes_exactly_and_stays_constrained(doc, key, value):
    lifted = outline.make(doc, L_SHAPE)
    p = lifted.Placement
    p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 30)
    lifted.Placement = p
    doc.recompute()
    handle = next(h for h in sizing.handles_for(lifted) if h.key == key)
    assert sizing.set_length(lifted, handle, value) == pytest.approx(value)
    assert lifted.Base.FullyConstrained
    assert bbox.tight(lifted.Shape).ZMin == pytest.approx(0.0, abs=1e-6)


def test_an_extrusion_of_something_else_is_not_ours_to_stretch(doc):
    box = doc.addObject("Part::Box", "B")
    ext = doc.addObject("Part::Extrusion", "E")
    ext.Base = box
    doc.recompute()
    assert sizing.handles_for(ext) == ()


# -- the A2 tools ------------------------------------------------------------------

def _same(a, b):
    """Same space: equal volume, and every vertex of one is a vertex of the other
    (outlines are straight-sided, so vertices pin them down)."""
    assert a.Volume == pytest.approx(b.Volume, rel=1e-9)
    for v in a.Vertexes:
        assert min((v.Point - w.Point).Length for w in b.Vertexes) < 1e-6


@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_a_turned_drawing_mirrors_exactly(doc, axis):
    lifted = outline.make(doc, L_SHAPE)
    p = lifted.Placement
    p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(1, 2, 3), 35)
    p.Base = p.Base + FreeCAD.Vector(0, 0, 6)
    lifted.Placement = p
    doc.recompute()
    centre = mirror.middle_of([lifted])
    want = lifted.Shape.mirror(centre, {"x": FreeCAD.Vector(1, 0, 0), "y": FreeCAD.Vector(0, 1, 0),
                                        "z": FreeCAD.Vector(0, 0, 1)}[axis])
    mirror.mirror([lifted], axis)
    _same(lifted.Shape, want)
    assert lifted.Base.FullyConstrained and lifted.Base.Placement.isIdentity()


def test_a_drawing_with_a_hole_in_a_group_mirrors(doc):
    lifted = outline.make(doc, L_SHAPE)
    hole = placement.create(doc, catalog.BY_KEY["Box"], at=(15, 10))
    hole.Length = hole.Width = 4
    roles.ensure_role(hole, roles.HOLE)
    doc.recompute()
    group = roles.group(doc, [lifted, hole])
    want = group.Shape.mirror(mirror.middle_of([group]), FreeCAD.Vector(1, 0, 0))
    mirror.mirror([group], "x")
    _same(group.Shape, want)


def test_duplicating_a_drawing_copies_its_outline(doc):
    lifted = outline.make(doc, L_SHAPE)
    copy = placement.duplicate(doc, lifted)
    assert copy.Base is not lifted.Base and copy.Base.TypeId == "Sketcher::SketchObject"
    assert copy.Shape.Volume == pytest.approx(lifted.Shape.Volume)
    assert bbox.tight(copy.Shape).XMin == pytest.approx(40 + placement.GAP)
    assert (lifted.Base, copy.Base) in list(placement.pairs(lifted, copy))
    outline.scale(copy, "x", 2.0)                 # editing the copy's outline...
    doc.recompute()
    assert bbox.tight(lifted.Shape).XLength == pytest.approx(30)   # ...leaves the original


def test_align_and_drop_treat_a_drawing_like_any_shape(doc):
    lifted = outline.make(doc, L_SHAPE)
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(80, 0))
    p = lifted.Placement
    p.Base = p.Base + FreeCAD.Vector(0, 0, 9)
    lifted.Placement = p
    doc.recompute()
    assert placement.drop(lifted)
    assert bbox.tight(lifted.Shape).ZMin == pytest.approx(0.0, abs=1e-6)
    align.align([lifted, box], "x", "max")
    assert bbox.tight(lifted.Shape).XMax == pytest.approx(bbox.tight(box.Shape).XMax)


# -- the file, in a FreeCAD without this addon ---------------------------------------

READER = r'''
import sys
import FreeCAD
d = FreeCAD.openDocument(sys.argv[1])
for o in d.Objects:
    print("OBJ", o.Name, o.TypeId, "|".join(o.State) or "-", int(hasattr(o, "Proxy")),
          round(o.Shape.Volume, 3) if o.TypeId == "Part::Extrusion" else "-")
sk = d.getObject("Outline")
print("FULLY", int(sk.FullyConstrained))
# What a Sketcher user would do: change a dimension, and the height.
i = [n for n, c in enumerate(sk.Constraints) if c.Type == "DistanceX" and c.Value > 25][0]
sk.setDatum(i, FreeCAD.Units.Quantity("60 mm"))
d.getObject("Drawing").LengthFwd = 20
d.recompute()
e = d.getObject("Drawing")
print("RE", "|".join(e.State) or "-", round(e.Shape.Volume, 3), int(e.Shape.isValid()),
      int(sk.FullyConstrained))
'''


def test_a_drawing_reopens_editable_in_sketcher_without_the_addon(doc, run_isolated, tmp_path):
    lifted = outline.make(doc, L_SHAPE)
    volume = lifted.Shape.Volume
    path = tmp_path / "drawing.FCStd"
    doc.saveAs(str(path))

    lines = run_isolated(READER, path).strip().splitlines()
    objs = {p[1]: p for p in (ln.split(" ") for ln in lines if ln.startswith("OBJ "))}
    assert objs["Outline"][2] == "Sketcher::SketchObject"
    assert objs["Drawing"][2] == "Part::Extrusion"
    for p in objs.values():
        assert p[3] == "Up-to-date" and p[4] == "0"
    assert float(objs["Drawing"][5]) == pytest.approx(volume)
    assert "FULLY 1" in lines
    re = next(ln.split(" ") for ln in lines if ln.startswith("RE "))
    assert re[1] == "Up-to-date" and re[3] == "1" and re[4] == "1"
    assert float(re[2]) > 2 * volume                  # longer and taller
