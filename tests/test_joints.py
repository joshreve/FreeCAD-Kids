"""Level 4, Build: joining shapes with stock Assembly joints (freecad.kids.joints)."""
import FreeCAD
import pytest

from freecad.kids import joints, roles, tiers

V = FreeCAD.Vector
UP, DOWN = V(0, 0, 1), V(0, 0, -1)


def box(doc, name, size=(10, 10, 10), at=(0, 0, 0), turn=0):
    b = doc.addObject("Part::Box", name)
    b.Length, b.Width, b.Height = size
    b.Placement = FreeCAD.Placement(V(*at), FreeCAD.Rotation(turn, 0, 0))
    doc.recompute()
    return b


def face(obj, normal):
    """The face of obj whose outward normal (world) is ``normal``."""
    for i, f in enumerate(obj.Shape.Faces, 1):
        if f.normalAt(0, 0).isEqual(normal, 1e-6):
            return "Face%d" % i
    raise AssertionError("no face facing %s" % normal)


def stick_on_top(a, b, kind=joints.STICK, **kw):
    return joints.join(a, face(a, UP), b, face(b, DOWN), kind, **kw)


def solved(doc):
    asm = doc.getObject("Assembly")
    return asm.solve() == 0 and all(o.isValid() for o in doc.Objects)


def centre(obj):
    return obj.Shape.BoundBox.Center


# --- joining ----------------------------------------------------------------

def test_stick_puts_the_second_shape_face_to_face_on_the_first(doc):
    base = box(doc, "Base", (40, 20, 5))
    lid = box(doc, "Lid", at=(100, 50, 0), turn=30)
    joint = stick_on_top(base, lid)

    assert joint.JointType == "Fixed" and joint.Name.startswith("Fixed")
    assert lid.Shape.BoundBox.ZMin == pytest.approx(5.0, abs=1e-6)
    # Face centre on face centre.
    assert (centre(lid).x, centre(lid).y) == pytest.approx((20, 10), abs=1e-6)
    assert base.Placement.Base == V(0, 0, 0)          # the first one stays put
    assert solved(doc)


def test_each_kind_is_its_stock_joint(doc):
    base = box(doc, "Base", (100, 100, 5))
    made = {}
    for i, kind in enumerate(joints.KINDS):
        top = box(doc, kind, at=(200 + 20 * i, 0, 0))
        made[kind] = stick_on_top(base, top, kind)
    assert {k: j.JointType for k, j in made.items()} == {
        "Stick": "Fixed", "Hinge": "Revolute", "Slide": "Slider", "Ball": "Ball"}
    assert {joints.kind_of(j) for j in made.values()} == set(joints.KINDS)


def test_the_file_is_an_ordinary_assembly(doc):
    base = box(doc, "Base")
    lid = box(doc, "Lid", at=(30, 0, 0))
    stick_on_top(base, lid)
    asm = doc.getObject("Assembly")
    assert asm.TypeId == "Assembly::AssemblyObject"
    group = joints.joint_group(asm)
    assert group.TypeId == "Assembly::JointGroup" and group.Name == "Joints"
    assert {o.Name for o in joints.parts(asm)} == {"Base", "Lid"}
    assert sorted(type(o.Proxy).__name__ for o in group.Group) == ["GroundedJoint", "Joint"]
    # The kids mark is hidden, like KidsRole.
    assert asm.getEditorMode(joints.KIDS_PROP) == ["Hidden"]
    # The child sees the two shapes, never the assembly or its joints.
    assert {o.Name for o in tiers.visible(doc)} == {"Base", "Lid"}
    assert all(tiers.classify(o) == tiers.SCAFFOLDING for o in [asm, group, *group.Group])


def test_a_hinged_part_turns_and_stays_turned(doc):
    base = box(doc, "Base", (40, 40, 5))
    wheel = doc.addObject("Part::Cylinder", "Wheel")
    wheel.Radius, wheel.Height = 8, 3
    wheel.Placement.Base = V(80, 0, 0)
    doc.recompute()
    joints.join(base, face(base, UP), wheel, face(wheel, DOWN), joints.HINGE)
    asm = doc.getObject("Assembly")
    axis_point = V(20, 20, 5)
    turn = FreeCAD.Placement(V(), FreeCAD.Rotation(UP, 35), axis_point)
    wheel.Placement = turn.multiply(wheel.Placement)
    assert asm.solve() == 0
    assert wheel.Placement.Rotation.Angle == pytest.approx(35 * 3.141592653589793 / 180, abs=1e-6)
    # Lifting it off is undone by the solver.
    wheel.Placement.Base = wheel.Placement.Base + V(0, 0, 7)
    assert asm.solve() == 0
    assert wheel.Shape.BoundBox.ZMin == pytest.approx(5.0, abs=1e-6)


