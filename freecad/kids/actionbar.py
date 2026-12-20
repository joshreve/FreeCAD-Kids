"""The floating action bar: what you can do to a shape, right next to it.

Select one shape and a small bar appears beside it in the 3D view:

- **Move**: FreeCAD's own transform tool (arrows to slide, rings to turn),
  plus X / Y / Z boxes giving the shape's centre (one reference point for
  every shape, whatever its own origin) and Turn X / Y / Z in degrees (the
  shape turns about its middle; one on the floor stays on it). **Numbers**
  shows or hides FreeCAD's panel of exact values (remembered). Then **Done**.
- **Resize**: arrows on the shape's sides (freecad.kids.resize), a snap
  choice, a box per size, the shape's other numbers (a cone's Top, a tower's
  Sides, how far round a cylinder or ring goes), and **Done**. **Keep shape**
  (remembered) makes every arrow and typed size scale the whole shape evenly.
- **Colour**: a grid of named colours.
- **Hole** (pressed = a hole, shown see-through), **Duplicate** (a copy beside
  it), **Ungroup** for a group. With several shapes selected: **Group**, Hole,
  Duplicate.
- **Align** (two or more shapes): a panel of nine choices, lining their left
  edges, centres or right edges up (and front to back, bottom to top) with
  the selection's.
- **Outline** (a drawing): dots on its corners and sides to drag
  (freecad.kids.outline_edit), a snap choice, and **Done**.
- **Spin** (a lifted drawing): click two points to draw the spin line (along
  a side or beside the outline, freecad.kids.spinline), and the outline spins
  round it into a round shape standing up. **Lift** (a spun one) lays it
  back down.
- **Mirror**: flip left-right, front-back or upside down (several shapes
  flip together, as one arrangement). Not for joined shapes.
- **Size reference** (a see-through banana, apple, coin, bank card, battery...
  beside the model): Move, Drop, and a button naming what it is ("Banana")
  whose menu switches it to another kind. Nothing else: it is not part of
  the model, and is left out when several things are selected.
- **Drop**, only while a selected shape is off the floor (lifted, or sunk
  into it): puts each one straight down onto the floor.
- **Join** (Build, level 4): the second row offers Stick, Hinge, Slide and
  Ball; click a side of the shape that moves, then the side it goes on
  (freecad.kids.joinpick), and for Slide an edge pointing the way it slides.
  It snaps on, one undo step. **Unjoin** takes a joined shape off what it is
  joined to. A part that can move is dragged straight in the view: it turns,
  slides or tilts with its joint (freecad.kids.jointdrag), and Move on a
  joined shape moves everything joined to it.

Every box is clicked and typed into: Enter applies it exactly (one undo
step), Esc puts the number back, Done keeps a number typed but not Entered.

Two rows: the actions on top, and under them, while a tool runs, its tip,
snap, numbers and Done (Cancel while drawing a spin line or joining). The small arrow at
the end of the top row shows icons only, names moving into the tooltips
(remembered; the Draw chooser follows it too).

The dots at the bar's left end are a grip: drag them to move the bar out of
the way (the selection stays). It keeps that offset, still following the
shape, until another shape is selected. The bar follows the shape as the
camera or the shape moves, and goes away
when nothing (or more than one thing) is selected. It is a child widget of
the 3D view, drawn over it: nothing here changes the document except the
tools it starts, so a file made with it is an ordinary FreeCAD file.
"""
import os
import time
from dataclasses import dataclass

import FreeCAD
import FreeCADGui
from PySide6 import QtCore, QtGui, QtWidgets

from freecad.kids import (
    align,
    build,
    colours,
    joints,
    letters,
    outline,
    reference,
    resize,
    sizing,
)

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")
PREFS = resize.PREFS
TASKS_DOCK = "Tasks"     # objectName of the dock FreeCAD puts task panels in
GAP_PX = 16              # between the shape's outline on screen and the bar

IDLE, MOVING, RESIZING, OUTLINE, SPINNING, JOINING = (
    "idle", "moving", "resizing", "outline", "spinning", "joining")
#: Modes with a snap choice: handles or a line drawn in the view.
SNAPPED = (RESIZING, OUTLINE, SPINNING)
#: Modes with something of their own in the view, ended by end_resize.
HANDLED = SNAPPED + (JOINING,)
#: Modes whose tip line shows on the bar's second row.
TIPPED = (OUTLINE, SPINNING, JOINING)
#: Modes ended with Cancel: nothing is made until they finish.
CANCELLED = (SPINNING, JOINING)
#: The join kinds' buttons: what a child reads when hovering one.
KIND_TIPS = {
    joints.STICK: "Stuck together, like glue",
    joints.HINGE: "Turns round, like a door or a wheel",
    joints.SLIDE: "Slides along, like a drawer",
    joints.BALL: "Tilts any way, like your shoulder",
}
OUTLINE_TIP = "Drag a yellow dot to move a corner, a blue dot to bend a side."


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


def _inside(area, widget, at):
    """(x, y) for a floating widget at ``at``, moved just enough to stay in area."""
    x = max(area.left() + 4, min(at.x(), area.right() - widget.width() - 4))
    y = max(area.top() + 4, min(at.y(), area.bottom() - widget.height() - 4))
    return x, y


class Grip(QtWidgets.QWidget):
    """Dots at a floating bar's left end: drag them to move the bar out of the
    way. The press lands on this widget, never the 3D view, so the selection
    stays as it is. ``on_drag(dx, dy)`` gets how far the mouse has gone since
    the press; ``on_press()`` comes first, to note where the bar was."""

    DOT = 3

    def __init__(self, on_drag, on_press=None):
        super().__init__()
        self.on_drag = on_drag
        self.on_press = on_press or (lambda: None)
        self.pressed_at = None
        self.setFixedWidth(18)
        self.setMinimumHeight(44)
        self.setCursor(QtCore.Qt.SizeAllCursor)
        self.setToolTip("Drag to move this bar")

    def paintEvent(self, _event):  # noqa: N802 (Qt API)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(self.palette().color(QtGui.QPalette.Mid))
        cx, cy = self.width() / 2.0, self.height() / 2.0
        for col in (-1, 1):
            for row in (-2, -1, 0, 1, 2):
                p.drawEllipse(QtCore.QPointF(cx + col * 3.5, cy + row * 6.5), self.DOT / 2.0,
                              self.DOT / 2.0)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == QtCore.Qt.LeftButton:
            self.pressed_at = event.globalPosition().toPoint()
            self.on_press()
        event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self.pressed_at is not None:
            d = event.globalPosition().toPoint() - self.pressed_at
            self.on_drag(d.x(), d.y())
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.pressed_at = None
        event.accept()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        event.accept()


