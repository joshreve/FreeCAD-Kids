"""Draw & Lift, the drawing part: click corners on the floor, then lift.

- Click on the floor to put down a corner (snapped like the grid).
- A line follows the mouse from the last corner. It turns red where a corner
  cannot go (the lines would cross), and the hint says why.
- Click the first corner again, or press Enter, to finish. The outline lifts
  into a solid (freecad.kids.outline) and Resize starts on it, so the Height
  arrow and box are right there.
- Backspace or a right click takes the last corner away. Esc stops.

Drawn as Coin lines and dots under an ``SoAnnotation``, so they show over
everything. A Qt event filter on the 3D view takes the left clicks (so they
do not select or rotate anything) and leaves the other buttons, the wheel
and the mouse move to FreeCAD, so the view can still be turned and zoomed
while drawing. Nothing changes in the document until the outline is lifted:
one undo step, "Draw shape".
"""
import contextlib

import FreeCADGui
from pivy import coin
from PySide6 import QtCore

import FreeCAD
from freecad.kids import doc as kdoc
from freecad.kids import outline, placement, resize

CLOSE_PX = 14            # this close to the first corner closes the outline
LINE = (1.0, 0.78, 0.0)  # yellow, like the hot resize arrow
BAD = (0.93, 0.22, 0.2)
CLOSE = (0.25, 0.85, 0.35)
Z = 0.05                 # just above the floor grid

HINT_START = "Click on the floor to put down the first corner.\nEsc to stop."
HINT_MORE = ("Click to add corners. Click the first corner (or press Enter) to finish.\n"
             "Backspace takes a corner away. Esc to stop.")
HINT_CLOSE = "Click to finish the outline."

_KEYS = (QtCore.Qt.Key_Escape, QtCore.Qt.Key_Backspace, QtCore.Qt.Key_Return,
         QtCore.Qt.Key_Enter)


def _snapped(x, y):
    step = resize.snap_step()
    return (placement.snap(x, step), placement.snap(y, step)) if step else (x, y)


