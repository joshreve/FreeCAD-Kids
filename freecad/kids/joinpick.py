"""Joining by clicking, level 4 (Build): the side of one shape, then the side
of the shape it goes on.

Started by the action bar's **Join**, with a kind (joints.KINDS) chosen on its
second row:

- Click a side (a face) of the shape that moves. A dot marks it.
- Click a side of another shape: the first one moves there, face to face.
- For **Slide**, one more click: an edge, straight, that points the way it
  slides (an edge of either shape, or of any other).
- Backspace or a right click takes the last click back, or with none, stops
  (``on_stop``), as Esc does.

A finished pick calls ``on_done(pick)``, a ``Pick``; the caller joins (one
undo step) and may hand an error back with ``refuse``, which starts the pick
again with the reason as the hint. Nothing here changes the document. Faces
are found with the view's own pick (``getObjectInfo``), which names the
shape itself even inside an assembly or a group's result; FreeCAD keeps
highlighting what is under the mouse, since mouse moves pass through. Drawn
under an ``SoAnnotation``; a Qt event filter takes the left clicks only.
"""
import contextlib
from dataclasses import dataclass

import FreeCAD
from pivy import coin
from PySide6 import QtCore

from freecad.kids import joints, reference, resize

DOT = (0.96, 0.71, 0.0)      # the yellow of the icons: "this one"

HINT_FIRST = "Click a side of the shape that moves.\nEsc to stop."
HINT_SECOND = "Now click the side it goes on, on another shape.\nBackspace goes back."
HINT_EDGE = "Click an edge that points the way it slides.\nBackspace goes back."
NOT_A_SIDE = "Click on a side of a shape, not its edge or corner."
NOT_AN_EDGE = "Click a straight edge: the way it slides."
SAME_SHAPE = "That is the same shape. Click a side of another one."

_KEYS = (QtCore.Qt.Key_Escape, QtCore.Qt.Key_Backspace)


@dataclass
class Pick:
    """What was clicked: ``mover`` and its face go on ``target``'s face."""
    mover: object
    mover_face: str
    target: object
    target_face: str
    kind: str
    direction: tuple = None      # Slide only: a world vector


def element_kind(name):
    """"Face", "Edge", "Vertex" or None, from an element name like Face3."""
    for k in ("Face", "Edge", "Vertex"):
        if name and name.startswith(k) and name[len(k):].isdigit():
            return k
    return None


def straight_direction(obj, edge_name):
    """An edge's direction in the world, or None if it is not straight."""
    try:
        edge = obj.Shape.getElement(edge_name)
    except Exception:
        return None
    if edge.Curve.TypeId not in ("Part::GeomLine", "Part::GeomLineSegment"):
        return None
    a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
    d = b - a
    if d.Length < 1e-9:
        return None
    d.normalize()
    return (d.x, d.y, d.z)


def shape_at(doc, info):
    """The document shape a pick names, if it can be joined at all."""
    if not info:
        return None
    obj = doc.getObject(info.get("Object", ""))
    if obj is None or reference.is_reference(obj) or joints.is_assembly(obj):
        return None
    if joints.is_joint(obj) or joints.is_ground(obj):     # a marker, not a shape
        return None
    return obj


def pick(view, coin_pos, element=None):
    """(shape, info) under the mouse, looking past the joint markers: the
    stock padlock and joint frames are drawn on top of everything, and a
    child aiming at the shape behind one means the shape. With ``element``
    ("Face" or "Edge"), the first one of those on that same shape: an edge
    is picked a few pixels wide, and a small face (an axle's end) can be all
    edge to a child's click (measured on 1.1). (None, None) if no shape is
    there."""
    doc = FreeCAD.ActiveDocument
    if doc is None:
        return None, None
    at = (int(coin_pos[0]), int(coin_pos[1]))
    try:
        hits = view.getObjectsInfo(at) or []
    except Exception:
        hits = []
    if not hits:
        one = view.getObjectInfo(at)
        hits = [one] if one else []
    first = None
    for info in hits:
        obj = doc.getObject(info.get("Object", ""))
        if obj is not None and (joints.is_joint(obj) or joints.is_ground(obj)):
            continue
        if first is None:
            first = info
        elif info.get("Object") != first.get("Object"):
            break                                   # never through to a shape behind
        if element is None or str(info.get("Component", "")).startswith(element):
            return shape_at(doc, info), info
    if first is None:
        return None, None
    return shape_at(doc, first), first


