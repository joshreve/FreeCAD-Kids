"""The big-icon look: theme-following colours and the accessibility floor."""
import re

from freecad.kids import style


def test_theme_styled_parts_use_no_fixed_colours():
    # The toolbar and shelf follow FreeCAD's light or dark theme; a fixed
    # colour there would be unreadable in one of them.
    for sheet in (style.TOOLBAR, style.shelf_sheet()):
        assert not re.search(r"#[0-9a-fA-F]{3,6}\b|rgba?\(", sheet)


def test_targets_meet_the_accessibility_floor():
    assert style.TARGET >= 44
    assert "min-height: %dpx" % style.TARGET in style.TOOLBAR
    assert style.TOOLBAR_ICON >= 32


def test_only_kids_owned_widgets_are_styled():
    # Selectors are scoped to the shelf body and the action bar by objectName,
    # and the toolbar sheet is set on the Kids toolbar alone.
    for sheet in (style.shelf_sheet(), style.ACTION_BAR):
        for rule in re.findall(r"^\s*([^{}\s][^{}]*)\{", sheet, re.M):
            for selector in rule.split(","):
                assert selector.strip().startswith(("#KidsShelfBody", "#KidsActionBar"))