class DrawTool(QtCore.QObject):
    """One outline being drawn in the active 3D view. Ends by itself."""

    def __init__(self, on_hint=None, on_end=None, level=None):
        super().__init__()
        self.level = level        # a new document is stamped with this one
        self.on_hint = on_hint or (lambda text: None)
        self.on_end = on_end or (lambda lifted: None)
        if FreeCAD.ActiveDocument is None:
            FreeCAD.newDocument()
        self.doc = FreeCAD.ActiveDocument
        self.view = FreeCADGui.ActiveDocument.ActiveView
        self.gl = resize.gl_widget()
        self.maths = resize.ViewMaths(self.view, self.gl)
        self.points = []
        self.cursor = None          # snapped floor point under the mouse
        self.reason = None          # why the cursor point cannot be a corner
        self.closing = False
        self.active = True          # before the event filter: it fires at once
        self._build_nodes()
        self._watched = [w for w in (self.gl, self.gl.focusProxy()) if w is not None]
        for w in self._watched:
            w.installEventFilter(self)
        self.gl.setCursor(QtCore.Qt.CrossCursor)
        self.on_hint(HINT_START)

    # -- drawing on screen ---------------------------------------------------------

    def _build_nodes(self):
        self.root = coin.SoAnnotation()
        self.root.setName("KidsDrawing")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)

        style = coin.SoDrawStyle()
        style.lineWidth = 3
        self.root.addChild(style)
        # The sides put down so far, and the one following the mouse: only
        # that one turns red when its corner cannot go there.
        lines = coin.SoSeparator()
        self.line_colour = coin.SoBaseColor()
        self.line_coords = coin.SoCoordinate3()
        self.line_set = coin.SoLineSet()
        for n in (self.line_colour, self.line_coords, self.line_set):
            lines.addChild(n)
        band = coin.SoSeparator()
        self.band_colour = coin.SoBaseColor()
        self.band_coords = coin.SoCoordinate3()
        self.band_set = coin.SoLineSet()
        for n in (self.band_colour, self.band_coords, self.band_set):
            band.addChild(n)

        dots = coin.SoSeparator()
        dot_colour = coin.SoBaseColor()
        dot_colour.rgb = LINE
        self.dot_coords = coin.SoCoordinate3()
        self.dots = coin.SoMarkerSet()
        self.dots.markerIndex = coin.SoMarkerSet.CIRCLE_FILLED_9_9
        for n in (dot_colour, self.dot_coords, self.dots):
            dots.addChild(n)

        first = coin.SoSeparator()
        self.first_colour = coin.SoBaseColor()
        self.first_coords = coin.SoCoordinate3()
        self.first_dot = coin.SoMarkerSet()
        self.first_dot.markerIndex = coin.SoMarkerSet.CIRCLE_LINE_9_9
        for n in (self.first_colour, self.first_coords, self.first_dot):
            first.addChild(n)

        for n in (lines, band, dots, first):
            self.root.addChild(n)
        self.view.getSceneGraph().addChild(self.root)
        self.refresh()

    def refresh(self):
        pts = list(self.points)
        self._polyline(self.line_coords, self.line_set, pts)
        self.line_colour.rgb = CLOSE if self.closing and not self.reason else LINE
        band = []
        if self.points and self.cursor is not None:
            band = [self.points[-1], self.points[0] if self.closing else self.cursor]
        self._polyline(self.band_coords, self.band_set, band)
        self.band_colour.rgb = BAD if self.reason else (CLOSE if self.closing else LINE)

        corners = list(self.points)
        if not corners and self.cursor is not None:
            corners = [self.cursor]                      # where the first one would go
        self.dot_coords.point.setValues(0, len(corners), [(x, y, Z) for x, y in corners])
        self.dot_coords.point.setNum(len(corners))
        self.dots.numPoints = len(corners)

        if self.points:
            x, y = self.points[0]
            self.first_coords.point.setValues(0, 1, [(x, y, Z)])
            self.first_coords.point.setNum(1)
            self.first_dot.numPoints = 1
            self.first_dot.markerIndex = (coin.SoMarkerSet.CIRCLE_FILLED_9_9 if self.closing
                                          else coin.SoMarkerSet.CIRCLE_LINE_9_9)
            self.first_colour.rgb = CLOSE if self.closing else LINE
        else:
            self.first_dot.numPoints = 0

    @staticmethod
    def _polyline(coords, line_set, pts):
        coords.point.setValues(0, len(pts), [(x, y, Z) for x, y in pts])
        coords.point.setNum(len(pts))
        line_set.numVertices.setValues(0, 1, [len(pts)])
        line_set.numVertices.setNum(1 if len(pts) >= 2 else 0)

    # -- where the mouse is -----------------------------------------------------------

    def _floor(self, event):
        pos = self.maths.coin_pos(event)
        o, d = self.maths.ray(pos)
        hit = placement.ray_to_ground((o.x, o.y, o.z), (d.x, d.y, d.z))
        return None if hit is None else _snapped(hit[0], hit[1])

    def _near_first(self, event):
        if len(self.points) < 3:
            return False
        x, y = self.points[0]
        at = self.maths.to_qt(FreeCAD.Vector(x, y, 0))
        p = event.position()
        return ((at.x() - p.x()) ** 2 + (at.y() - p.y()) ** 2) ** 0.5 <= CLOSE_PX

    def _track(self, event):
        self.closing = self._near_first(event)
        self.cursor = self._floor(event)
        self.reason = None
        if self.closing:
            self.reason = outline.problem(self.points)
        elif self.cursor is not None and self.points and self.cursor != self.points[-1]:
            # (On the corner just put down: nothing wrong, it just has not moved.)
            self.reason = outline.can_add(self.points, self.cursor)
        self.refresh()
        if self.reason:
            self.on_hint(self.reason)
        elif self.closing:
            self.on_hint(HINT_CLOSE)
        else:
            self.on_hint(HINT_MORE if self.points else HINT_START)

    # -- events -------------------------------------------------------------------------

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
                        self._click(event)
                    return True
                if event.button() == QtCore.Qt.RightButton and self.points:
                    self.take_back()
                    return True
            if t == QtCore.QEvent.MouseButtonRelease and (
                    event.button() == QtCore.Qt.LeftButton
                    or (event.button() == QtCore.Qt.RightButton and self.points)):
                return True
            if t == QtCore.QEvent.ContextMenu and self.points:
                return True
            if t == QtCore.QEvent.ShortcutOverride and event.key() in _KEYS:
                event.accept()                     # ours, not FreeCAD's shortcuts
                return True
            if t == QtCore.QEvent.KeyPress and event.key() in _KEYS:
                key = event.key()
                if key == QtCore.Qt.Key_Escape:
                    self.stop()
                elif key == QtCore.Qt.Key_Backspace:
                    self.take_back()
                else:
                    self.finish()
                return True
        except Exception as exc:  # never let a bug here swallow every click
            FreeCAD.Console.PrintError("Kids draw: %r\n" % (exc,))
            self.stop()
        return False

    def _click(self, event):
        self._track(event)
        if self.closing:
            self.finish()
            return
        if self.cursor is None or self.reason:
            return
        self.points.append(self.cursor)
        self._track(event)

    def add(self, x, y):
        """Put down a corner at a floor point (snapped). For keyboards and tests."""
        p = _snapped(x, y)
        reason = outline.can_add(self.points, p)
        if reason:
            self.on_hint(reason)
            return False
        self.points.append(p)
        self.refresh()
        self.on_hint(HINT_MORE)
        return True

    def take_back(self):
        if self.points:
            self.points.pop()
        self.closing = False
        self.reason = None
        self.refresh()
        self.on_hint(HINT_MORE if self.points else HINT_START)

    # -- the end ------------------------------------------------------------------------

    def finish(self):
        """Lift the outline. Returns the new solid, or None (and says why)."""
        reason = outline.problem(self.points)
        if reason:
            self.on_hint(reason)
            return None
        doc = self.doc
        doc.openTransaction("Draw shape")
        try:
            lifted = outline.make(doc, self.points)
            kdoc.stamp(doc, self.level or kdoc.DRAW_LEVEL)
            vo = getattr(lifted.Base, "ViewObject", None)
            if vo is not None:
                vo.Visibility = False
        except Exception:
            doc.abortTransaction()
            doc.recompute()
            raise
        doc.commitTransaction()
        self._end(lifted)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(lifted)
        from freecad.kids import actionbar
        bar = actionbar.controller()
        if bar is not None:                  # straight into Resize: Height is right there
            bar.sync()
            bar.start_resize()
        return lifted

    def stop(self):
        """Stop without making anything."""
        self._end(None)

    def _end(self, lifted):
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
        self.on_end(lifted)
