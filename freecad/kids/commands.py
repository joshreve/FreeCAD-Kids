"""GUI commands. Thin wrappers; all real behaviour lives in roles/doc/tiers."""
import os

import FreeCADGui

import FreeCAD
from freecad.kids import catalog, placement, roles

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")

SHAPE_COMMANDS = [shape.command for shape in catalog.SHAPES]
BUILD_COMMANDS = ["Kids_Move", "Kids_ToggleHole", "Kids_Group", "Kids_Ungroup"]


def add_shape(shape, at=None):
    """Put a shelf shape into the active document, making one if needed.

    ``at`` is the (x, y) on the ground the child clicked; None places it in the
    next free spot. One undo step. The new shape is left selected.
    """
    document = FreeCAD.ActiveDocument or FreeCAD.newDocument()
    document.openTransaction("Add %s" % shape.label)
    try:
        obj = placement.create(document, shape, at=at)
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
    """FreeCAD's own transform dragger, under a name a child understands.

    A1 moves shapes with the stock tool; A2 replaces it with kids gizmos.
    """

    def GetResources(self):
        return {
            "MenuText": "Move",
            "ToolTip": "Move or turn the selected shape",
            "Pixmap": os.path.join(ICONS, "move.svg"),
        }

    def IsActive(self):
        return len(FreeCADGui.Selection.getSelection()) == 1

    def Activated(self):
        FreeCADGui.runCommand("Std_TransformManip", 0)


class _ToggleHole:
    def GetResources(self):
        return {
            "MenuText": "Solid / Hole",
            "ToolTip": "Switch between adding material and removing it",
            "Pixmap": os.path.join(ICONS, "hole.svg"),
        }

    def IsActive(self):
        return bool(FreeCADGui.Selection.getSelection())

    def Activated(self):
        document = FreeCAD.ActiveDocument
        document.openTransaction("Solid / Hole")
        for obj in FreeCADGui.Selection.getSelection():
            current = roles.role_of(obj)
            roles.ensure_role(obj, roles.SOLID if current == roles.HOLE else roles.HOLE)
        document.recompute()
        document.commitTransaction()


class _Group:
    def GetResources(self):
        return {
            "MenuText": "Group",
            "ToolTip": "Join the selected shapes, cutting out any holes",
            "Pixmap": os.path.join(ICONS, "group.svg"),
        }

    def IsActive(self):
        return len(FreeCADGui.Selection.getSelection()) > 1

    def Activated(self):
        document = FreeCAD.ActiveDocument
        selection = list(FreeCADGui.Selection.getSelection())
        document.openTransaction("Group")
        result = roles.group(document, selection)
        document.commitTransaction()
        if result is None:
            FreeCAD.Console.PrintWarning(
                "Pick at least one solid shape to group.\n"
            )


class _Ungroup:
    def GetResources(self):
        return {
            "MenuText": "Ungroup",
            "ToolTip": "Split a group back into its shapes",
            "Pixmap": os.path.join(ICONS, "ungroup.svg"),
        }

    def IsActive(self):
        return any(
            obj.TypeId in roles_group_types()
            for obj in FreeCADGui.Selection.getSelection()
        )

    def Activated(self):
        document = FreeCAD.ActiveDocument
        document.openTransaction("Ungroup")
        for obj in list(FreeCADGui.Selection.getSelection()):
            roles.ungroup(document, obj)
        document.commitTransaction()


def roles_group_types():
    from freecad.kids import tiers
    return tiers.GROUPS


def register():
    """Idempotent: FreeCAD calls Initialize once, but reloads happen in dev."""
    for shape in catalog.SHAPES:
        FreeCADGui.addCommand(shape.command, _AddShape(shape))
    FreeCADGui.addCommand("Kids_Move", _Move())
    FreeCADGui.addCommand("Kids_ToggleHole", _ToggleHole())
    FreeCADGui.addCommand("Kids_Group", _Group())
    FreeCADGui.addCommand("Kids_Ungroup", _Ungroup())
