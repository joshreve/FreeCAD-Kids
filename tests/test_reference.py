"""Size references: real-size, see-through things to build beside, never printed."""
import pytest

from freecad.kids import bbox, build, catalog, placement, printing, reference, roles

#: Each kind's real size: its longest side, in mm, and how close it must be.
SIZES = {"Banana": (197, 5), "Apple": (80.4, 1), "Ruler": (310, 0.01), "Die": (16, 0.01),
         "ToyBrick": (31.8, 0.01), "Coin": (24.26, 0.01), "Card": (85.6, 0.01),
         "Battery": (50.5, 0.01)}


def test_every_kind_has_a_real_size():
    assert set(SIZES) == set(reference.BY_KEY)


@pytest.mark.parametrize("kind", reference.KINDS, ids=lambda k: k.key)
def test_each_kind_is_one_valid_solid_at_its_real_size(kind):
    shape = kind.build()
    assert shape.isValid() and len(shape.Solids) == 1
    box = bbox.local(shape)
    longest, tolerance = SIZES[kind.key]
    assert max(box.XLength, box.YLength, box.ZLength) == pytest.approx(longest, abs=tolerance)


def test_a_toy_brick_is_two_by_four_with_studs():
    box = bbox.local(reference.BY_KEY["ToyBrick"].build())
    assert (box.XLength, box.YLength, box.ZLength) == pytest.approx((31.8, 15.8, 11.3), abs=1e-6)


def test_coin_card_and_battery_have_their_standard_sizes():
    sizes = {k: bbox.local(reference.BY_KEY[k].build()) for k in ("Coin", "Card", "Battery")}
    coin, card, battery = sizes["Coin"], sizes["Card"], sizes["Battery"]
    assert (coin.XLength, coin.ZLength) == pytest.approx((24.26, 1.75), abs=1e-6)
    assert (card.XLength, card.YLength, card.ZLength) == pytest.approx(
        (85.60, 53.98, 0.76), abs=1e-6)
    assert (battery.XLength, battery.YLength, battery.ZLength) == pytest.approx(
        (50.5, 14.5, 14.5), abs=1e-6)


def test_a_reference_stands_on_the_floor_beside_the_model(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    ref = reference.make(doc, "Apple")
    assert reference.is_reference(ref) and reference.kind_of(ref).key == "Apple"
    assert ref.Label == "Size reference: Apple"
    r, b = bbox.tight(ref.Shape), bbox.tight(box.Shape)
    assert r.ZMin == pytest.approx(0, abs=1e-6)
    assert r.XMin > b.XMax                                  # beside it, not in it
    assert ref.getEditorMode(reference.PROP) == ["Hidden"]


def test_switching_keeps_where_it_stands(doc):
    ref = reference.make(doc, "Banana", at=(100, 40))
    reference.set_kind(ref, "Die")
    box = bbox.tight(ref.Shape)
    assert reference.kind_of(ref).key == "Die" and ref.Label == "Size reference: Die"
    assert (box.Center.x, box.Center.y, box.ZMin) == pytest.approx((100, 40, 0), abs=1e-6)
    assert reference.last_kind() == "Die"
    import FreeCAD
    FreeCAD.ParamGet(reference.PREFS).RemString("ReferenceKind")


def test_switching_is_one_undo_step(doc):
    doc.UndoMode = 1
    ref = reference.make(doc, "Banana")
    doc.recompute()
    build.switch_reference(ref, "Ruler")
    assert doc.UndoNames[0] == "Size reference: 30 cm ruler"
    doc.undo()
    doc.recompute()
    assert reference.kind_of(ref).key == "Banana"
    assert bbox.local(ref.Shape).XLength == pytest.approx(197, abs=5)


def test_a_reference_never_prints(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    reference.make(doc, "Banana")
    assert printing.printable(doc) == [box]


def test_a_reference_is_not_part_of_the_model(doc):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0))
    ball = placement.create(doc, catalog.BY_KEY["Ball"], at=(40, 0))
    ref = reference.make(doc, "Apple")
    assert build.duplicate([ref]) == []
    build.set_hole([ref], True)
    assert roles.ROLE_PROP not in ref.PropertiesList
    assert not build.can_mirror([ref])
    group = build.group([box, ball, ref])
    assert ref not in group.Shapes and ref.InList == []


def test_a_reference_reopens_without_the_addon(doc, run_isolated, tmp_path):
    ref = reference.make(doc, "Die")
    volume = ref.Shape.Volume
    path = tmp_path / "ref.FCStd"
    doc.saveAs(str(path))
    out = run_isolated(
        "import FreeCAD\n"
        "d = FreeCAD.openDocument(sys.argv[1])\n"
        "f = d.getObject(%r)\n"
        "print(f.TypeId, f.KidsReference, f.Shape.isValid(), round(f.Shape.Volume, 3))\n"
        % ref.Name,
        path,
    )
    assert out.split() == ["Part::Feature", "Die", "True", str(round(volume, 3))]
