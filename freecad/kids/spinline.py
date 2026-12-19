"""Drawing the spin line: two clicks say what an outline spins round.

Used by Draw & Lift once an outline is closed and **Spin** is picked, and by
the action bar's Spin on a lifted drawing. The line lies in the outline's
plane (the floor, for a fresh drawing):

- Click once for one end of the line, then again for the other. Each point
  snaps like the grid when the outline lies flat.
- The line follows the mouse, drawn right across the outline, so it is
  easy to see what it runs along. It turns red where it would cut through
  the outline (it may run along a side or beside it), and the hint says why.
- Backspace or a right click takes the first point back, or with none,
  goes back a step (``on_back``). Esc stops (``on_stop``).

The second good click calls ``on_done(a, b)`` with the two points in the
outline's own frame (outline.spin's ``axis``). Nothing here changes the
document. Drawn under an ``SoAnnotation``; a Qt event filter takes the left
clicks and leaves the mouse moves, the wheel and the other buttons to
FreeCAD, so the view still turns and zooms.
"""
import contextlib

import FreeCAD
from pivy import coin
from PySide6 import QtCore

from freecad.kids import outline, placement, resize

LINE = (0.2, 0.55, 1.0)      # blue: not the outline's yellow or green
BAD = (0.93, 0.22, 0.2)
LIFT_MM = 0.08               # drawn just above the plane, over the grid
OVERHANG = 6.0               # mm the line runs past the outline each way

HINT_FIRST = ("Click where the spin line starts. It can run along a side or beside "
              "the shape.\nBackspace goes back. Esc to stop.")
HINT_SECOND = "Click where the spin line ends.\nBackspace takes the first point back."

_KEYS = (QtCore.Qt.Key_Escape, QtCore.Qt.Key_Backspace)


