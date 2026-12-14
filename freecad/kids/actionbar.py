"""The floating action bar: what you can do to a shape, right next to it.

Select one shape and a small bar appears beside it in the 3D view:

- **Move**: FreeCAD's own transform tool (arrows to slide, rings to turn).
  While it is open, the bar offers **Numbers**, which shows or hides the panel
  of exact values. The choice is remembered. Then **Done**.
- **Resize**: white handles on the shape's sides (freecad.kids.resize), a
  snap choice, the sizes, and **Done**. Each size is a box you can click and
  type into: Enter makes the shape exactly that size (one undo step), Esc puts
  the number back.

The bar follows the shape as the camera or the shape moves, and goes away
when nothing (or more than one thing) is selected. It is a child widget of
the 3D view, drawn over it: nothing here changes the document except the
tools it starts, so a file made with it is an ordinary FreeCAD file.
"""
import os
import time

import FreeCADGui
from PySide6 import QtCore, QtGui, QtWidgets

import FreeCAD
from freecad.kids import resize, sizing

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")
PREFS = resize.PREFS
TASKS_DOCK = "Tasks"     # objectName of the dock FreeCAD puts task panels in
GAP_PX = 16              # between the shape's outline on screen and the bar

IDLE, MOVING, RESIZING = "idle", "moving", "resizing"


def show_numbers():
    return FreeCAD.ParamGet(PREFS).GetBool("ShowNumbers", False)


def _tasks_dock():
    mw = FreeCADGui.getMainWindow()
    dock = mw.findChild(QtWidgets.QDockWidget, TASKS_DOCK)
    if dock is not None:
        return dock
    for d in mw.findChildren(QtWidgets.QDockWidget):   # renamed in some release?
        if any("TaskView" in w.metaObject().className() for w in d.findChildren(QtWidgets.QWidget)):
            return d
    return None


def _button(text, icon=None, checkable=False):
    b = QtWidgets.QToolButton()
    b.setText(text)
    b.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
    if icon:
        b.setIcon(QtGui.QIcon(os.path.join(ICONS, icon)))
        b.setIconSize(QtCore.QSize(28, 28))
    b.setCheckable(checkable)
    b.setMinimumHeight(44)                     # a child's fingertip, not a mouse pointer
    b.setFocusPolicy(QtCore.Qt.NoFocus)        # keep keys (Esc) going to the 3D view
    font = b.font()
    font.setPointSizeF(font.pointSizeF() * 1.2)
    b.setFont(font)
    return b


class SizeField(QtWidgets.QLineEdit):
    """One size on the bar: shows the live value, and takes a typed one."""

    cancelled = QtCore.Signal()

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.shown = None
        self.setFocusPolicy(QtCore.Qt.ClickFocus)   # typing only after a click
        self.setAlignment(QtCore.Qt.AlignRight)
        self.setMinimumHeight(36)
        self.setFixedWidth(QtGui.QFontMetrics(self.font()).horizontalAdvance("00000.00") + 16)
        v = QtGui.QDoubleValidator(0.0, 100000.0, 2, self)
        v.setNotation(QtGui.QDoubleValidator.StandardNotation)
        v.setLocale(QtCore.QLocale.c())             # "12.5", whatever the language
        self.setValidator(v)

    def show_value(self, value):
        self.shown = round(value, 2)
        text = "%g" % self.shown
        if not self.hasFocus() and self.text() != text:   # also mends a half-typed box
            self.setText(text)

    def focusInEvent(self, event):  # noqa: N802 (Qt API)
        super().focusInEvent(event)
        QtCore.QTimer.singleShot(0, self.selectAll)    # type straight over the old number

    def event(self, event):
        # Keep Esc for this box while typing, not FreeCAD's shortcuts.
        if (event.type() == QtCore.QEvent.ShortcutOverride
                and event.key() == QtCore.Qt.Key_Escape):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):  # noqa: N802 (Qt API)
        if event.key() == QtCore.Qt.Key_Escape:
            self.cancelled.emit()
            return
        super().keyPressEvent(event)


