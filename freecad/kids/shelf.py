"""The shelf: big tiles a child clicks to put shapes into the world.

One rule covers mouse and keyboard alike:

- click a tile once and it is *armed*: the next click on the ground puts the
  shape down right there;
- click the armed tile again, or press Enter on it, and the shape goes in the
  next free spot beside the others (the keyboard path, since a keyboard
  cannot point at the ground);
- Esc, or clicking a different tile, changes your mind.

Below the shapes, the **Draw** tile starts Draw & Lift (freecad.kids.draw):
click corners on the floor, close the outline, and it lifts into a solid.
Pressed while drawing; click it again (or Esc) to stop. Beside it, the
**Blocks** tile builds out of 10 mm cubes (freecad.kids.blocktool); with a
block build selected it goes on with that one. **Size reference** puts a
see-through banana (or apple, ruler, die, toy brick) beside the model
(freecad.kids.reference).

Shelves are per level, and cumulative: level 1 (Blocks) has only the Blocks
tile; level 2 (Shapes) adds the shapes and Draw. The
picker at the top changes level, offering only levels up to the ceiling (none
at all when the ceiling is level 1). Picking re-stamps a kids document; a
document not yet stamped (new, or a regular file) takes the level when the
first thing is made in it, and the pick carries on to new documents.

Armed state is shown three ways, never by colour alone: the tile stays pressed,
its label gains an arrow, and the hint above the tiles says what happens next.

Accessibility floor: tiles are 96 px logical (well over 44 px at any Windows
scaling), focusable, and carry an accessible name and a tooltip.
"""
import contextlib
import os

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtGui, QtWidgets

from freecad.kids import catalog, placement, shell
from freecad.kids import doc as kdoc

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")
TILE = 96
ICON = 56
COLUMNS = 2

HINT_IDLE = "Pick a shape."
HINT_IDLE_BLOCKS = "Click Blocks, then click the floor to put a block down."
HINT_ARMED = (
    "Click on the ground or on a shape to put your {label} down.\n"
    "Click the {label} again to put it next to the others. Esc to cancel."
)


def ground_hit(view, position):
    """(x, y) on the ground under a view position, or None if the ray misses."""
    from pivy import coin  # noqa: F401  getCameraNode() needs the SWIG wrappers loaded

    x, y = position
    point = view.getPoint(x, y)
    camera = view.getCameraNode()
    if "Perspective" in camera.getTypeId().getName().getString():
        eye = camera.position.getValue()
        origin = (eye[0], eye[1], eye[2])
        direction = (point.x - origin[0], point.y - origin[1], point.z - origin[2])
    else:
        d = view.getViewDirection()
        # The focal plane can sit below the ground; start the ray well behind it.
        origin = (point.x - d.x * 1e6, point.y - d.y * 1e6, point.z - d.z * 1e6)
        direction = (d.x, d.y, d.z)
    hit = placement.ray_to_ground(origin, direction)
    return None if hit is None else (hit[0], hit[1])


def shape_hit(view, position):
    """(x, y, z) of the point clicked on a solid shape, or None (the floor,
    the grid, nothing there)."""
    try:
        info = view.getObjectInfo(tuple(position))
    except Exception:
        return None
    if not info:
        return None
    doc = FreeCAD.ActiveDocument
    obj = doc.getObject(info.get("Object", "")) if doc is not None else None
    sub = info.get("SubName") or ""
    if obj is not None and "." in sub:          # a shape inside a joined toy
        with contextlib.suppress(Exception):
            obj = obj.getSubObject(sub[:sub.rindex(".") + 1], retType=1) or obj
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull() or not shape.Solids:
        return None
    try:
        return (float(info["x"]), float(info["y"]), float(info["z"]))
    except (KeyError, TypeError, ValueError):
        return None


