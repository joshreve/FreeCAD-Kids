"""The start gallery: what to make, when kids mode has nothing open.

A panel over the window with big tiles: **Start fresh** (a new document at
the shelf's level), **Open…**, each lesson (freecad.kids.lessons: a copy of
the lesson file in the child's own folder, opened in kids mode), and the
recent kids files with their pictures. It appears when kids mode starts with
no document open and when the last one closes, and from **New…** on the Kids
toolbar. Not now (or Esc) puts it away.
"""
import os

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtGui, QtWidgets

from freecad.kids import lessons

COMMAND = "Kids_New"
ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")
TILE = 132

_panel = None


PREFS = "User parameter:BaseApp/Preferences/Mod/Kids"
RECENT = "KidsRecent"     # kids files opened or saved, newest first, one per line


def remember(path):
    """Note a kids file as just used. FreeCAD's own recent list cannot be
    added to from Python (measured: no API, and FreeCADGui.open does nothing
    from a macro), so kids mode keeps its own."""
    params = FreeCAD.ParamGet(PREFS)
    paths = params.GetString(RECENT, "").splitlines()
    params.SetString(RECENT, "\n".join(lessons.remembered(paths, path)))


def recent_paths():
    """Kids mode's own recent files, then FreeCAD's, newest first."""
    ours = FreeCAD.ParamGet(PREFS).GetString(RECENT, "").splitlines()
    group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
    count = group.GetInt("RecentFiles", 4) or 4
    return ours + [group.GetString("MRU%d" % i, "") for i in range(max(count, 10))]


def _tile(text, icon, tip, on_click):
    tile = QtWidgets.QToolButton()
    tile.setText(text)
    tile.setIcon(icon)
    tile.setIconSize(QtCore.QSize(64, 64))
    tile.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
    tile.setFixedSize(TILE, TILE)
    tile.setToolTip(tip)
    tile.setAccessibleName(text)
    tile.setProperty("kidsTile", True)
    font = tile.font()
    font.setPointSizeF(font.pointSizeF() * 1.1)
    tile.setFont(font)
    tile.clicked.connect(on_click)
    return tile


def _icon(name):
    return QtGui.QIcon(os.path.join(ICONS, name))


def _thumbnail(info):
    if info.thumbnail:
        pixmap = QtGui.QPixmap()
        if pixmap.loadFromData(info.thumbnail):
            return QtGui.QIcon(pixmap)
    return _icon("kids.svg")