class ActionBar(QtWidgets.QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("KidsActionBar")
        self.setAutoFillBackground(True)
        self.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.setStyleSheet(
            "#KidsActionBar { background: rgba(40, 44, 52, 230); border-radius: 10px;"
            " border: 1px solid #888; }"
            "#KidsActionBar QToolButton { color: white; padding: 4px 10px; }"
            "#KidsActionBar QLabel { color: white; }"
            "#KidsActionBar QLineEdit { background: white; color: black;"
            " border-radius: 4px; padding: 2px 4px; }")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)

        self.move_btn = _button("Move", "move.svg")
        self.resize_btn = _button("Resize", "resize.svg")
        self.numbers_btn = _button("Numbers", checkable=True)
        self.snap_label = QtWidgets.QLabel("Snap")
        self.snap = QtWidgets.QComboBox()
        self.snap.setFocusPolicy(QtCore.Qt.NoFocus)
        self.snap.setMinimumHeight(36)
        for v in resize.SNAP_CHOICES:
            self.snap.addItem("Off" if v == 0 else "%g mm" % v, v)
        self.sizes = QtWidgets.QWidget()
        self.sizes_lay = QtWidgets.QHBoxLayout(self.sizes)
        self.sizes_lay.setContentsMargins(8, 0, 4, 0)
        self.sizes_lay.setSpacing(4)
        self.fields = {}
        self.done_btn = _button("Done")
        for w in (self.move_btn, self.resize_btn, self.numbers_btn, self.snap_label,
                  self.snap, self.sizes, self.done_btn):
            lay.addWidget(w)
        self.hide()

    def set_sizes(self, handles):
        """One labelled box per handle, in the handles' order."""
        while self.sizes_lay.count():
            w = self.sizes_lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.fields = {}
        for h in handles:
            field = SizeField(h.key)
            self.fields[h.key] = field
            self.sizes_lay.addWidget(QtWidgets.QLabel(h.label))
            self.sizes_lay.addWidget(field)
            self.sizes_lay.addWidget(QtWidgets.QLabel("mm"))
            self.sizes_lay.addSpacing(6)
        return self.fields


