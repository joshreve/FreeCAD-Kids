"""The big-icon look of kids mode.

Only widgets kids mode owns are styled: the Kids toolbar, the shelf and the
action bar. FreeCAD's own toolbars, menus and the application stylesheet are
never touched, so leaving kids mode has nothing of this to restore, and a
crash in kids mode cannot leave FreeCAD looking different.

Colours come from the palette (``palette(highlight)``), never fixed values,
and backgrounds are left transparent: FreeCAD's dark theme sets its colours
in its own stylesheet, not the palette, so ``palette(button)`` stays light
under light text there (measured). The shelf's tile area is see-through to
the shelf's body, which the theme colours, and the tiles' labels take the
colour the theme draws the shelf's hint in (the theme's own button rule drew
them dim); the picker's buttons are right without it. Sizes are logical pixels: Qt scales them with
Windows display scaling.
"""
from freecad.kids.shell import KIDS_TOOLBARS

#: The Kids toolbar's icons: big enough to read and hit, with the name under.
TOOLBAR_ICON = 40
#: Every target at least this tall (the accessibility floor is 44 px).
TARGET = 44

TOOLBAR = """
QToolBar { spacing: 4px; padding: 2px; }
QToolBar QToolButton {
    min-width: 64px; min-height: %(target)dpx;
    padding: 4px 6px; border-radius: 8px; border: 1px solid transparent;
}
QToolBar QToolButton:hover { border-color: palette(highlight); }
QToolBar QToolButton:checked, QToolBar QToolButton:pressed {
    background: palette(highlight); color: palette(highlighted-text);
}
QToolBar QToolButton:disabled { color: palette(mid); }
""" % {"target": TARGET}

#: The shelf's body (objectName KidsShelfBody): tiles and the level picker.
#: The tiles' scroll area is see-through, so the body's colour, which the
#: theme's stylesheet sets, shows behind the tiles. %(text)s is the theme's
#: text colour (``shelf_sheet``).
SHELF = """
#KidsShelfBody QToolButton {
    border-radius: 10px; border: 1px solid palette(mid);
    background: transparent; padding: 4px;
}
#KidsShelfBody QScrollArea, #KidsShelfBody #KidsShelfTiles { background: transparent; }
#KidsShelfBody QToolButton[kidsTile="true"] { color: %(text)s; }
#KidsShelfBody QToolButton:hover { border: 2px solid palette(highlight); }
#KidsShelfBody QToolButton:checked {
    background: palette(highlight); color: palette(highlighted-text);
    border: 2px solid palette(highlighted-text);
}
#KidsShelfBody QToolButton:focus { border: 2px dashed palette(highlight); }
"""


def shelf_sheet(text=None):
    """The shelf's stylesheet, its tiles' labels in ``text`` (a QColor).

    Without one, ``palette(window-text)``.
    """
    colour = text.name() if text is not None else "palette(window-text)"
    return SHELF.replace("%(text)s", colour)


def themed_window(widget):
    """The background colour the theme gives ``widget`` (see themed_text)."""
    from PySide6 import QtGui
    widget.ensurePolished()
    return widget.palette().color(QtGui.QPalette.Window)


def themed_text(label):
    """The text colour the theme draws ``label`` in.

    A stylesheet's colours reach a widget's palette when it is polished, so a
    label the theme styles reports the theme's colour, not the palette's.
    """
    from PySide6 import QtGui
    label.ensurePolished()
    return label.palette().color(QtGui.QPalette.WindowText)


#: The action bar floats over the 3D view on its own dark glass in either
#: theme, so its buttons carry their own colours rather than the theme's
#: (under the light theme they were white text on light buttons).
ACTION_BAR = """
#KidsActionBar { background: rgba(40, 44, 52, 230); border-radius: 10px;
    border: 1px solid #888; }
#KidsActionBar QToolButton { color: white; padding: 4px 10px;
    background: rgba(255, 255, 255, 28); border: 1px solid rgba(255, 255, 255, 60);
    border-radius: 6px; }
#KidsActionBar QToolButton:hover { border-color: palette(highlight); }
#KidsActionBar QToolButton:checked, #KidsActionBar QToolButton:pressed {
    background: palette(highlight); color: palette(highlighted-text); }
#KidsActionBar QToolButton:disabled { color: rgba(255, 255, 255, 110); }
#KidsActionBar QLabel { color: white; }
#KidsActionBar QLineEdit { background: white; color: black;
    border-radius: 4px; padding: 2px 4px; }
"""


def toolbar():
    import FreeCADGui
    from PySide6 import QtWidgets
    window = FreeCADGui.getMainWindow()
    (name,) = KIDS_TOOLBARS
    return window.findChild(QtWidgets.QToolBar, name) if window else None


def apply():
    """Give the Kids toolbar its big icons. Safe to call again."""
    from PySide6 import QtCore
    bar = toolbar()
    if bar is None:
        return False
    bar.setIconSize(QtCore.QSize(TOOLBAR_ICON, TOOLBAR_ICON))
    bar.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
    bar.setStyleSheet(TOOLBAR)
    return True