@pytest.mark.parametrize("direction", [(1, 0, 0), (0, 1, 0), (1, 1, 0)])
def test_a_slide_slides_along_its_direction_only(doc, direction):
    track = box(doc, "Track", (80, 80, 5), at=(3, 4, 0), turn=20)
    car = box(doc, "Car", (10, 8, 6), at=(150, 60, 0))
    stick_on_top(track, car, joints.SLIDE, direction=direction)
    asm = doc.getObject("Assembly")
    d = V(*direction).normalize()
    across = UP.cross(d)
    start = car.Placement.Base
    car.Placement.Base = start + d * 9 + across * 5 + UP * 4
    assert asm.solve() == 0
    moved = car.Placement.Base - start
    assert (moved.dot(d), moved.dot(across), moved.z) == pytest.approx((9, 0, 0), abs=1e-6)
    assert car.Shape.BoundBox.ZMin == pytest.approx(5.0, abs=1e-6)


def test_a_ball_turns_any_way_about_its_centre(doc):
    base = box(doc, "Base", (40, 40, 5))
    arm = box(doc, "Arm", (4, 4, 20), at=(80, 0, 0))
    stick_on_top(base, arm, joints.BALL)
    asm = doc.getObject("Assembly")
    pivot = V(20, 20, 5)
    tilt = FreeCAD.Placement(V(), FreeCAD.Rotation(V(1, 1, 0), 30), pivot)
    arm.Placement = tilt.multiply(arm.Placement)
    expected = arm.Placement.copy()
    assert asm.solve() == 0
    assert arm.Placement.isSame(expected, 1e-6)
    arm.Placement.Base = arm.Placement.Base + V(5, 0, 0)    # pulled off: back in its socket
    assert asm.solve() == 0
    assert arm.Placement.multVec(V(2, 2, 0)).isEqual(pivot, 1e-6)


def test_the_faces_picked_always_touch(doc):
    """Assembly lines up the faces' own frames; facing the same way would sink
    the second shape into the first. Picking a cylinder's top puts it on upside down."""
    base = box(doc, "Base", (40, 40, 5))
    wheel = doc.addObject("Part::Cylinder", "Wheel")
    wheel.Radius, wheel.Height = 8, 3
    wheel.Placement.Base = V(80, 0, 0)
    doc.recompute()
    top = face(wheel, UP)
    joints.join(base, face(base, UP), wheel, top, joints.HINGE)
    assert wheel.Shape.BoundBox.ZMin == pytest.approx(5.0, abs=1e-6)
    assert wheel.Shape.getElement(top).CenterOfMass.z == pytest.approx(5.0, abs=1e-6)
    side = box(doc, "Side", at=(-80, 0, 0))
    joints.join(base, face(base, V(1, 0, 0)), side, face(side, V(1, 0, 0)))
    assert side.Shape.BoundBox.XMin == pytest.approx(40.0, abs=1e-6)
    assert solved(doc)


# --- clusters, pieces and grounds --------------------------------------------

def _names(objs):
    return {o.Name for o in objs}


def test_clusters_pieces_and_one_ground_each(doc):
    car = box(doc, "Car", (40, 20, 5))
    roof = box(doc, "Roof", (20, 20, 5), at=(100, 0, 0))
    flag = box(doc, "Flag", (2, 2, 10), at=(200, 0, 0))
    stick_on_top(car, roof)
    stick_on_top(roof, flag, joints.HINGE)
    assert _names(joints.cluster(car)) == {"Car", "Roof", "Flag"}
    assert _names(joints.piece(car)) == {"Car", "Roof"}
    assert _names(joints.piece(flag)) == {"Flag"}
    grounds = [o for o in doc.Objects if joints.is_ground(o)]
    assert [g.ObjectToGround.Name for g in grounds] == ["Car"]
    assert solved(doc)


def test_joining_two_clusters_moves_the_second_whole_and_keeps_one_ground(doc):
    a = box(doc, "A", (40, 40, 5))
    b = box(doc, "B", at=(100, 0, 0))
    c = box(doc, "C", (30, 30, 5), at=(-100, 0, 0))
    d = box(doc, "D", at=(-100, 100, 0))
    stick_on_top(a, b)
    stick_on_top(c, d)
    gap = d.Placement.Base - c.Placement.Base
    joints.join(b, face(b, UP), c, face(c, DOWN))      # C (and D with it) onto B
    assert c.Shape.BoundBox.ZMin == pytest.approx(15.0, abs=1e-6)
    assert (d.Placement.Base - c.Placement.Base).isEqual(gap, 1e-6)
    assert [g.ObjectToGround.Name for g in doc.Objects if joints.is_ground(g)] == ["A"]
    assert solved(doc)


@pytest.mark.parametrize("case", ["same", "hole", "joined", "kind"])
def test_refusals_say_why(doc, case):
    a = box(doc, "A")
    b = box(doc, "B", at=(30, 0, 0))
    kind = joints.STICK
    if case == "same":
        b = a
    elif case == "hole":
        roles.ensure_role(b, roles.HOLE)
    elif case == "joined":
        stick_on_top(a, b)
    else:
        kind = "Glue"
    before = len(doc.Objects)
    with pytest.raises(joints.JoinError) as why:
        joints.join(a, "Face6", b, "Face5", kind)
    assert str(why.value)[0].isupper() and str(why.value).endswith(".")
    assert len(doc.Objects) == before