class SpinLine(QtCore.QObject):
    """A spin line being drawn for one outline in the active 3D view.

    ``frame`` is the outline's Placement in the world (identity for an
    outline drawn on the floor, a lifted drawing's own Placement otherwise);
    ``ol`` the outline in that frame."""

    def __init__(self, frame, ol, on_done, on_hint=None, on_back=None, on_stop=None):
        super().__init__()
        self.frame = FreeCAD.Placement(frame)
        self.inverse = self.frame.inverse()
        self.ol = ol
        self.poly = outline.polyline(ol)
        self.on_done = on_done
        self.on_hint = on_hint or (lambda text: None)
        self.on_back = on_back or (lambda: None)
        self.on_stop = on_stop or (lambda: None)
        import FreeCADGui
        self.view = FreeCADGui.ActiveDocument.ActiveView
        self.gl = resize.gl_widget()
        self.maths = resize.ViewMaths(self.view, self.gl)
        self.drag = False            # (the action bar asks its handles this)
        self.start = None            # (x, y) in the outline's frame
        self.cursor = None
        self.reason = None
        self.active = True
        self._build_nodes()
        self._watched = [w for w in (self.gl, self.gl.focusProxy()) if w is not None]
        for w in self._watched:
            w.installEventFilter(self)
        self.gl.setCursor(QtCore.Qt.CrossCursor)
        self.on_hint(HINT_FIRST)

    # -- where the mouse is ----------------------------------------------------------

    def _own(self, event):
        """The point under the mouse on the outline's plane, in its frame."""
        o, d = self.maths.ray(self.maths.coin_pos(event))
        o, d = self.inverse.multVec(o), self.inverse.Rotation.multVec(d)
        if abs(d.z) < 1e-9:
            return None
        t = -o.z / d.z
        if t < 0:
            return None
        x, y = o.x + t * d.x, o.y + t * d.y
        return self._snapped(x, y)

    def _snapped(self, x, y):
        """Snap in the world's grid when the outline lies flat, else not at all."""
        step = resize.snap_step()
        up = self.frame.Rotation.multVec(FreeCAD.Vector(0, 0, 1))
        if not step or abs(up.z) < 0.999:
            return (x, y)
        w = self.frame.multVec(FreeCAD.Vector(x, y, 0))
        p = self.inverse.multVec(FreeCAD.Vector(placement.snap(w.x, step),
                                                placement.snap(w.y, step), w.z))
        return (p.x, p.y)

    def problem(self, a, b):
        return outline.axis_problem(self.ol, a, b)

    def _track(self, event):
        self.cursor = self._own(event)
        self.reason = None
        if self.start is not None and self.cursor is not None:
            self.reason = self.problem(self.start, self.cursor)
        self.refresh()
        if self.reason and self.start is not None and self.cursor != self.start:
            self.on_hint(self.reason)
        else:
            self.on_hint(HINT_SECOND if self.start is not None else HINT_FIRST)

    # -- drawing on screen -------------------------------------------------------------

    def _build_nodes(self):
        self.root = coin.SoAnnotation()
        self.root.setName("KidsSpinLine")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        style = coin.SoDrawStyle()
        style.lineWidth = 3
        style.linePattern = 0xF0F0              # dashed: a line to spin round, not a side
        self.root.addChild(style)
        self.colour = coin.SoBaseColor()
        self.coords = coin.SoCoordinate3()
        self.lines = coin.SoLineSet()
        self.dot_coords = coin.SoCoordinate3()
        self.dots = coin.SoMarkerSet()
        self.dots.markerIndex = coin.SoMarkerSet.CIRCLE_FILLED_9_9
        for n in (self.colour, self.coords, self.lines):
            self.root.addChild(n)
        dots = coin.SoSeparator()
        for n in (self.dot_coords, self.dots):
            dots.addChild(n)
        self.root.addChild(dots)
        self.view.getSceneGraph().addChild(self.root)
        self.refresh()

    def _world(self, p):
        v = self.frame.multVec(FreeCAD.Vector(p[0], p[1], 0))
        n = self.frame.Rotation.multVec(FreeCAD.Vector(0, 0, LIFT_MM))
        return (v.x + n.x, v.y + n.y, v.z + n.z)

    def ends(self):
        """The line as drawn: through both points, right across the outline."""
        a = self.start if self.start is not None else self.cursor
        b = self.cursor if self.start is not None else None
        if a is None or b is None or a == b:
            return [a] if a is not None else []
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = (dx * dx + dy * dy) ** 0.5
        ux, uy = dx / n, dy / n
        ts = [(p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in self.poly] + [0.0, n]
        lo, hi = min(ts) - OVERHANG, max(ts) + OVERHANG
        return [(a[0] + lo * ux, a[1] + lo * uy), (a[0] + hi * ux, a[1] + hi * uy)]

    def refresh(self, **_ignored):
        line = self.ends()
        pts = [self._world(p) for p in line] if len(line) == 2 else []
        self.coords.point.setValues(0, len(pts), pts)
        self.coords.point.setNum(len(pts))
        self.lines.numVertices.setValues(0, 1, [len(pts)])
        self.lines.numVertices.setNum(1 if pts else 0)
        self.colour.rgb = BAD if self.reason else LINE
        dots = [p for p in (self.start, self.cursor) if p is not None]
        self.dot_coords.point.setValues(0, len(dots), [self._world(p) for p in dots])
        self.dot_coords.point.setNum(len(dots))
        self.dots.numPoints = len(dots)

    # -- events ------------------------------------------------------------------------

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
                        self.click(self.cursor)
                    return True
                if event.button() == QtCore.Qt.RightButton:
                    self.take_back()
                    return True
            if t == QtCore.QEvent.MouseButtonRelease and event.button() in (
                    QtCore.Qt.LeftButton, QtCore.Qt.RightButton):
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
            FreeCAD.Console.PrintError("Kids spin line: %r\n" % (exc,))
            self.stop()
        return False

    def click(self, p):
        """Put down a point of the line (in the outline's frame). For tests too."""
        if p is None:
            return False
        if self.start is None:
            self.start = p
            self.cursor = p
            self.refresh()
            self.on_hint(HINT_SECOND)
            return True
        reason = self.problem(self.start, p)
        if reason:
            self.on_hint(reason)
            return False
        a = self.start
        self.remove()
        self.on_done(a, p)
        return True

    def take_back(self):
        if self.start is not None:
            self.start = None
            self.reason = None
            self.refresh()
            self.on_hint(HINT_FIRST)
            return
        self.remove()
        self.on_back()

    def stop(self):
        if self.active:
            self.remove()
            self.on_stop()

    def remove(self):
        """Take the line and the event filter away (no callback)."""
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
