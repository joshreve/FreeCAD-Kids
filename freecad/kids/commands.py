"""GUI commands. Thin wrappers; behaviour lives in build, roles, placement, doc."""
import os

import FreeCADGui

import FreeCAD
from freecad.kids import build, catalog, placement

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")

SHAPE_COMMANDS = [shape.command for shape in catalog.SHAPES]
BUILD_COMMANDS = ["Kids_Move", "Kids_Resize", "Kids_ToggleHole", "Kids_Duplicate", "Kids_Group",
                  "Kids_Ungroup", "Kids_Align", "Kids_Mirror", "Kids_Drop", "Kids_Grid"]
#: The action bar tool each build command is, for its level (catalog.ACTION_LEVELS).
#: The grid is not a tool: every level has it.
COMMAND_ACTIONS = {"Kids_Move": "Move", "Kids_Resize": "Resize", "Kids_ToggleHole": "Hole",
                   "Kids_Duplicate": "Duplicate", "Kids_Group": "Group",
                   "Kids_Ungroup": "Ungroup", "Kids_Align": "Align", "Kids_Mirror": "Mirror",
                   "Kids_Drop": "Drop"}


def offered(command, level=None):
    """Whether the shelf's level (or ``level``) offers a build command."""
    action = COMMAND_ACTIONS.get(command)
    if action is None:
        return True
    if level is None:
        from freecad.kids import shelf
        level = shelf.current_level()
    return catalog.ACTION_LEVELS[action] <= level


def show_for_level(level):
    """Hide the build commands a level does not offer, on the toolbar and menu.

    FreeCAD names each command's action after the command, and the toolbar
    and the menu share it. IsActive refuses them too, for shortcuts.
    """
    from PySide6 import QtGui
    window = FreeCADGui.getMainWindow()
    for command in COMMAND_ACTIONS:
        for action in window.findChildren(QtGui.QAction, command):
            action.setVisible(offered(command, level))


def add_shape(shape, at=None, level=None):
    """Put a shelf shape into the active document, making one if needed.

    ``at`` is the (x, y) on the ground the child clicked; None places it in the
    next free spot. One undo step. The new shape is left selected. A document
    not yet stamped is stamped with ``level``, by default the shelf's.
    """
    if level is None:
        from freecad.kids import shelf
        level = shelf.current_level()
    document = FreeCAD.ActiveDocument or FreeCAD.newDocument()
    from freecad.kids import resize
    document.openTransaction("Add %s" % shape.label)
    try:
        # A clicked spot snaps to the same step as the floor grid's fine lines.
        obj = placement.create(document, shape, at=at, grid=resize.snap_step(),
                               level=level)
        from freecad.kids import outline
        sketch = outline.sketch_of(obj)            # a ready-made outline's sketch
        if sketch is not None and getattr(sketch, "ViewObject", None) is not None:
            sketch.ViewObject.Visibility = False
    finally:
        document.commitTransaction()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj)
    return obj


class _AddShape:
    """Menu command for one shelf shape. Always places in the next free spot."""

    def __init__(self, shape):
        self.shape = shape

    def GetResources(self):
        return {
            "MenuText": self.shape.label,
            "ToolTip": self.shape.tip,
            "Pixmap": os.path.join(ICONS, self.shape.icon),
        }

    def IsActive(self):
        return True

    def Activated(self):
        add_shape(self.shape)