# --- taking joints away -------------------------------------------------------

def test_the_last_unjoin_dissolves_the_assembly(doc):
    base = box(doc, "Base", (40, 20, 5))
    lid = box(doc, "Lid", at=(100, 50, 0))
    before = _names(doc.Objects)
    joint = stick_on_top(base, lid)
    where = lid.Placement.copy()
    joints.unjoin(joint)
    assert _names(doc.Objects) == before               # nothing left behind
    assert lid.Placement.isSame(where, 1e-9)           # stays where it was joined
    assert all(not o.InList for o in (base, lid))


def test_unjoining_the_middle_splits_into_grounded_clusters(doc):
    a = box(doc, "A", (40, 40, 5))
    b = box(doc, "B", at=(100, 0, 0))
    c = box(doc, "C", at=(200, 0, 0))
    stick_on_top(a, b)
    middle = stick_on_top(b, c, joints.HINGE)
    joints.join(c, face(c, V(1, 0, 0)), box(doc, "D", at=(300, 0, 0)), "Face1")
    joints.unjoin(middle)
    assert _names(joints.cluster(a)) == {"A", "B"}
    assert _names(joints.cluster(c)) == {"C", "D"}
    grounded = sorted(g.ObjectToGround.Name for g in doc.Objects if joints.is_ground(g))
    assert len(grounded) == 2 and "A" in grounded and grounded[1] in ("C", "D")
    assert solved(doc)


def test_a_lone_shape_leaves_the_assembly(doc):
    a = box(doc, "A", (40, 40, 5))
    b = box(doc, "B", at=(100, 0, 0))
    c = box(doc, "C", at=(200, 0, 0))
    stick_on_top(a, b)
    last = joints.join(b, face(b, UP), c, face(c, DOWN))
    joints.unjoin(last)
    asm = doc.getObject("Assembly")
    assert _names(joints.parts(asm)) == {"A", "B"}
    assert not c.InList and not joints.grounds_of(c)


def test_forget_takes_every_joint_of_a_shape(doc):
    a = box(doc, "A", (40, 40, 5))
    b = box(doc, "B", at=(100, 0, 0))
    stick_on_top(a, b)
    assert joints.forget(b) == 1
    assert doc.getObject("Assembly") is None
    doc.removeObject("B")                              # now safe to delete
    doc.recompute()
    assert all(o.isValid() for o in doc.Objects)


# --- groups, undo --------------------------------------------------------------

def test_a_group_joins_whole_and_its_operands_stay_inside_it(doc):
    base = box(doc, "Base", (40, 40, 5))
    x = box(doc, "X")
    y = box(doc, "Y", at=(5, 0, 0))
    fused = roles.group(doc, [x, y])
    fused.Placement.Base = V(80, 80, 0)
    doc.recompute()
    stick_on_top(base, fused)
    asm = doc.getObject("Assembly")
    assert _names(joints.parts(asm)) == {"Base", fused.Name}
    assert (x.Placement.Base, y.Placement.Base) == (V(0, 0, 0), V(5, 0, 0))
    assert fused.Shape.BoundBox.ZMin == pytest.approx(5.0, abs=1e-6)
    assert fused.Shape.Volume == pytest.approx(1500.0)
    assert {o.Name for o in tiers.visible(doc)} == {"Base", fused.Name}
    joints.forget(fused)
    assert doc.getObject("Assembly") is None
    assert all(not any(p.TypeId == joints.ASSEMBLY_TYPE for p in o.InList) for o in (x, y, fused))


def test_one_undo_step_takes_a_join_back(doc):
    doc.UndoMode = 1
    base = box(doc, "Base", (40, 20, 5))
    lid = box(doc, "Lid", at=(100, 50, 0), turn=30)
    before, where = _names(doc.Objects), lid.Placement.copy()
    doc.openTransaction("Stick")
    stick_on_top(base, lid)
    doc.commitTransaction()
    doc.undo()
    doc.recompute()
    assert _names(doc.Objects) == before
    assert lid.Placement.isSame(where, 1e-9)
    doc.redo()
    doc.recompute()
    assert lid.Shape.BoundBox.ZMin == pytest.approx(5.0, abs=1e-6)
    assert solved(doc)


# --- the contract: a stranger's FreeCAD -----------------------------------------

READER = r'''
import sys
import FreeCAD
d = FreeCAD.openDocument(sys.argv[1])
asm = d.getObject("Assembly")
print("KIDS", "freecad.kids" in sys.modules)
print("TYPE", asm.TypeId)
print("PROXIES", ",".join(sorted(type(o.Proxy).__name__ for o in d.Joints.Group)))
print("TYPES", ",".join(sorted(o.JointType for o in d.Joints.Group if hasattr(o, "JointType"))))
d.Wheel.Placement.Base = d.Wheel.Placement.Base + FreeCAD.Vector(0, 0, 9)
print("SOLVE", asm.solve())
d.recompute()
print("ZMIN", round(d.Wheel.Shape.BoundBox.ZMin, 6))
print("VALID", all(o.isValid() for o in d.Objects))
'''