def icons_only():
    """Floating bars show icons only (names in the tooltips)."""
    return FreeCAD.ParamGet(PREFS).GetBool("BarIconsOnly", False)


def set_icons_only(on):
    FreeCAD.ParamGet(PREFS).SetBool("BarIconsOnly", bool(on))


def compact_button(b, compact):
    """Show a button as its icon alone, its name moving into the tooltip, or as
    icon and name. A button with no icon keeps its name either way. Call again
    after changing its text."""
    if b.property("kidsTip") is None:                  # its own tooltip, kept once
        b.setProperty("kidsTip", b.toolTip())
    tip = b.property("kidsTip")
    name = b.text().replace("\u25be", "").strip()
    icon_only = bool(compact) and not b.icon().isNull()
    b.setToolButtonStyle(QtCore.Qt.ToolButtonIconOnly if icon_only
                         else QtCore.Qt.ToolButtonTextBesideIcon)
    b.setMinimumWidth(44 if icon_only else 0)
    b.setToolTip((name + (": " + tip if tip else "")) if icon_only else tip)


@dataclass
class Number:
    """One number on the bar: a size, a setting or a position."""
    key: str
    label: str
    unit: str
    read: object            # () -> float
    write: object           # (float) -> None, makes its own undo step
    lowest: float = 0.0
    whole: bool = False
    text: bool = False      # words (letters), not a number


class NumberField(QtWidgets.QLineEdit):
    """One number on the bar: shows the live value, and takes a typed one."""

    cancelled = QtCore.Signal()

    def __init__(self, number):
        super().__init__()
        self.number = number
        self.key = number.key
        self.shown = None
        self.setFocusPolicy(QtCore.Qt.ClickFocus)   # typing only after a click
        self.setMinimumHeight(36)
        if number.text:
            from freecad.kids import letters
            self.setMaxLength(letters.MAX_CHARS)
            self.setFixedWidth(QtGui.QFontMetrics(self.font()).horizontalAdvance("M" * 10) + 16)
            return
        self.setAlignment(QtCore.Qt.AlignRight)
        self.setFixedWidth(QtGui.QFontMetrics(self.font()).horizontalAdvance("00000.00") + 16)
        v = QtGui.QDoubleValidator(number.lowest, 100000.0, 0 if number.whole else 2, self)
        v.setNotation(QtGui.QDoubleValidator.StandardNotation)
        v.setLocale(QtCore.QLocale.c())             # "12.5", whatever the language
        self.setValidator(v)

    def show_value(self, value):
        if self.number.text:
            self.shown = value
            text = value
        else:
            self.shown = round(value, 2) + 0.0      # + 0.0: never show "-0"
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


def _swatch_icon(rgb, size=28):
    pix = QtGui.QPixmap(size, size)
    pix.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(QtGui.QPen(QtGui.QColor(200, 200, 200), 1.5))
    p.setBrush(QtGui.QColor.fromRgbF(*rgb))
    p.drawRoundedRect(QtCore.QRectF(1.5, 1.5, size - 3, size - 3), 5, 5)
    p.end()
    return QtGui.QIcon(pix)


class ColourMenu(QtWidgets.QMenu):
    """A grid of named colours. Emits picked(rgb) and closes."""

    picked = QtCore.Signal(tuple)

    def __init__(self, parent, current):
        super().__init__(parent)
        grid = QtWidgets.QWidget()
        lay = QtWidgets.QGridLayout(grid)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        here = colours.name_of(current)
        self.swatches = {}
        for i, (name, rgb) in enumerate(colours.PALETTE):
            b = QtWidgets.QToolButton()
            b.setIcon(_swatch_icon(rgb, 36))
            b.setIconSize(QtCore.QSize(36, 36))
            b.setFixedSize(48, 48)                 # a fingertip
            b.setToolTip(name)
            b.setAccessibleName(name)
            b.setCheckable(True)
            b.setChecked(name == here)              # shown by the pressed frame, not colour alone
            b.clicked.connect(lambda _c=False, rgb=rgb: self._pick(rgb))
            lay.addWidget(b, i // 6, i % 6)
            self.swatches[name] = b
        action = QtWidgets.QWidgetAction(self)
        action.setDefaultWidget(grid)
        self.addAction(action)

    def _pick(self, rgb):
        self.picked.emit(tuple(rgb))
        self.close()


def _align_icon(axis, where, size=40):
    """Three bars of different lengths lined up one way, with a yellow guide
    line where they meet. Up-down choices stand up; front-back ones are tilted."""
    pix = QtGui.QPixmap(size, size)
    pix.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    if axis == "y":       # front-back: tilted like the floor in the usual view
        p.translate(size / 2, size / 2)
        p.rotate(-35)
        p.scale(0.82, 0.82)
        p.translate(-size / 2, -size / 2)
    m, thick, gap = 5, 7, 4
    full = size - 2 * m
    lengths = (full, full * 0.55, full * 0.8)
    standing = axis == "z"
    for k, n in enumerate(lengths):
        start = {"min": m, "mid": m + (full - n) / 2, "max": m + full - n}[where]
        across = m + 2 + k * (thick + gap)
        if standing:      # bars stand up; bottoms are at the bottom of the icon
            rect = QtCore.QRectF(across, size - start - n, thick, n)
        else:
            rect = QtCore.QRectF(start, across, n, thick)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor("#4C9AFF"))
        p.drawRoundedRect(rect, 2, 2)
    guide = {"min": m, "mid": size / 2, "max": size - m}[where]
    p.setPen(QtGui.QPen(QtGui.QColor("#F5B400"), 2.5))
    if standing:
        p.drawLine(QtCore.QPointF(1, size - guide), QtCore.QPointF(size - 1, size - guide))
    else:
        p.drawLine(QtCore.QPointF(guide, 1), QtCore.QPointF(guide, size - 1))
    p.end()
    return QtGui.QIcon(pix)