class _Move:
    """FreeCAD's own transform tool, under a name a child understands.

    Started through the action bar when it is running, so the bar switches to
    its Numbers / Done buttons.
    """

    def GetResources(self):
        return {
            "MenuText": "Move",
            "ToolTip": "Move or turn the selected shape",
            "Pixmap": os.path.join(ICONS, "move.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Move"):
            return False
        return len(FreeCADGui.Selection.getSelection()) == 1

    def Activated(self):
        from freecad.kids import actionbar
        bar = actionbar.controller()
        if bar is not None:
            bar.sync()
            bar.start_move()
        else:
            FreeCADGui.runCommand("Std_TransformManip", 0)


class _Resize:
    """White handles on the selected shape's sides, to pull it bigger or smaller."""

    def GetResources(self):
        return {
            "MenuText": "Resize",
            "ToolTip": "Pull the white handles to make the shape bigger or smaller",
            "Pixmap": os.path.join(ICONS, "resize.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Resize"):
            return False
        from freecad.kids import actionbar, sizing
        sel = FreeCADGui.Selection.getSelection()
        return (actionbar.controller() is not None and len(sel) == 1
                and sizing.can_resize(sel[0]))

    def Activated(self):
        from freecad.kids import actionbar
        bar = actionbar.controller()
        bar.sync()
        bar.start_resize()


class _ToggleHole:
    def GetResources(self):
        return {
            "MenuText": "Solid / Hole",
            "ToolTip": "Switch between adding material and removing it",
            "Pixmap": os.path.join(ICONS, "hole.svg"),
        }

    def IsActive(self):
        if not offered("Kids_ToggleHole"):
            return False
        return bool(FreeCADGui.Selection.getSelection())

    def Activated(self):
        build.toggle_hole(FreeCADGui.Selection.getSelection())


class _Duplicate:
    def GetResources(self):
        return {
            "MenuText": "Duplicate",
            "ToolTip": "Make a copy of the selected shapes, next to them",
            "Pixmap": os.path.join(ICONS, "duplicate.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Duplicate"):
            return False
        return bool(FreeCADGui.Selection.getSelection())

    def Activated(self):
        build.duplicate(FreeCADGui.Selection.getSelection())


class _Group:
    def GetResources(self):
        return {
            "MenuText": "Group",
            "ToolTip": "Join the selected shapes, cutting out any holes",
            "Pixmap": os.path.join(ICONS, "group.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Group"):
            return False
        return len(FreeCADGui.Selection.getSelection()) > 1

    def Activated(self):
        build.group(FreeCADGui.Selection.getSelection())


class _Ungroup:
    def GetResources(self):
        return {
            "MenuText": "Ungroup",
            "ToolTip": "Split a group back into its shapes",
            "Pixmap": os.path.join(ICONS, "ungroup.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Ungroup"):
            return False
        return any(build.can_ungroup(o) for o in FreeCADGui.Selection.getSelection())

    def Activated(self):
        build.ungroup(FreeCADGui.Selection.getSelection())


class _Align:
    """Line the selection up; the same nine-choice panel as the bar."""

    def GetResources(self):
        return {
            "MenuText": "Align",
            "ToolTip": "Line the selected shapes up by their edges or centres",
            "Pixmap": os.path.join(ICONS, "align.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Align"):
            return False
        return len(FreeCADGui.Selection.getSelection()) > 1

    def Activated(self):
        from PySide6 import QtGui

        from freecad.kids import actionbar
        objects = [o for o in FreeCADGui.Selection.getSelection() if hasattr(o, "Shape")]
        menu = actionbar.AlignMenu(FreeCADGui.getMainWindow())
        menu.picked.connect(lambda axis, where: build.line_up(objects, axis, where))
        menu.popup(QtGui.QCursor.pos())


class _Mirror:
    """Flip the selection; asks which way with the same menu as the bar."""

    def GetResources(self):
        return {
            "MenuText": "Mirror",
            "ToolTip": "Flip the selected shapes left-right, front-back or upside down",
            "Pixmap": os.path.join(ICONS, "mirror.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Mirror"):
            return False
        return bool(FreeCADGui.Selection.getSelection())

    def Activated(self):
        from PySide6 import QtGui

        from freecad.kids import actionbar
        objects = [o for o in FreeCADGui.Selection.getSelection() if hasattr(o, "Shape")]
        menu = actionbar.flip_menu(FreeCADGui.getMainWindow(),
                                   lambda axis: build.flip(objects, axis))
        menu.popup(QtGui.QCursor.pos())


class _Drop:
    def GetResources(self):
        return {
            "MenuText": "Drop to floor",
            "ToolTip": "Put the selected shapes down on the floor",
            "Pixmap": os.path.join(ICONS, "drop.svg"),
        }

    def IsActive(self):
        if not offered("Kids_Drop"):
            return False
        return bool(FreeCADGui.Selection.getSelection())

    def Activated(self):
        build.drop([o for o in FreeCADGui.Selection.getSelection() if hasattr(o, "Shape")])


class _Grid:
    """Show or hide the floor grid. Remembered between sessions."""

    def GetResources(self):
        from freecad.kids import grid
        return {
            "MenuText": "Grid",
            "ToolTip": "Show or hide the grid on the floor",
            "Pixmap": os.path.join(ICONS, "grid.svg"),
            "Checkable": grid.shown(),
        }

    def IsActive(self):
        return True

    def Activated(self, checked=None):
        from freecad.kids import grid
        grid.set_shown(not grid.shown() if checked is None else bool(checked))


def register():
    """Idempotent: FreeCAD calls Initialize once, but reloads happen in dev."""
    for shape in catalog.SHAPES:
        FreeCADGui.addCommand(shape.command, _AddShape(shape))
    FreeCADGui.addCommand("Kids_Move", _Move())
    FreeCADGui.addCommand("Kids_Resize", _Resize())
    FreeCADGui.addCommand("Kids_ToggleHole", _ToggleHole())
    FreeCADGui.addCommand("Kids_Duplicate", _Duplicate())
    FreeCADGui.addCommand("Kids_Group", _Group())
    FreeCADGui.addCommand("Kids_Ungroup", _Ungroup())
    FreeCADGui.addCommand("Kids_Align", _Align())
    FreeCADGui.addCommand("Kids_Mirror", _Mirror())
    FreeCADGui.addCommand("Kids_Drop", _Drop())
    FreeCADGui.addCommand("Kids_Grid", _Grid())