def test_a_joined_file_is_a_working_assembly_without_kids(doc, run_isolated, tmp_path):
    base = box(doc, "Base", (40, 40, 5))
    lid = box(doc, "Lid", at=(100, 0, 0))
    wheel = doc.addObject("Part::Cylinder", "Wheel")
    wheel.Radius, wheel.Height = 8, 3
    wheel.Placement.Base = V(-80, 0, 0)
    doc.recompute()
    stick_on_top(base, lid)
    joints.join(base, face(base, V(0, -1, 0)), wheel, "Face3", joints.HINGE)
    path = tmp_path / "joined.FCStd"
    doc.saveAs(str(path))
    zmin = round(wheel.Shape.BoundBox.ZMin, 6)

    out = dict(line.split(" ", 1) for line in run_isolated(READER, path).strip().splitlines())
    assert out["KIDS"] == "False"
    assert out["TYPE"] == "Assembly::AssemblyObject"
    assert out["PROXIES"] == "GroundedJoint,Joint,Joint"
    assert out["TYPES"] == "Fixed,Revolute"
    assert out["SOLVE"] == "0"                         # the hinge pulls it back
    assert float(out["ZMIN"]) == pytest.approx(zmin, abs=1e-6)
    assert out["VALID"] == "True"


# --- joining from the action bar (build, joinpick) ---------------------------

def test_join_from_the_bar_is_one_undo_step_and_a_refusal_changes_nothing(doc):
    from freecad.kids import build
    doc.UndoMode = 1
    a, b = box(doc, "A"), box(doc, "B", at=(30, 0, 0))
    hole = box(doc, "H", at=(60, 0, 0))
    roles.ensure_role(hole, roles.HOLE)
    before = len(doc.Objects)
    with pytest.raises(joints.JoinError, match="hole"):
        build.join(hole, face(hole, DOWN), a, face(a, UP), joints.STICK)
    assert len(doc.Objects) == before and joints.kids_assembly(doc) is None
    assert build.can_join(a) and not build.can_join(hole)
    build.join(b, face(b, DOWN), a, face(a, UP), joints.HINGE)
    assert centre(b).z == pytest.approx(15.0) and build.can_unjoin([b])
    assert doc.UndoNames[0] == "Join"
    build.unjoin([b])
    assert doc.UndoNames[0] == "Unjoin" and joints.kids_assembly(doc) is None
    assert centre(b).z == pytest.approx(15.0) and not build.can_unjoin([a, b])
    doc.undo()
    assert len(joints.joints(doc)) == 1


def test_the_picker_reads_elements_and_straight_edges(doc):
    from freecad.kids import joinpick
    assert joinpick.element_kind("Face12") == "Face"
    assert joinpick.element_kind("Edge3") == "Edge"
    assert joinpick.element_kind("Vertex1") == "Vertex"
    assert joinpick.element_kind("") is None and joinpick.element_kind("Faces") is None
    b = box(doc, "A", size=(20, 10, 5))
    directions = {joinpick.straight_direction(b, "Edge%d" % i)
                  for i in range(1, len(b.Shape.Edges) + 1)}
    assert {tuple(round(abs(c)) for c in d) for d in directions} == {
        (1, 0, 0), (0, 1, 0), (0, 0, 1)}
    cyl = doc.addObject("Part::Cylinder", "C")
    doc.recompute()
    curved = [i for i, e in enumerate(cyl.Shape.Edges, 1) if e.Curve.TypeId == "Part::GeomCircle"]
    assert joinpick.straight_direction(cyl, "Edge%d" % curved[0]) is None


def test_the_picker_only_offers_shapes(doc):
    from freecad.kids import joinpick
    a, b = box(doc, "A"), box(doc, "B", at=(30, 0, 0))
    stick_on_top(a, b)
    assert joinpick.shape_at(doc, {"Object": "A", "Component": "Face1"}) is a
    assert joinpick.shape_at(doc, None) is None
    assert joinpick.shape_at(doc, {"Object": "Assembly"}) is None
    ground = next(o for o in doc.Objects if joints.is_ground(o))
    assert joinpick.shape_at(doc, {"Object": ground.Name}) is None
    assert joinpick.shape_at(doc, {"Object": joints.joints(doc)[0].Name}) is None


class _View:
    def __init__(self, hits):
        self.hits = hits

    def getObjectsInfo(self, at):  # noqa: N802 (FreeCAD API)
        return self.hits


def test_the_picker_looks_past_an_edge_to_the_side_behind_it(doc):
    from freecad.kids import joinpick
    a, b = box(doc, "A"), box(doc, "B", at=(30, 0, 0))
    stick_on_top(a, b)
    FreeCAD.setActiveDocument(doc.Name)
    ground = next(o for o in doc.Objects if joints.is_ground(o)).Name
    hit = [{"Object": ground}, {"Object": "B", "Component": "Edge3"},
           {"Object": "B", "Component": "Face2"}, {"Object": "A", "Component": "Face6"}]
    def got(hits, element):
        obj, info = joinpick.pick(_View(hits), (5, 5), element)
        return obj.Name, info["Component"]
    assert got(hit, "Face") == ("B", "Face2")          # past the padlock and the edge
    assert got(hit, "Edge") == ("B", "Edge3")
    assert got(hit, None) == ("B", "Edge3")            # what is nearest
    # Never through to a shape behind: the child clicked B's edge.
    assert got([hit[1], hit[3]], "Face") == ("B", "Edge3")
    assert joinpick.pick(_View([{"Object": ground}]), (5, 5), "Face") == (None, None)