class AlignMenu(QtWidgets.QMenu):
    """Nine ways to line shapes up: a row per direction. Emits picked(axis,
    where) and closes."""

    picked = QtCore.Signal(str, str)

    ROWS = (("x", "Left \u2194 right"), ("y", "Front \u2194 back"), ("z", "Up \u2195 down"))

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        panel = QtWidgets.QWidget()
        lay = QtWidgets.QGridLayout(panel)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setHorizontalSpacing(4)
        lay.setVerticalSpacing(6)
        self.choices = {}
        for row, (axis, title) in enumerate(self.ROWS):
            label = QtWidgets.QLabel(title)
            font = label.font()
            font.setPointSizeF(font.pointSizeF() * 1.15)
            label.setFont(font)
            lay.addWidget(label, row, 0)
            for col, where in enumerate(align.WHERE):
                name = align.NAMES[axis][col]
                b = QtWidgets.QToolButton()
                b.setIcon(_align_icon(axis, where))
                b.setIconSize(QtCore.QSize(40, 40))
                b.setText(name)
                b.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
                b.setMinimumSize(84, 66)            # a fingertip
                b.setToolTip("Line up the " + name.lower())
                b.setAccessibleName("Align " + name.lower())
                b.clicked.connect(lambda _c=False, a=axis, w=where: self._pick(a, w))
                lay.addWidget(b, row, col + 1)
                self.choices[(axis, where)] = b
        action = QtWidgets.QWidgetAction(self)
        action.setDefaultWidget(panel)
        self.addAction(action)

    def _pick(self, axis, where):
        self.picked.emit(axis, where)
        self.close()


def flip_menu(parent, on_pick):
    """The three flips, big enough for a child's click. on_pick(axis)."""
    menu = QtWidgets.QMenu(parent)
    menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    font = menu.font()
    font.setPointSizeF(font.pointSizeF() * 1.3)
    menu.setFont(font)
    menu.setStyleSheet("QMenu::item { padding: 10px 24px; }")
    for axis, text in build.FLIPS:
        action = menu.addAction(text)
        action.triggered.connect(lambda _c=False, axis=axis: on_pick(axis))
    return menu


#: All a size reference offers besides switching what it is.
REFERENCE_ACTIONS = frozenset({"Move", "Drop"})


def reference_menu(parent, current, on_pick):
    """The kinds of size reference, big enough for a child's click. on_pick(key)."""
    menu = QtWidgets.QMenu(parent)
    menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    font = menu.font()
    font.setPointSizeF(font.pointSizeF() * 1.3)
    menu.setFont(font)
    menu.setStyleSheet("QMenu::item { padding: 10px 24px; }")
    for kind in reference.KINDS:
        action = menu.addAction("%s  (%s)" % (kind.label, kind.size))
        action.setCheckable(True)
        action.setChecked(kind.key == current)
        action.triggered.connect(lambda _c=False, key=kind.key: on_pick(key))
    return menu


