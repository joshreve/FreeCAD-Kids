"""Resize handles: a white cube on each side of a shape that a child can pull.

Why not Coin draggers: in FreeCAD 26.3 a real press activates an SoDragger,
but the held-button motion never reaches it, so it cannot be dragged by hand
(spikes/README.md). Instead:

- the handles are plain Coin cubes under an ``SoAnnotation``, so they draw on
  top of everything and are never hidden inside the shape;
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

CUBE_PX = 26        # handle size on screen, logical px
OFFSET_PX = 14      # gap between the shape's side and the handle
HIT_PX = 24         # a press this close to a handle's centre grabs it (48 px target)

WHITE = (0.97, 0.97, 0.97)
HOT = (1.0, 0.8, 0.1)
EDGE = (0.15, 0.15, 0.15)


def snap_step():
    return FreeCAD.ParamGet(PREFS).GetFloat("SnapMM", DEFAULT_SNAP)


def set_snap_step(step):
    FreeCAD.ParamGet(PREFS).SetFloat("SnapMM", float(step))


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
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR   # flat: reads as a control, not a part
        self.root.addChild(light)
        self.parts = {h.key: self._cube() for h in self.handles}
        self.drag = None
        self.hot = None
        self.k = 1.0
        self.anchors = {}
        self.view.getSceneGraph().addChild(self.root)
        self.gl.installEventFilter(self)
        self._camera = None
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._watch_camera)
        self.timer.start(120)
        self.refresh(rescale=True)

    def _cube(self):
        sep, xf = coin.SoSeparator(), coin.SoTransform()
        sep.addChild(xf)
        outline = coin.SoSeparator()      # a dark wire cube around the white one
        omat = coin.SoMaterial()
        omat.diffuseColor.setValue(*EDGE)
        style = coin.SoDrawStyle()
        style.style = coin.SoDrawStyle.LINES
        style.lineWidth = 2
        ocube = coin.SoCube()
        ocube.width = ocube.height = ocube.depth = CUBE_PX * 1.02
        outline.addChild(omat)
        outline.addChild(style)
        outline.addChild(ocube)
        mat = coin.SoMaterial()
        mat.diffuseColor.setValue(*WHITE)
        cube = coin.SoCube()
        cube.width = cube.height = cube.depth = CUBE_PX
        sep.addChild(mat)
        sep.addChild(cube)
        sep.addChild(outline)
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
        rotation = self.obj.Placement.Rotation
        q = rotation.Q
        for h in self.handles:
            at = sizing.anchor(self.obj, h) + sizing.axis_direction(self.obj, h) * (
                (OFFSET_PX + CUBE_PX / 2) * self.k)
            self.anchors[h.key] = at
            xf = self.parts[h.key]["xf"]
            xf.translation.setValue(at.x, at.y, at.z)
            xf.rotation.setValue(q[0], q[1], q[2], q[3])
            xf.scaleFactor.setValue(self.k, self.k, self.k)
            busy = h.key == self.hot or (self.drag and self.drag["handle"].key == h.key)
            self.parts[h.key]["mat"].diffuseColor.setValue(*(HOT if busy else WHITE))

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
        best, best_d = None, HIT_PX * self.maths.dpr
        for h in self.handles:
            x, y = self.view.getPointOnViewport(self.anchors[h.key])
            d = math.hypot(x - pos[0], y - pos[1])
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
        self.drag = {"handle": h, "p0": p0, "u": u, "s0": s0,
                     "start": sizing.begin(self.obj, h)}
        self.obj.Document.openTransaction("Resize " + self.obj.Label)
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
        sizing.resize(self.obj, d["handle"], d["start"], s - d["s0"], snap_step())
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
        doc.openTransaction("Resize " + self.obj.Label)
        try:
            got = sizing.set_length(self.obj, handle, value)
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
