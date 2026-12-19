"""Blocks, the building part: click to put blocks down and stack them.

- Click the floor to put down a block. Next to the build it joins it;
  anywhere else it starts a new build.
- Click the side of a block to stack one there. An outline cube shows where
  it will go, red where it can't ("under the floor").
- Right-click a block to take it away.
- Esc or Enter stops; the build is left selected (not before: the
  selection colour would hide its own).

Each block is one undo step ("Add block", "Take block away"), so Ctrl+Z
works while building. The document side is freecad.kids.blocks.

Like the Draw tool, a Qt event filter on the 3D view takes left clicks (and
right clicks on a block) and lets the wheel, other buttons and mouse moves
through, so the view can still be turned and zoomed while building.
"""
import contextlib

import FreeCAD
import FreeCADGui
from pivy import coin
from PySide6 import QtCore

from freecad.kids import blocks, resize, tiers

GOOD = (1.0, 0.78, 0.0)  # yellow, like the hot resize arrow
BAD = (0.93, 0.22, 0.2)
GHOST = 1.02             # the outline cube is a touch bigger, so it shows on the faces

HINT_START = "Click on the floor to put down a block.\nEsc or Enter to stop."
HINT_MORE = ("Click the side of a block to stack another one on it.\n"
             "Right-click a block to take it away. Esc or Enter to stop.")

_VIEW_PROPS = ("ShapeColor", "Transparency")
_KEYS = (QtCore.Qt.Key_Escape, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)


def _alive(obj):
    if obj is None:
        return False
    try:
        doc = obj.Document
        return doc is not None and doc.getObject(obj.Name) is obj
    except Exception:
        return False


def _looks(obj):
    vo = getattr(obj, "ViewObject", None)
    return {p: getattr(vo, p) for p in _VIEW_PROPS if vo is not None and hasattr(vo, p)}


def show_build(obj, looks=None):
    """The build shows as one thing: its blocks hidden inside it, its looks kept."""
    vo = getattr(obj, "ViewObject", None)
    if vo is None:
        return
    for prop, value in (looks or {}).items():
        with contextlib.suppress(Exception):
            setattr(vo, prop, value)
    vo.Visibility = True
    if obj.TypeId == "Part::MultiFuse":
        for child in obj.Shapes:
            cvo = getattr(child, "ViewObject", None)
            if cvo is not None:
                cvo.Visibility = False


