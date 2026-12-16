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
block build selected it goes on with that one.

Armed state is shown three ways, never by colour alone: the tile stays pressed,
its label gains an arrow, and the hint above the tiles says what happens next.

Accessibility floor: tiles are 96 px logical (well over 44 px at any Windows
scaling), focusable, and carry an accessible name and a tooltip.
"""
import os

import FreeCADGui
from PySide6 import QtCore, QtGui, QtWidgets

import FreeCAD
from freecad.kids import catalog, placement, shell
from freecad.kids import doc as kdoc

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")
TILE = 96
ICON = 56
COLUMNS = 2

HINT_IDLE = "Pick a shape."
HINT_ARMED = (
    "Click on the ground to put your {label} down.\n"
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


class _GroundClick:
    """Listens for one left click (or Esc) in a 3D view, then detaches."""

    def __init__(self, view, on_point, on_cancel):
        self.view, self.on_point, self.on_cancel = view, on_point, on_cancel
        self._mouse = view.addEventCallback("SoMouseButtonEvent", self._on_mouse)
        self._key = view.addEventCallback("SoKeyboardEvent", self._on_key)

    def _on_mouse(self, info):
        if info.get("State") != "DOWN" or info.get("Button") != "BUTTON1":
            return
        at = ground_hit(self.view, info["Position"])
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
        layout = QtWidgets.QVBoxLayout(body)
        self.hint = QtWidgets.QLabel(HINT_IDLE, body)
        self.hint.setWordWrap(True)
        font = self.hint.font()
        font.setPointSizeF(font.pointSizeF() * 1.2)
        self.hint.setFont(font)
        layout.addWidget(self.hint)
        # The tiles scroll under the hint: more shapes than fit a short screen.
        tiles = QtWidgets.QWidget()
        self.grid = QtWidgets.QGridLayout(tiles)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setAlignment(QtCore.Qt.AlignTop)
        self.scroll = QtWidgets.QScrollArea(body)
        self.scroll.setWidget(tiles)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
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
        self._escape = QtGui.QShortcut(QtGui.QKeySequence("Esc"), self, self.disarm)

    # -- contents -------------------------------------------------------------

    def set_level(self, level):
        shapes = catalog.shapes_for_level(level) or catalog.shapes_for_level(kdoc.DEFAULT_LEVEL)
        if level == self.level and self.tiles:
            return
        self.disarm()
        for tile in self.tiles.values():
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
        rows = (len(shapes) + COLUMNS - 1) // COLUMNS
        self.grid.addWidget(self.draw_tile, rows, 0)
        self.grid.addWidget(self.blocks_tile, rows, 1)
        self.level = level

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
            self.drawing = draw.DrawTool(on_hint=self.hint.setText, on_end=self._drawn)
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
        self.hint.setText(HINT_IDLE)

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
                                                on_end=self._built)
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
        self.hint.setText(HINT_IDLE)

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
        self.hint.setText(HINT_IDLE)

    def place(self, shape, at):
        """Put the shape down at (x, y), or in the next free spot when at is None."""
        from freecad.kids import commands

        self.disarm()
        return commands.add_shape(shape, at=at)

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


def show():
    """Show the shelf for the active document's level, creating it on first use."""
    global _shelf
    window = FreeCADGui.getMainWindow()
    if _shelf is None:
        _shelf = Shelf(window)
        window.addDockWidget(QtCore.Qt.RightDockWidgetArea, _shelf)
    document = FreeCAD.ActiveDocument
    level = (kdoc.level_of(document) if document else None) or kdoc.DEFAULT_LEVEL
    _shelf.set_level(level)
    _shelf.show()
    return _shelf


def hide():
    if _shelf is not None:
        _shelf.disarm()
        _shelf.hide()
