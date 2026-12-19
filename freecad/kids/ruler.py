"""The ruler: how far is it from here to there?

**Ruler** on the Kids toolbar, then click two points: on a shape (the point
on its surface under the mouse) or on the floor. A line joins them and a
label says how far, in millimetres, and how much of that is across, deep and
up. While choosing the second point the line follows the mouse. A third
click starts a new measurement. Esc, or Ruler again, puts it away.

Nothing in the document changes: the line and label are drawn over the view.
"""
import contextlib
import math
import os

FROM = "Click where to measure from: on a shape or on the floor.\nEsc to stop."
TO = "Click where to measure to."
AGAIN = "Click to measure something else. Esc to stop."
COMMAND = "Kids_Ruler"

LINE = (0.98, 0.45, 0.10)     # orange: not the yellow of drawing or resizing


def _mm(value):
    """Whole millimetres, or tenths under 10 mm, where they matter."""
    value = abs(value)
    if value < 10 and round(value, 1) != round(value):
        return "%.1f" % value
    return "%d" % round(value)


def distance_text(a, b):
    """``"48 mm"`` and the parts of it that are across, deep and up.

    ``a`` and ``b`` are (x, y, z) in mm. Parts under 0.05 mm are left out, so
    a straight line along one direction is just its length.
    """
    d = [q - p for p, q in zip(a, b, strict=True)]
    total = math.sqrt(sum(c * c for c in d))
    parts = ["%s %s" % (word, _mm(c)) for word, c in zip(("across", "deep", "up"), d, strict=True)
             if abs(c) >= 0.05]
    text = "%s mm" % _mm(total)
    if len(parts) > 1:
        text += " (%s)" % ", ".join(parts)
    return text


# -- the tool (GUI) -------------------------------------------------------------------

_tool = None


