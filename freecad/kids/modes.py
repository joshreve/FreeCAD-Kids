"""Which interface a document opens in, and switching between the two live.

When a document is opened, freecad.kids.doc.open_action decides from its
``Meta`` and the user's settings: a kids file switches FreeCAD into kids mode
at the file's level (capped by the ceiling); anything else keeps the current
mode. **Open in kids mode…** and **Open in FreeCAD mode…** in the File menu
(every workbench, kids mode too) open a file and override that, once.

Settings, in ``User parameter:BaseApp/Preferences/Mod/Kids``:

- ``OpenKidsFilesInKids`` (bool, default true): let kids files switch modes;
- ``LevelCeiling`` (int, 0 = none): the highest level this user may open.

FreeCAD gives Python no "finished loading" signal (measured on 26.3: an App
document observer sees ``slotCreatedDocument`` only, before ``Meta`` is
read). So the decision waits for the event loop's next turn, by which time
the document is loaded.

Switching live: **Kids mode** (a button beside the workbench selector, and
View > Kids mode) and **FreeCAD mode** (the last button on the Kids toolbar,
and View > FreeCAD mode) swap the interface over the same open documents,
nothing reloaded: selection, camera and undo history stay. Leaving kids mode
goes to the last other workbench used. In kids mode, bringing another
document forward shows that document's level on the shelf.
"""
import os

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtWidgets

from freecad.kids import doc as kdoc

PREFS = "User parameter:BaseApp/Preferences/Mod/Kids"
KIDS_WORKBENCH = "KidsWorkbench"
#: Where "Open in FreeCAD mode" goes when kids mode was the first workbench.
FALLBACK_WORKBENCH = "PartWorkbench"

_override = None        # TO_KIDS / TO_REGULAR for the document being opened
_last_regular = None    # the workbench to go back to when leaving kids mode
_observer = None


def _params():
    return FreeCAD.ParamGet(PREFS)


def ceiling():
    value = _params().GetInt("LevelCeiling", 0)
    return value if value in kdoc.LEVELS else None


def set_ceiling(level):
    """Cap the level this user may open; 0 or None for no limit."""
    level = level or 0
    if level and level not in kdoc.LEVELS:
        raise ValueError("unknown kids level: %r" % (level,))
    _params().SetInt("LevelCeiling", int(level))
    _settings_changed()


def prefer_kids():
    return _params().GetBool("OpenKidsFilesInKids", True)


def set_prefer_kids(on):
    _params().SetBool("OpenKidsFilesInKids", bool(on))


def _settings_changed():
    """A new ceiling shows at once: the shelf in front follows it."""
    if in_kids():
        from freecad.kids import shelf
        shelf.show()


def active_workbench():
    """The active workbench's name, or None. FreeCAD raises AssertionError
    ("No active workbench") rather than returning None while it starts up
    (measured on 26.3 with a long-used profile)."""
    try:
        wb = FreeCADGui.activeWorkbench()
    except AssertionError:
        return None
    return wb.name() if wb is not None else None


def in_kids():
    return active_workbench() == KIDS_WORKBENCH


# -- remembering the workbench kids mode was entered from ---------------------------------


#: FreeCAD's empty placeholder, active before the start workbench loads: no
#: toolbars, no tree. Never a place to leave kids mode for (measured: FreeCAD
#: set to start in kids mode passes through it first).
NONE_WORKBENCH = "NoneWorkbench"


def _workbench_changed(name):
    global _last_regular
    if name and name not in (KIDS_WORKBENCH, NONE_WORKBENCH):
        _last_regular = name


def regular_workbench():
    """The workbench to leave kids mode for: the last other one used."""
    if _last_regular and _last_regular in FreeCADGui.listWorkbenches():
        return _last_regular
    start = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General").GetString(
        "AutoloadModule", "")
    if start not in ("", KIDS_WORKBENCH, NONE_WORKBENCH) \
            and start in FreeCADGui.listWorkbenches():
        return start
    return FALLBACK_WORKBENCH


# -- acting on an opened document ----------------------------------------------------------


def apply(document, override=None):
    """Put the interface in the mode ``document`` opens in. Returns the action."""
    if document is None:
        return kdoc.STAY
    action, _level = kdoc.open_action(document, in_kids(), ceiling(), prefer_kids(), override)
    if FreeCAD.ActiveDocument is not document:
        FreeCAD.setActiveDocument(document.Name)
    if action == kdoc.TO_KIDS:
        FreeCADGui.activateWorkbench(KIDS_WORKBENCH)   # Activated() shows the shelf's level
    elif action == kdoc.TO_REGULAR:
        FreeCADGui.activateWorkbench(regular_workbench())
    elif in_kids():
        from freecad.kids import shelf
        shelf.show()                                   # the new document's level
    return action


def _remember_if_kids(document):
    if document.FileName and kdoc.level_of(document) is not None:
        from freecad.kids import gallery
        gallery.remember(document.FileName)


def _opened(name, override):
    if name in FreeCAD.listDocuments():
        try:
            _remember_if_kids(FreeCAD.getDocument(name))
            apply(FreeCAD.getDocument(name), override)
        except Exception as exc:
            FreeCAD.Console.PrintError("Kids: choosing a mode for %s: %r\n" % (name, exc))


def _brought_forward():
    if in_kids():
        from freecad.kids import shelf
        shelf.show()                                   # this document's level


