"""Regular -> kids: a child must be able to do real work on a parent's file.

Kids mode cannot reshape a Pad - no child-facing gesture could mean that - but
it must compose with it, and neither side may break the other's history.
"""
import pytest
from fixtures import partdesign_bracket

from freecad.kids import roles, tiers


def test_scaffolding_is_hidden_from_the_child(doc):
    body, _ = partdesign_bracket(doc)

    counts = tiers.summary(doc)
    # One body + nine origin/datum objects + sketch + pad were created.
    assert counts[tiers.SCAFFOLDING] >= 9, counts

    shown = tiers.visible(doc)
    for obj in shown:
        assert tiers.classify(obj) != tiers.SCAFFOLDING
        assert obj.TypeId not in tiers.SCAFFOLDING_TYPES

    # No origin furniture, no sketches reach the child.
    names = {o.TypeId for o in shown}
    assert not names & set(tiers.SCAFFOLDING_TYPES)
    assert "Sketcher::SketchObject" not in names


def test_partdesign_body_is_a_foreign_solid_not_editable(doc):
    body, _ = partdesign_bracket(doc)

    assert tiers.classify(body) == tiers.FOREIGN
    # Composable, but never reshapeable.
    assert body not in tiers.editable(doc)
    assert body in tiers.visible(doc)


def test_child_can_cut_a_hole_through_a_parent_made_part(doc):
    """The collaboration story, end to end, from both sides."""
    import FreeCAD

    body, pad = partdesign_bracket(doc, length=8.0)
    original = body.Shape.Volume
    assert original == pytest.approx(8000.0)

    hole = doc.addObject("Part::Cylinder", "KidsHole")
    hole.Radius, hole.Height = 4, 30
    hole.Placement.Base = FreeCAD.Vector(20, 12, -5)
    roles.ensure_role(hole, roles.HOLE)

    cut = roles.group(doc, [body, hole], name="KidsGroup")

    assert cut.TypeId == "Part::Cut"
    assert cut.Shape.isValid()
    assert len(cut.Shape.Solids) == 1
    assert cut.Shape.Volume < original

    # The child keeps editing their hole.
    hole.Radius = 7
    doc.recompute()
    assert cut.Shape.isValid()
    smaller = cut.Shape.Volume
    assert smaller < original

    # And the parent then keeps editing their bracket. Neither history breaks.
    pad.Length = 20
    doc.recompute()
    assert cut.Shape.isValid(), "parent's edit invalidated the child's work"
    assert pad.State == ["Up-to-date"]
    assert cut.Shape.Volume > smaller


def test_a_file_with_no_solids_degrades_gracefully(doc):
    """TechDraw pages, analyses, 2D drawings: open, show nothing, do not crash."""
    doc.addObject("Sketcher::SketchObject", "LooseSketch")
    doc.recompute()

    assert tiers.editable(doc) == []
    # Must not raise.
    assert isinstance(tiers.summary(doc), dict)
