"""Letters: words drawn into a Block-constrained sketch and lifted."""
import FreeCAD
import pytest

from freecad.kids import bbox, catalog, letters, mirror, placement, sizing

pytestmark = pytest.mark.skipif(letters.font_path() is None, reason="no font for letters")


def _handle(obj, key):
    return next(h for h in sizing.handles_for(obj) if h.key == key)


def test_words_are_a_fully_constrained_sketch_lifted(doc):
    obj = letters.make(doc, "Hi 5", size=10, height=3)
    sk = obj.Base
    assert obj.TypeId == "Part::Extrusion" and sk.TypeId == "Sketcher::SketchObject"
    assert sk.FullyConstrained
    assert {c.Type for c in sk.Constraints} == {"Block"}
    assert len(sk.Constraints) == sk.GeometryCount
    assert obj.Shape.isValid() and len(obj.Shape.Solids) >= 3        # H, i (two), 5
    b = bbox.tight(obj.Shape)
    assert (b.XMin, b.YMin, b.ZMin, b.ZMax) == pytest.approx((0, 0, 0, 3), abs=1e-6)
    assert obj.Label == "Hi 5"
    assert letters.text_of(obj) == "Hi 5" and letters.size_of(obj) == 10


def test_changing_the_words(doc):
    obj = letters.make(doc, "AB")
    wide = bbox.tight(obj.Shape).XLength
    letters.set_text(obj, "ABCD")
    assert obj.Label == "ABCD" and letters.text_of(obj) == "ABCD"
    assert bbox.tight(obj.Shape).XLength > 1.5 * wide
    assert obj.Base.FullyConstrained
    for bad in ("", "   ", "x" * (letters.MAX_CHARS + 1)):
        with pytest.raises(ValueError):
            letters.set_text(obj, bad)
    assert letters.text_of(obj) == "ABCD"


def test_a_renamed_shape_keeps_its_name(doc):
    obj = letters.make(doc, "AB")
    obj.Label = "Door sign"
    letters.set_text(obj, "CD")
    assert obj.Label == "Door sign"


def test_size_makes_the_letters_bigger_all_over(doc):
    obj = letters.make(doc, "Kit", size=10)
    p = obj.Placement
    p.Base = FreeCAD.Vector(20, 30, 0)
    obj.Placement = p
    doc.recompute()
    before = bbox.tight(obj.Shape)
    h = _handle(obj, "size")
    got = sizing.set_length(obj, h, 2 * before.YLength)
    after = bbox.tight(obj.Shape)
    assert got == pytest.approx(2 * before.YLength, abs=1e-6)
    assert after.XLength == pytest.approx(2 * before.XLength, rel=1e-6)
    assert (after.XMin, after.YMin, after.ZMin) == pytest.approx(
        (before.XMin, before.YMin, 0), abs=1e-6)                     # near side stays
    assert letters.size_of(obj) == pytest.approx(20)


def test_a_typed_height_is_stored_as_typed(doc):
    """The tight box of curved letters is measured a hair off; the property
    must not be (a typed 6 was stored as 5.9999996)."""
    obj = letters.make(doc, "ABC", size=10)
    doc.recompute()
    sizing.set_length(obj, _handle(obj, "height"), 6)
    assert obj.LengthFwd.Value == 6.0
    assert obj.Placement.Base.z == 0.0
    sizing.set_centre(obj, "x", 12.5)
    assert sizing.centre(obj).x == pytest.approx(12.5, abs=1e-6)
    assert obj.Placement.Base.x == round(obj.Placement.Base.x, sizing.KEEP_DECIMALS)


def test_only_size_and_height_and_nothing_else(doc):
    obj = letters.make(doc, "AB")
    assert [h.key for h in sizing.handles_for(obj)] == ["size", "height"]
    assert sizing.settings_for(obj) == ()
    assert not mirror.can_mirror(obj)                  # words read backwards: not offered


def test_an_edit_in_sketcher_is_left_alone(doc):
    import Part
    obj = letters.make(doc, "AB")
    obj.Base.addGeometry(Part.LineSegment(FreeCAD.Vector(0, -5, 0), FreeCAD.Vector(5, -5, 0)))
    doc.recompute()
    assert not letters.is_text(obj)
    assert sizing.handles_for(obj) == ()
    with pytest.raises(ValueError):
        letters.set_text(obj, "CD")


def test_the_shelf_puts_letters_on_the_floor(doc):
    obj = placement.create(doc, catalog.BY_KEY["Text"], at=(40, 10))
    assert letters.text_of(obj) == "ABC" and obj.Label == "ABC"
    b = bbox.tight(obj.Shape)
    assert b.ZMin == pytest.approx(0, abs=1e-6)
    assert b.Center.x == pytest.approx(40, abs=1e-6)
    copy = placement.duplicate(doc, obj)
    assert letters.text_of(copy) == "ABC" and copy.Base is not obj.Base


def test_letters_reopen_without_the_addon(doc, run_isolated, tmp_path):
    obj = letters.make(doc, "Go!")
    volume = obj.Shape.Volume
    path = tmp_path / "letters.FCStd"
    doc.saveAs(str(path))
    out = run_isolated(
        "import FreeCAD\n"
        "d = FreeCAD.openDocument(sys.argv[1])\n"
        "for o in d.Objects: o.touch()\n"
        "d.recompute()\n"
        "f = d.getObject(%r)\n"
        "print(f.State, f.Base.FullyConstrained, f.Shape.isValid(), round(f.Shape.Volume, 6))\n"
        % obj.Name,
        path,
    )
    state, fully, valid, vol = out.split()[-4:]
    assert (fully, valid) == ("True", "True") and "Invalid" not in state
    assert float(vol) == pytest.approx(volume)