class _GroundClick:
    """Listens for one left click (or Esc) in a 3D view, then detaches.
    A click on a shape gives the point on it, else the spot on the ground."""

    def __init__(self, view, on_point, on_cancel):
        self.view, self.on_point, self.on_cancel = view, on_point, on_cancel
        self._mouse = view.addEventCallback("SoMouseButtonEvent", self._on_mouse)
        self._key = view.addEventCallback("SoKeyboardEvent", self._on_key)

    def _on_mouse(self, info):
        if info.get("State") != "DOWN" or info.get("Button") != "BUTTON1":
            return
        at = shape_hit(self.view, info["Position"]) or ground_hit(self.view, info["Position"])
        # Never change the document from inside a Coin event callback.
        QtCore.QTimer.singleShot(0, lambda: self.on_point(at))

    def _on_key(self, info):
        if info.get("State") == "DOWN" and info.get("Key") == "ESCAPE":
            QtCore.QTimer.singleShot(0, self.on_cancel)

    def detach(self):
        try:
            self.view.removeEventCallback("SoMouseButtonEvent", self._mouse)
            self.view.removeEventCallback("SoKeyboardEvent", self._key)
        except Exception:
            pass  # the view was closed under us


class Shelf(QtWidgets.QDockWidget):
    def __init__(self, parent=None):
        super().__init__("Shapes", parent)
        self.setObjectName(shell.SHELF_DOCK)
        # Movable, but a child cannot close it by accident.
        self.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable)

        body = QtWidgets.QWidget(self)
        body.setObjectName("KidsShelfBody")
        from freecad.kids import style
        body.setStyleSheet(style.shelf_sheet())
        self.body = body
        layout = QtWidgets.QVBoxLayout(body)
        # The level picker: one button a level, up to the ceiling.
        self.picker = QtWidgets.QWidget(body)
        row = QtWidgets.QHBoxLayout(self.picker)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.levels = QtWidgets.QButtonGroup(self.picker)
        self.levels.setExclusive(True)
        for level, name in sorted(kdoc.LEVEL_NAMES.items()):
            button = QtWidgets.QToolButton(self.picker)
            button.setText(name.replace("&", "&&"))
            button.setCheckable(True)
            button.setObjectName("KidsLevel_%d" % level)
            button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            button.setMinimumHeight(36)
            button.setToolTip("Level %d: %s" % (level, name))
            button.setAccessibleName("Level %d: %s" % (level, name))
            self.levels.addButton(button, level)
            row.addWidget(button)
        self.levels.idClicked.connect(self.on_pick)
        layout.addWidget(self.picker)
        # A lesson's steps, when the document in front is one (freecad.kids.lessons).
        self.lesson = QtWidgets.QFrame(body)
        self.lesson.setObjectName("KidsLesson")
        self.lesson.setStyleSheet(
            "#KidsLesson { border: 2px solid palette(highlight); border-radius: 10px; }")
        box = QtWidgets.QVBoxLayout(self.lesson)
        self.lesson_title = QtWidgets.QLabel(self.lesson)
        font = self.lesson_title.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.15)
        self.lesson_title.setFont(font)
        self.lesson_text = QtWidgets.QLabel(self.lesson)
        self.lesson_text.setWordWrap(True)
        font = self.lesson_text.font()
        font.setPointSizeF(font.pointSizeF() * 1.15)
        self.lesson_text.setFont(font)
        row = QtWidgets.QHBoxLayout()
        self.lesson_back = QtWidgets.QToolButton(self.lesson)
        self.lesson_back.setText("Back")
        self.lesson_next = QtWidgets.QToolButton(self.lesson)
        self.lesson_next.setText("Next")
        for button in (self.lesson_back, self.lesson_next):
            button.setMinimumHeight(36)
            button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            button.setFocusPolicy(QtCore.Qt.NoFocus)
        self.lesson_back.clicked.connect(lambda: self.lesson_step(-1))
        self.lesson_next.clicked.connect(lambda: self.lesson_step(1))
        row.addWidget(self.lesson_back)
        row.addWidget(self.lesson_next)
        box.addWidget(self.lesson_title)
        box.addWidget(self.lesson_text)
        box.addLayout(row)
        self.lesson.hide()
        self._lesson_doc = None
        layout.addWidget(self.lesson)
        self.hint = QtWidgets.QLabel(HINT_IDLE, body)
        self.hint.setWordWrap(True)
        font = self.hint.font()
        font.setPointSizeF(font.pointSizeF() * 1.2)
        self.hint.setFont(font)
        layout.addWidget(self.hint)
        # The tiles scroll under the hint: more shapes than fit a short screen.
        tiles = QtWidgets.QWidget()
        tiles.setObjectName("KidsShelfTiles")
        self.grid = QtWidgets.QGridLayout(tiles)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setAlignment(QtCore.Qt.AlignTop)
        self.scroll = QtWidgets.QScrollArea(body)
        self.scroll.setWidget(tiles)
        self.scroll.setWidgetResizable(True)
        # Never narrower than two whole tiles: the scroll area does not pass
        # its contents' width on to the dock.
        bar = self.scroll.style().pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent)
        self.scroll.setMinimumWidth(
            COLUMNS * TILE + (COLUMNS - 1) * max(self.grid.spacing(), 6) + bar + 4)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.viewport().setAutoFillBackground(False)   # the body shows through
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll, 1)
        self.setWidget(body)

        self.tiles = {}
        self.level = None
        self.armed = None
        self._listener = None
        self.drawing = None
        self.draw_tile = None
        self.building = None
        self.blocks_tile = None
        self.reference_tile = None
        self._escape = QtGui.QShortcut(QtGui.QKeySequence("Esc"), self, self.disarm)

    def match_theme(self):
        """Tile labels in the colour the theme draws the hint in."""
        from freecad.kids import style
        text = style.themed_text(self.hint)
        if text != getattr(self, "_theme_text", None):
            self._theme_text = text
            self.body.setStyleSheet(style.shelf_sheet(text))

    # -- contents -------------------------------------------------------------

    def set_level(self, level, ceiling=None):
        self._show_picker(level, ceiling)
        if level == self.level:
            return
        shapes = catalog.shapes_for_level(level)
        self.level = level   # before disarm, so its hint is this level's
        self.disarm()
        for tile in self.tiles.values():
            # Gone now, not when the event loop next deletes: the tools move in
            # to these cells straight away.
            self.grid.removeWidget(tile)
            tile.hide()
            tile.deleteLater()
        self.tiles = {}
        for index, shape in enumerate(shapes):
            tile = self._make_tile(shape)
            self.grid.addWidget(tile, index // COLUMNS, index % COLUMNS)
            self.tiles[shape.key] = tile
        if self.draw_tile is None:
            self.draw_tile = self._tile("Draw", "draw.svg",
                                        "Draw an outline on the floor, then lift it up")
            self.draw_tile.setObjectName("KidsTile_Draw")
            self.draw_tile.clicked.connect(self.on_draw)
        if self.blocks_tile is None:
            self.blocks_tile = self._tile(
                "Blocks", "blocks.svg", "Build out of blocks: click to put them down, stack them")
            self.blocks_tile.setObjectName("KidsTile_Blocks")
            self.blocks_tile.clicked.connect(self.on_blocks)
        if self.reference_tile is None:
            self.reference_tile = self._tile(
                "Size reference", "reference.svg",
                "Put something you know beside your model, to see how big it is: "
                "a banana, an apple, a coin, a card, a battery and more")
            self.reference_tile.setObjectName("KidsTile_Reference")
            self.reference_tile.clicked.connect(self.on_reference)
        tools = {"Draw": self.draw_tile, "Blocks": self.blocks_tile,
                 "Reference": self.reference_tile}
        shown = catalog.tools_for_level(level)
        for name, tile in tools.items():
            self.grid.removeWidget(tile)
            tile.setVisible(name in shown)
        # The tools start a new row under the shapes.
        first = (len(shapes) + COLUMNS - 1) // COLUMNS * COLUMNS
        for index, name in enumerate(shown, start=first):
            self.grid.addWidget(tools[name], index // COLUMNS, index % COLUMNS)
        self.setWindowTitle(kdoc.LEVEL_NAMES.get(level, "Shapes").replace("&", "&&"))

    def _show_picker(self, level, ceiling):
        offered = kdoc.picker_levels(ceiling)
        for button in self.levels.buttons():
            button.setVisible(self.levels.id(button) in offered)
        self.picker.setVisible(len(offered) > 1)
        button = self.levels.button(level)
        if button is not None:
            button.setChecked(True)

    def on_pick(self, level):
        """A level picked on the shelf: this document's level from now on.

        Not an undo step: FreeCAD does not record Meta in undo, so the picker
        itself takes a pick back. Re-stamping marks the file changed, so the
        level is saved with it.
        """
        global _picked
        _picked = level
        document = FreeCAD.ActiveDocument
        if document is not None and kdoc.level_of(document) is not None \
                and level != self.level:
            kdoc.set_level(document, level)
        show()

    # -- a lesson's steps ------------------------------------------------------

    def show_lesson(self, document):
        """Show the steps of the lesson ``document`` is, or hide the panel."""
        from freecad.kids import lessons
        lesson = lessons.lesson_of(document)
        self._lesson_doc = document.Name if lesson is not None else None
        if lesson is None:
            self.lesson.hide()
            return
        index = max(0, min(_lesson_steps.get(document.Name, 0), len(lesson.steps) - 1))
        _lesson_steps[document.Name] = index
        self.lesson_title.setText("%s  (%d of %d)" % (lesson.title, index + 1, len(lesson.steps)))
        self.lesson_text.setText(lesson.steps[index])
        self.lesson_back.setEnabled(index > 0)
        self.lesson_next.setEnabled(index + 1 < len(lesson.steps))
        self.lesson.show()

    def lesson_step(self, delta):
        name = self._lesson_doc
        if name is None or name not in FreeCAD.listDocuments():
            return
        _lesson_steps[name] = _lesson_steps.get(name, 0) + delta
        self.show_lesson(FreeCAD.getDocument(name))

    def idle_hint(self):
        return HINT_IDLE if catalog.shapes_for_level(self.level or kdoc.DEFAULT_LEVEL) \
            else HINT_IDLE_BLOCKS

    def _make_tile(self, shape):
        tile = self._tile(shape.label, shape.icon, shape.tip)
        tile.setObjectName("KidsTile_" + shape.key)
        tile.clicked.connect(lambda _checked=False, s=shape: self.on_tile(s))
        return tile

    def _tile(self, label, icon, tip):
        tile = QtWidgets.QToolButton()
        tile.setText(label)
        tile.setIcon(QtGui.QIcon(os.path.join(ICONS, icon)))
        tile.setIconSize(QtCore.QSize(ICON, ICON))
        tile.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
        tile.setMinimumSize(TILE, TILE)
        tile.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        tile.setCheckable(True)
        tile.setProperty("kidsTile", True)      # styled by freecad.kids.style.SHELF
        tile.setFocusPolicy(QtCore.Qt.StrongFocus)
        tile.setToolTip(tip)
        font = tile.font()
        font.setPointSizeF(font.pointSizeF() * 1.25)
        tile.setFont(font)
        tile.setAccessibleName(label)
        tile.setAccessibleDescription(tip)
        return tile

    # -- the one rule ----------------------------------------------------------

    def on_tile(self, shape):
        if self.armed is shape:
            self.place(shape, None)
        else:
            self.arm(shape)

    def on_draw(self):
        """The Draw tile: start drawing, or stop if already drawing."""
        if self.drawing is not None:
            self.disarm()
            return
        self.disarm()
        from freecad.kids import draw
        if _active_3d_view() is None and FreeCAD.ActiveDocument is None:
            FreeCAD.newDocument()
        try:
            self.drawing = draw.DrawTool(on_hint=self.hint.setText, on_end=self._drawn,
                                         level=self.level)
        except Exception as exc:
            FreeCAD.Console.PrintError("Kids draw: %r\n" % (exc,))
            self.drawing = None
        self.draw_tile.setChecked(self.drawing is not None)
        self.draw_tile.setText("\u25b6 Draw" if self.drawing else "Draw")

    def _drawn(self, _lifted):
        self.drawing = None
        if self.draw_tile is not None:
            self.draw_tile.setChecked(False)
            self.draw_tile.setText("Draw")
        self.hint.setText(self.idle_hint())

    def on_reference(self):
        """The Size reference tile: a reference beside the model, selected."""
        self.disarm()
        self.reference_tile.setChecked(False)
        from freecad.kids import build
        obj = build.add_reference()
        kdoc.stamp(obj.Document, self.level)

    def on_blocks(self):
        """The Blocks tile: start building (on the selected build, if one is), or stop."""
        if self.building is not None:
            self.disarm()
            return
        chosen = FreeCADGui.Selection.getSelection()
        self.disarm()
        from freecad.kids import blocks, blocktool
        if _active_3d_view() is None and FreeCAD.ActiveDocument is None:
            FreeCAD.newDocument()
        build = chosen[0] if len(chosen) == 1 and blocks.is_blocks(chosen[0]) else None
        try:
            self.building = blocktool.BlockTool(build, on_hint=self.hint.setText,
                                                on_end=self._built, level=self.level)
        except Exception as exc:
            FreeCAD.Console.PrintError("Kids blocks: %r\n" % (exc,))
            self.building = None
        self.blocks_tile.setChecked(self.building is not None)
        self.blocks_tile.setText("\u25b6 Blocks" if self.building else "Blocks")

    def _built(self, _build):
        self.building = None
        if self.blocks_tile is not None:
            self.blocks_tile.setChecked(False)
            self.blocks_tile.setText("Blocks")
        self.hint.setText(self.idle_hint())

    def arm(self, shape):
        self.disarm()
        if FreeCAD.ActiveDocument is None:
            FreeCAD.newDocument()
        self.armed = shape
        self._show_armed(shape)
        view = _active_3d_view()
        if view is not None:
            self._listener = _GroundClick(
                view, lambda at, s=shape: self.place(s, at), self.disarm
            )

    def disarm(self):
        from freecad.kids import ruler
        ruler.stop()                          # one tool at a time
        if self.drawing is not None:
            self.drawing.stop()               # calls _drawn
        if self.building is not None:
            self.building.stop()              # calls _built
        if self._listener is not None:
            self._listener.detach()
            self._listener = None
        self.armed = None
        for key, tile in self.tiles.items():
            tile.setChecked(False)
            tile.setText(catalog.BY_KEY[key].label)
        self.hint.setText(self.idle_hint())

    def place(self, shape, at):
        """Put the shape down at (x, y), or in the next free spot when at is None."""
        from freecad.kids import commands

        self.disarm()
        return commands.add_shape(shape, at=at, level=self.level)

    def _show_armed(self, shape):
        for key, tile in self.tiles.items():
            armed = key == shape.key
            tile.setChecked(armed)
            label = catalog.BY_KEY[key].label
            tile.setText("▶ " + label if armed else label)
        self.hint.setText(HINT_ARMED.format(label=shape.label))


def _active_3d_view():
    gui_doc = FreeCADGui.ActiveDocument
    view = getattr(gui_doc, "ActiveView", None) if gui_doc else None
    return view if view is not None and hasattr(view, "addEventCallback") else None


_shelf = None
_picked = kdoc.DEFAULT_LEVEL   # the level a document not yet stamped shows
_lesson_steps = {}             # document name -> the lesson step shown


def show():
    """Show the shelf for the active document's level, creating it on first use."""
    global _shelf
    window = FreeCADGui.getMainWindow()
    if _shelf is None:
        _shelf = Shelf(window)
        window.addDockWidget(QtCore.Qt.RightDockWidgetArea, _shelf)
    from freecad.kids import modes
    ceiling = modes.ceiling()
    _shelf.set_level(kdoc.shown_level(FreeCAD.ActiveDocument, ceiling, _picked), ceiling)
    _shelf.match_theme()
    _offer_level_tools(_shelf.level)
    if FreeCAD.ActiveDocument is not None:
        _shelf.show_lesson(FreeCAD.ActiveDocument)
    else:
        _shelf.lesson.hide()
    _shelf.show()
    return _shelf


def _offer_level_tools(level):
    """The toolbar and the action bar offer what the shelf's level does."""
    from freecad.kids import actionbar, commands
    commands.show_for_level(level)
    bar = actionbar.controller()
    if bar is not None:
        bar.sync()


def hide():
    if _shelf is not None:
        _shelf.disarm()
        _shelf.hide()


def current_level():
    """The level things are being made at: what the shelf shows."""
    if _shelf is not None and _shelf.level is not None:
        return _shelf.level
    from freecad.kids import modes
    return kdoc.shown_level(FreeCAD.ActiveDocument, modes.ceiling(), _picked)