class ActionBar(QtWidgets.QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("KidsActionBar")
        self.setAutoFillBackground(True)
        self.setFrameShape(QtWidgets.QFrame.StyledPanel)
        from freecad.kids import style
        self.setStyleSheet(style.ACTION_BAR)
        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(4)

        # Dragging the grip moves the bar; the controller says how (on_grip_*).
        self.on_grip_press = lambda: None
        self.on_grip_drag = lambda dx, dy: None
        self.grip = Grip(lambda dx, dy: self.on_grip_drag(dx, dy),
                         lambda: self.on_grip_press())
        outer.addWidget(self.grip)
        # Two rows: what you can do to the shape on top, and below it the
        # tool that is running (its tip, snap, numbers and Done).
        rows = QtWidgets.QVBoxLayout()
        rows.setSpacing(4)
        outer.addLayout(rows)
        self.actions_row = QtWidgets.QWidget()
        lay = QtWidgets.QHBoxLayout(self.actions_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        rows.addWidget(self.actions_row)
        self.tools_row = QtWidgets.QWidget()
        tools = QtWidgets.QHBoxLayout(self.tools_row)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(4)
        rows.addWidget(self.tools_row)
        self.move_btn = _button("Move", "move.svg")
        self.resize_btn = _button("Resize", "resize.svg")
        self.colour_btn = _button("Colour")
        self.colour_btn.setIconSize(QtCore.QSize(28, 28))
        self.hole_btn = _button("Hole", "hole.svg", checkable=True)   # pressed = a hole
        self.hole_btn.setToolTip("A hole cuts itself out of the shapes it is grouped with")
        self.duplicate_btn = _button("Duplicate", "duplicate.svg")
        self.group_btn = _button("Group", "group.svg")
        self.group_btn.setToolTip("Join the selected shapes, cutting out any holes")
        self.ungroup_btn = _button("Ungroup", "ungroup.svg")
        self.align_btn = _button("Align", "align.svg")
        self.align_btn.setToolTip("Line the selected shapes up")
        self.outline_btn = _button("Outline", "draw.svg")
        self.outline_btn.setToolTip("Move the corners and bend the sides")
        self.spin_btn = _button("Spin", "spin.svg")
        self.spin_btn.setToolTip(
            "Draw a line, then the outline spins round it, like a pot on a wheel")
        self.lift_btn = _button("Lift", "lift.svg")
        self.lift_btn.setToolTip("Lay the outline down and lift it straight up")
        self.tip = QtWidgets.QLabel(OUTLINE_TIP)
        self.join_btn = _button("Join", "join.svg")
        self.join_btn.setToolTip("Join this shape to another, so it sticks, turns or slides")
        self.unjoin_btn = _button("Unjoin", "unjoin.svg")
        self.unjoin_btn.setToolTip("Take this shape off what it is joined to")
        self.kind_btns = {}
        self.kinds = QtWidgets.QButtonGroup(self)
        self.kinds.setExclusive(True)
        for kind in joints.KINDS:
            b = _button(kind, "joint_%s.svg" % kind.lower(), checkable=True)
            b.setToolTip(KIND_TIPS[kind])
            self.kinds.addButton(b)
            self.kind_btns[kind] = b
        self.mirror_btn = _button("Mirror", "mirror.svg")
        self.mirror_btn.setToolTip("Flip the shape the other way round")
        self.drop_btn = _button("Drop", "drop.svg")
        self.drop_btn.setToolTip("Put the shape down on the floor")
        self.reference_btn = _button("Banana", "reference.svg")
        self.reference_btn.setToolTip("Change it to something else you know the size of")
        self.numbers_btn = _button("Numbers", checkable=True)
        self.keep_btn = _button("Keep shape", "keep.svg", checkable=True)
        self.keep_btn.setToolTip("Every size changes together, so the shape keeps its look")
        self.compact_btn = QtWidgets.QToolButton()
        self.compact_btn.setFocusPolicy(QtCore.Qt.NoFocus)
        self.compact_btn.setMinimumSize(30, 44)
        font = self.compact_btn.font()
        font.setPointSizeF(font.pointSizeF() * 1.6)
        self.compact_btn.setFont(font)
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
        self.actions = (self.move_btn, self.resize_btn, self.colour_btn, self.hole_btn,
                        self.duplicate_btn, self.group_btn, self.ungroup_btn, self.align_btn,
                        self.outline_btn, self.spin_btn, self.lift_btn, self.join_btn,
                        self.unjoin_btn, self.mirror_btn, self.drop_btn, self.reference_btn)
        for w in self.actions:
            lay.addWidget(w)
        # How far a hinged part has turned or a sliding one slid (level 4).
        self.joint_box = QtWidgets.QWidget()
        jlay = QtWidgets.QHBoxLayout(self.joint_box)
        jlay.setContentsMargins(8, 0, 4, 0)
        jlay.setSpacing(4)
        self.joint_label = QtWidgets.QLabel()
        self.joint_unit = QtWidgets.QLabel()
        self.joint_field = None
        jlay.addWidget(self.joint_label)
        jlay.addWidget(self.joint_unit)
        lay.insertWidget(lay.indexOf(self.unjoin_btn) + 1, self.joint_box)
        self.joint_box.hide()
        lay.addStretch(1)
        outer.addWidget(self.compact_btn)          # the right end, beside both rows
        for w in (*self.kind_btns.values(), self.tip, self.numbers_btn, self.keep_btn,
                  self.snap_label, self.snap, self.sizes, self.done_btn):
            tools.addWidget(w)
        tools.addStretch(1)
        self.compact = None
        self.set_compact(icons_only())
        self.hide()

    def set_compact(self, compact):
        """Icons only (names in the tooltips), or icons with their names."""
        compact = bool(compact)
        if compact == self.compact:
            return
        self.compact = compact
        for b in self.actions + (self.keep_btn, *self.kind_btns.values()):
            compact_button(b, compact)
        self.compact_btn.setText("\u00bb" if compact else "\u00ab")
        self.compact_btn.setToolTip("Show the names on the buttons" if compact
                                    else "Show only icons, to take less room")
        self.fit()

    def fit(self):
        """Size the bar to what it shows. The rows are widgets of their own,
        whose size hints only catch up on a later event: bring every layout up
        to date first, or the bar keeps its old size. The top row goes when it
        has no buttons (a running tool shows only the bottom one)."""
        self.actions_row.setVisible(any(not b.isHidden() for b in self.actions))
        for w in (self.sizes, self.actions_row, self.tools_row):
            w.layout().activate()
        self.layout().activate()
        self.adjustSize()

    def set_joint(self, number):
        """The box beside Join for ``number`` (a new field), or none."""
        if self.joint_field is not None:
            self.joint_field.hide()
            self.joint_field.deleteLater()
            self.joint_field = None
        if number is None:
            return None
        self.joint_label.setText(number.label)
        self.joint_unit.setText(number.unit)
        self.joint_field = NumberField(number)
        what = "turned" if number.unit == "\u00b0" else "slid"
        self.joint_box.setToolTip("How far it has %s from where it was joined. "
                                  "Type a number to move it there." % what)
        self.joint_box.layout().insertWidget(1, self.joint_field)
        return self.joint_field

    def name_changed(self, button):
        """A button's name changed (the size reference's): keep its tooltip right."""
        compact_button(button, self.compact)

    def set_numbers(self, numbers):
        """One labelled box per number, in order."""
        while self.sizes_lay.count():
            w = self.sizes_lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.fields = {}
        for n in numbers:
            field = NumberField(n)
            self.fields[n.key] = field
            self.sizes_lay.addWidget(QtWidgets.QLabel(n.label))
            self.sizes_lay.addWidget(field)
            if n.unit:
                self.sizes_lay.addWidget(QtWidgets.QLabel(n.unit))
            self.sizes_lay.addSpacing(6)
        return self.fields


class Controller(QtCore.QObject):
    """Owns the bar for the active 3D view and the tool it has started."""

    def __init__(self):
        super().__init__()
        self.mode = IDLE
        self.obj = None
        self.many = []
        self.bar = None
        self.view = None
        self.gl = None
        self.handles = None
        self._hide_tasks_until = 0.0
        self._drop_seen = None      # what the Drop button was last worked out for
        self.offset = QtCore.QPoint()   # where the grip has moved the bar from its spot
        self._offset_at_press = QtCore.QPoint()
        self._offset_for = None         # the shape that offset was made for
        self.join_kind = joints.STICK   # the kind Join starts with: the last one used
        self.dragger = None             # drags joined parts (level 4)
        self.follower = None            # keeps a joined toy together during Move
        self.relock = None              # locks a grounded part again after Move
        self.joint_key = None           # (joint, part) the joint box is showing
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

    def _selection(self):
        """The shapes selected. A size reference counts only on its own: it is
        not part of the model, so it never joins what several shapes do."""
        sel = [o for o in FreeCADGui.Selection.getSelection() if hasattr(o, "Shape")]
        return reference.without(sel) if len(sel) > 1 else sel

    def _targets(self):
        """What the bar acts on: the one shape, or the several selected."""
        return [self.obj] if self.obj is not None else list(self.many)

    def sync(self):
        """Match the bar to the selection."""
        sel = self._selection()
        obj = sel[0] if len(sel) == 1 else None
        self.many = sel if len(sel) > 1 else []
        if obj is not self.obj:
            if self.mode in HANDLED:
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
            if self.dragger is not None:
                self.dragger.remove()
            from freecad.kids import jointdrag
            self.dragger = jointdrag.JointDrag(view, gl, allowed=self._may_drag,
                                               on_select=self._select_part, on_moved=self._place)
            self.bar = ActionBar(gl.parentWidget())
            self.bar.on_grip_press = self._grip_pressed
            self.bar.on_grip_drag = self._grip_dragged
            self.bar.move_btn.clicked.connect(self.start_move)
            self.bar.resize_btn.clicked.connect(self.start_resize)
            self.bar.colour_btn.clicked.connect(self.pick_colour)
            self.bar.hole_btn.clicked.connect(self._hole_clicked)
            self.bar.duplicate_btn.clicked.connect(lambda: build.duplicate(self._targets()))
            self.bar.group_btn.clicked.connect(lambda: build.group(list(self.many)))
            self.bar.ungroup_btn.clicked.connect(lambda: build.ungroup(self._targets()))
            self.bar.drop_btn.clicked.connect(self._drop_clicked)
            self.bar.mirror_btn.clicked.connect(self.pick_flip)
            self.bar.reference_btn.clicked.connect(self.pick_reference)
            self.bar.align_btn.clicked.connect(self.pick_align)
            self.bar.outline_btn.clicked.connect(self.start_outline)
            self.bar.spin_btn.clicked.connect(self.start_spin)
            self.bar.lift_btn.clicked.connect(lambda: build.lift(self.obj))
            self.bar.join_btn.clicked.connect(self.start_join)
            self.bar.unjoin_btn.clicked.connect(self._unjoin_clicked)
            for kind, b in self.bar.kind_btns.items():
                b.clicked.connect(lambda _c=False, k=kind: self._kind_picked(k))
            self.bar.numbers_btn.toggled.connect(self._numbers_toggled)
            self.bar.done_btn.clicked.connect(self.done)
            self.bar.keep_btn.toggled.connect(resize.set_keep_shape)
            self.bar.compact_btn.clicked.connect(self._toggle_compact)
            self.bar.snap.currentIndexChanged.connect(
                lambda _i: resize.set_snap_step(self.bar.snap.currentData()))

    def _update(self):
        bar = self.bar
        if bar is None:
            return
        targets = self._targets()
        if not targets and self.mode == IDLE:
            bar.hide()
            return
        idle = self.mode == IDLE
        one = idle and self.obj is not None
        offered = level_actions()
        ref = one and reference.is_reference(self.obj)
        if ref:
            offered = REFERENCE_ACTIONS
        bar.reference_btn.setVisible(ref)
        if ref:
            bar.reference_btn.setText(reference.kind_of(self.obj).label + "  \u25be")
            bar.name_changed(bar.reference_btn)
        bar.move_btn.setVisible(one and "Move" in offered)
        bar.resize_btn.setVisible(one and "Resize" in offered and sizing.can_resize(self.obj))
        bar.hole_btn.setVisible(idle and "Hole" in offered)
        bar.hole_btn.setChecked(bool(targets) and all(build.is_hole(o) for o in targets))
        bar.duplicate_btn.setVisible(idle and "Duplicate" in offered)
        bar.group_btn.setVisible(idle and "Group" in offered and len(self.many) > 1)
        bar.ungroup_btn.setVisible(idle and "Ungroup" in offered
                                   and any(build.can_ungroup(o) for o in targets))
        bar.mirror_btn.setVisible(idle and "Mirror" in offered and build.can_mirror(targets))
        bar.align_btn.setVisible(idle and "Align" in offered and len(self.many) > 1)
        drawn = one and "Outline" in offered and outline.editable(self.obj) is not None
        bar.outline_btn.setVisible(drawn)
        bar.spin_btn.setVisible(drawn and "Spin" in offered and outline.is_lifted(self.obj))
        bar.lift_btn.setVisible(drawn and "Lift" in offered and outline.is_spun(self.obj))
        bar.join_btn.setVisible(one and "Join" in offered and build.can_join(self.obj))
        bar.unjoin_btn.setVisible(idle and "Unjoin" in offered and build.can_unjoin(targets))
        self._show_joint(one and "Join" in offered)
        for kind, b in bar.kind_btns.items():
            b.setVisible(self.mode == JOINING)
            b.setChecked(kind == self.join_kind)
        bar.tip.setVisible(self.mode in TIPPED)
        self._drop_seen = None
        self._check_drop()
        bar.numbers_btn.setVisible(self.mode == MOVING)
        bar.snap_label.setVisible(self.mode in SNAPPED)
        bar.snap.setVisible(self.mode in SNAPPED)
        bar.sizes.setVisible(not idle)
        bar.colour_btn.setVisible(one and "Colour" in offered)
        if one:
            bar.colour_btn.setIcon(_swatch_icon(colours.current(self.obj)))
        bar.done_btn.setVisible(not idle)
        bar.done_btn.setText("Cancel" if self.mode in CANCELLED else "Done")
        bar.keep_btn.setVisible(self.mode == RESIZING)
        bar.keep_btn.blockSignals(True)
        bar.keep_btn.setChecked(resize.keep_shape())
        bar.keep_btn.blockSignals(False)
        bar.tools_row.setVisible(not idle)
        if self.mode in SNAPPED:
            step = resize.snap_step()
            i = min(range(len(resize.SNAP_CHOICES)),
                    key=lambda n: abs(resize.SNAP_CHOICES[n] - step))
            bar.snap.blockSignals(True)
            bar.snap.setCurrentIndex(i)
            bar.snap.blockSignals(False)
        bar.fit()
        bar.show()
        bar.raise_()
        self._place()

    def _place(self):
        """Beside the shape's outline on screen, kept inside the view."""
        targets = self._targets()
        if self.bar is None or not self.bar.isVisible() or not targets:
            return
        try:
            box = FreeCAD.BoundBox()
            for o in targets:
                box.add(o.Shape.BoundBox)
        except Exception:
            return
        pts = [self.maths.to_qt(FreeCAD.Vector(x, y, z))
               for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax)
               for z in (box.ZMin, box.ZMax)]
        right = max(p.x() for p in pts)
        top = min(p.y() for p in pts)
        if targets != self._offset_for:      # another shape: back to its usual spot
            self.offset = QtCore.QPoint()
            self._offset_for = list(targets)
        at = self.gl.mapTo(self.bar.parentWidget(), QtCore.QPoint(int(right + GAP_PX), int(top)))
        spot = QtCore.QPoint(*_inside(self.gl.geometry(), self.bar, at))
        # The grip's offset is from the spot as shown (kept in the view), so a
        # drag moves the bar at once even where that spot was pulled back in.
        x, y = _inside(self.gl.geometry(), self.bar, spot + self.offset)
        if self.bar.grip.pressed_at is not None:    # dragged against an edge: no overshoot
            self.offset = QtCore.QPoint(x, y) - spot
        if self.bar.pos() != QtCore.QPoint(x, y):
            self.bar.move(x, y)

    def _toggle_compact(self):
        """Icons only, or icons and names: remembered, for every floating bar."""
        set_icons_only(not icons_only())
        if self.bar is not None:
            self.bar.set_compact(icons_only())
            self._place()

    def _grip_pressed(self):
        self._offset_at_press = QtCore.QPoint(self.offset)

    def _grip_dragged(self, dx, dy):
        """Move the bar with the grip. It keeps that offset from its usual spot
        (so it still follows the shape) until another shape is selected."""
        self.offset = self._offset_at_press + QtCore.QPoint(dx, dy)
        self._place()

    def _tick(self):
        if self.mode != MOVING and time.monotonic() < self._hide_tasks_until:
            self._hide_tasks()
        if self.mode == MOVING:
            gui_doc = FreeCADGui.ActiveDocument
            if gui_doc is None or gui_doc.getInEdit() is None:
                self._after_move()          # closed by Esc, OK or another tool
                return
            self._apply_numbers()
        if self.mode != IDLE:
            self._show_numbers(from_tick=True)  # catches drags in FreeCAD's tool, undo
        elif self.bar is not None and self.bar.isVisible():
            self._check_drop()                  # catches undo, and moves from elsewhere
            self._joint_value()                 # follows a drag, and undo
        self._place()

    # -- move -------------------------------------------------------------------

    def start_move(self):
        if self.obj is None:
            return
        if self.mode in HANDLED:
            self.end_resize()
        self._end_follow()
        if joints.is_joined(self.obj):
            from freecad.kids import jointdrag
            self.follower = jointdrag.Follower(self.obj)
            self.relock = joints.unlock(self.obj)   # before the tool looks at it
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.obj)
        FreeCADGui.runCommand("Std_TransformManip", 0)
        self.mode = MOVING
        self._set_numbers(self._position_numbers())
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

    def _end_follow(self):
        if self.follower is not None:
            self.follower.remove()
            self.follower = None
        if self.relock is not None:
            self.relock()
            self.relock = None

    def _may_drag(self):
        """Joined parts drag at level 4 while nothing else is running."""
        if self.mode != IDLE or "Join" not in level_actions():
            return False
        from freecad.kids import shelf
        sh = shelf._shelf
        return sh is None or (sh.drawing is None and sh.building is None and sh.armed is None)

    def _select_part(self, obj):
        if FreeCADGui.Selection.getSelection() != [obj]:
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(obj)

    def _after_move(self):
        self._end_follow()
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
        if self.mode in (OUTLINE, SPINNING):
            self.end_resize()
        self.handles = resize.ResizeHandles(self.obj, on_change=self._show_numbers)
        self.mode = RESIZING
        self._set_numbers(self._size_numbers())
        self._update()

    # -- outline ----------------------------------------------------------------

    def start_outline(self):
        if self.obj is None or outline.editable(self.obj) is None:
            return
        if self.mode == MOVING:
            self.done()
        if self.mode in HANDLED:
            self.end_resize()
        from freecad.kids import outline_edit
        self.handles = outline_edit.OutlineHandles(self.obj, on_change=self._outline_changed)
        self.mode = OUTLINE
        self._set_numbers([])
        self._update()

    # -- spin -------------------------------------------------------------------

    def start_spin(self):
        """Spin: draw the line the drawing spins round (freecad.kids.spinline)."""
        obj = self.obj
        if obj is None or not build.can_spin(obj):
            return
        if self.mode == MOVING:
            self.done()
        if self.mode in HANDLED:
            self.end_resize()
        from freecad.kids import spinline
        self.handles = spinline.SpinLine(
            obj.Placement, outline.editable(obj),
            on_done=lambda a, b: self._spin_line_drawn(obj, a, b),
            on_hint=self._spin_hint, on_back=self._spin_ended, on_stop=self._spin_ended)
        self.mode = SPINNING
        self._set_numbers([])
        self._update()
        self._spin_hint(spinline.HINT_FIRST)

    def _spin_hint(self, text):
        if self.bar is not None and self.mode == SPINNING:
            self.bar.tip.setText(text)
            self.bar.fit()

    def _spin_ended(self):
        self.handles = None
        self.mode = IDLE
        if self.bar is not None:
            self.bar.tip.setText(OUTLINE_TIP)
        self.sync()

    def _spin_line_drawn(self, obj, a, b):
        self._spin_ended()
        build.spin(obj, axis=(a, b))

    # -- join -------------------------------------------------------------------

    def start_join(self):
        """Join: click a side of this shape, then the side it goes on
        (freecad.kids.joinpick). The kind is chosen on the second row."""
        obj = self.obj
        if obj is None or not build.can_join(obj):
            return
        if self.mode == MOVING:
            self.done()
        if self.mode in HANDLED:
            self.end_resize()
        from freecad.kids import joinpick
        self.handles = joinpick.JoinPicker(
            self.join_kind, on_done=self._join_picked, on_hint=self._join_hint,
            on_stop=self._join_ended)
        self.mode = JOINING
        self._set_numbers([])
        self._update()
        self._join_hint(self.handles.hint())

    def _kind_picked(self, kind):
        self.join_kind = kind
        if self.mode == JOINING and self.handles is not None:
            self.handles.set_kind(kind)

    def _join_hint(self, text):
        if self.bar is not None and self.mode == JOINING:
            self.bar.tip.setText(text)
            self.bar.fit()

    def _join_ended(self):
        self.handles = None
        self.mode = IDLE
        if self.bar is not None:
            self.bar.tip.setText(OUTLINE_TIP)
        self.sync()

    def _join_picked(self, pick):
        """Both sides are clicked: join them (one undo step), or say why not."""
        try:
            build.join(pick.mover, pick.mover_face, pick.target, pick.target_face,
                       pick.kind, pick.direction)
        except joints.JoinError as exc:
            if self.handles is not None:
                self.handles.refuse(str(exc))
            return
        except Exception as exc:
            FreeCAD.Console.PrintError("Kids join: %r\n" % (exc,))
            if self.handles is not None:
                self.handles.refuse("That didn't work. Try other sides.")
            return
        if self.handles is not None:
            self.handles.remove()
        self._join_ended()

    def _unjoin_clicked(self):
        build.unjoin(self._targets())
        self._update()

    def _outline_changed(self):
        if self.bar is not None and self.handles is not None:
            message = getattr(self.handles, "message", None)
            self.bar.tip.setText(message or OUTLINE_TIP)

    # -- the numbers on the bar ---------------------------------------------------

    def _size_numbers(self):
        obj, handles = self.obj, self.handles
        numbers = []
        if letters.is_text(obj):
            numbers.append(Number(
                "text:words", "Words", "", read=lambda: letters.text_of(obj) or "",
                write=lambda v: self._undoable("Change letters",
                                               lambda: letters.set_text(obj, v)),
                text=True))
        numbers += [Number("size:" + h.key, h.label, "mm",
                          read=lambda h=h: sizing.length(obj, h),
                          write=lambda v, h=h: handles.set_size(h.key, v),
                          lowest=sizing.MIN_SIZE)
                   for h in handles.handles]
        for st in sizing.settings_for(obj):
            numbers.append(Number(
                "set:" + st.key, st.label, st.unit,
                read=lambda st=st: sizing.get_setting(obj, st),
                write=lambda v, st=st: self._undoable(
                    "Change " + st.label, lambda: sizing.set_setting(obj, st, v)),
                lowest=st.minimum, whole=st.whole))
        return numbers

    def _position_numbers(self):
        """Where the shape's centre is (one reference point for every shape),
        and how far it is turned about each axis."""
        obj = self.obj
        return [Number("pos:" + a, a.upper(), "mm",
                       read=lambda a=a: getattr(sizing.centre(obj), a),
                       write=lambda v, a=a: self._undoable(
                           "Move " + obj.Label, lambda: sizing.set_centre(obj, a, v)),
                       lowest=-100000.0)
                for a in "xyz"] + [
            Number("turn:" + a, "Turn " + a.upper(), "°",
                   read=lambda a=a: sizing.angles(obj)[a],
                   write=lambda v, a=a: self._undoable(
                       "Turn " + obj.Label, lambda: sizing.set_angle(obj, a, v)),
                   lowest=-360.0)
            for a in "xyz"]

    def _undoable(self, name, change):
        doc = self.obj.Document
        doc.openTransaction(name)
        try:
            change()
        except Exception:
            doc.abortTransaction()
            doc.recompute()
            raise
        doc.commitTransaction()
        if self.handles is not None:
            self.handles.refresh(rescale=True)
        if self.mode == MOVING:
            self._reopen_move_tool()

    def _reopen_move_tool(self):
        """FreeCAD's move arrows stay where they were when the shape is moved
        from outside; reopen the tool so they sit on the shape again."""
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and gui_doc.getInEdit() is not None:
            gui_doc.resetEdit()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.obj)
        FreeCADGui.runCommand("Std_TransformManip", 0)
        QtCore.QTimer.singleShot(0, self._apply_numbers)

    def _set_numbers(self, numbers):
        for field in self.bar.set_numbers(numbers).values():
            field.editingFinished.connect(lambda f=field: self._typed(f))
            field.cancelled.connect(lambda f=field: self._cancelled(f))
        self._show_numbers()

    def _show_numbers(self, from_tick=False):
        """Put the shape's current numbers in the boxes (not one being typed in)."""
        if self.bar is None or self.obj is None:
            return
        changed = False
        for field in self.bar.fields.values():
            try:
                value = field.number.read()
                if not field.number.text:
                    value = round(value, 2)
            except Exception:
                return
            changed |= value != field.shown
            field.show_value(value)
        if changed:
            self.bar.fit()
            if from_tick and self.handles is not None and not self.handles.drag:
                self.handles.refresh(rescale=True)      # changed under us (undo)

    def _typed(self, field):
        if self.mode == IDLE or self.bar is None or field.key not in self.bar.fields:
            return
        self.bar.tip.setVisible(self.mode in TIPPED)   # an old "why not" is done with
        if field.number.text:
            self._typed_words(field)
            return
        try:
            value = float(field.text())
        except ValueError:
            value = None
        if value is not None and field.shown is not None and abs(value - field.shown) >= 0.005:
            try:
                field.number.write(value)
            except Exception as exc:
                FreeCAD.Console.PrintError("Kids: %r\n" % (exc,))
        field.shown = None                          # force the real value back in
        field.clearFocus()
        self._show_numbers()
        self._return_focus()

    def _typed_words(self, field):
        words = field.text()
        if words != field.shown:
            try:
                field.number.write(words)
            except ValueError as exc:               # why not, for the child to read
                self.bar.tip.setText(str(exc))
                self.bar.tip.setVisible(True)
            except Exception as exc:
                FreeCAD.Console.PrintError("Kids: %r\n" % (exc,))
        field.shown = None                          # force the real words back in
        field.clearFocus()
        self._show_numbers()
        self._return_focus()

    def _cancelled(self, field):
        field.blockSignals(True)                    # no editingFinished: nothing to apply
        field.clearFocus()
        field.blockSignals(False)
        field.shown = None
        self._show_numbers()
        self._return_focus()

    def _apply_focused(self):
        """Done with a number typed but not Entered: keep it."""
        if self.bar is not None:
            for field in list(self.bar.fields.values()):
                if field.hasFocus():
                    self._typed(field)

    # -- a joint's number ---------------------------------------------------------

    def _joint_drive(self):
        obj = self.obj
        if obj is None or not joints.is_joined(obj):
            return None
        d = joints.drive(obj)
        return d if d is not None and d.kind in (joints.HINGE, joints.SLIDE) else None

    def _show_joint(self, offered):
        """Beside Join: how far the selected part's hinge has turned or its
        slide slid, from where it was joined. Typing a number moves it there."""
        d = self._joint_drive() if offered else None
        key = (d.joint.Name, d.mover.Name) if d is not None else None
        if key != self.joint_key or (d is not None and self.bar.joint_field is None):
            self.joint_key = key
            number = None
            if d is not None:
                hinge = d.kind == joints.HINGE
                number = Number("joint", "Turn" if hinge else "Slide", "\u00b0" if hinge else "mm",
                                read=lambda d=d: d.position(),
                                write=lambda v, d=d: self._joint_write(d, v),
                                lowest=-100000.0)
            field = self.bar.set_joint(number)
            if field is not None:
                field.editingFinished.connect(lambda f=field: self._joint_typed(f))
                field.cancelled.connect(lambda f=field: self._joint_cancelled(f))
        self.bar.joint_box.setVisible(d is not None)
        self._joint_value()

    def _joint_value(self):
        field = self.bar.joint_field if self.bar is not None else None
        if field is None or not self.bar.joint_box.isVisible():
            return
        try:
            value = round(field.number.read(), 2)
        except Exception:
            return
        if value != field.shown:
            field.show_value(value)
            self.bar.fit()

    def _joint_write(self, d, value):
        doc = d.mover.Document
        doc.openTransaction("Turn" if d.kind == joints.HINGE else "Slide")
        try:
            moved = joints.set_position(d, value)
        except Exception:
            doc.abortTransaction()
            raise
        if moved:
            doc.recompute()
            doc.commitTransaction()
        else:
            doc.abortTransaction()                  # it could not get there: nothing changed

    def _joint_typed(self, field):
        if field is not self.bar.joint_field:
            return
        try:
            value = float(field.text())
        except ValueError:
            value = None
        if value is not None and field.shown is not None and abs(value - field.shown) >= 0.005:
            try:
                field.number.write(value)
            except Exception as exc:
                FreeCAD.Console.PrintError("Kids: %r\n" % (exc,))
        field.shown = None                          # the real value back in
        field.clearFocus()
        self._joint_value()
        self._place()
        self._return_focus()

    def _joint_cancelled(self, field):
        field.blockSignals(True)
        field.clearFocus()
        field.blockSignals(False)
        field.shown = None
        self._joint_value()
        self._return_focus()

    def _return_focus(self):
        if self.gl is not None:
            self.gl.setFocus()

    # -- building ---------------------------------------------------------------

    def _check_drop(self):
        """Show Drop only while a selected shape is off the floor.

        The careful floor check measures the shape, so it runs again only when
        a shape's quick box changes (it moved, turned, was resized or undone).
        """
        bar = self.bar
        targets = self._targets()
        if bar is None:
            return
        if self.mode != IDLE or not targets:
            bar.drop_btn.setVisible(False)
            return
        try:
            seen = tuple((o.Name, str(o.Shape.BoundBox)) for o in targets)
        except Exception:
            return
        if seen == self._drop_seen:
            return
        self._drop_seen = seen
        try:
            wanted = build.can_drop(targets)
        except Exception:
            wanted = False
        if bar.drop_btn.isHidden() == wanted:
            bar.drop_btn.setVisible(wanted)
            bar.fit()

    def pick_reference(self):
        """What the size reference is: a menu of the kinds, with their sizes."""
        if self.bar is None or not reference.is_reference(self.obj):
            return
        btn = self.bar.reference_btn
        menu = reference_menu(self.bar, reference.kind_of(self.obj).key,
                              lambda key: build.switch_reference(self.obj, key))
        menu.popup(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
        self.reference_shown = menu     # for tests and probes

    def pick_flip(self):
        if self.bar is None or not self._targets():
            return
        btn = self.bar.mirror_btn
        menu = flip_menu(self.bar, self._flip)
        menu.popup(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
        self.flip_shown = menu          # for tests and probes

    def pick_align(self):
        if self.bar is None or len(self.many) < 2:
            return
        btn = self.bar.align_btn
        menu = AlignMenu(self.bar)
        menu.picked.connect(self._align)
        menu.popup(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
        self.align_shown = menu         # for tests and probes

    def _align(self, axis, where):
        build.line_up(list(self.many), axis, where)
        self._update()

    def _flip(self, axis):
        build.flip(self._targets(), axis)
        self._update()

    def _drop_clicked(self):
        build.drop(self._targets())
        self._update()

    def _hole_clicked(self, on):
        build.set_hole(self._targets(), bool(on))
        self._update()

    # -- colour -----------------------------------------------------------------

    def pick_colour(self):
        if self.obj is None or self.bar is None:
            return
        menu = ColourMenu(self.bar, colours.current(self.obj))
        menu.picked.connect(self._colour_picked)
        btn = self.bar.colour_btn
        menu.popup(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))

    def _colour_picked(self, rgb):
        obj = self.obj
        if obj is None:
            return
        self._undoable("Colour " + obj.Label, lambda: colours.apply(obj, rgb))
        self._update()

    def end_resize(self):
        if self.handles is not None:
            self.handles.remove()
            self.handles = None
        if self.mode in CANCELLED and self.bar is not None:
            self.bar.tip.setText(OUTLINE_TIP)
        self.mode = IDLE

    # -- both -------------------------------------------------------------------

    def done(self):
        if self.mode == MOVING:
            self._apply_focused()
            gui_doc = FreeCADGui.ActiveDocument
            if gui_doc is not None and gui_doc.getInEdit() is not None:
                gui_doc.resetEdit()
            self._after_move()
        elif self.mode in HANDLED:
            if self.bar is not None:
                self._apply_focused()
            self.end_resize()
            self.sync()

    def stop(self):
        if self.mode == MOVING:
            self.done()
        self.end_resize()
        self._end_follow()
        if self.dragger is not None:
            self.dragger.remove()
            self.dragger = None
        self.timer.stop()
        FreeCADGui.Selection.removeObserver(self)
        if self.bar is not None:
            self.bar.hide()
            self.bar.setParent(None)
            self.bar.deleteLater()
            self.bar = None


_controller = None


_keeper = None


def start():
    """Kids mode began: offer the bar whenever one shape is selected, and
    keep kids assemblies tidy whatever deletes a joined shape."""
    global _controller, _keeper
    if _keeper is None:
        _keeper = joints.Keeper().start()
    if _controller is None:
        _controller = Controller()
        _controller.sync()


def stop():
    global _controller, _keeper
    if _controller is not None:
        _controller.stop()
        _controller = None
    if _keeper is not None:
        _keeper.stop()
        _keeper = None


def level_actions():
    """The action bar tools the shelf's level offers."""
    from freecad.kids import catalog, shelf
    return catalog.actions_for_level(shelf.current_level())


def controller():
    return _controller
