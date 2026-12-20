"""Dragging joined parts, level 4 (Build): they move the way their joint lets them.

Over a part that can move (joints.drive) the cursor becomes an open hand.
Press and drag it, and the solver follows live (joints.Motion):

- **Hinge**: it turns round the hinge, following the mouse round the axis
  (whole degrees; 5 at a time while Snap is on).
- **Slide**: it slides along its line, as far as the mouse goes along it
  (in Snap steps while Snap is on).
- **Ball**: it tilts about the ball's centre, towards the mouse.

One drag is one undo step. Esc during a drag puts it back. A press that
does not move just selects the part, as a click does anywhere else. Parts
that cannot move (stuck all the way to the grounded part, or that part
itself) are left to FreeCAD: a click selects them and Move moves them.

``Follower`` keeps a joined toy together while Move moves one of its parts:
every change of that part's Placement moves the rest of its cluster by the
same amount, inside whatever transaction made the change (FreeCAD's move
tool, a typed number), so it is one undo step with it.

Nothing here draws in the scene; a Qt event filter on the 3D view takes the
left button only over a movable part.
"""
import contextlib
import math

import FreeCAD
from PySide6 import QtCore

from freecad.kids import joints, resize

START_PX = 4                 # how far the mouse moves before a press is a drag
EDGE_ON = 0.25               # |cos| below which a hinge's plane is seen edge-on
DEG_PER_PX = 0.6             # turning by mouse height when the plane is edge-on
VERBS = {joints.HINGE: "Turn", joints.SLIDE: "Slide", joints.BALL: "Tilt"}


def _snap(value, step):
    return round(value / step) * step if step else value


def signed_angle(v0, v1, axis):
    """Degrees from v0 to v1 round ``axis`` (right-handed)."""
    return math.degrees(math.atan2(v0.cross(v1).dot(axis), v0.dot(v1)))


def _on_plane(o, d, origin, normal):
    den = d.dot(normal)
    if abs(den) < 1e-9:
        return None
    return o + d * ((origin - o).dot(normal) / den)


