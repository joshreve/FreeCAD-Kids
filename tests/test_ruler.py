"""The ruler's words: how far, and how much across, deep and up."""
from freecad.kids import ruler


def test_a_straight_line_is_just_its_length():
    assert ruler.distance_text((0, 0, 0), (40, 0, 0)) == "40 mm"
    assert ruler.distance_text((0, 0, 5), (0, 0, 25)) == "20 mm"


def test_a_slanted_line_says_its_parts():
    assert ruler.distance_text((0, 0, 0), (30, 40, 0)) == "50 mm (across 30, deep 40)"
    assert ruler.distance_text((10, 0, 0), (0, 0, 20)) == "22 mm (across 10, up 20)"


def test_small_lengths_keep_their_tenths():
    assert ruler.distance_text((0, 0, 0), (2.5, 0, 0)) == "2.5 mm"
    assert ruler.distance_text((0, 0, 0), (3.0, 0, 0)) == "3 mm"
    assert ruler.distance_text((0, 0, 0), (12.4, 0, 0)) == "12 mm"


def test_tiny_wobbles_do_not_count_as_a_direction():
    assert ruler.distance_text((0, 0, 0), (40, 0.01, 0)) == "40 mm"