# --- moving (A6c) --------------------------------------------------------------

def _door(doc, kind=joints.HINGE):
    """A base, a block jointed on its top, a cap stuck to the block's side."""
    a = box(doc, "Base", size=(40, 40, 10))
    b = box(doc, "Door", size=(10, 10, 20), at=(60, 0, 0))
    c = box(doc, "Cap", size=(4, 4, 4), at=(90, 0, 0))
    stick_on_top(a, b, kind)
    side = V(1, 0, 0)
    joints.join(b, face(b, side), c, face(c, -side), joints.STICK)
    return a, b, c


def test_move_may_take_the_grounded_part_and_gives_the_lock_back(doc):
    a, b, _c = _door(doc)
    assert joints.ground_of(b) == a
    locked = "ReadOnly" in a.getPropertyStatus("Placement")   # 26.3 locks it; 1.1 does not
    lock = joints.unlock(a)
    assert "ReadOnly" not in a.getPropertyStatus("Placement")
    lock()
    assert ("ReadOnly" in a.getPropertyStatus("Placement")) == locked
    lock = joints.unlock(a)
    joints.unjoin(joints.joints_of(a)[0])                  # no longer grounded: stays free
    lock()
    assert "ReadOnly" not in a.getPropertyStatus("Placement")


def test_a_drag_moves_the_nearest_joint_that_can_move(doc):
    a, b, c = _door(doc)
    d = joints.drive(b)
    assert d.kind == joints.HINGE and d.anchor == a and d.mover == b
    assert {p.Name for p in d.parts} == {"Door", "Cap"}
    stuck = joints.drive(c)                     # the cap is stuck: it turns the door
    assert stuck.joint == d.joint and stuck.mover == b
    assert joints.drive(a) is None              # the grounded part stays still
    lone = box(doc, "Lone", at=(-50, 0, 0))
    assert joints.drive(lone) is None


def test_stuck_all_the_way_down_does_not_drag(doc):
    a, b, _c = _door(doc, joints.STICK)
    assert joints.drive(b) is None


def test_a_hinge_turns_its_side_round_the_axis(doc):
    a, b, c = _door(doc)
    m = joints.Motion(joints.drive(b))
    origin, axis = m.drive.axis()
    assert abs(axis.z) == pytest.approx(1.0)
    before_b, before_c = centre(b), centre(c)
    assert m.turn(90)
    turned = FreeCAD.Rotation(axis, 90)
    for obj, was in ((b, before_b), (c, before_c)):
        want = origin + turned.multVec(was - origin)
        assert centre(obj).isEqual(want, 1e-4), (obj.Name, centre(obj), want)
    assert centre(b).isEqual(before_b, 1e-4)    # it turns about its own middle
    assert solved(doc) and centre(a).isEqual(V(20, 20, 5), 1e-6)
    m.turn(0)                                   # measured from the start
    assert centre(c).isEqual(before_c, 1e-4)


def test_a_slide_moves_along_its_line_only(doc):
    a = box(doc, "Track", size=(60, 10, 4))
    car = box(doc, "Car", size=(8, 8, 6), at=(0, 30, 0))
    stick_on_top(a, car, joints.SLIDE, direction=(1, 0, 0))
    m = joints.Motion(joints.drive(car))
    before = centre(car)
    assert m.slide(12)
    moved = centre(car) - before
    assert abs(moved.x) == pytest.approx(12, abs=1e-4)
    assert moved.y == pytest.approx(0, abs=1e-4) and moved.z == pytest.approx(0, abs=1e-4)
    assert solved(doc)


def test_a_hinge_says_how_far_it_has_turned_and_turns_to_a_number(doc):
    a, b, c = _door(doc)
    d = joints.drive(b)
    assert d.position() == pytest.approx(0, abs=1e-6)       # as joined
    origin, axis = d.axis()
    cap = centre(c)
    assert joints.Motion(d).turn(30)
    assert d.position() == pytest.approx(30, abs=1e-4)
    for want in (90, -45, 180, 0):
        assert joints.set_position(d, want)
        got = d.position()
        assert got == pytest.approx(want, abs=1e-4) or abs(abs(got) - 180) < 1e-4
    assert centre(c).isEqual(cap, 1e-4)                     # back where it was joined
    assert joints.set_position(d, 270)                     # the same as -90
    assert d.position() == pytest.approx(-90, abs=1e-4)
    assert solved(doc)