class BlockTool(QtCore.QObject):
    """Building with blocks in the active 3D view. Ends by itself."""

    def __init__(self, build=None, on_hint=None, on_end=None, level=None):
        super().__init__()
        self.level = level        # a new document is stamped with this one
        self.on_hint = on_hint or (lambda text: None)
        self.on_end = on_end or (lambda build: None)
        if FreeCAD.ActiveDocument is None:
            FreeCAD.newDocument()
        self.doc = FreeCAD.ActiveDocument
        self.view = FreeCADGui.ActiveDocument.ActiveView
        self.gl = resize.gl_widget()
        self.maths = resize.ViewMaths(self.view, self.gl)
        self.current = build if build is not None and blocks.is_blocks(build) else None
        self.target = None
        self._ate_right = False
        self.active = True          # before the event filter: it fires at once
        self._build_nodes()
        self._watched = [w for w in (self.gl, self.gl.focusProxy()) if w is not None]
        for w in self._watched:
            w.installEventFilter(self)
        self.gl.setCursor(QtCore.Qt.CrossCursor)
        FreeCADGui.Selection.clearSelection()
        self.on_hint(HINT_MORE if self.current is not None else HINT_START)

    # -- the outline cube --------------------------------------------------------------

    def _build_nodes(self):
        self.root = coin.SoSeparator()
        self.root.setName("KidsBlocks")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.switch = coin.SoSwitch()
        ghost = coin.SoSeparator()
        self.xf = coin.SoTransform()
        self.colour = coin.SoBaseColor()
        self.colour.rgb = GOOD
        style = coin.SoDrawStyle()
        style.style = coin.SoDrawStyle.LINES
        style.lineWidth = 3
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        cube = coin.SoCube()
        cube.width = cube.height = cube.depth = blocks.SIZE * GHOST
        for n in (self.xf, light, self.colour, style, cube):
            ghost.addChild(n)
        self.switch.addChild(ghost)
        self.switch.whichChild = coin.SO_SWITCH_NONE
        self.root.addChild(self.switch)
        self.view.getSceneGraph().addChild(self.root)

    def _show(self, target):
        if target is None or target.add is None:
            self.switch.whichChild = coin.SO_SWITCH_NONE
            return
        frame = target.build.Placement if target.build is not None else FreeCAD.Placement()
        where = blocks.cube_placement(frame, target.add)
        half = blocks.SIZE / 2
        centre = where.multVec(FreeCAD.Vector(half, half, half))
        self.xf.translation.setValue(centre.x, centre.y, centre.z)
        q = where.Rotation.Q
        self.xf.rotation.setValue(q[0], q[1], q[2], q[3])
        self.colour.rgb = BAD if target.reason else GOOD
        self.switch.whichChild = 0

    # -- where the mouse is --------------------------------------------------------------

    def builds(self):
        return [o for o in tiers.visible(self.doc) if blocks.is_blocks(o)]

    def aim(self, origin, direction):
        """What a click along this ray would do (a blocks.Target, or None)."""
        if not _alive(self.current) or not blocks.is_blocks(self.current):
            self.current = None
        direction = FreeCAD.Vector(direction).normalize()
        return blocks.target(self.builds(), FreeCAD.Vector(origin), direction, self.current)

    def _ray(self, event):
        return self.maths.ray(self.maths.coin_pos(event))

    def _track(self, event):
        self.target = self.aim(*self._ray(event))
        self._show(self.target)
        if self.target is not None and self.target.reason:
            self.on_hint(self.target.reason)
        else:
            self.on_hint(HINT_MORE if self.current is not None else HINT_START)

    # -- events --------------------------------------------------------------------------

    def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
        if not self.active:
            return False
        try:
            t = event.type()
            if t == QtCore.QEvent.MouseMove:
                self._track(event)
                return False                       # FreeCAD still sees it: navigation
            if t in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick):
                if event.button() == QtCore.Qt.LeftButton:
                    if t == QtCore.QEvent.MouseButtonPress:
                        self._track(event)
                        self.put(self.target)
                    return True
                if event.button() == QtCore.Qt.RightButton:
                    self._track(event)
                    self._ate_right = self.target is not None and self.target.hit is not None
                    if self._ate_right and t == QtCore.QEvent.MouseButtonPress:
                        self.take(self.target)
                    return self._ate_right
            if t == QtCore.QEvent.MouseButtonRelease:
                if event.button() == QtCore.Qt.LeftButton:
                    return True
                if event.button() == QtCore.Qt.RightButton and self._ate_right:
                    return True
            if t == QtCore.QEvent.ContextMenu and self._ate_right:
                self._ate_right = False
                return True
            if t == QtCore.QEvent.ShortcutOverride and event.key() in _KEYS:
                event.accept()                     # ours, not FreeCAD's shortcuts
                return True
            if t == QtCore.QEvent.KeyPress and event.key() in _KEYS:
                self.stop()
                return True
        except Exception as exc:  # never let a bug here swallow every click
            FreeCAD.Console.PrintError("Kids blocks: %r\n" % (exc,))
            self.stop()
        return False

    # -- changing the build --------------------------------------------------------------

    def put(self, target):
        """Fill target.add. Returns the build, or None if nothing went down."""
        if target is None or target.add is None:
            return None
        if target.reason:
            self.on_hint(target.reason)
            return None
        old = target.build
        looks = _looks(old) if old is not None else {}
        doc = self.doc
        doc.openTransaction("Add block")
        try:
            build = (blocks.start(doc, target.add, self.level) if old is None
                     else blocks.add(old, target.add))
            show_build(build, looks)
        except Exception:
            doc.abortTransaction()
            doc.recompute()
            raise
        doc.commitTransaction()
        self._now(build)
        return build

    def take(self, target):
        """Take away the block at target.hit. Returns the build, or None if it is gone."""
        if target is None or target.hit is None or target.build is None:
            return None
        looks = _looks(target.build)
        doc = self.doc
        doc.openTransaction("Take block away")
        try:
            build = blocks.remove(target.build, target.hit)
            if build is not None:
                show_build(build, looks)
        except Exception:
            doc.abortTransaction()
            doc.recompute()
            raise
        doc.commitTransaction()
        self._now(build)
        return build

    def _now(self, build):
        self.current = build
        self.target = None
        self._show(None)
        # Not selected while building: the selection colour would hide its own,
        # and the action bar would keep jumping. Stopping selects it.
        FreeCADGui.Selection.clearSelection()
        self.on_hint(HINT_MORE if build is not None else HINT_START)

    # -- the end -------------------------------------------------------------------------

    def stop(self):
        if not self.active:
            return
        self.active = False
        for w in self._watched:
            with contextlib.suppress(RuntimeError):
                w.removeEventFilter(self)
        with contextlib.suppress(RuntimeError):
            self.gl.unsetCursor()
        with contextlib.suppress(RuntimeError):     # the view was closed under us
            self.view.getSceneGraph().removeChild(self.root)
        build = self.current if _alive(self.current) else None
        if build is not None:
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(build)
        self.on_end(build)
