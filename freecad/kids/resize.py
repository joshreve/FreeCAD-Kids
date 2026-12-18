"""Resize handles: a 3D arrow on each side of a shape that a child can pull.

Why not Coin draggers: in FreeCAD 26.3 a real press activates an SoDragger,
but the held-button motion never reaches it, so it cannot be dragged by hand
(spikes/README.md). Instead:

- the handles are plain Coin arrows under an ``SoAnnotation``, so they draw on
  top of everything and are never hidden inside the shape. They point out of
  the side they pull and take FreeCAD's axis colours (red x, green y, blue z,
  by the way they point in the world), to match its move arrows;
- a Qt event filter on the 3D view's GL widget catches a press near a handle
  (a screen-space hit test) and consumes the whole drag, so FreeCAD's
  navigation and selection never see it. Presses elsewhere pass through;
- the cursor maps onto the handle's own line in space, and ``sizing`` turns
  the distance pulled into new parameters.

Handles keep a fixed size on screen. Their scale is frozen for the length of a
drag, or they would shift under the cursor as the shape grows. One drag is
one undo step; Esc cancels it.
"""
import contextlib
import math

import FreeCADGui
from pivy import coin
from PySide6 import QtCore, QtOpenGLWidgets

import FreeCAD
from freecad.kids import sizing

PREFS = "User parameter:BaseApp/Preferences/Mod/Kids"
SNAP_CHOICES = (0.0, 0.5, 1.0, 2.0, 5.0, 10.0)
DEFAULT_SNAP = 1.0

GAP_PX = 10         # between the shape's side and the arrow's tail
STEM_PX = 56        # arrow shaft length on screen, logical px (spike v2 size)
STEM_R_PX = 5
HEAD_PX = 26        # arrow head length
HEAD_R_PX = 13
HIT_PX = 22         # a press this close to an arrow grabs it (a 44 px wide target)

AXIS_COLOURS = {"x": (0.9, 0.2, 0.2), "y": (0.25, 0.75, 0.25), "z": (0.25, 0.45, 1.0)}
HOT = (1.0, 0.8, 0.1)


def snap_step():
    return FreeCAD.ParamGet(PREFS).GetFloat("SnapMM", DEFAULT_SNAP)


def set_snap_step(step):
    FreeCAD.ParamGet(PREFS).SetFloat("SnapMM", float(step))


def keep_shape():
    """Keep shape: every arrow and typed size scales the whole shape evenly."""
    return FreeCAD.ParamGet(PREFS).GetBool("KeepShape", False)


def set_keep_shape(on):
    FreeCAD.ParamGet(PREFS).SetBool("KeepShape", bool(on))


def gl_widget():
    """The QOpenGLWidget of the active 3D view."""
    mw = FreeCADGui.getMainWindow()
    widgets = [w for w in mw.findChildren(QtOpenGLWidgets.QOpenGLWidget) if w.isVisible()]
    return max(widgets, key=lambda w: w.width() * w.height()) if widgets else None


class ViewMaths:
    """Screen <-> world conversions for one 3D view."""

    def __init__(self, view, gl):
        self.view, self.gl = view, gl

    @property
    def dpr(self):
        return self.gl.devicePixelRatioF()

    def _height(self):
        region = self.view.getViewer().getSoRenderManager().getViewportRegion()
        return region.getViewportSizePixels()[1]

    def coin_pos(self, event):
        """A Qt mouse position as Coin pixels (y up)."""
        h = self._height()
        p = event.position()
        return (int(p.x() * self.dpr), int(h - 1 - p.y() * self.dpr))

    def to_qt(self, point):
        """A world point as logical Qt pixels in the GL widget."""
        h = self._height()
        x, y = self.view.getPointOnViewport(point)
        return QtCore.QPointF(x / self.dpr, (h - 1 - y) / self.dpr)

    def mm_per_px(self, at):
        right = self.view.getCameraOrientation().multVec(FreeCAD.Vector(1, 0, 0))
        a = self.view.getPointOnViewport(at)
        b = self.view.getPointOnViewport(at + right)
        px = math.hypot(b[0] - a[0], b[1] - a[1]) / self.dpr
        return 1.0 / px if px > 1e-9 else 1.0

    def ray(self, pos):
        point = self.view.getPoint(*pos)
        cam = self.view.getCameraNode()
        if "Perspective" in cam.getTypeId().getName().getString():
            e = cam.position.getValue()
            origin = FreeCAD.Vector(e[0], e[1], e[2])
            return origin, (point - origin).normalize()
        d = self.view.getViewDirection()
        return point - d * 1e6, d

    def along_line(self, pos, p0, u):
        """How far along the line p0 + s*u the cursor ray passes closest."""
        o, d = self.ray(pos)
        w0 = p0 - o
        b, c = u.dot(d), d.dot(d)
        dd, e = u.dot(w0), d.dot(w0)
        den = c - b * b
        return None if abs(den) < 1e-9 else (b * e - c * dd) / den


