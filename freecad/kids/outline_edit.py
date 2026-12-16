"""Reshape a drawing's outline in the 3D view: dots on its corners and sides.

- **Corner dots** (big, yellow): drag to move the corner.
- **Side dots** (small, blue), in the middle of each side: drag to bend the
  side into a curve; drag it back onto the straight line to straighten it.

The dots sit on the outline itself, in its own plane: on top of a lifted
drawing, and standing up through the middle of a spun one (so a vase's
profile is shaped where it is seen). Drags snap to the grid step, and a
change that would make the outline cross itself (or a spun outline cross its
middle line) is not taken: the dot stops where the outline was last good.
Each drag is one undo step, "Change outline"; Esc during a drag undoes it.
The document work is freecad.kids.outline (GUI-free).
"""
import contextlib
import math

import FreeCADGui
from pivy import coin
from PySide6 import QtCore

import FreeCAD
from freecad.kids import bbox, outline, placement, resize, sizing

HIT_PX = 18
CORNER = (1.0, 0.78, 0.0)
SIDE = (0.35, 0.62, 1.0)
HOT = (0.25, 0.85, 0.35)
LINE = (1.0, 0.78, 0.0)


def _marker(name, size, fallback):
    """One of FreeCAD's bigger marker bitmaps, if this FreeCAD offers it."""
    try:
        return FreeCADGui.getMarkerIndex(name, size)
    except Exception:
        return fallback


