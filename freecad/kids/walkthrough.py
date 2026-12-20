"""First-run walkthrough: a short look round kids mode.

The first time kids mode starts, a card steps through what is on the screen,
outlining each part as it goes: the shelf, the level picker, the Kids
toolbar, the action bar, undo, and the way to grown-up FreeCAD. Back, Next,
and Skip; Enter goes on, Esc stops. Finishing or skipping it once is enough
(``WalkthroughSeen`` in ``Mod/Kids``); **Show me around** in the Kids menu
brings it back.

Nothing in the document changes, and the card never takes the keyboard from
the window: it is a frame over the main window, not a dialog.
"""
from dataclasses import dataclass

PREFS = "User parameter:BaseApp/Preferences/Mod/Kids"
SEEN = "WalkthroughSeen"
COMMAND = "Kids_ShowMeAround"

#: What a step points at.
NOTHING, SHELF, PICKER, TOOLBAR, VIEW, SWITCH = (
    "nothing", "shelf", "picker", "toolbar", "view", "switch")


@dataclass(frozen=True)
class Step:
    title: str
    text: str
    target: str = NOTHING
    #: Shown only from this level up (the picker and its levels need two).
    level: int = 1
    #: Text instead at level 1, where the shelf has Blocks alone.
    text_blocks: str = ""
    #: Text instead when the picker offers Build (level 4).
    text_build: str = ""


STEPS = (
    Step("Welcome to kids mode",
         "Build things out of shapes, then print them or share them. Everything "
         "you make is a real FreeCAD file."),
    Step("The shelf",
         "Click a shape, then click the floor to put it down. Click the shape "
         "again and it goes next to the others.",
         SHELF,
         text_blocks="Click Blocks, then click the floor to put a block down. "
                     "Click the side of a block to stack another one on it."),
    Step("Ways to build",
         "Blocks or Shapes: pick how you want to build. With Shapes you can "
         "also draw your own outline and lift it up.",
         PICKER, level=2,
         text_build="Blocks, Shapes or Build: pick how you want to build. With Shapes you "
                    "can draw your own outline and lift it up. With Build, shapes join "
                    "together and move."),
    Step("Change a shape",
         "Click a shape to choose it. A bar appears next to it: Move, Resize, "
         "Colour, Hole and more.",
         VIEW,
         text_blocks="Click what you built to choose it. A bar appears next to it: "
                     "Move, Colour and Duplicate."),
    Step("Put shapes together",
         "Choose two shapes and Group them to join them. Make one a Hole first "
         "and grouping cuts it out of the other.",
         TOOLBAR, level=2),
    Step("Make it move",
         "Choose a shape and click Join, then pick Stick, Hinge, Slide or Ball. Click "
         "a side of it, then the side it goes on. Drag a hinged part to turn it.",
         VIEW, level=4),
    Step("Made a mistake?",
         "Press Ctrl+Z to undo it. Press it again to undo more."),
    Step("For grown-ups",
         "FreeCAD mode opens the same file in the full FreeCAD. Kids mode, next "
         "to the workbench list, comes back.",
         SWITCH),
)


def steps_for(level, picker_shown=True, offered=None):
    """The steps to show at a level, with that level's words. ``offered`` is
    the levels on the picker (all that ship when None)."""
    from freecad.kids import doc as kdoc
    build = kdoc.TOP_LEVEL in (kdoc.picker_levels() if offered is None else offered)
    chosen = []
    for step in STEPS:
        if step.level > level or (step.target == PICKER and not picker_shown):
            continue
        text = step.text
        if level == 1 and step.text_blocks:
            text = step.text_blocks
        elif build and step.text_build:
            text = step.text_build
        chosen.append(Step(step.title, text, step.target, step.level))
    return chosen


def seen():
    import FreeCAD
    return FreeCAD.ParamGet(PREFS).GetBool(SEEN, False)


def mark_seen():
    import FreeCAD
    FreeCAD.ParamGet(PREFS).SetBool(SEEN, True)


# -- the card (GUI) -----------------------------------------------------------------------

_card = None


