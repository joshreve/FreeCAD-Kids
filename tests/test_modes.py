"""Which interface a document opens in (freecad.kids.doc.open_action)."""
import pytest

from freecad.kids import doc as kdoc

KIDS, REGULAR, STAY = kdoc.TO_KIDS, kdoc.TO_REGULAR, kdoc.STAY


@pytest.fixture
def kids_file(doc):
    kdoc.set_level(doc, 3)
    return doc


def test_a_kids_file_switches_into_kids_mode_at_its_level(kids_file):
    assert kdoc.open_action(kids_file, in_kids=False) == (KIDS, 3)
    assert kdoc.open_action(kids_file, in_kids=True) == (STAY, 3)


def test_the_ceiling_caps_the_level(kids_file):
    assert kdoc.open_action(kids_file, in_kids=False, ceiling=2) == (KIDS, 2)
    assert kdoc.open_action(kids_file, in_kids=False, ceiling=4) == (KIDS, 3)


def test_a_regular_file_keeps_the_current_mode(doc):
    assert kdoc.open_action(doc, in_kids=False) == (STAY, None)
    # A child in kids mode composes with it there, at the default level.
    assert kdoc.open_action(doc, in_kids=True) == (STAY, kdoc.DEFAULT_LEVEL)
    assert kdoc.open_action(doc, in_kids=True, ceiling=1) == (STAY, 1)


def test_turning_the_switch_off_keeps_the_mode(kids_file):
    assert kdoc.open_action(kids_file, in_kids=False, prefer_kids=False) == (STAY, None)


def test_open_in_kids_mode_takes_a_regular_file_there(doc):
    assert kdoc.open_action(doc, in_kids=False, override=KIDS) == (KIDS, kdoc.DEFAULT_LEVEL)


def test_open_in_kids_mode_overrides(kids_file):
    assert kdoc.open_action(kids_file, in_kids=True, override=KIDS) == (STAY, 3)
    assert kdoc.open_action(kids_file, in_kids=False, prefer_kids=False,
                            override=KIDS) == (KIDS, 3)


def test_open_in_freecad_mode_overrides(kids_file):
    assert kdoc.open_action(kids_file, in_kids=True, override=REGULAR) == (REGULAR, None)
    assert kdoc.open_action(kids_file, in_kids=False, override=REGULAR) == (STAY, None)


def test_shown_level(doc):
    assert kdoc.shown_level(None) == kdoc.DEFAULT_LEVEL
    assert kdoc.shown_level(doc) == kdoc.DEFAULT_LEVEL
    kdoc.set_level(doc, 4)
    assert kdoc.shown_level(doc, ceiling=3) == 3


def test_the_ceiling_offers_no_limit_and_each_level_that_ships():
    choices = kdoc.ceiling_choices()
    assert choices[0] == (0, "No limit")
    assert [value for value, _text in choices[1:]] == sorted(kdoc.LEVEL_NAMES)
    assert all(value in kdoc.LEVELS for value, _text in choices[1:])
    assert choices[1] == (1, "Level 1: Blocks")
