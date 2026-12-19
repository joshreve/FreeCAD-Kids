"""Blocks: cubes on a lattice, as a plain box or a fuse of boxes."""
import FreeCAD
import pytest

from freecad.kids import bbox, blocks, mirror, placement, roles, tiers

S = blocks.SIZE


def V(x, y, z):
    return FreeCAD.Vector(x, y, z)


def _down_at(x, y, height=200.0):
    """A ray straight down onto (x, y)."""
    return V(x, y, height), V(0, 0, -1)


def test_one_block_is_a_plain_box_on_the_floor(doc):
    one = blocks.start(doc, (2, -1, 0))
    assert one.TypeId == "Part::Box" and one.Label == "Block"
    assert blocks.cells(one) == {(0, 0, 0): one}
    b = bbox.tight(one.Shape)
    assert (b.XMin, b.YMin, b.ZMin, b.XMax) == pytest.approx((2 * S, -S, 0, 3 * S))
    assert roles.role_of(one) == roles.SOLID
    assert tiers.classify(one) == tiers.NATIVE


def test_a_second_block_makes_a_fuse_that_takes_over(doc):
    one = blocks.start(doc, (2, -1, 0))
    roles.ensure_role(one, roles.HOLE)
    build_ = blocks.add(one, (0, 0, 1))
    assert build_.TypeId == "Part::MultiFuse" and build_.Label == "Blocks"
    assert build_.Refine
    assert roles.role_of(build_) == roles.HOLE           # the role moved up
    assert roles.role_of(one) == roles.SOLID
    assert build_.Placement.Base == V(2 * S, -S, 0)      # and the Placement
    assert set(blocks.cells(build_)) == {(0, 0, 0), (0, 0, 1)}
    assert build_.Shape.Volume == pytest.approx(2 * S ** 3)
    assert len(build_.Shape.Faces) == 6                  # refined: one tall box
    assert tiers.visible(doc) == [build_]


def test_taking_blocks_away_ends_as_a_plain_box_where_it_was(doc):
    b = blocks.start(doc, (0, 0, 0))
    for cell in ((1, 0, 0), (1, 1, 0), (1, 1, 1)):
        b = blocks.add(b, cell)
    moved = b.Placement
    moved.Base = V(3.5, 7, 4)
    moved.Rotation = FreeCAD.Rotation(V(0, 0, 1), 30)
    b.Placement = moved
    doc.recompute()
    where = blocks.cube_placement(b.Placement, (1, 1, 1))
    for cell in ((0, 0, 0), (1, 0, 0), (1, 1, 0)):
        b = blocks.remove(b, cell)
    assert b.TypeId == "Part::Box"
    assert b.Placement.isSame(where, 1e-9)
    assert [o.Name for o in doc.Objects] == [b.Name]
    assert blocks.remove(b, (0, 0, 0)) is None
    assert doc.Objects == []


def test_refused_cells(doc):
    b = blocks.add(blocks.start(doc, (0, 0, 0)), (1, 0, 0))
    assert blocks.problem(b, (1, 0, 0)) == blocks.TAKEN
    assert blocks.problem(b, (0, 0, -1)) == blocks.UNDER
    assert blocks.problem(b, (0, 0, 1)) is None
    with pytest.raises(ValueError):
        blocks.add(b, (0, 0, -1))
    with pytest.raises(ValueError):
        blocks.start(doc, (0, 0, -1))


def test_what_counts_as_a_build(doc):
    b = blocks.add(blocks.start(doc, (0, 0, 0)), (0, 1, 0))
    assert blocks.is_blocks(b)
    other = doc.addObject("Part::Box", "Box")             # 10 mm: a block too
    assert blocks.is_blocks(other)
    other.Length = 20
    assert not blocks.is_blocks(other)
    child = blocks.cells(b)[(0, 1, 0)]
    child.Placement = FreeCAD.Placement(V(0, 5, 0), FreeCAD.Rotation())
    assert not blocks.is_blocks(b)                         # off the lattice


def test_a_ray_from_above_stacks_on_top(doc):
    b = blocks.add(blocks.start(doc, (0, 0, 0)), (1, 0, 0))
    t = blocks.target([b], *_down_at(15, 5), current=b)
    assert t.build is b and t.hit == (1, 0, 0) and t.add == (1, 0, 1) and t.reason is None