def _make_tool_class():
    import FreeCAD
    import FreeCADGui
    from pivy import coin
    from PySide6 import QtCore, QtWidgets

    from freecad.kids import placement, resize

    class Ruler(QtCore.QObject):
        def __init__(self, on_hint, on_end):
            super().__init__()
            self.on_hint, self.on_end = on_hint, on_end
            self.view = FreeCADGui.ActiveDocument.ActiveView
            self.gl = resize.gl_widget()
            self.maths = resize.ViewMaths(self.view, self.gl)
            self.a = self.b = None
            self.done = False
            self.active = True
            self.root = coin.SoAnnotation()
            self.root.setName("KidsRuler")
            pick = coin.SoPickStyle()
            pick.style = coin.SoPickStyle.UNPICKABLE
            colour = coin.SoBaseColor()
            colour.rgb = LINE
            style = coin.SoDrawStyle()
            style.lineWidth = 3
            self.coords = coin.SoCoordinate3()
            self.line = coin.SoLineSet()
            self.dots = coin.SoMarkerSet()
            self.dots.markerIndex = coin.SoMarkerSet.CIRCLE_FILLED_9_9
            for n in (pick, colour, style, self.coords, self.line, self.dots):
                self.root.addChild(n)
            self.view.getSceneGraph().addChild(self.root)
            self.label = QtWidgets.QLabel(self.gl)
            self.label.setObjectName("KidsRulerLabel")
            self.label.setStyleSheet(
                "#KidsRulerLabel { background: rgba(40, 44, 52, 230); color: white;"
                " border-radius: 8px; padding: 4px 10px; }")
            font = self.label.font()
            font.setPointSizeF(font.pointSizeF() * 1.3)
            font.setBold(True)
            self.label.setFont(font)
            self.label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
            self.label.hide()
            self._watched = [w for w in (self.gl, self.gl.focusProxy()) if w is not None]
            for w in self._watched:
                w.installEventFilter(self)
            self.gl.setCursor(QtCore.Qt.CrossCursor)
            self.refresh()
            self.on_hint(FROM)

        # where the mouse points: a shape's surface, else the floor
        def point(self, event):
            pos = self.maths.coin_pos(event)
            info = self.view.getObjectInfo(pos)
            if info and all(k in info for k in ("x", "y", "z")):
                return (float(info["x"]), float(info["y"]), float(info["z"]))
            o, d = self.maths.ray(pos)
            hit = placement.ray_to_ground((o.x, o.y, o.z), (d.x, d.y, d.z))
            return None if hit is None else (hit[0], hit[1], 0.0)

        def refresh(self):
            pts = [p for p in (self.a, self.b) if p is not None]
            self.coords.point.setValues(0, len(pts), pts)
            self.coords.point.setNum(len(pts))
            self.line.numVertices.setValues(0, 1, [len(pts)])
            self.line.numVertices.setNum(1 if len(pts) == 2 else 0)
            self.dots.numPoints = len(pts)
            if len(pts) == 2:
                self.label.setText(distance_text(self.a, self.b))
                self.label.adjustSize()
                middle = FreeCAD.Vector(*[(p + q) / 2 for p, q in zip(self.a, self.b,
                                                                     strict=True)])
                at = self.maths.to_qt(middle)
                self.label.move(int(at.x()) + 12, int(at.y()) - self.label.height() - 6)
                self.label.show()
                self.label.raise_()
            else:
                self.label.hide()

        def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
            if not self.active:
                return False
            try:
                t = event.type()
                if t == QtCore.QEvent.MouseMove and self.a is not None and not self.done:
                    point = self.point(event)
                    if point is not None:
                        self.b = point
                        self.refresh()
                    return False                    # navigation still works
                if t == QtCore.QEvent.MouseButtonPress and event.button() == QtCore.Qt.LeftButton:
                    self.click(event)
                    return True
                if t in (QtCore.QEvent.MouseButtonRelease, QtCore.QEvent.MouseButtonDblClick) \
                        and event.button() == QtCore.Qt.LeftButton:
                    return True
                if t == QtCore.QEvent.ShortcutOverride and event.key() == QtCore.Qt.Key_Escape:
                    event.accept()
                    return True
                if t == QtCore.QEvent.KeyPress and event.key() == QtCore.Qt.Key_Escape:
                    self.stop()
                    return True
            except Exception as exc:     # never let a bug here swallow every click
                FreeCAD.Console.PrintError("Kids ruler: %r\n" % (exc,))
                self.stop()
            return False

        def click(self, event):
            point = self.point(event)
            if point is None:
                return
            if self.a is None or self.done:
                self.a, self.b, self.done = point, None, False
                self.on_hint(TO)
            else:
                self.b, self.done = point, True
                self.on_hint(AGAIN)
            self.refresh()

        def stop(self):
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
            with contextlib.suppress(RuntimeError):
                self.label.deleteLater()
            self.on_end()

    return Ruler


def _hint(text):
    from freecad.kids import shelf
    if shelf._shelf is not None:
        shelf._shelf.hint.setText(text)


def _ended():
    global _tool
    _tool = None
    from freecad.kids import shelf
    if shelf._shelf is not None:
        shelf._shelf.hint.setText(shelf._shelf.idle_hint())


def start():
    """Start measuring in the active view. Returns the tool."""
    global _tool
    import FreeCAD
    stop()
    if FreeCAD.ActiveDocument is None:
        FreeCAD.newDocument()
    from freecad.kids import shelf
    if shelf._shelf is not None:
        shelf._shelf.disarm()                 # one tool at a time
    _tool = _make_tool_class()(_hint, _ended)
    return _tool


def stop():
    if _tool is not None:
        _tool.stop()


def tool():
    return _tool


class _Ruler:
    def GetResources(self):
        from freecad.kids.init_gui import ICONS
        return {"MenuText": "Ruler",
                "ToolTip": "Measure how far it is between two points",
                "Pixmap": os.path.join(ICONS, "ruler.svg")}

    def IsActive(self):
        import FreeCADGui
        return FreeCADGui.ActiveDocument is not None

    def Activated(self):
        if _tool is not None:
            stop()
        else:
            start()


def register():
    import FreeCADGui
    FreeCADGui.addCommand(COMMAND, _Ruler())
