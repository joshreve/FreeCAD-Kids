"""Draw & Lift, the drawing part: click corners on the floor, then lift or spin.

- Click on the floor to put down a corner (snapped like the grid).
- A line follows the mouse from the last corner. It turns red where a corner
  cannot go (the lines would cross), and the hint says why.
- Click the first corner again, or press Enter, to close the outline. Then a
  small chooser beside it asks what to make (drag its grip to move it):
  **Lift** (or Enter, L) lifts it straight up; **Spin** (or S) asks for the
  spin line, two clicks along a side or beside the outline
  (freecad.kids.spinline), and spins the outline round it. Either way Resize
  starts on the new solid, so its arrows and boxes are right there.
- Backspace or a right click takes the last corner away (while choosing, it
  opens the outline again; while drawing the spin line, it goes back to the
  chooser). Esc stops.

Drawn as Coin lines and dots under an ``SoAnnotation``, so they show over
everything. A Qt event filter on the 3D view takes the left clicks (so they
do not select or rotate anything) and leaves the other buttons, the wheel
and the mouse move to FreeCAD, so the view can still be turned and zoomed
while drawing. Nothing changes in the document until the outline is lifted or spun:
one undo step, "Draw shape".
"""
import contextlib

import FreeCADGui
from pivy import coin
from PySide6 import QtCore, QtWidgets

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
HINT_CHOOSE = ("Lift it straight up, or Spin it round a line you draw?\n"
               "Backspace to keep drawing. Esc to stop.")

DRAWING, CHOOSING, SPIN_LINE = "drawing", "choosing", "spin line"

_KEYS = (QtCore.Qt.Key_Escape, QtCore.Qt.Key_Backspace, QtCore.Qt.Key_Return,
         QtCore.Qt.Key_Enter)
_CHOOSE_KEYS = (QtCore.Qt.Key_L, QtCore.Qt.Key_S)
GAP_PX = 16


def _snapped(x, y):
    step = resize.snap_step()
    return (placement.snap(x, step), placement.snap(y, step)) if step else (x, y)