def test_a_slide_says_how_far_it_has_slid_and_slides_to_a_number(doc):
    a = box(doc, "Track", size=(60, 10, 4))
    car = box(doc, "Car", size=(8, 8, 6), at=(0, 30, 0))
    stick_on_top(a, car, joints.SLIDE, direction=(1, 0, 0))
    d = joints.drive(car)
    assert d.position() == pytest.approx(0, abs=1e-6)
    start = centre(car)
    assert joints.set_position(d, 15)
    assert d.position() == pytest.approx(15, abs=1e-4)
    assert (centre(car) - start).Length == pytest.approx(15, abs=1e-4)
    assert joints.set_position(d, -5)
    assert d.position() == pytest.approx(-5, abs=1e-4)
    assert solved(doc)


def test_a_ball_has_no_one_number(doc):
    a = box(doc, "Base", size=(20, 20, 10))
    arm = box(doc, "Arm", size=(4, 4, 20), at=(40, 0, 0))
    stick_on_top(a, arm, joints.BALL)
    d = joints.drive(arm)
    assert d.position() is None and not joints.set_position(d, 10)


def test_the_car_lesson_wheel_starts_at_nought(doc):
    from freecad.kids import lessons
    _car, wheels = lessons.build_car(doc, 4)
    assert joints.drive(wheels[0]).position() == pytest.approx(0, abs=1e-6)


def test_a_ball_tilts_about_its_centre(doc):
    a = box(doc, "Base", size=(20, 20, 10))
    arm = box(doc, "Arm", size=(4, 4, 20), at=(40, 0, 0))
    stick_on_top(a, arm, joints.BALL)
    m = joints.Motion(joints.drive(arm))
    origin, _axis = m.drive.axis()
    before = centre(arm)
    assert m.tilt(FreeCAD.Rotation(V(1, 0, 0), 30))
    after = centre(arm)
    assert (after - origin).Length == pytest.approx((before - origin).Length, abs=1e-4)
    assert not after.isEqual(before, 1e-3) and solved(doc)


def test_moving_the_toy_takes_every_joined_part(doc):
    a, b, c = _door(doc)
    joints.Motion(joints.drive(b)).turn(45)
    starts = {o.Name: centre(o) for o in (a, b, c)}
    delta = FreeCAD.Placement(V(5, -3, 0), FreeCAD.Rotation())
    b.Placement = delta.multiply(b.Placement)
    moved = joints.move_together(b, delta)
    assert {o.Name for o in moved} == {"Base", "Cap"}
    for o in (a, b, c):
        assert centre(o).isEqual(starts[o.Name] + V(5, -3, 0), 1e-4)
    assert solved(doc)


def test_a_drag_is_one_undo_step(doc):
    doc.UndoMode = 1
    a, b, c = _door(doc)
    before = centre(c)
    doc.openTransaction("Turn")
    m = joints.Motion(joints.drive(b))
    for deg in (10, 20, 30, 60):
        m.turn(deg)
    doc.commitTransaction()
    assert not centre(c).isEqual(before, 1e-3)
    doc.undo()
    assert centre(c).isEqual(before, 1e-4)


# --- other tools with joined shapes (A6d) ---------------------------------------

def test_making_a_joined_shape_a_hole_drops_its_joints_in_one_step(doc):
    from freecad.kids import build
    doc.UndoMode = 1
    a, b, c = _door(doc)
    build.set_hole([c], True)
    assert not joints.is_joined(c) and joints.is_joined(b)
    assert joints.assembly_of(c) is None and doc.UndoNames[0] == "Hole"
    doc.undo()
    assert joints.is_joined(c) and len(joints.joints(doc)) == 2


def test_grouping_joined_shapes_drops_their_joints(doc):
    from freecad.kids import build
    doc.UndoMode = 1
    a, b, c = _door(doc)
    g = build.group([b, c])
    assert joints.joints(doc) == [] and joints.kids_assembly(doc) is None
    assert joints.assembly_of(g) is None and g.Shape.isValid()
    doc.undo()
    assert len(joints.joints(doc)) == 2 and solved(doc)


def test_ungrouping_a_joined_group_drops_its_joints(doc):
    from freecad.kids import build
    a = box(doc, "Base", size=(40, 40, 10))
    g = build.group([box(doc, "P", at=(60, 0, 0)), box(doc, "Q", at=(65, 0, 5))])
    stick_on_top(a, g, joints.HINGE)
    parts = build.ungroup([g])
    assert len(parts) == 2 and joints.joints(doc) == []
    assert joints.kids_assembly(doc) is None
    assert all(joints.assembly_of(p) is None for p in parts)


def test_deleting_a_joined_shape_tidies_in_the_same_undo_step(doc):
    doc.UndoMode = 1
    keeper = joints.Keeper().start()
    try:
        a, b, c = _door(doc)
        before = _names(doc.Objects)
        doc.openTransaction("Delete")
        doc.removeObject(c.Name)              # a leaf: the hinge stays
        doc.commitTransaction()
        assert [joints.kind_of(j) for j in joints.joints(doc)] == [joints.HINGE]
        assert solved(doc) and doc.UndoNames[0] == "Delete"
        doc.openTransaction("Delete")
        doc.removeObject(b.Name)              # the middle: nothing is joined now
        doc.commitTransaction()
        assert joints.joints(doc) == [] and joints.kids_assembly(doc) is None
        assert joints.assembly_of(a) is None and not joints.grounds_of(a)
        doc.undo()
        doc.undo()
        assert _names(doc.Objects) == before and len(joints.joints(doc)) == 2 and solved(doc)
    finally:
        keeper.stop()


