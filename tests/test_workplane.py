"""The floor grid's layout."""
import pytest

from freecad.kids import workplane


def test_an_empty_floor_is_a_200_mm_plate():
    assert workplane.half_size([]) == 100.0


def test_the_plate_grows_to_cover_the_build_in_50_mm_steps():
    assert workplane.half_size([(-10, -10, 75, 10)]) == 100.0
    assert workplane.half_size([(-10, -10, 90, 10)]) == 150.0     # 90 + 20 margin
    assert workplane.half_size([(0, 0, 130, 5)]) == 150.0        # 130 + 20 margin
    assert workplane.half_size([(-260, 0, 0, 5)]) == 300.0


@pytest.mark.parametrize("snap,expect", [
    (1.0, (1.0, 10.0)), (2.0, (2.0, 10.0)), (5.0, (5.0, 10.0)),
    (10.0, (10.0, 50.0)), (0.5, (1.0, 10.0)), (0.0, (1.0, 10.0)),
])
def test_fine_lines_follow_the_snap_step(snap, expect):
    assert workplane.spacing(snap, 100.0) == expect


def test_too_many_fine_lines_are_dropped():
    assert workplane.spacing(1.0, 150.0) == (None, 10.0)        # 300 lines would be a wash


def test_lines_put_strong_ones_on_tens_and_the_axes_apart():
    out = workplane.lines(20.0, 5.0, 10.0)
    xs = sorted({seg[0][0] for seg in out["strong"] if seg[0][0] == seg[1][0]})
    assert xs == [-20.0, -10.0, 10.0, 20.0]
    fine_xs = sorted({seg[0][0] for seg in out["fine"] if seg[0][0] == seg[1][0]})
    assert fine_xs == [-15.0, -5.0, 5.0, 15.0]
    assert out["x_axis"] == [((-20.0, 0.0), (20.0, 0.0))]
    assert out["y_axis"] == [((0.0, -20.0), (0.0, 20.0))]
    assert len(out["fine"]) == 8 and len(out["strong"]) == 8