class Gallery(QtWidgets.QFrame):
    def __init__(self, window):
        super().__init__(window)
        self.setObjectName("KidsGallery")
        from freecad.kids import style
        # The theme's colours, as it draws the main window: under the dark
        # theme palette(window) is light while the theme's text is white.
        text = style.themed_text(window)
        self.setStyleSheet(
            "#KidsGallery { background: %s; border: 2px solid palette(highlight);"
            " border-radius: 14px; } #KidsGallery QLabel { color: %s; }"
            % (style.themed_window(window).name(), text.name())
            + style.shelf_sheet(text).replace("#KidsShelfBody", "#KidsGallery"))
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 16)
        top = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("What do you want to make?")
        font = title.font()
        font.setPointSizeF(font.pointSizeF() * 1.6)
        font.setBold(True)
        title.setFont(font)
        top.addWidget(title, 1)
        later = QtWidgets.QPushButton("Not now")
        later.setMinimumHeight(40)
        later.clicked.connect(self.close_panel)
        top.addWidget(later)
        layout.addLayout(top)

        self._row(layout, "Start", [
            _tile("Start fresh", _icon("new.svg"), "A new, empty model", self.fresh),
            _tile("Open...", _icon("open.svg"), "Open something you saved", self.open_file),
        ])
        from freecad.kids import modes
        self._row(layout, "Lessons", [
            _tile(lesson.title, _icon(lesson.icon), lesson.blurb,
                  lambda _c=False, k=lesson.key: self.lesson(k))
            for lesson in lessons.offered(modes.ceiling())])
        recent = lessons.recent_files(recent_paths())
        if recent:
            self._row(layout, "Your things", [
                _tile(info.label, _thumbnail(info), info.path,
                      lambda _c=False, p=info.path: self.open_path(p))
                for info in recent])
        self.setFixedWidth(4 * (TILE + 8) + 44)
        self.adjustSize()
        window.installEventFilter(self)
        QtWidgets.QApplication.instance().installEventFilter(self)

    def _row(self, layout, heading, tiles):
        label = QtWidgets.QLabel(heading)
        font = label.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.15)
        label.setFont(font)
        layout.addWidget(label)
        row = QtWidgets.QHBoxLayout()
        for tile in tiles:
            row.addWidget(tile)
        row.addStretch(1)
        layout.addLayout(row)

    def place(self):
        area = self.parentWidget().rect()
        self.move(area.center() - QtCore.QPoint(self.width() // 2, self.height() // 2))
        self.raise_()

    def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
        kind = event.type()
        if kind == QtCore.QEvent.Resize and watched is self.parentWidget():
            QtCore.QTimer.singleShot(0, self.place)
        elif kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress) \
                and self.isVisible() and event.key() == QtCore.Qt.Key_Escape:
            event.accept()
            if kind == QtCore.QEvent.KeyPress:
                QtCore.QTimer.singleShot(0, self.close_panel)
            return True
        return False

    # -- the choices ---------------------------------------------------------

    def fresh(self):
        self.close_panel()
        FreeCAD.newDocument()

    def open_file(self):
        self.close_panel()
        FreeCADGui.runCommand("Kids_OpenInKids")

    def open_path(self, path):
        self.close_panel()
        from freecad.kids import doc as kdoc
        from freecad.kids import modes
        modes.open_in(path, kdoc.TO_KIDS)

    def lesson(self, key):
        try:
            path = lessons.start(key)
        except OSError as exc:
            QtWidgets.QMessageBox.information(self, "Lessons", "That did not work: %s" % (exc,))
            return
        self.open_path(path)
        QtCore.QTimer.singleShot(0, _look_at_it)

    def close_panel(self):
        global _panel
        QtWidgets.QApplication.instance().removeEventFilter(self)
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.deleteLater()
        if _panel is self:
            _panel = None
        from freecad.kids import walkthrough
        walkthrough.show_first_time()        # waited for the gallery


def _look_at_it():
    """A lesson file carries no view (made headless), so it opened looking
    straight down: turn to the corner view and frame what is there. FreeCAD
    1.1 opens such a file with an assembly in it all hidden: show what the
    child should see (lessons.to_show)."""
    gui_doc = FreeCADGui.ActiveDocument
    view = getattr(gui_doc, "ActiveView", None) if gui_doc else None
    doc = FreeCAD.ActiveDocument
    if doc is not None and lessons.lesson_of(doc) is not None:
        from freecad.kids import joints
        joints.dress(doc)                    # made headless: no joint markers yet
        for obj in lessons.to_show(doc):
            if getattr(obj, "ViewObject", None) is not None:
                obj.ViewObject.Visibility = True
    if view is not None and hasattr(view, "viewIsometric"):
        view.viewIsometric()
        if FreeCAD.ActiveDocument is not None and FreeCAD.ActiveDocument.Objects:
            view.fitAll()


def show():
    """Show the gallery (again). Returns it."""
    global _panel
    hide()
    _panel = Gallery(FreeCADGui.getMainWindow())
    _panel.place()
    _panel.show()
    _panel.raise_()
    return _panel


def hide():
    if _panel is not None:
        _panel.close_panel()


def panel():
    return _panel


_coming = False


def show_if_empty():
    """On entering kids mode, or when the last document closes."""
    global _coming
    _coming = True
    QtCore.QTimer.singleShot(400, _show_if_still_empty)


def will_show():
    """True between show_if_empty and the gallery appearing (or not)."""
    return _coming


def _show_if_still_empty():
    global _coming
    _coming = False
    from freecad.kids import modes
    if modes.in_kids() and not FreeCAD.listDocuments() and _panel is None:
        show()


class _New:
    def GetResources(self):
        return {"MenuText": "New...", "ToolTip": "Start something new, or a lesson",
                "Pixmap": os.path.join(ICONS, "new.svg")}

    def IsActive(self):
        return True

    def Activated(self):
        show()


def register():
    FreeCADGui.addCommand(COMMAND, _New())
