"""The Kids page in Edit > Preferences: settings for a parent or teacher.

- **Highest level**: the level ceiling. A file made at a higher level opens
  at the ceiling, and the shelf never shows more than it.
- **Open kids files in kids mode**: let a kids file switch FreeCAD into kids
  mode when opened. Off, every file opens in the current mode; **Open in kids
  mode…** still works.

The page is not locked: like every FreeCAD preference, anyone at the
computer can change it. It sets this user's defaults; it is not a
restriction a child cannot get round. The values live with the others in
``Mod/Kids`` (freecad.kids.modes).
"""
import FreeCADGui
from PySide6 import QtWidgets

from freecad.kids import doc as kdoc
from freecad.kids import modes

GROUP = "Kids"   # the group in the Preferences list; its icon is preferences-kids.svg


class KidsPreferences:
    """A FreeCAD preference page: ``form``, ``loadSettings``, ``saveSettings``."""

    def __init__(self, _parent=None):
        self.form = QtWidgets.QWidget()
        self.form.setObjectName("Kids_PreferencesPage")
        self.form.setWindowTitle("Kids mode")
        layout = QtWidgets.QVBoxLayout(self.form)

        levels = QtWidgets.QGroupBox("Levels")
        rows = QtWidgets.QFormLayout(levels)
        self.ceiling = QtWidgets.QComboBox()
        self.ceiling.setObjectName("Kids_Ceiling")
        for value, text in kdoc.ceiling_choices():
            self.ceiling.addItem(text, value)
        self.ceiling.setToolTip(
            "A file made at a higher level opens at this one, and the shelf never shows more")
        rows.addRow("Highest level:", self.ceiling)
        note = QtWidgets.QLabel(
            "Pin a child or a class to a level without changing their files. "
            "Files keep the level they were made at.")
        note.setWordWrap(True)
        rows.addRow(note)
        layout.addWidget(levels)

        opening = QtWidgets.QGroupBox("Opening files")
        column = QtWidgets.QVBoxLayout(opening)
        self.prefer_kids = QtWidgets.QCheckBox("Open kids files in kids mode")
        self.prefer_kids.setObjectName("Kids_PreferKids")
        self.prefer_kids.setToolTip(
            "Off: every file opens in the mode FreeCAD is in. "
            "File > Open in kids mode… still works")
        column.addWidget(self.prefer_kids)
        layout.addWidget(opening)
        layout.addStretch(1)

    def loadSettings(self):  # noqa: N802 (FreeCAD API)
        index = self.ceiling.findData(modes.ceiling() or 0)
        if index < 0:      # a ceiling set outside this page, such as level 4
            index = 0      # allows everything that ships
        self.ceiling.setCurrentIndex(index)
        self.prefer_kids.setChecked(modes.prefer_kids())

    def saveSettings(self):  # noqa: N802 (FreeCAD API)
        modes.set_prefer_kids(self.prefer_kids.isChecked())
        chosen = self.ceiling.currentData() or 0
        if chosen != (modes.ceiling() or 0):
            modes.set_ceiling(chosen)      # in kids mode, the shelf follows at once


def register():
    """Add the page and its group icon. Called once when the GUI loads."""
    from freecad.kids.init_gui import ICONS
    FreeCADGui.addIconPath(ICONS)
    FreeCADGui.addPreferencePage(KidsPreferences, GROUP)