def _to_segment(p, a, b):
    """Screen distance from point p to the segment a-b."""
    ax, ay = a[0], a[1]
    dx, dy = b[0] - ax, b[1] - ay
    span = dx * dx + dy * dy
    t = 0.0 if span < 1e-9 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / span))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


class ResizeHandles(QtCore.QObject):
    """Size handles on one shape in the active 3D view. Call remove() when done."""

    def __init__(self, obj, on_change=None):
        super().__init__()
        self.obj = obj
        self.on_change = on_change or (lambda: None)
        self.view = FreeCADGui.ActiveDocument.ActiveView
        self.gl = gl_widget()
        self.maths = ViewMaths(self.view, self.gl)
        self.handles = sizing.handles_for(obj)
        self.root = coin.SoAnnotation()
        self.root.setName("KidsResizeHandles")
        self.parts = {h.key: self._arrow() for h in self.handles}
        self.drag = None
        self.hot = None
        self.k = 1.0
        self.anchors = {}     # a point on each arrow's line: its middle
        self.ends = {}        # each arrow's tail and tip, for the hit test
        self.view.getSceneGraph().addChild(self.root)
        self.gl.installEventFilter(self)
        self._camera = None
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._watch_camera)
        self.timer.start(120)
        self.refresh(rescale=True)

    def _arrow(self):
        """An arrow along Coin's +Y from the origin, sized in screen pixels
        (the transform scales it by mm per pixel)."""
        sep, xf = coin.SoSeparator(), coin.SoTransform()
        sep.addChild(xf)
        mat = coin.SoMaterial()
        mat.specularColor.setValue(0.4, 0.4, 0.4)
        mat.shininess = 0.5
        sep.addChild(mat)
        stem_at = coin.SoTranslation()
        stem_at.translation.setValue(0, GAP_PX + STEM_PX / 2, 0)
        stem = coin.SoCylinder()
        stem.radius, stem.height = STEM_R_PX, STEM_PX
        head_at = coin.SoTranslation()               # relative to the stem's middle
        head_at.translation.setValue(0, STEM_PX / 2 + HEAD_PX / 2, 0)
        head = coin.SoCone()
        head.bottomRadius, head.height = HEAD_R_PX, HEAD_PX
        for node in (stem_at, stem, head_at, head):
            sep.addChild(node)
        self.root.addChild(sep)
        return {"xf": xf, "mat": mat}

    # -- drawing --------------------------------------------------------------

    def refresh(self, rescale=False):
        try:
            box = self.obj.Shape.BoundBox
        except Exception:
            return
        if rescale:
            self.k = self.maths.mm_per_px(box.Center)
        turn = self.obj.Placement.Rotation
        for h in self.handles:
            base = sizing.anchor(self.obj, h)
            u = sizing.axis_direction(self.obj, h)
            tail = base + u * (GAP_PX * self.k)
            tip = base + u * ((GAP_PX + STEM_PX + HEAD_PX) * self.k)
            self.ends[h.key] = (tail, tip)
            self.anchors[h.key] = (tail + tip) * 0.5
            local = FreeCAD.Rotation(FreeCAD.Vector(0, 1, 0), sizing.axis_vector(h))
            q = turn.multiply(local).Q
            xf = self.parts[h.key]["xf"]
            xf.translation.setValue(base.x, base.y, base.z)
            xf.rotation.setValue(q[0], q[1], q[2], q[3])
            xf.scaleFactor.setValue(self.k, self.k, self.k)
            busy = h.key == self.hot or (self.drag and self.drag["handle"].key == h.key)
            world_axis = max("xyz", key=lambda a, u=u: abs(getattr(u, a)))
            self.parts[h.key]["mat"].diffuseColor.setValue(
                *(HOT if busy else AXIS_COLOURS[world_axis]))

    def _watch_camera(self):
        if self.drag:
            return
        try:
            state = (tuple(self.view.getCameraOrientation().Q),
                     round(self.maths.mm_per_px(self.obj.Shape.BoundBox.Center), 6))
        except Exception:
            return
        if state != self._camera:
            self._camera = state
            self.refresh(rescale=True)

    # -- input ----------------------------------------------------------------

    def handle_at(self, pos):
        """The arrow nearest a press, on screen, if it is close enough."""
        best, best_d = None, HIT_PX * self.maths.dpr
        for h in self.handles:
            tail, tip = self.ends[h.key]
            d = _to_segment(pos, self.view.getPointOnViewport(tail),
                            self.view.getPointOnViewport(tip))
            if d < best_d:
                best, best_d = h, d
        return best

    def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
        try:
            t = event.type()
            if t == QtCore.QEvent.MouseMove:
                return self._on_move(event)
            if t == QtCore.QEvent.MouseButtonPress and event.button() == QtCore.Qt.LeftButton:
                return self._on_press(event)
            if t == QtCore.QEvent.MouseButtonRelease and event.button() == QtCore.Qt.LeftButton:
                return self._on_release()
            if t == QtCore.QEvent.KeyPress and event.key() == QtCore.Qt.Key_Escape and self.drag:
                self.cancel()
                return True
        except Exception as exc:  # never let a bug here swallow every click
            FreeCAD.Console.PrintError("Kids resize: %r\n" % (exc,))
            self._abandon()
        return False

    def _on_press(self, event):
        pos = self.maths.coin_pos(event)
        h = self.handle_at(pos)
        if h is None:
            return False
        p0 = self.anchors[h.key]
        u = sizing.axis_direction(self.obj, h)
        s0 = self.maths.along_line(pos, p0, u)
        if s0 is None:      # looking straight down the handle's line
            return True
        even = keep_shape()
        self.drag = {"handle": h, "p0": p0, "u": u, "s0": s0, "even": even,
                     "start": sizing.begin_even(self.obj) if even else sizing.begin(self.obj, h)}
        self.obj.Document.openTransaction(("Scale " if even else "Resize ") + self.obj.Label)
        self.gl.setCursor(QtCore.Qt.ClosedHandCursor)
        self.refresh()
        return True

    def _on_move(self, event):
        pos = self.maths.coin_pos(event)
        if not self.drag:
            h = self.handle_at(pos)
            key = h.key if h else None
            if key != self.hot:
                self.hot = key
                self.gl.setCursor(QtCore.Qt.OpenHandCursor if key else QtCore.Qt.ArrowCursor)
                self.refresh()
            return False
        d = self.drag
        s = self.maths.along_line(pos, d["p0"], d["u"])
        if s is None:
            return True
        change = sizing.scale_even if d["even"] else sizing.resize
        change(self.obj, d["handle"], d["start"], s - d["s0"], snap_step())
        self.refresh()
        self.on_change()
        return True

    def _on_release(self):
        if not self.drag:
            return False
        self.obj.Document.commitTransaction()
        self.drag = None
        self.gl.setCursor(QtCore.Qt.OpenHandCursor if self.hot else QtCore.Qt.ArrowCursor)
        self.refresh(rescale=True)
        return True

    def cancel(self):
        if not self.drag:
            return
        self.obj.Document.abortTransaction()
        self.obj.Document.recompute()
        self.drag = None
        self.refresh(rescale=True)
        self.on_change()

    def set_size(self, key, value):
        """Make the shape exactly ``value`` mm along one handle: one undo step."""
        handle = next((h for h in self.handles if h.key == key), None)
        if handle is None or self.drag:
            return None
        doc = self.obj.Document
        even = keep_shape()
        doc.openTransaction(("Scale " if even else "Resize ") + self.obj.Label)
        try:
            got = (sizing.set_length_even if even else sizing.set_length)(self.obj, handle, value)
        except Exception:
            doc.abortTransaction()
            doc.recompute()
            raise
        doc.commitTransaction()
        self.refresh(rescale=True)
        self.on_change()
        return got

    def _abandon(self):
        if self.drag:
            with contextlib.suppress(Exception):
                self.obj.Document.commitTransaction()
        self.drag = None

    def remove(self):
        self.cancel()
        self.timer.stop()
        try:
            self.gl.removeEventFilter(self)
            self.gl.unsetCursor()
        except RuntimeError:
            pass
        with contextlib.suppress(RuntimeError):     # the view was closed under us
            self.view.getSceneGraph().removeChild(self.root)