class Chooser(QtWidgets.QFrame):
    """Lift or Spin, floating beside the closed outline. The grip moves it."""

    def __init__(self, parent, on_lift, on_spin, on_drag, on_press):
        super().__init__(parent)
        from freecad.kids import actionbar, style
        self.setObjectName("KidsDrawChooser")
        self.setAutoFillBackground(True)
        self.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.setStyleSheet(style.ACTION_BAR.replace("#KidsActionBar", "#KidsDrawChooser"))
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        self.grip = actionbar.Grip(on_drag, on_press)
        lay.addWidget(self.grip)
        self.lift_btn = actionbar._button("Lift", "lift.svg")
        self.lift_btn.setToolTip("Lift the outline straight up (Enter)")
        self.spin_btn = actionbar._button("Spin", "spin.svg")
        self.spin_btn.setToolTip("Draw a line, then the outline spins round it (S)")
        self.lift_btn.clicked.connect(on_lift)
        self.spin_btn.clicked.connect(on_spin)
        lay.addWidget(self.lift_btn)
        lay.addWidget(self.spin_btn)
        for b in (self.lift_btn, self.spin_btn):        # icons only, like the bar
            actionbar.compact_button(b, actionbar.icons_only())
        self.adjustSize()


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
        self.stage = DRAWING
        self.chooser = None
        self.spin_line = None
        self.offset = QtCore.QPoint()     # where the chooser's grip has moved it
        self._offset_at_press = QtCore.QPoint()
        self.place_timer = QtCore.QTimer(self)
        self.place_timer.timeout.connect(self._place_chooser)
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
        closed = self.stage != DRAWING
        if closed and pts:
            pts.append(pts[0])
        self._polyline(self.line_coords, self.line_set, pts)
        self.line_colour.rgb = CLOSE if (self.closing or closed) and not self.reason else LINE
        band = []
        if self.points and self.cursor is not None and not closed:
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
        if not self.active or self.stage == SPIN_LINE:     # the spin line has its own
            return False
        try:
            t = event.type()
            if self.stage == CHOOSING:
                return self._choosing_event(event)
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

    def _choosing_event(self, event):
        """While the chooser is up: its keys; clicks on the view do nothing."""
        t = event.type()
        if t in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick,
                 QtCore.QEvent.MouseButtonRelease):
            if event.button() == QtCore.Qt.LeftButton:
                return True
            if event.button() == QtCore.Qt.RightButton:
                if t == QtCore.QEvent.MouseButtonPress:
                    self.keep_drawing()
                return True
        if t == QtCore.QEvent.ContextMenu:
            return True
        keys = _KEYS + _CHOOSE_KEYS
        if t == QtCore.QEvent.ShortcutOverride and event.key() in keys:
            event.accept()
            return True
        if t == QtCore.QEvent.KeyPress and event.key() in keys:
            key = event.key()
            if key == QtCore.Qt.Key_Escape:
                self.stop()
            elif key == QtCore.Qt.Key_Backspace:
                self.keep_drawing()
            elif key == QtCore.Qt.Key_S:
                self.spin()
            else:
                self.lift()
            return True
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
        """Close the outline and ask Lift or Spin. False (and says why) if it
        cannot close."""
        reason = outline.problem(self.points)
        if reason:
            self.on_hint(reason)
            return False
        self.stage = CHOOSING
        self.closing = False
        self.reason = None
        self.refresh()
        if self.chooser is None:
            self.chooser = Chooser(self.gl.parentWidget(), self.lift, self.spin,
                                   self._grip_dragged, self._grip_pressed)
        self.chooser.show()
        self.chooser.raise_()
        self._place_chooser()
        self.place_timer.start(100)
        self.on_hint(HINT_CHOOSE)
        return True

    def keep_drawing(self):
        """Back from the chooser: the outline opens again to add corners."""
        self._hide_chooser()
        self.stage = DRAWING
        self.refresh()
        self.on_hint(HINT_MORE)

    def _hide_chooser(self):
        self.place_timer.stop()
        if self.chooser is not None:
            with contextlib.suppress(RuntimeError):
                self.chooser.hide()

    def _grip_pressed(self):
        self._offset_at_press = QtCore.QPoint(self.offset)

    def _grip_dragged(self, dx, dy):
        self.offset = self._offset_at_press + QtCore.QPoint(dx, dy)
        self._place_chooser()

    def _place_chooser(self):
        """Beside the outline on screen (plus where the grip moved it), in the view."""
        c = self.chooser
        if c is None or not c.isVisible() or not self.points:
            return
        try:
            pts = [self.maths.to_qt(FreeCAD.Vector(x, y, 0)) for x, y in self.points]
        except Exception:
            return
        at = self.gl.mapTo(c.parentWidget(), QtCore.QPoint(
            int(max(p.x() for p in pts) + GAP_PX), int(min(p.y() for p in pts))))
        from freecad.kids.actionbar import _inside
        spot = QtCore.QPoint(*_inside(self.gl.geometry(), c, at))
        x, y = _inside(self.gl.geometry(), c, spot + self.offset)
        if c.grip.pressed_at is not None:           # dragged against an edge: no overshoot
            self.offset = QtCore.QPoint(x, y) - spot
        if c.pos() != QtCore.QPoint(x, y):
            c.move(x, y)

    def lift(self):
        """Lift the closed outline. Returns the new solid, or None (and says why)."""
        if self.stage == DRAWING and not self.finish():
            return None
        return self._make("lift", lambda doc: outline.make(doc, self.points))

    def spin(self):
        """Spin: hide the chooser and draw the spin line (freecad.kids.spinline)."""
        if self.stage == DRAWING and not self.finish():
            return False
        from freecad.kids import spinline
        self._hide_chooser()
        self.stage = SPIN_LINE
        pts = outline.tidy(self.points)
        if outline.area(pts) < 0:
            pts.reverse()
        self.spin_line = spinline.SpinLine(
            FreeCAD.Placement(), outline.Outline(pts), on_done=self.spin_about,
            on_hint=self.on_hint, on_back=self._back_to_choosing, on_stop=self.stop)
        return True

    def _back_to_choosing(self):
        self.spin_line = None
        self.stage = DRAWING
        self.finish()

    def spin_about(self, a, b):
        """Spin the outline round the floor line through a and b. Returns the
        new solid, or None (and says why)."""
        reason = outline.axis_problem(outline.Outline(outline.tidy(self.points)), a, b)
        if reason:
            self.on_hint(reason)
            return None
        return self._make("spin", lambda doc: outline.make_spun(doc, self.points, a, b))

    def _make(self, _how, build):
        doc = self.doc
        doc.openTransaction("Draw shape")
        try:
            solid = build(doc)
            kdoc.stamp(doc, self.level or kdoc.DRAW_LEVEL)
            vo = getattr(outline.sketch_of(solid), "ViewObject", None)
            if vo is not None:
                vo.Visibility = False
        except Exception:
            doc.abortTransaction()
            doc.recompute()
            raise
        doc.commitTransaction()
        self._end(solid)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(solid)
        from freecad.kids import actionbar
        bar = actionbar.controller()
        if bar is not None:                  # straight into Resize: its sizes are right there
            bar.sync()
            bar.start_resize()
        return solid

    def stop(self):
        """Stop without making anything."""
        self._end(None)

    def _end(self, lifted):
        if not self.active:
            return
        self.active = False
        self._hide_chooser()
        if self.chooser is not None:
            with contextlib.suppress(RuntimeError):
                self.chooser.deleteLater()
            self.chooser = None
        if self.spin_line is not None:
            self.spin_line.remove()
            self.spin_line = None
        for w in self._watched:
            with contextlib.suppress(RuntimeError):
                w.removeEventFilter(self)
        with contextlib.suppress(RuntimeError):
            self.gl.unsetCursor()
        with contextlib.suppress(RuntimeError):     # the view was closed under us
            self.view.getSceneGraph().removeChild(self.root)
        self.on_end(lifted)