class JoinPicker(QtCore.QObject):
    """Clicking two faces (and for Slide, an edge) in the active 3D view."""

    def __init__(self, kind, on_done, on_hint=None, on_stop=None):
        super().__init__()
        import FreeCADGui
        self.kind = kind
        self.on_done = on_done
        self.on_hint = on_hint or (lambda text: None)
        self.on_stop = on_stop or (lambda: None)
        self.doc = FreeCAD.ActiveDocument
        self.view = FreeCADGui.ActiveDocument.ActiveView
        self.gl = resize.gl_widget()
        self.maths = resize.ViewMaths(self.view, self.gl)
        self.drag = False            # (the action bar asks its handles this)
        self.first = None            # (obj, face, point)
        self.second = None           # (obj, face, point): Slide waits for its edge
        self.active = True
        self._build_nodes()
        self._watched = [w for w in (self.gl, self.gl.focusProxy()) if w is not None]
        for w in self._watched:
            w.installEventFilter(self)
        self.gl.setCursor(QtCore.Qt.PointingHandCursor)
        self.on_hint(self.hint())

    def hint(self):
        if self.first is None:
            return HINT_FIRST
        if self.second is None:
            return HINT_SECOND
        return HINT_EDGE

    def set_kind(self, kind):
        """The kind changed on the bar. Leaving Slide drops a waiting edge step."""
        self.kind = kind
        if self.second is not None and kind != joints.SLIDE:
            self._finish(None)
            return
        self.on_hint(self.hint())

    # -- clicks -------------------------------------------------------------------

    def click(self, obj, element, point=None):
        """A click on ``element`` (Face3, Edge2...) of ``obj``. For tests too.
        Returns True if it was taken."""
        if obj is None:
            return False
        what = element_kind(element)
        if self.first is not None and self.second is not None:      # Slide's edge
            direction = straight_direction(obj, element) if what == "Edge" else None
            if direction is None:
                self.on_hint(NOT_AN_EDGE)
                return False
            self._finish(direction)
            return True
        if what != "Face":
            self.on_hint(NOT_A_SIDE)
            return False
        if self.first is None:
            why = joints.why_not(obj)
            if why:
                self.on_hint(why)
                return False
            self.first = (obj, element, point)
            self.refresh()
            self.on_hint(HINT_SECOND)
            return True
        mover = self.first[0]
        if obj == mover:
            self.on_hint(SAME_SHAPE)
            return False
        why = joints.problem(obj, mover, self.kind)
        if why:
            self.on_hint(why)
            return False
        self.second = (obj, element, point)
        if self.kind == joints.SLIDE:
            self.refresh()
            self.on_hint(HINT_EDGE)
            return True
        self._finish(None)
        return True

    def _finish(self, direction):
        (mover, mface, _p), (target, tface, _q) = self.first, self.second
        pick = Pick(mover, mface, target, tface, self.kind, direction)
        self.first = self.second = None
        self.refresh()
        self.on_hint(HINT_FIRST)
        self.on_done(pick)

    def refuse(self, reason):
        """The join could not be made: start again, saying why."""
        self.first = self.second = None
        self.refresh()
        self.on_hint(reason)

    def take_back(self):
        if self.second is not None:
            self.second = None
        elif self.first is not None:
            self.first = None
        else:
            self.stop()
            return
        self.refresh()
        self.on_hint(self.hint())

    def _clicked(self, event):
        edge = self.kind == joints.SLIDE and self.second is not None
        obj, info = pick(self.view, self.maths.coin_pos(event), "Edge" if edge else "Face")
        if obj is None:
            self.on_hint(self.hint() if self.first is None else NOT_A_SIDE)
            return
        point = FreeCAD.Vector(info.get("x", 0), info.get("y", 0), info.get("z", 0))
        self.click(obj, info.get("Component", ""), point)

    # -- drawing on screen ------------------------------------------------------------

    def _build_nodes(self):
        self.root = coin.SoAnnotation()
        self.root.setName("KidsJoinPick")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        colour = coin.SoBaseColor()
        colour.rgb = DOT
        self.root.addChild(colour)
        self.coords = coin.SoCoordinate3()
        self.dots = coin.SoMarkerSet()
        self.dots.markerIndex = coin.SoMarkerSet.CIRCLE_FILLED_9_9
        self.root.addChild(self.coords)
        self.root.addChild(self.dots)
        self.view.getSceneGraph().addChild(self.root)
        self.refresh()

    def refresh(self, **_ignored):
        pts = [tuple(p[2]) for p in (self.first, self.second)
               if p is not None and p[2] is not None]
        self.coords.point.setValues(0, len(pts), pts)
        self.coords.point.setNum(len(pts))
        self.dots.numPoints = len(pts)

    # -- events -------------------------------------------------------------------------

    def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
        if not self.active:
            return False
        try:
            t = event.type()
            # A click acts on its release: acting on the press would end the
            # pick and leave the release to FreeCAD, which selects whatever is
            # under the mouse (the new joint's marker).
            if t in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick) and (
                    event.button() in (QtCore.Qt.LeftButton, QtCore.Qt.RightButton)):
                return True
            if t == QtCore.QEvent.MouseButtonRelease:
                if event.button() == QtCore.Qt.LeftButton:
                    self._clicked(event)
                    return True
                if event.button() == QtCore.Qt.RightButton:
                    self.take_back()
                    return True
            if t == QtCore.QEvent.ContextMenu:
                return True
            if t == QtCore.QEvent.ShortcutOverride and event.key() in _KEYS:
                event.accept()
                return True
            if t == QtCore.QEvent.KeyPress and event.key() in _KEYS:
                if event.key() == QtCore.Qt.Key_Escape:
                    self.stop()
                else:
                    self.take_back()
                return True
        except Exception as exc:  # never let a bug here swallow every click
            FreeCAD.Console.PrintError("Kids join: %r\n" % (exc,))
            self.stop()
        return False

    def stop(self):
        if self.active:
            self.remove()
            self.on_stop()

    def remove(self):
        """Take the dots and the event filter away (no callback)."""
        if not self.active:
            return
        self.active = False
        for w in self._watched:
            with contextlib.suppress(RuntimeError):
                w.removeEventFilter(self)
        with contextlib.suppress(RuntimeError):
            self.gl.unsetCursor()
        with contextlib.suppress(RuntimeError):
            self.view.getSceneGraph().removeChild(self.root)