def test_resizing_keeps_the_joint_and_the_parts_fit_again(doc):
    a, b, c = _door(doc)
    a.Height = 30
    doc.recompute()
    assert centre(b).z == pytest.approx(40.0, abs=1e-4)      # still on top
    assert centre(c).z == pytest.approx(40.0, abs=1e-4) and solved(doc)


def test_drop_takes_the_whole_toy_down(doc):
    from freecad.kids import build, placement
    a, b, c = _door(doc)
    assert not build.can_drop([b])          # the door is up, but the toy stands
    up = FreeCAD.Placement(V(0, 0, 15), FreeCAD.Rotation())
    a.Placement = up.multiply(a.Placement)
    joints.move_together(a, up)
    assert build.can_drop([b])
    build.drop([b])
    assert placement.on_floor(a) and centre(b).z == pytest.approx(20.0, abs=1e-4)
    assert solved(doc)


def test_align_moves_a_joined_shape_with_its_toy(doc):
    from freecad.kids import build
    a, b, c = _door(doc)
    lone = box(doc, "Lone", at=(0, 80, 0))
    offsets = {o.Name: centre(o) - centre(b) for o in (a, c)}
    build.line_up([b, lone], "x", "max")
    assert b.Shape.BoundBox.XMax == pytest.approx(lone.Shape.BoundBox.XMax, abs=1e-4)
    for o in (a, c):
        assert (centre(o) - centre(b)).isEqual(offsets[o.Name], 1e-4)
    assert solved(doc)


def test_mirror_is_not_offered_for_joined_shapes(doc):
    from freecad.kids import build
    a, b, c = _door(doc)
    lone = box(doc, "Lone", at=(0, 80, 0))
    assert build.can_mirror([lone]) and not build.can_mirror([b])
    assert not build.can_mirror([lone, c])


def test_spinning_a_joined_drawing_drops_its_joints(doc):
    from freecad.kids import build, outline
    a = box(doc, "Base", size=(40, 40, 10))
    drawn = outline.make(doc, [(60, 0), (66, 0), (66, 6), (60, 6)])
    doc.recompute()
    stick_on_top(a, drawn)
    spun = build.spin(drawn)
    assert spun is not None and joints.joints(doc) == []
    assert joints.kids_assembly(doc) is None


def test_a_copy_of_a_joined_shape_is_not_joined(doc):
    from freecad.kids import build
    a, b, c = _door(doc)
    copy, = build.duplicate([b])
    assert not joints.is_joined(copy) and joints.assembly_of(copy) is None
    assert len(joints.joints(doc)) == 2


# --- redrawn shapes keep their joints ---------------------------------------
#
# New letters, or a drawing resized or rounded, are drawn again from scratch:
# every face gets a new name and a joint on one loses it. The joint is put
# back on the face it was on (or, when that face has gone, the nearest one
# the same way round).

def _on_top_of(part, obj):
    return part.Shape.BoundBox.ZMin == pytest.approx(obj.Shape.BoundBox.ZMax, abs=1e-6)


def test_new_letters_keep_a_part_joined_on_the_first_letter(doc):
    from freecad.kids import letters
    word = letters.make(doc, "HI")
    lid = box(doc, "Lid", (2, 2, 2), at=(50, 0, 0))
    joint = stick_on_top(word, lid)
    for text in ("HELLO", "OHI", "I", "HI"):
        letters.set_text(word, text)
        assert joints.joints(doc) == [joint] and not joints.broken(joint)
        first = min((s.BoundBox for s in word.Shape.Solids), key=lambda b: b.XMin)
        x, y = centre(lid).x, centre(lid).y
        assert first.XMin < x < first.XMax and first.YMin < y < first.YMax, text
        assert _on_top_of(lid, word) and solved(doc)


def test_bigger_letters_keep_their_joint_and_take_the_part_along(doc):
    from freecad.kids import letters
    word = letters.make(doc, "HI")
    lid = box(doc, "Lid", (2, 2, 2), at=(50, 0, 0))
    joint = stick_on_top(word, lid)
    before = centre(lid)
    letters.set_size(word, 20)
    assert not joints.broken(joint) and solved(doc)
    assert (centre(lid).x, centre(lid).y) == pytest.approx((2 * before.x, 2 * before.y), abs=1e-3)


def test_letters_stuck_on_a_base_stay_on_it_with_new_words(doc):
    from freecad.kids import letters
    base = box(doc, "Base", (60, 20, 5))
    word = letters.make(doc, "HI")
    word.Placement.Base = V(0, 40, 0)
    doc.recompute()
    joint = stick_on_top(base, word, joints.HINGE)
    letters.set_text(word, "HELLO")
    assert not joints.broken(joint) and solved(doc)
    assert _on_top_of(word, base)


