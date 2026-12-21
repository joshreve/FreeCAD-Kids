"""Export for printing: what prints, where it sits, and one part per colour."""
import re
import zipfile

import FreeCAD
import pytest

from freecad.kids import build, catalog, placement, printing

RED, BLUE = (0.86, 0.15, 0.15), (0.20, 0.45, 0.90)


def _box(doc, x, size=20.0):
    box = placement.create(doc, catalog.BY_KEY["Box"], at=(x, 0))
    box.Length = box.Width = box.Height = size
    doc.recompute()
    return box


def test_what_prints_is_the_top_level_solids_and_not_loose_holes(doc):
    a, b = _box(doc, 0), _box(doc, 60)
    loose = _box(doc, 120)
    build.set_hole([loose], True)
    assert printing.printable(doc) == [a, b]
    from freecad.kids import roles
    group = roles.group(doc, [a, b])
    doc.recompute()
    assert printing.printable(doc) == [group]          # operands are inside it


def test_a_print_that_fits_is_not_scaled_and_one_too_big_is(doc):
    box = _box(doc, 0)
    assert printing.fit_scale([box.Shape]) == 1.0
    box.Length = 440.0
    doc.recompute()
    assert printing.fit_scale([box.Shape]) == pytest.approx(0.5)


def test_the_print_stands_centred_on_the_bed(doc):
    box = _box(doc, 0)
    box.Placement.Base = FreeCAD.Vector(-300, 45, 17)
    doc.recompute()
    (part,) = printing.parts([box], lambda o: RED)
    bb = part.shape.BoundBox
    assert bb.ZMin == pytest.approx(0, abs=1e-6)
    assert (bb.XMin + bb.XMax) / 2 == pytest.approx(printing.DEFAULT_BED[0] / 2)
    assert (bb.YMin + bb.YMax) / 2 == pytest.approx(printing.DEFAULT_BED[1] / 2)
    assert box.Placement.Base == FreeCAD.Vector(-300, 45, 17)  # the document is untouched


def test_scaling_to_fit_shrinks_the_print_not_the_shape(doc):
    box = _box(doc, 0)
    box.Length = 440.0
    doc.recompute()
    (part,) = printing.parts([box], lambda o: RED, scale=0.5)
    assert part.shape.BoundBox.XLength == pytest.approx(220.0)
    assert box.Length == 440.0


def test_one_part_per_colour_and_later_shapes_win_overlaps(doc):
    a, b, c = _box(doc, 0), _box(doc, 10), _box(doc, 100)   # a and b overlap
    paint = {a.Name: RED, b.Name: BLUE, c.Name: RED}
    result = printing.parts([a, b, c], lambda o: paint[o.Name])
    assert [p.name for p in result] == ["Red", "Blue"]
    red, blue = result
    assert blue.shape.Volume == pytest.approx(8000.0)            # b whole
    assert red.shape.Volume == pytest.approx(8000.0 + 4000.0)    # c, and a less b
    assert red.shape.common(blue.shape).Volume == pytest.approx(0.0, abs=1e-6)


def test_the_3mf_has_one_object_with_a_coloured_named_part_per_colour(doc, tmp_path):
    a, b = _box(doc, 0), _box(doc, 60)
    paint = {a.Name: RED, b.Name: BLUE}
    path = str(tmp_path / "print.3mf")
    printing.write_3mf(path, printing.parts([a, b], lambda o: paint[o.Name]), "My <model>")
    with zipfile.ZipFile(path) as z:
        assert set(z.namelist()) == {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model",
                                     printing.PRUSA_CONFIG}
        model = z.read("3D/3dmodel.model").decode()
        config = z.read(printing.PRUSA_CONFIG).decode()
    assert re.findall(r'<base name="(\w+)" displaycolor="(#\w+)"', model) == [
        ("Red", "#DB2626FF"), ("Blue", "#3373E6FF")]
    # one printed object: one mesh, each triangle in its part's colour
    assert re.findall(r'<object id="(\d+)"', model) == ["2"]
    assert re.findall(r'<item objectid="(\d+)" />', model) == ["2"]
    colours = re.findall(r'<triangle [^>]* pid="1" p1="(\d)" />', model)
    assert colours == ["0"] * 12 + ["1"] * 12                     # two boxes, in order
    assert "My &lt;model&gt;" in model
    # PrusaSlicer's parts: the triangles of each, its name and its own extruder
    assert re.findall(r'<volume firstid="(\d+)" lastid="(\d+)">', config) == [
        ("0", "11"), ("12", "23")]
    assert re.findall(r'key="name" value="([^"]*)"', config) == [
        "My &lt;model&gt;", "Red", "Blue"]
    assert re.findall(r'key="extruder" value="(\d)"', config) == ["1", "2"]
    import xml.dom.minidom
    xml.dom.minidom.parseString(model)                           # well-formed
    xml.dom.minidom.parseString(config)


def test_the_3mf_reads_back_as_closed_solids_in_millimetres(doc, tmp_path):
    import Mesh
    box = _box(doc, 0)
    path = str(tmp_path / "print.3mf")
    printing.write_3mf(path, printing.parts([box], lambda o: RED))
    mesh = Mesh.Mesh(path)
    assert mesh.isSolid() and not mesh.hasNonManifolds()
    assert mesh.Volume == pytest.approx(8000.0, rel=1e-3)