class JointDrag(QtCore.QObject):
    """The drag filter for one 3D view. ``allowed()`` says whether it may act
    now (level 4, nothing else running); ``on_select(obj)`` selects a part
    clicked without dragging; ``on_moved()`` follows every step."""

    def __init__(self, view, gl, allowed, on_select, on_moved=None):
        super().__init__()
        self.view = view
        self.gl = gl
        self.maths = resize.ViewMaths(view, gl)
        self.allowed = allowed
        self.on_select = on_select
        self.on_moved = on_moved or (lambda: None)
        self.pressed = None          # (obj, drive, qt pos, coin pos)
        self.motion = None
        self.grab = None             # what the press measured: (mode, data)
        self.value = None            # degrees, mm or a Rotation: for tests and the bar
        self._hand = False
        self._watched = [w for w in (gl, gl.focusProxy()) if w is not None]
        for w in self._watched:
            w.installEventFilter(self)

    # -- what is under the mouse ------------------------------------------------------

    def _movable_at(self, event):
        from freecad.kids import joinpick
        obj, _info = joinpick.pick(self.view, self.maths.coin_pos(event))
        if obj is None or not joints.is_joined(obj):
            return obj, None
        return obj, joints.drive(obj)

    def _cursor(self, shape):
        if shape is None:
            if self._hand:
                with contextlib.suppress(RuntimeError):
                    self.gl.unsetCursor()
                self._hand = False
            return
        self.gl.setCursor(shape)
        self._hand = True

    # -- a drag -------------------------------------------------------------------------

    def begin(self, drive, coin_pos):
        """Start moving ``drive`` from the mouse at ``coin_pos``. For tests too."""
        doc = drive.mover.Document
        doc.openTransaction(VERBS.get(drive.kind, "Move"))
        self.motion = joints.Motion(drive)
        self.value = None
        o, d = self.maths.ray(coin_pos)
        origin, axis = drive.axis()
        self.grab = ("none", None)
        if drive.kind == joints.HINGE:
            p = _on_plane(o, d, origin, axis) if abs(d.dot(axis)) > EDGE_ON else None
            if p is not None and (p - origin).Length > 1e-3:
                self.grab = ("plane", p - origin)
            else:
                self.grab = ("height", coin_pos[1])
        elif drive.kind == joints.SLIDE:
            s = self.maths.along_line(coin_pos, origin, axis)
            if s is not None and abs(d.dot(axis)) < 0.97:
                self.grab = ("line", s)
            else:
                self.grab = ("height", coin_pos[1])
        elif drive.kind == joints.BALL:
            p = _on_plane(o, d, origin, d)
            if p is not None and (p - origin).Length > 1e-3:
                self.grab = ("ball", (d, p - origin))

    def follow(self, coin_pos):
        """Move to where the mouse is now."""
        if self.motion is None:
            return
        drive = self.motion.drive
        origin, axis = drive.axis()      # on the side that stays: it does not move
        mode, data = self.grab
        o, d = self.maths.ray(coin_pos)
        step = resize.snap_step()
        if drive.kind == joints.HINGE:
            if mode == "plane":
                p = _on_plane(o, d, origin, axis)
                if p is None or (p - origin).Length < 1e-3:
                    return
                angle = signed_angle(data, p - origin, axis)
            else:
                angle = (coin_pos[1] - data) * DEG_PER_PX
            self.value = _snap(angle, 5 if step else 1)
            self.motion.turn(self.value)
        elif drive.kind == joints.SLIDE:
            if mode == "line":
                s = self.maths.along_line(coin_pos, origin, axis)
                if s is None:
                    return
                dist = s - data
            else:
                dist = (coin_pos[1] - data) * self.maths.mm_per_px(origin)
            self.value = _snap(dist, step)
            self.motion.slide(self.value)
        elif drive.kind == joints.BALL and mode == "ball":
            normal, v0 = data
            p = _on_plane(o, d, origin, normal)
            if p is None or (p - origin).Length < 1e-3:
                return
            self.value = FreeCAD.Rotation(v0, p - origin)
            self.motion.tilt(self.value)
        self.on_moved()

    def end(self, keep=True):
        """Finish the drag: one undo step, or (``keep`` False) put it back."""
        if self.motion is None:
            return
        doc = self.motion.drive.mover.Document
        if keep:
            doc.commitTransaction()
        else:
            self.motion.cancel()
            doc.abortTransaction()
        doc.recompute()
        self.motion = None
        self.grab = None

    # -- events -------------------------------------------------------------------------

    def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
        try:
            return self._event(event)
        except Exception as exc:  # never let a bug here swallow every click
            FreeCAD.Console.PrintError("Kids drag: %r\n" % (exc,))
            if self.motion is not None:
                self.end(keep=True)
            self.pressed = None
            return False

    def _event(self, event):
        t = event.type()
        if self.motion is None and self.pressed is None and not self.allowed():
            self._cursor(None)
            return False
        if t == QtCore.QEvent.MouseMove:
            if self.pressed is None:
                _obj, drive = self._movable_at(event)
                self._cursor(QtCore.Qt.OpenHandCursor if drive is not None else None)
                return False
            obj, drive, at, coin_at = self.pressed
            if self.motion is None:
                moved = event.position() - at
                if abs(moved.x()) + abs(moved.y()) < START_PX:
                    return True
                self.on_select(obj)
                self.begin(drive, coin_at)
                self._cursor(QtCore.Qt.ClosedHandCursor)
            self.follow(self.maths.coin_pos(event))
            return True
        if t in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick):
            if event.button() != QtCore.Qt.LeftButton or event.modifiers() != QtCore.Qt.NoModifier:
                return False
            obj, drive = self._movable_at(event)
            if drive is None:
                return False
            self.pressed = (obj, drive, event.position(), self.maths.coin_pos(event))
            return True
        if t == QtCore.QEvent.MouseButtonRelease and event.button() == QtCore.Qt.LeftButton:
            if self.pressed is None:
                return False
            obj = self.pressed[0]
            self.pressed = None
            if self.motion is not None:
                self.end(keep=True)
            self.on_select(obj)
            self._cursor(QtCore.Qt.OpenHandCursor)
            return True
        if self.motion is not None and t == QtCore.QEvent.ShortcutOverride and (
                event.key() == QtCore.Qt.Key_Escape):
            event.accept()
            return True
        if self.motion is not None and t == QtCore.QEvent.KeyPress and (
                event.key() == QtCore.Qt.Key_Escape):
            self.end(keep=False)
            self.pressed = None
            return True
        return False

    def remove(self):
        if self.motion is not None:
            self.end(keep=True)
        for w in self._watched:
            with contextlib.suppress(RuntimeError):
                w.removeEventFilter(self)
        self._cursor(None)


class Follower:
    """While Move moves ``obj``, its joined parts move with it."""

    def __init__(self, obj):
        self.obj = obj
        self.last = obj.getGlobalPlacement()
        self.busy = False
        FreeCAD.addDocumentObserver(self)

    def slotChangedObject(self, obj, prop):  # noqa: N802 (FreeCAD API)
        if self.busy or obj is not self.obj or prop != "Placement":
            return
        self.busy = True
        try:
            now = obj.getGlobalPlacement()
            delta = now.multiply(self.last.inverse())
            self.last = now
            joints.move_together(obj, delta)
        finally:
            self.busy = False

    def remove(self):
        with contextlib.suppress(Exception):
            FreeCAD.removeDocumentObserver(self)