class OutlineHandles(QtCore.QObject):
    """Dots on one drawing's outline in the active 3D view. Call remove()."""

    def __init__(self, obj, on_change=None):
        super().__init__()
        self.obj = obj
        self.on_change = on_change or (lambda: None)
        self.view = FreeCADGui.ActiveDocument.ActiveView
        self.gl = resize.gl_widget()
        self.maths = resize.ViewMaths(self.view, self.gl)
        self.drag = None
        self.hot = None              # ("corner" | "side", index)
        self.dots = {}               # same key -> world point
        self.message = None          # why the last drag position was refused
        self.root = coin.SoAnnotation()
        self.root.setName("KidsOutlineHandles")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.line_coords, self.line_set = self._lines()
        big = _marker("CIRCLE_FILLED", 15, coin.SoMarkerSet.CIRCLE_FILLED_9_9)
        small = _marker("CIRCLE_FILLED", 11, coin.SoMarkerSet.CIRCLE_FILLED_9_9)
        self.corner_coords, self.corner_set = self._markers(CORNER, big)
        self.side_coords, self.side_set = self._markers(SIDE, small)
        self.hot_coords, self.hot_set = self._markers(HOT, big)
        self.view.getSceneGraph().addChild(self.root)
        self._watched = [w for w in (self.gl, self.gl.focusProxy()) if w is not None]
        for w in self._watched:
            w.installEventFilter(self)
        self._seen = None
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._watch)          # undo, moves from elsewhere
        self.timer.start(150)
        self.refresh()

    # -- drawing ---------------------------------------------------------------------

    def _lines(self):
        sep = coin.SoSeparator()
        style = coin.SoDrawStyle()
        style.lineWidth = 2
        colour = coin.SoBaseColor()
        colour.rgb = LINE
        coords, lines = coin.SoCoordinate3(), coin.SoLineSet()
        for n in (style, colour, coords, lines):
            sep.addChild(n)
        self.root.addChild(sep)
        return coords, lines

    def _markers(self, rgb, index):
        sep = coin.SoSeparator()
        colour = coin.SoBaseColor()
        colour.rgb = rgb
        coords, markers = coin.SoCoordinate3(), coin.SoMarkerSet()
        markers.markerIndex = index
        for n in (colour, coords, markers):
            sep.addChild(n)
        self.root.addChild(sep)
        return coords, markers

    @staticmethod
    def _put(coords, nodes, pts):
        coords.point.setValues(0, len(pts), [(p.x, p.y, p.z) for p in pts])
        coords.point.setNum(len(pts))
        if isinstance(nodes, coin.SoLineSet):
            nodes.numVertices.setValues(0, 1, [len(pts)])
            nodes.numVertices.setNum(1 if len(pts) >= 2 else 0)
        else:
            nodes.numPoints = len(pts)

    def _plane_z(self):
        """The outline's plane in the shape's own frame: on top of a lifted
        drawing, through the middle of a spun one."""
        return self.obj.LengthFwd.Value if outline.is_lifted(self.obj) else 0.0

    def _world(self, x, y):
        return self.obj.Placement.multVec(FreeCAD.Vector(x, y, self._plane_z()))

    def refresh(self, rescale=False):          # rescale: same call as the resize arrows
        ol = outline.editable(self.obj)
        if ol is None:
            for coords, nodes in ((self.line_coords, self.line_set),
                                  (self.corner_coords, self.corner_set),
                                  (self.side_coords, self.side_set),
                                  (self.hot_coords, self.hot_set)):
                self._put(coords, nodes, [])
            self.dots = {}
            return
        poly = [self._world(x, y) for x, y in outline.polyline(ol)]
        self._put(self.line_coords, self.line_set, poly + poly[:1])
        corners = [self._world(x, y) for x, y in ol.corners]
        sides = [self._world(*outline.side_middle(ol, i)) for i in range(len(ol.corners))]
        self.dots = {("corner", i): p for i, p in enumerate(corners)}
        self.dots.update({("side", i): p for i, p in enumerate(sides)})
        busy = self.drag["key"] if self.drag else self.hot
        self._put(self.corner_coords, self.corner_set, corners)
        self._put(self.side_coords, self.side_set, sides)
        self._put(self.hot_coords, self.hot_set, [self.dots[busy]] if busy in self.dots else [])

    def _watch(self):
        if self.drag:
            return
        try:
            state = (getattr(outline.sketch_of(self.obj), outline.PROP, ""),
                     tuple(self.obj.Placement.toMatrix().A))
        except Exception:
            return
        if state != self._seen:
            self._seen = state
            self.refresh()

    # -- input -------------------------------------------------------------------------

    def dot_at(self, pos):
        """The dot nearest a screen position (Coin pixels), if close enough.
        Corners win over sides when both are near."""
        best, best_d = None, HIT_PX * self.maths.dpr
        for key, p in self.dots.items():
            x, y = self.view.getPointOnViewport(p)
            d = math.hypot(x - pos[0], y - pos[1]) - (0.5 if key[0] == "corner" else 0)
            if d < best_d:
                best, best_d = key, d
        return best

    def _local(self, pos):
        """Where the cursor ray meets the outline's plane, in the outline's own
        (x, y) as it was when the drag began; None if it runs along the plane."""
        o, d = self.maths.ray(pos)
        pl = self.drag["placement"] if self.drag else self.obj.Placement
        n = pl.Rotation.multVec(FreeCAD.Vector(0, 0, 1))
        p0 = pl.multVec(FreeCAD.Vector(0, 0, self._plane_z()))
        den = n.dot(d)
        if abs(den) < 1e-9:
            return None
        hit = o + d * (n.dot(p0 - o) / den)
        q = pl.inverse().multVec(hit)
        return (q.x, q.y)

    def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
        try:
            t = event.type()
            if t == QtCore.QEvent.MouseMove:
                return self._on_move(event)
            if t == QtCore.QEvent.MouseButtonPress and event.button() == QtCore.Qt.LeftButton:
                return self._on_press(event)
            if t == QtCore.QEvent.MouseButtonRelease and event.button() == QtCore.Qt.LeftButton:
                return self._on_release()
            if t == QtCore.QEvent.ShortcutOverride and event.key() == QtCore.Qt.Key_Escape \
                    and self.drag:
                event.accept()
                return True
            if t == QtCore.QEvent.KeyPress and event.key() == QtCore.Qt.Key_Escape and self.drag:
                self.cancel()
                return True
        except Exception as exc:  # never let a bug here swallow every click
            FreeCAD.Console.PrintError("Kids outline: %r\n" % (exc,))
            self._abandon()
        return False

    def _on_press(self, event):
        key = self.dot_at(self.maths.coin_pos(event))
        if key is None:
            return False
        ol = outline.editable(self.obj)
        if ol is None:
            return False
        self.drag = {"key": key, "start": ol, "zmin": bbox.tight(self.obj.Shape).ZMin,
                     "placement": FreeCAD.Placement(self.obj.Placement),
                     "changed": False, "last": None}
        self.obj.Document.openTransaction("Change outline")
        self.gl.setCursor(QtCore.Qt.ClosedHandCursor)
        self.refresh()
        return True

    def _on_move(self, event):
        pos = self.maths.coin_pos(event)
        if not self.drag:
            key = self.dot_at(pos)
            if key != self.hot:
                self.hot = key
                self.gl.setCursor(QtCore.Qt.OpenHandCursor if key else QtCore.Qt.ArrowCursor)
                self.refresh()
            return False
        at = self._local(pos)
        if at is not None:
            self.move_to(at)
        return True

    def move_to(self, at):
        """Drag the held dot to ``at`` (the outline's own x, y). Returns None if
        taken, else why not (words for a child)."""
        d = self.drag
        kind, i = d["key"]
        ol = d["start"].copy()
        x, y = at                         # in the frame the drag began in
        step = resize.snap_step()
        if kind == "corner":
            ol.corners[i] = (placement.snap(x, step), placement.snap(y, step))
        else:
            ol.bulges[i] = outline.bulge_through(ol, i, (x, y), step)
        if d["last"] is not None and _same(ol, d["last"]):
            return self.message
        self.message = _refused(self.obj, ol)
        if self.message is None:
            # From the drag's starting state each time: outline.reshape may move
            # a lifted drawing's own origin, and must measure from where it began.
            self.obj.Placement = d["placement"]
            outline.write(outline.sketch_of(self.obj), d["start"])
            outline.reshape(self.obj, ol)
            sizing._keep_on(self.obj, d["zmin"])
            d["last"] = ol
            d["changed"] = True
            self.on_change()
        self.refresh()
        return self.message

    def _on_release(self):
        if not self.drag:
            return False
        doc = self.obj.Document
        if self.drag["changed"]:
            doc.commitTransaction()
        else:
            doc.abortTransaction()
        self.drag = None
        self.message = None
        self.gl.setCursor(QtCore.Qt.OpenHandCursor if self.hot else QtCore.Qt.ArrowCursor)
        self.refresh()
        self.on_change()
        return True

    def cancel(self):
        if not self.drag:
            return
        self.obj.Document.abortTransaction()
        self.obj.Document.recompute()
        self.drag = None
        self.message = None
        self.refresh()
        self.on_change()

    def _abandon(self):
        if self.drag:
            with contextlib.suppress(Exception):
                self.obj.Document.commitTransaction()
        self.drag = None

    def remove(self):
        self.cancel()
        self.timer.stop()
        for w in self._watched:
            with contextlib.suppress(RuntimeError):
                w.removeEventFilter(self)
        with contextlib.suppress(RuntimeError):
            self.gl.unsetCursor()
        with contextlib.suppress(RuntimeError):     # the view was closed under us
            self.view.getSceneGraph().removeChild(self.root)


# -- the maths (no Coin) -------------------------------------------------------------------

def _same(a, b):
    return a.corners == b.corners and a.bulges == b.bulges and a.rounds == b.rounds


def _refused(obj, ol):
    """Why this outline cannot be taken, or None."""
    reason = outline.outline_problem(ol)
    if reason:
        return reason
    if outline.is_spun(obj) and min(p[0] for p in outline.polyline(ol)) < -1e-9:
        return "It can't cross the middle line."
    return None