def test_stl_is_one_fused_solid(doc, tmp_path):
    import Mesh
    a, b = _box(doc, 0), _box(doc, 10)
    path = str(tmp_path / "print.stl")
    printing.write_stl(path, [a, b])
    mesh = Mesh.Mesh(path)
    assert mesh.isSolid()
    assert mesh.Volume == pytest.approx(12000.0, rel=1e-3)


def test_nothing_to_print_says_so(doc):
    with pytest.raises(ValueError, match="nothing to print"):
        printing.parts([], lambda o: RED)


def test_file_names_come_from_the_document(doc):
    doc.Label = 'Rocket: v2?'
    assert printing.default_name(doc) == "Rocket v2"
    doc.Label = "Unnamed"
    assert printing.default_name(doc) == "my model"


# --- a joined toy prints apart (level 4) ------------------------------------

def _pieces_apart(shapes_by_piece):
    """Every piece stands on the bed and no two pieces' boxes overlap."""
    import Part
    boxes = [Part.makeCompound(s).BoundBox for s in shapes_by_piece]
    for i, a in enumerate(boxes):
        assert a.ZMin == pytest.approx(0, abs=1e-6)
        for b in boxes[i + 1:]:
            assert a.XMax <= b.XMin + 1e-6 or b.XMax <= a.XMin + 1e-6 \
                or a.YMax <= b.YMin + 1e-6 or b.YMax <= a.YMin + 1e-6


def _by_piece(objects, shapes):
    where = {o.Name: s for o, s in zip(objects, shapes, strict=True)}
    return [[where[o.Name] for o in p] for p in printing.pieces(objects)]


def test_a_model_with_no_joints_is_one_piece_as_it_stands(doc):
    a, b = _box(doc, 0), _box(doc, 60)
    objects = printing.printable(doc)
    assert printing.pieces(objects) == [[a, b]]
    assert printing.apart(objects) == 0
    assert all(s.isEqual(o.Shape) for s, o in zip(printing.arranged(objects), (a, b), strict=True))


def test_the_car_prints_its_body_its_joined_wheel_and_the_loose_wheels_apart(doc):
    from freecad.kids import lessons
    car, wheels = lessons.build_car(doc, 4)
    objects = printing.printable(doc)
    names = [[o.Label for o in p] for p in printing.pieces(objects)]
    assert ["Car"] in names and ["Wheel 1"] in names
    assert ["Wheel 2", "Wheel 3", "Wheel 4"] in names         # loose: as they stand
    shapes = printing.arranged(objects)
    _pieces_apart(_by_piece(objects, shapes))
    wheel = shapes[objects.index(wheels[0])]
    assert wheel.BoundBox.ZLength == pytest.approx(6, abs=1e-6)   # laid on its side
    assert wheels[0].Shape.BoundBox.ZLength > 15                          # model untouched


def test_stuck_shapes_stay_one_piece_and_a_hinged_one_comes_apart(doc):
    from freecad.kids import joints
    base, lid, door = _box(doc, 0), _box(doc, 60, 10), _box(doc, 120, 10)

    def face(obj, z):
        return next("Face%d" % i for i, f in enumerate(obj.Shape.Faces, 1)
                    if f.normalAt(0, 0).isEqual(FreeCAD.Vector(0, 0, z), 1e-6))
    joints.join(base, face(base, 1), lid, face(lid, -1), joints.STICK)
    joints.join(lid, face(lid, 1), door, face(door, -1), joints.HINGE)
    doc.recompute()
    objects = printing.printable(doc)
    assert sorted(sorted(o.Name for o in p) for p in printing.pieces(objects)) == \
        sorted([sorted([base.Name, lid.Name]), [door.Name]])
    _pieces_apart(_by_piece(objects, printing.arranged(objects)))


def test_a_loose_shape_touching_a_toy_prints_with_the_part_it_touches(doc):
    from freecad.kids import joints
    base, door = _box(doc, 0), _box(doc, 60, 10)
    knob = _box(doc, 200, 4)

    def face(obj, z):
        return next("Face%d" % i for i, f in enumerate(obj.Shape.Faces, 1)
                    if f.normalAt(0, 0).isEqual(FreeCAD.Vector(0, 0, z), 1e-6))
    joints.join(base, face(base, 1), door, face(door, -1), joints.HINGE)
    knob.Placement.Base = door.Shape.BoundBox.Center + FreeCAD.Vector(-2, -2, 5)
    doc.recompute()
    objects = printing.printable(doc)
    groups = sorted(sorted(o.Name for o in p) for p in printing.pieces(objects))
    assert groups == sorted([[base.Name], sorted([door.Name, knob.Name])])


def test_pieces_apart_print_in_both_formats(doc, tmp_path):
    from freecad.kids import lessons
    lessons.build_car(doc, 4)
    objects = printing.printable(doc)
    parts = printing.parts(objects, lambda o: RED)
    assert len(parts) == 1 and parts[0].shape.BoundBox.ZMin == pytest.approx(0, abs=1e-6)
    assert len(parts[0].shape.Solids) == 5                      # car and four wheels
    path = printing.write_stl(str(tmp_path / "car.stl"), objects)
    import Mesh
    assert Mesh.Mesh(path).CountPoints > 0
    scale = printing.fit_scale(printing.arranged(objects))
    assert 0 < scale <= 1.0
    assert printing.apart(objects) == 5                          # what lands on the bed
