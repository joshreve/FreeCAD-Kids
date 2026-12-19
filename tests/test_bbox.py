"""Tight boxes, checked against shapes whose box is known exactly."""
import math
import random

import FreeCAD
import pytest

from freecad.kids import bbox


def _egg(doc, r1, r2, r3):
    obj = doc.addObject("Part::Ellipsoid", "Egg")
    obj.Radius1, obj.Radius2, obj.Radius3 = r1, r2, r3
    doc.recompute()
    return obj


def _exact(obj):
    """An ellipsoid's world box: per axis, the length of that row of R * radii."""
    m = obj.Placement.Rotation.toMatrix()
    rows = ((m.A11, m.A12, m.A13), (m.A21, m.A22, m.A23), (m.A31, m.A32, m.A33))
    radii = (obj.Radius2.Value, obj.Radius3.Value, obj.Radius1.Value)    # local x, y, z
    base = obj.Placement.Base
    halves = [math.sqrt(sum((a * r) ** 2 for a, r in zip(row, radii, strict=True)))
              for row in rows]
    return [(base[i] - halves[i], base[i] + halves[i]) for i in range(3)]


def _spans(box):
    return [(box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax)]


@pytest.mark.parametrize("r2", [6.5, 6.65, 6.6, 7.3, 4.1, 9.95])
def test_an_egg_measures_its_true_size(doc, r2):
    """FreeCAD's own tight box read an egg 13 mm long as 12.94."""
    obj = _egg(doc, 12, r2, 8)
    box = bbox.local(obj.Shape)
    assert box.XLength == pytest.approx(2 * r2, abs=1e-6)
    assert (box.YLength, box.ZLength) == pytest.approx((16, 24), abs=1e-6)


def test_turned_eggs_measure_their_true_size(doc):
    rng = random.Random(7)
    obj = _egg(doc, 12, 6.65, 8)
    for _ in range(12):
        obj.Radius2 = rng.uniform(3, 15)
        obj.Placement = FreeCAD.Placement(
            FreeCAD.Vector(rng.uniform(-20, 20), rng.uniform(-20, 20), rng.uniform(0, 20)),
            FreeCAD.Rotation(rng.uniform(0, 360), rng.uniform(-90, 90), rng.uniform(0, 360)))
        doc.recompute()
        got = _spans(bbox.tight(obj.Shape))
        for (lo, hi), (elo, ehi) in zip(got, _exact(obj), strict=True):
            assert (lo, hi) == pytest.approx((elo, ehi), abs=1e-6)


def test_a_cut_egg_measures_only_what_is_left(doc):
    """A trimmed face: sampling must not count the part that was cut away."""
    obj = _egg(doc, 12, 6.65, 8)
    cutter = doc.addObject("Part::Box", "Cutter")
    cutter.Length = cutter.Width = cutter.Height = 30
    cutter.Placement.Base = FreeCAD.Vector(2, -15, -15)
    doc.recompute()
    box = bbox.local(obj.Shape.cut(cutter.Shape))
    assert (box.XMin, box.XMax) == pytest.approx((-6.65, 2), abs=1e-6)
    assert (box.ZMin, box.ZMax) == pytest.approx((-12, 12), abs=1e-6)
