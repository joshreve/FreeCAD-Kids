"""Which interface a document opens in, and the File menu's two explicit opens.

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
"""
import os

import FreeCADGui
from PySide6 import QtCore, QtWidgets

import FreeCAD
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


def prefer_kids():
    return _params().GetBool("OpenKidsFilesInKids", True)


def in_kids():
    wb = FreeCADGui.activeWorkbench()
    return wb is not None and wb.name() == KIDS_WORKBENCH


# -- remembering the workbench kids mode was entered from ---------------------------------


def _workbench_changed(name):
    global _last_regular
    if name and name != KIDS_WORKBENCH:
        _last_regular = name


def regular_workbench():
    """The workbench to leave kids mode for: the last other one used."""
    if _last_regular and _last_regular in FreeCADGui.listWorkbenches():
        return _last_regular
    start = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General").GetString(
        "AutoloadModule", "")
    if start and start != KIDS_WORKBENCH and start in FreeCADGui.listWorkbenches():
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


def _opened(name, override):
    if name in FreeCAD.listDocuments():
        try:
            apply(FreeCAD.getDocument(name), override)
        except Exception as exc:
            FreeCAD.Console.PrintError("Kids: choosing a mode for %s: %r\n" % (name, exc))


class _Observer:
    """An App document observer: hears every new or opened document."""

    def slotCreatedDocument(self, document):  # noqa: N802 (FreeCAD API)
        global _override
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


class _FileMenu:
    """Adds the two opens after File > Open in every workbench."""

    def modifyMenuBar(self):  # noqa: N802 (FreeCAD API)
        # Each goes straight after Open, so the last one listed comes first.
        return [{"insert": OPEN_IN_FREECAD, "menuItem": "Std_Open", "after": ""},
                {"insert": OPEN_IN_KIDS, "menuItem": "Std_Open", "after": ""}]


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
    FreeCADGui.addWorkbenchManipulator(_FileMenu())
    _observer = _Observer()
    FreeCAD.addDocumentObserver(_observer)
    FreeCADGui.getMainWindow().workbenchActivated.connect(_workbench_changed)
    wb = FreeCADGui.activeWorkbench()
    if wb is not None:
        _workbench_changed(wb.name())