class Controller(QtCore.QObject):
    """Owns the bar for the active 3D view and the tool it has started."""

    def __init__(self):
        super().__init__()
        self.mode = IDLE
        self.obj = None
        self.bar = None
        self.view = None
        self.gl = None
        self.handles = None
        self._hide_tasks_until = 0.0
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(100)
        FreeCADGui.Selection.addObserver(self)

    # FreeCAD selection observer. Deferred: never act inside its callback.
    def addSelection(self, *_args):  # noqa: N802
        QtCore.QTimer.singleShot(0, self.sync)

    def removeSelection(self, *_args):  # noqa: N802
        QtCore.QTimer.singleShot(0, self.sync)

    def setSelection(self, *_args):  # noqa: N802
        QtCore.QTimer.singleShot(0, self.sync)

    def clearSelection(self, *_args):  # noqa: N802
        QtCore.QTimer.singleShot(0, self.sync)

    # -- state ------------------------------------------------------------------

    def _selected(self):
        sel = FreeCADGui.Selection.getSelection()
        if len(sel) != 1 or not hasattr(sel[0], "Shape"):
            return None
        return sel[0]

    def sync(self):
        """Match the bar to the selection."""
        obj = self._selected()
        if obj is not self.obj:
            if self.mode == RESIZING:
                self.end_resize()
            # MOVING: FreeCAD's tool keeps its own object; _tick notices its end.
            if self.mode != MOVING:
                self.obj = obj
        self._ensure_bar()
        self._update()

    def _ensure_bar(self):
        gui_doc = FreeCADGui.ActiveDocument
        view = getattr(gui_doc, "ActiveView", None) if gui_doc else None
        gl = resize.gl_widget()
        if view is None or gl is None:
            return
        # Python view wrappers are new objects each call; the GL widget is stable.
        if self.bar is None or gl is not self.gl:
            if self.bar is not None:
                self.bar.deleteLater()
            self.view = view
            self.gl = gl
            self.maths = resize.ViewMaths(view, gl)
            self.bar = ActionBar(gl.parentWidget())
            self.bar.move_btn.clicked.connect(self.start_move)
            self.bar.resize_btn.clicked.connect(self.start_resize)
            self.bar.numbers_btn.toggled.connect(self._numbers_toggled)
            self.bar.done_btn.clicked.connect(self.done)
            self.bar.snap.currentIndexChanged.connect(
                lambda _i: resize.set_snap_step(self.bar.snap.currentData()))

    def _update(self):
        bar = self.bar
        if bar is None:
            return
        if self.obj is None and self.mode == IDLE:
            bar.hide()
            return
        idle = self.mode == IDLE
        bar.move_btn.setVisible(idle)
        bar.resize_btn.setVisible(idle)
        bar.resize_btn.setEnabled(sizing.can_resize(self.obj) if self.obj else False)
        bar.numbers_btn.setVisible(self.mode == MOVING)
        bar.snap_label.setVisible(self.mode == RESIZING)
        bar.snap.setVisible(self.mode == RESIZING)
        bar.sizes.setVisible(self.mode == RESIZING)
        bar.done_btn.setVisible(not idle)
        if self.mode == RESIZING:
            step = resize.snap_step()
            i = min(range(len(resize.SNAP_CHOICES)),
                    key=lambda n: abs(resize.SNAP_CHOICES[n] - step))
            bar.snap.blockSignals(True)
            bar.snap.setCurrentIndex(i)
            bar.snap.blockSignals(False)
        bar.adjustSize()
        bar.show()
        bar.raise_()
        self._place()

    def _place(self):
        """Beside the shape's outline on screen, kept inside the view."""
        if self.bar is None or not self.bar.isVisible() or self.obj is None:
            return
        try:
            box = self.obj.Shape.BoundBox
        except Exception:
            return
        pts = [self.maths.to_qt(FreeCAD.Vector(x, y, z))
               for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax)
               for z in (box.ZMin, box.ZMax)]
        right = max(p.x() for p in pts)
        top = min(p.y() for p in pts)
        at = self.gl.mapTo(self.bar.parentWidget(), QtCore.QPoint(int(right + GAP_PX), int(top)))
        area = self.gl.geometry()
        x = max(area.left() + 4, min(at.x(), area.right() - self.bar.width() - 4))
        y = max(area.top() + 4, min(at.y(), area.bottom() - self.bar.height() - 4))
        if self.bar.pos() != QtCore.QPoint(x, y):
            self.bar.move(x, y)

    def _tick(self):
        if self.mode != MOVING and time.monotonic() < self._hide_tasks_until:
            self._hide_tasks()
        if self.mode == MOVING:
            gui_doc = FreeCADGui.ActiveDocument
            if gui_doc is None or gui_doc.getInEdit() is None:
                self._after_move()          # closed by Esc, OK or another tool
                return
            self._apply_numbers()
        if self.mode == RESIZING:
            self._show_sizes(from_tick=True)    # catches undo / redo too
        self._place()

    # -- move -------------------------------------------------------------------

    def start_move(self):
        if self.obj is None:
            return
        if self.mode == RESIZING:
            self.end_resize()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.obj)
        FreeCADGui.runCommand("Std_TransformManip", 0)
        self.mode = MOVING
        self.bar.numbers_btn.blockSignals(True)
        self.bar.numbers_btn.setChecked(show_numbers())
        self.bar.numbers_btn.blockSignals(False)
        # FreeCAD shows the Tasks panel itself as the tool opens; correct it after.
        QtCore.QTimer.singleShot(0, self._apply_numbers)
        self._update()

    def _numbers_toggled(self, on):
        FreeCAD.ParamGet(PREFS).SetBool("ShowNumbers", bool(on))
        self._apply_numbers()

    def _apply_numbers(self):
        dock = _tasks_dock()
        if dock is not None and self.mode == MOVING and dock.isVisible() != show_numbers():
            dock.setVisible(show_numbers())

    def _after_move(self):
        self.mode = IDLE
        self._hide_tasks()
        # FreeCAD re-shows the panel about 0.2 s after its tool closes (measured
        # on 26.3). Keep hiding it for a moment, from the timer in _tick.
        self._hide_tasks_until = time.monotonic() + 1.0
        self.sync()

    def _hide_tasks(self):
        """Kids mode keeps the Tasks panel hidden between tools."""
        if self.mode == MOVING:
            return
        dock = _tasks_dock()
        if dock is not None and dock.isVisible():
            dock.setVisible(False)

    # -- resize -----------------------------------------------------------------

    def start_resize(self):
        if self.obj is None or not sizing.can_resize(self.obj):
            return
        if self.mode == MOVING:
            self.done()
        self.handles = resize.ResizeHandles(self.obj, on_change=self._show_sizes)
        self.mode = RESIZING
        for field in self.bar.set_sizes(self.handles.handles).values():
            field.editingFinished.connect(lambda f=field: self._size_typed(f))
            field.cancelled.connect(lambda f=field: self._size_cancelled(f))
        self._show_sizes()
        self._update()

    def _show_sizes(self, from_tick=False):
        """Put the shape's current sizes in the boxes (not one being typed in)."""
        if self.bar is None or self.handles is None:
            return
        changed = False
        for h in self.handles.handles:
            field = self.bar.fields.get(h.key)
            if field is None:
                continue
            try:
                value = round(sizing.length(self.obj, h), 2)
            except Exception:
                return
            changed |= value != field.shown
            field.show_value(value)
        if changed and from_tick and not self.handles.drag:
            self.handles.refresh(rescale=True)      # the size changed under us (undo)

    def _size_typed(self, field):
        if self.handles is None or self.mode != RESIZING:
            return
        try:
            value = float(field.text())
        except ValueError:
            value = None
        if value is not None and field.shown is not None and abs(value - field.shown) >= 0.005:
            try:
                self.handles.set_size(field.key, value)
            except Exception as exc:
                FreeCAD.Console.PrintError("Kids resize: %r\n" % (exc,))
        field.shown = None                          # force the real size back in
        field.clearFocus()
        self._show_sizes()
        self._return_focus()

    def _size_cancelled(self, field):
        field.blockSignals(True)                    # no editingFinished: nothing to apply
        field.clearFocus()
        field.blockSignals(False)
        field.shown = None
        self._show_sizes()
        self._return_focus()

    def _return_focus(self):
        if self.gl is not None:
            self.gl.setFocus()

    def end_resize(self):
        if self.handles is not None:
            self.handles.remove()
            self.handles = None
        self.mode = IDLE

    # -- both -------------------------------------------------------------------

    def done(self):
        if self.mode == MOVING:
            gui_doc = FreeCADGui.ActiveDocument
            if gui_doc is not None and gui_doc.getInEdit() is not None:
                gui_doc.resetEdit()
            self._after_move()
        elif self.mode == RESIZING:
            if self.bar is not None:
                for field in self.bar.fields.values():
                    if field.hasFocus():            # typed but not Entered: keep it
                        self._size_typed(field)
            self.end_resize()
            self.sync()

    def stop(self):
        if self.mode == MOVING:
            self.done()
        self.end_resize()
        self.timer.stop()
        FreeCADGui.Selection.removeObserver(self)
        if self.bar is not None:
            self.bar.hide()
            self.bar.setParent(None)
            self.bar.deleteLater()
            self.bar = None


_controller = None


def start():
    """Kids mode began: offer the bar whenever one shape is selected."""
    global _controller
    if _controller is None:
        _controller = Controller()
        _controller.sync()


def stop():
    global _controller
    if _controller is not None:
        _controller.stop()
        _controller = None


def controller():
    return _controller
