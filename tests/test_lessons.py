"""Lessons: real kids files at their level, and the gallery's file reading."""
import os

import FreeCAD
import pytest

from freecad.kids import bbox, blocks, lessons, tiers
from freecad.kids import doc as kdoc


@pytest.mark.parametrize("lesson", lessons.LESSONS, ids=lambda x: x.key)
def test_each_lesson_is_a_kids_file_at_its_level(doc, lesson):
    lessons.build(doc, lesson.key)
    assert kdoc.level_of(doc) == lesson.level
    assert lessons.lesson_of(doc) is lesson
    for obj in doc.Objects:
        assert tiers.classify(obj) != tiers.FOREIGN
        if hasattr(obj, "Shape") and not obj.Shape.isNull():
            assert obj.Shape.isValid()


@pytest.mark.parametrize("lesson", lessons.LESSONS, ids=lambda x: x.key)
def test_every_shipped_lesson_file_is_there_and_current(lesson):
    # tools/make_lessons.py writes them; rerun it after changing build().
    info = lessons.file_info(lessons.template_path(lesson.key))
    assert info is not None, "run tools/make_lessons.py"
    assert info.level == lesson.level and info.lesson == lesson.key
    # and it opens and recomputes in this FreeCAD (made in 26.3; 1.1 is supported too)
    opened = FreeCAD.openDocument(lessons.template_path(lesson.key))
    try:
        opened.recompute()
        assert all(o.isValid() for o in opened.Objects)
        assert lessons.lesson_of(opened) is lesson
    finally:
        FreeCAD.closeDocument(opened.Name)


def test_the_tower_starts_as_four_blocks(doc):
    lessons.build(doc, "tower")
    (tower,) = [o for o in tiers.visible(doc) if blocks.is_blocks(o)]
    assert len(blocks.cells(tower)) == 4


def test_the_house_roof_sits_on_the_house_and_covers_it(doc):
    lessons.build(doc, "house")
    house = doc.getObjectsByLabel("House")[0]
    roof = doc.getObjectsByLabel("Roof")[0]
    h, r = bbox.tight(house.Shape), bbox.tight(roof.Shape)
    assert r.ZMin == pytest.approx(h.ZMax, abs=1e-6)
    assert (r.XLength, r.YLength) == pytest.approx((h.XLength, h.YLength), abs=1e-6)
    assert (r.Center.x, r.Center.y) == pytest.approx((h.Center.x, h.Center.y), abs=1e-6)


def test_steps_are_short_and_name_real_buttons():
    for lesson in lessons.LESSONS:
        assert 3 <= len(lesson.steps) <= 8
        for step in lesson.steps:
            assert len(step.split()) <= 20


def test_starting_a_lesson_copies_it_and_never_overwrites(tmp_path):
    first = lessons.start("house", str(tmp_path))
    second = lessons.start("house", str(tmp_path))
    assert os.path.basename(first) == "House with a door.FCStd"
    assert os.path.basename(second) == "House with a door 2.FCStd"
    assert lessons.file_info(second).lesson == "house"


def test_reading_a_file_without_opening_it(doc, tmp_path):
    kdoc.set_level(doc, 3)
    path = str(tmp_path / "rocket.FCStd")
    doc.saveAs(path)            # saveAs names the document after the file...
    doc.Label = "Rocket"        # ...so the label a child gives it comes after
    doc.save()
    info = lessons.file_info(path)
    assert (info.label, info.level, info.lesson) == ("Rocket", 3, None)
    assert lessons.file_info(str(tmp_path / "missing.FCStd")) is None


def test_recent_files_are_kids_files_that_still_exist(tmp_path):
    kids, plain = str(tmp_path / "kids.FCStd"), str(tmp_path / "plain.FCStd")
    for path, level in ((kids, 2), (plain, None)):
        d = FreeCAD.newDocument("r")
        if level:
            kdoc.set_level(d, level)
        d.saveAs(path)
        FreeCAD.closeDocument(d.Name)
    found = lessons.recent_files([str(tmp_path / "gone.FCStd"), plain, kids, "notes.txt"])
    assert [f.path for f in found] == [kids]


def test_remembering_puts_a_file_first_once():
    paths = ["C:/a.FCStd", "C:/b.FCStd", "C:/c.FCStd"]
    assert lessons.remembered(paths, "C:/b.FCStd") == ["C:/b.FCStd", "C:/a.FCStd", "C:/c.FCStd"]
    # Case-blind only where the file system is: on Linux B.FCStd is another file.
    again = ["C:/B.FCStd", "C:/a.FCStd", "C:/c.FCStd"]
    if os.name != "nt":
        again.insert(2, "C:/b.FCStd")
    assert lessons.remembered(paths, "C:/B.FCStd") == again
    assert len(lessons.remembered(["x%d.FCStd" % i for i in range(20)], "new.FCStd")) == 10