def _target_widget(target):
    import FreeCADGui
    from PySide6 import QtWidgets

    from freecad.kids import shelf, style
    window = FreeCADGui.getMainWindow()
    if target == SHELF and shelf._shelf is not None:
        return shelf._shelf.scroll
    if target == PICKER and shelf._shelf is not None:
        return shelf._shelf.picker
    if target == TOOLBAR:
        return style.toolbar()
    if target == SWITCH:
        bar = style.toolbar()
        for button in (bar.findChildren(QtWidgets.QToolButton) if bar else ()):
            if button.text() == "FreeCAD mode" and button.isVisible():
                return button
        return bar
    if target == VIEW:
        from freecad.kids import resize
        return resize.gl_widget()
    return window if target == NOTHING else None


def _make_card():
    from PySide6 import QtCore, QtGui, QtWidgets

    class Card(QtWidgets.QFrame):
        def __init__(self, window, steps, on_close):
            super().__init__(window)
            self.setObjectName("KidsWalkthrough")
            from freecad.kids import style
            # The theme's colours, as it draws the main window (the palette
            # stays light under the dark theme).
            self.setStyleSheet(
                "#KidsWalkthrough { background: %s; border: 2px solid "
                "palette(highlight); border-radius: 12px; }"
                "#KidsWalkthrough QLabel { color: %s; background: transparent; }"
                "#KidsWalkthrough QPushButton { min-height: 40px; min-width: 88px;"
                " padding: 4px 12px; }"
                % (style.themed_window(window).name(), style.themed_text(window).name()))
            self.steps, self.on_close, self.index = steps, on_close, 0
            self.closed = False
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(18, 14, 18, 14)
            self.count = QtWidgets.QLabel()
            self.title = QtWidgets.QLabel()
            font = self.title.font()
            font.setPointSizeF(font.pointSizeF() * 1.5)
            font.setBold(True)
            self.title.setFont(font)
            self.text = QtWidgets.QLabel()
            self.text.setWordWrap(True)
            font = self.text.font()
            font.setPointSizeF(font.pointSizeF() * 1.25)
            self.text.setFont(font)
            layout.addWidget(self.count)
            layout.addWidget(self.title)
            layout.addWidget(self.text, 1)
            row = QtWidgets.QHBoxLayout()
            self.skip = QtWidgets.QPushButton("Skip")
            self.back = QtWidgets.QPushButton("Back")
            self.next = QtWidgets.QPushButton("Next")
            self.next.setDefault(True)
            row.addWidget(self.skip)
            row.addStretch(1)
            row.addWidget(self.back)
            row.addWidget(self.next)
            layout.addLayout(row)
            self.skip.clicked.connect(self.finish)
            self.back.clicked.connect(lambda: self.go(self.index - 1))
            self.next.clicked.connect(self.forward)
            # Keys through an application filter, not shortcuts: the shelf's
            # own Esc shortcut made a second one ambiguous, so neither fired.
            self.keys = {QtCore.Qt.Key_Escape: self.finish,
                         QtCore.Qt.Key_Return: self.forward,
                         QtCore.Qt.Key_Enter: self.forward}
            QtWidgets.QApplication.instance().installEventFilter(self)
            self.setFixedWidth(380)
            self.ring = QtWidgets.QFrame(window)            # outlines the target
            self.ring.setObjectName("KidsWalkthroughRing")
            self.ring.setStyleSheet(
                "#KidsWalkthroughRing { border: 4px solid palette(highlight);"
                " border-radius: 10px; background: transparent; }")
            self.ring.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
            window.installEventFilter(self)

        def eventFilter(self, watched, event):  # noqa: N802 (Qt API)
            kind = event.type()
            if kind == QtCore.QEvent.Resize and watched is self.parentWidget():
                QtCore.QTimer.singleShot(0, self.place)
            elif kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress) \
                    and self.isVisible() and event.key() in self.keys:
                event.accept()
                if kind == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
                    QtCore.QTimer.singleShot(0, self.keys[event.key()])
                return True
            return False

        def forward(self):
            if self.index + 1 >= len(self.steps):
                self.finish()
            else:
                self.go(self.index + 1)

        def go(self, index):
            self.index = max(0, min(index, len(self.steps) - 1))
            step = self.steps[self.index]
            self.count.setText("%d of %d" % (self.index + 1, len(self.steps)))
            self.title.setText(step.title)
            self.text.setText(step.text)
            self.back.setEnabled(self.index > 0)
            last = self.index + 1 == len(self.steps)
            self.next.setText("Let's build!" if last else "Next")
            self.skip.setVisible(not last)
            # The layout undercounts wrapped text (measured: the third line was
            # cut off), so measure it at the label's width and reserve that.
            layout = self.layout()
            margins = layout.contentsMargins()
            # less the frame's border (2 px a side, from the stylesheet) and a
            # little slack: measured at the full width, 2 lines became 3
            width = self.width() - margins.left() - margins.right() - 2 * 2 - 6
            needed = QtGui.QFontMetrics(self.text.font()).boundingRect(
                QtCore.QRect(0, 0, width, 10000), QtCore.Qt.TextWordWrap, step.text)
            self.text.setMinimumHeight(needed.height() + 4)
            layout.activate()
            self.resize(self.width(), layout.minimumSize().height())
            self.place()
            self.show()
            self.raise_()

        def place(self):
            window = self.parentWidget()
            area = window.rect()
            target = _target_widget(self.steps[self.index].target)
            ring = None
            if target is not None and target is not window and target.isVisible():
                ring = QtCore.QRect(target.mapTo(window, QtCore.QPoint(0, 0)), target.size())
            if ring is None:
                self.ring.hide()
                spot = area.center() - QtCore.QPoint(self.width() // 2, self.height() // 2)
            else:
                ring = ring.adjusted(-4, -4, 4, 4).intersected(area)
                self.ring.setGeometry(ring)
                self.ring.show()
                self.ring.raise_()
                margin = 16
                kind = self.steps[self.index].target
                if kind in (SHELF, PICKER):          # beside the dock, level with it
                    x = (ring.left() - self.width() - margin
                         if ring.center().x() > area.center().x() else ring.right() + margin)
                    y = ring.top()
                elif kind == VIEW:                   # inside the view, upper middle
                    x = ring.center().x() - self.width() // 2
                    y = ring.top() + ring.height() // 4
                else:                                # under the toolbar or its button
                    x = ring.left()
                    y = ring.bottom() + margin
                spot = QtCore.QPoint(x, y)
            spot.setX(max(area.left() + 8, min(spot.x(), area.right() - self.width() - 8)))
            spot.setY(max(area.top() + 8, min(spot.y(), area.bottom() - self.height() - 8)))
            self.move(spot)
            self.raise_()

        def finish(self):
            mark_seen()
            self.close_card()

        def close_card(self):
            if self.closed:
                return
            self.closed = True
            QtWidgets.QApplication.instance().removeEventFilter(self)
            self.parentWidget().removeEventFilter(self)
            self.ring.hide()
            self.ring.deleteLater()
            self.hide()
            self.deleteLater()
            self.on_close()

    return Card


def show(level=None):
    """Start the walkthrough from the first step. Returns the card."""
    global _card
    import FreeCADGui

    from freecad.kids import doc as kdoc
    from freecad.kids import modes, shelf
    close()
    if level is None:
        level = shelf.current_level()
    picker = shelf._shelf is not None and shelf._shelf.picker.isVisible()
    card_class = _make_card()
    steps = steps_for(level, picker, kdoc.picker_levels(modes.ceiling()))
    _card = card_class(FreeCADGui.getMainWindow(), steps, _closed)
    _card.go(0)
    return _card


def _closed():
    global _card
    _card = None


def close():
    """Take the card away without marking it seen (kids mode is closing)."""
    if _card is not None:
        _card.close_card()


def card():
    return _card


def show_first_time():
    """On entering kids mode: the walkthrough, if this user has not seen it."""
    if not seen():
        from PySide6 import QtCore
        # after the shelf and toolbar have their final places
        QtCore.QTimer.singleShot(600, _show_if_still_in_kids)


def _show_if_still_in_kids():
    from freecad.kids import gallery, modes
    if gallery.panel() is not None or gallery.will_show():
        return                       # the gallery shows it when it closes
    if modes.in_kids() and _card is None and not seen():
        show()


class _ShowMeAround:
    def GetResources(self):
        import os

        from freecad.kids.init_gui import ICONS
        return {"MenuText": "Show me around",
                "ToolTip": "A quick look at kids mode, step by step",
                "Pixmap": os.path.join(ICONS, "kids.svg")}

    def IsActive(self):
        from freecad.kids import modes
        return modes.in_kids()

    def Activated(self):
        show()


def register():
    import FreeCADGui
    FreeCADGui.addCommand(COMMAND, _ShowMeAround())