def test_a_ray_from_the_side_stacks_beside(doc):
    b = blocks.start(doc, (0, 0, 0))
    t = blocks.target([b], V(100, 5, 5), V(-1, 0, 0), current=b)
    assert t.hit == (0, 0, 0) and t.add == (1, 0, 0)
    t = blocks.target([b], V(5, -100, 5), V(0, 1, 0), current=b)
    assert t.add == (0, -1, 0)


def test_a_ray_from_below_is_refused(doc):
    b = blocks.start(doc, (0, 0, 0))
    t = blocks.target([b], V(5, 5, -50), V(0, 0, 1), current=b)
    assert t.hit == (0, 0, 0) and t.reason == blocks.UNDER


def test_a_slanted_ray_meets_the_nearest_block(doc):
    b = blocks.start(doc, (0, 0, 0))
    for cell in ((1, 0, 0), (2, 0, 0), (2, 0, 1)):
        b = blocks.add(b, cell)
    d = V(1, 0, -1).normalize()
    t = blocks.target([b], V(-35, 5, 70), d, current=b)  # meets the tall end's side
    assert t.hit == (2, 0, 1) and t.add == (1, 0, 1)


def test_the_floor_joins_a_touching_build_or_starts_a_new_one(doc):
    b = blocks.start(doc, (0, 0, 0))
    t = blocks.target([b], *_down_at(15, 5), current=b)
    assert t.build is b and t.add == (1, 0, 0) and t.hit is None
    t = blocks.target([b], *_down_at(45, 5), current=b)
    assert t.build is None and t.add == (4, 0, 0)
    t = blocks.target([b], *_down_at(-3, -3), current=None)
    assert t.build is None and t.add == (-1, -1, 0)
    assert blocks.target([b], V(0, 0, 10), V(0, 0, 1)) is None   # looking at the sky


def test_a_turned_build_stacks_square_to_itself(doc):
    b = blocks.add(blocks.start(doc, (0, 0, 0)), (1, 0, 0))
    p = b.Placement
    p.Rotation = FreeCAD.Rotation(V(0, 0, 1), 90)
    b.Placement = p
    doc.recompute()
    # Turned 90 about z: local +x is world +y. A ray from +y hits the far end.
    t = blocks.target([b], V(-5, 100, 5), V(0, -1, 0), current=b)
    assert t.hit == (1, 0, 0) and t.add == (2, 0, 0)
    b = blocks.add(b, t.add)
    assert bbox.tight(b.Shape).YMax == pytest.approx(3 * S)


def test_builds_work_with_the_rest_of_kids_mode(doc):
    b = blocks.add(blocks.start(doc, (0, 0, 0)), (1, 0, 1))      # an L standing up
    b = blocks.add(b, (1, 0, 0))
    copy = placement.duplicate(doc, b)
    assert blocks.is_blocks(copy) and set(blocks.cells(copy)) == set(blocks.cells(b))
    mirror.mirror([b], "x")
    doc.recompute()
    assert blocks.is_blocks(b)                         # mirrored by Placement only
    assert b.Shape.Volume == pytest.approx(3 * S ** 3)
    assert placement.on_floor(b)
    assert bbox.tight(b.Shape).XMin == pytest.approx(0)       # flipped in place


def test_a_build_reopens_without_the_addon(doc, run_isolated, tmp_path):
    b = blocks.start(doc, (0, 0, 0))
    for cell in ((1, 0, 0), (1, 0, 1)):
        b = blocks.add(b, cell)
    volume = b.Shape.Volume
    path = tmp_path / "blocks.FCStd"
    doc.saveAs(str(path))
    out = run_isolated(
        "import FreeCAD\n"
        "d = FreeCAD.openDocument(sys.argv[1])\n"
        "d.recompute()\n"
        "f = d.getObject(%r)\n"
        "print(f.TypeId, len(f.Shapes), f.Shape.isValid(), round(f.Shape.Volume, 6))\n" % b.Name,
        path,
    )
    kind, count, valid, vol = out.split()[-4:]
    assert (kind, count, valid) == ("Part::MultiFuse", "3", "True")
    assert float(vol) == pytest.approx(volume)


def test_the_floor_joins_any_touching_build(doc):
    a = blocks.start(doc, (0, 0, 0))
    far = blocks.start(doc, (5, 0, 0))
    t = blocks.target([a, far], *_down_at(5, -5), current=far)
    assert t.build is a and t.add == (0, -1, 0)
    t = blocks.target([a, far], *_down_at(5, -5), current=None)
    assert t.build is a
