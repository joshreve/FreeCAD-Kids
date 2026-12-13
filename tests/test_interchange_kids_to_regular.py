"""Kids -> regular: a kids file must be a real file to a stranger's FreeCAD.

The addon is deliberately not importable in the reader process. If these pass,
a parent with stock FreeCAD and no addon installed can open and edit their
child's model.
"""
import pytest

from freecad.kids import doc as kdoc
from freecad.kids import roles

READER = r'''
import sys
import FreeCAD
d = FreeCAD.openDocument(sys.argv[1])
brick = d.Brick
print("TYPEID", brick.TypeId)
print("STATE", "|".join(brick.State))
print("ROLE", getattr(brick, "KidsRole", "<missing>"))
print("META", d.Meta.get("KidsLevel"), d.Meta.get("KidsMode"))
print("VOLUME", round(brick.Shape.Volume, 3))
# The decisive check: still parametric, not a frozen lump.
brick.Length = 20
d.recompute()
print("REPARAM", round(brick.Shape.Volume, 3), "|".join(brick.State))
'''


def test_kids_document_opens_as_native_parametric_objects(doc, run_isolated, tmp_path):
    brick = doc.addObject("Part::Box", "Brick")
    brick.Length = brick.Width = brick.Height = 10
    roles.ensure_role(brick, roles.HOLE)
    kdoc.set_level(doc, 2)
    doc.recompute()

    path = tmp_path / "kid.FCStd"
    doc.saveAs(str(path))

    out = dict(
        line.split(" ", 1) for line in run_isolated(READER, path).strip().splitlines()
    )

    # Still a native Part primitive, not a FeaturePython husk.
    assert out["TYPEID"] == "Part::Box"
    assert out["STATE"] == "Up-to-date"

    # Kids metadata rode along without needing addon code to interpret it.
    assert out["ROLE"] == "Hole"
    assert out["META"] == "2 shapes"
    assert float(out["VOLUME"]) == pytest.approx(1000.0)

    # And a stranger's FreeCAD can still drive the parameters.
    volume, state = out["REPARAM"].split(" ")
    assert float(volume) == pytest.approx(2000.0)
    assert state == "Up-to-date"


def test_group_compiles_to_an_ordinary_boolean_tree(doc):
    """Regular mode must see a normal boolean tree, not a kids-shaped device."""
    base = doc.addObject("Part::Box", "Base")
    base.Length = base.Width = base.Height = 20
    roles.ensure_role(base, roles.SOLID)

    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius, hole.Height = 4, 40
    hole.Placement.Base.z = -10
    roles.ensure_role(hole, roles.HOLE)

    result = roles.group(doc, [base, hole])

    assert result.TypeId == "Part::Cut"
    assert result.Shape.isValid()
    assert len(result.Shape.Solids) == 1
    assert result.Shape.Volume < base.Shape.Volume


def test_role_property_is_hidden_from_the_tree(doc):
    brick = doc.addObject("Part::Box", "Brick")
    roles.ensure_role(brick)
    # 2 == hidden. Structure belongs in the tree, not a child-facing property.
    assert brick.getEditorMode("KidsRole") == ["Hidden"] or \
        "Hidden" in brick.getEditorMode("KidsRole")


def test_clearing_level_leaves_geometry_intact(doc):
    brick = doc.addObject("Part::Box", "Brick")
    doc.recompute()
    kdoc.set_level(doc, 2)
    assert kdoc.level_of(doc) == 2

    kdoc.clear_level(doc)
    assert kdoc.level_of(doc) is None
    assert brick.Shape.isValid()
    assert brick.Shape.Volume > 0