class _Observer:
    """An App document observer: hears every new or opened document, and
    which one is in front."""

    def slotActivateDocument(self, _document):  # noqa: N802 (FreeCAD API)
        QtCore.QTimer.singleShot(0, _brought_forward)

    def slotFinishSaveDocument(self, document, _path):  # noqa: N802 (FreeCAD API)
        try:
            _remember_if_kids(document)
        except Exception as exc:
            FreeCAD.Console.PrintError("Kids: noting a saved file: %r\n" % (exc,))

    def slotDeletedDocument(self, _document):  # noqa: N802 (FreeCAD API)
        if in_kids():
            from freecad.kids import gallery
            gallery.show_if_empty()      # the last one closed: what next?

    def slotCreatedDocument(self, document):  # noqa: N802 (FreeCAD API)
        global _override
        from freecad.kids import gallery
        if gallery.panel() is not None:
            QtCore.QTimer.singleShot(0, gallery.hide)   # something is open now
        override, _override = _override, None
        name = document.Name
        QtCore.QTimer.singleShot(0, lambda: _opened(name, override))


# -- the File menu's explicit opens ------------------------------------------------------


def _ask_file(title):
    path, _filter = QtWidgets.QFileDialog.getOpenFileName(
        FreeCADGui.getMainWindow(), title, _start_dir(), "FreeCAD files (*.FCStd *.fcstd)")
    return path or None


def _start_dir():
    path = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General").GetString(
        "FileOpenSavePath", "")
    return path if path and os.path.isdir(path) else os.path.expanduser("~")


def open_in(path, override):
    """Open ``path`` (or bring it forward if already open) in the given mode."""
    global _override
    for document in FreeCAD.listDocuments().values():
        if document.FileName and os.path.normcase(os.path.abspath(document.FileName)) \
                == os.path.normcase(os.path.abspath(path)):
            return apply(document, override)
    _override = override
    try:
        # (FreeCADGui.open does nothing when called from Python here: measured
        # on 26.3. openDocument also makes the 3D view.)
        FreeCAD.openDocument(path)               # the observer takes the override
    finally:
        _override = None
    return override


class _OpenIn:
    def __init__(self, override, text, tip):
        self.override, self.text, self.tip = override, text, tip

    def GetResources(self):
        from freecad.kids.init_gui import ICONS
        return {"MenuText": self.text, "ToolTip": self.tip,
                "Pixmap": os.path.join(ICONS, "kids.svg")}

    def IsActive(self):
        return True

    def Activated(self):
        path = _ask_file(self.text.rstrip("…"))
        if path:
            open_in(path, self.override)


OPEN_IN_KIDS = "Kids_OpenInKids"
OPEN_IN_FREECAD = "Kids_OpenInFreeCAD"
SWITCH_TO_KIDS = "Kids_SwitchToKids"
SWITCH_TO_FREECAD = "Kids_SwitchToFreeCAD"


def switch_to_kids():
    """Kids mode over whatever is open. Returns True if the mode changed."""
    if in_kids():
        return False
    FreeCADGui.activateWorkbench(KIDS_WORKBENCH)
    return True


def switch_to_freecad():
    """Back to ordinary FreeCAD, in the last other workbench used."""
    if not in_kids():
        return False
    FreeCADGui.activateWorkbench(regular_workbench())
    return True


class _Switch:
    def __init__(self, to_kids):
        self.to_kids = to_kids

    def GetResources(self):
        from freecad.kids.init_gui import ICONS
        if self.to_kids:
            return {"MenuText": "Kids mode", "Pixmap": os.path.join(ICONS, "kids.svg"),
                    "ToolTip": "Switch to kids mode. Everything open stays open"}
        return {"MenuText": "FreeCAD mode", "Pixmap": os.path.join(ICONS, "freecad_mode.svg"),
                "ToolTip": "Switch to ordinary FreeCAD. Everything open stays open"}

    def IsActive(self):
        return in_kids() != self.to_kids

    def Activated(self):
        (switch_to_kids if self.to_kids else switch_to_freecad)()


#: The toolbar holding FreeCAD's workbench selector.
WORKBENCH_TOOLBAR = "Workbench"


class _FileMenu:
    """Adds the two opens after File > Open, and the two switches after
    View > Workbench, in every workbench."""

    def modifyMenuBar(self):  # noqa: N802 (FreeCAD API)
        # Each goes straight after Open, so the last one listed comes first.
        return [{"insert": OPEN_IN_FREECAD, "menuItem": "Std_Open", "after": ""},
                {"insert": OPEN_IN_KIDS, "menuItem": "Std_Open", "after": ""},
                {"insert": SWITCH_TO_FREECAD, "menuItem": "Std_Workbench", "after": ""},
                {"insert": SWITCH_TO_KIDS, "menuItem": "Std_Workbench", "after": ""}]

    def modifyToolBars(self):  # noqa: N802 (FreeCAD API)
        # Beside the workbench selector. Kids mode hides that toolbar; its own
        # toolbar ends with the way back.
        return [{"append": SWITCH_TO_KIDS, "toolBar": WORKBENCH_TOOLBAR}]


def start():
    """Called once when FreeCAD's GUI loads the addon."""
    global _observer
    if _observer is not None:
        return
    FreeCADGui.addCommand(OPEN_IN_KIDS, _OpenIn(
        kdoc.TO_KIDS, "Open in kids mode…", "Open a file in kids mode, whatever it was made in"))
    FreeCADGui.addCommand(OPEN_IN_FREECAD, _OpenIn(
        kdoc.TO_REGULAR, "Open in FreeCAD mode…",
        "Open a file in ordinary FreeCAD, even one made in kids mode"))
    FreeCADGui.addCommand(SWITCH_TO_KIDS, _Switch(True))
    FreeCADGui.addCommand(SWITCH_TO_FREECAD, _Switch(False))
    FreeCADGui.addWorkbenchManipulator(_FileMenu())
    _observer = _Observer()
    FreeCAD.addDocumentObserver(_observer)
    FreeCADGui.getMainWindow().workbenchActivated.connect(_workbench_changed)
    _workbench_changed(active_workbench())