def test_a_drawing_stretched_keeps_a_side_hinge_on_the_same_side(doc):
    from freecad.kids import outline
    drawn = outline.make(doc, [(0, 0), (20, 0), (20, 10), (0, 10)])
    flap = box(doc, "Flap", (2, 2, 2), at=(50, 0, 0))
    RIGHT, LEFT = V(1, 0, 0), V(-1, 0, 0)
    joint = joints.join(drawn, face(drawn, RIGHT), flap, face(flap, LEFT), joints.HINGE)
    outline.scale(drawn, "x", 2.0)
    assert not joints.broken(joint) and solved(doc)
    assert flap.Shape.BoundBox.XMin == pytest.approx(drawn.Shape.BoundBox.XMax, abs=1e-6)


def test_a_rounded_drawing_keeps_its_joint(doc):
    from freecad.kids import outline
    drawn = outline.make(doc, [(0, 0), (20, 0), (20, 10), (0, 10)])
    lid = box(doc, "Lid", (2, 2, 2), at=(50, 0, 0))
    joint = stick_on_top(drawn, lid)
    outline.set_round(drawn, 2.0)
    assert len(drawn.Shape.Faces) > 6                  # new faces, new names
    assert not joints.broken(joint) and solved(doc) and _on_top_of(lid, drawn)


def test_a_spun_drawing_made_taller_keeps_its_lid_on_top_not_underneath(doc):
    """Its top and bottom lie the same way: the lid stays on the one facing it."""
    from freecad.kids import outline
    spun = outline.make_spun(doc, [(0, 0), (6, 0), (6, 20), (0, 20)], (0, 0), (0, 20))
    lid = box(doc, "Lid", (2, 2, 2), at=(50, 0, 0))
    joint = stick_on_top(spun, lid)
    outline.scale(spun, "y", 3.0)
    assert not joints.broken(joint) and solved(doc)
    assert spun.Shape.BoundBox.ZLength == pytest.approx(60, abs=1e-6)
    assert _on_top_of(lid, spun)


def test_undo_puts_the_old_letters_and_joint_back(doc):
    from freecad.kids import letters
    doc.UndoMode = 1
    word = letters.make(doc, "HI")
    lid = box(doc, "Lid", (2, 2, 2), at=(50, 0, 0))
    joint = stick_on_top(word, lid)
    before = centre(lid)
    doc.openTransaction("Change letters")
    letters.set_text(word, "OHI")
    doc.commitTransaction()
    doc.undo()
    doc.recompute()
    assert letters.text_of(word) == "HI" and not joints.broken(joint) and solved(doc)
    assert centre(lid).isEqual(before, 1e-6)


def test_new_letters_on_a_hinge_keep_how_far_it_had_turned(doc):
    """The words are the part that turns: the solver must not swing them."""
    from freecad.kids import build, letters
    word = letters.make(doc, "ABC", 5, 0.75)
    lid = box(doc, "Lid", (3, 3, 3), at=(80, 0, 0))
    build.join(word, face(word, UP), lid, face(lid, DOWN), joints.HINGE)
    assert joints.set_position(joints.drive(word), 30)
    letters.set_text(word, "HELLO")
    assert joints.drive(word).position() == pytest.approx(30, abs=1e-6)
    letters.set_size(word, 12)
    assert joints.drive(word).position() == pytest.approx(30, abs=1e-6)
    assert solved(doc)


def test_new_letters_on_a_slide_keep_how_far_they_had_slid(doc):
    from freecad.kids import build, letters
    track = box(doc, "Track", (60, 10, 4))
    word = letters.make(doc, "HI")
    word.Placement.Base = V(0, 40, 0)
    doc.recompute()
    build.join(word, face(word, DOWN), track, face(track, UP), joints.SLIDE, (1, 0, 0))
    d = joints.drive(word)
    assert joints.set_position(d, 7)
    letters.set_text(word, "HELLO")
    assert joints.drive(word).position() == pytest.approx(7, abs=1e-6) and solved(doc)


def test_letters_joined_upside_down_stay_upside_down_with_new_words(doc):
    """Joined by their top face, the words were turned over (Offset2 is a half
    turn): the joint finds the top again, not the bottom."""
    from freecad.kids import build, letters
    base = box(doc, "Base", (60, 20, 5))
    word = letters.make(doc, "HI")
    word.Placement.Base = V(0, 40, 0)
    doc.recompute()
    joint = build.join(word, face(word, UP), base, face(base, UP), joints.STICK)
    assert not joint.Offset2.isIdentity()
    assert _on_top_of(word, base) and face(word, DOWN)      # it is upside down
    letters.set_text(word, "HELLO")
    assert not joints.broken(joint) and solved(doc)
    assert _on_top_of(word, base)
    top = word.Shape.getElement(joint.Reference2[1][0])
    assert top.normalAt(0, 0).isEqual(DOWN, 1e-6)       # its own top, now facing down
