"""GUI commands. Thin wrappers; all real behaviour lives in roles/doc/tiers."""
import os

import FreeCADGui

import FreeCAD
from freecad.kids import doc as kdoc
from freecad.kids import roles

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")

#: (command name, label, primitive type, defaults)
_PRIMITIVES = [
    ("Kids_Box", "Box", "Part::Box", {"Length": 10, "Width": 10, "Height": 10}),
    ("Kids_Cylinder", "Cylinder", "Part::Cylinder", {"Radius": 5, "Height": 10}),
    ("Kids_Sphere", "Ball", "Part::Sphere", {"Radius": 5}),
    ("Kids_Cone", "Cone", "Part::Cone", {"Radius1": 5, "Radius2": 0, "Height": 10}),
    ("Kids_Torus", "Ring", "Part::Torus", {"Radius1": 8, "Radius2": 2}),
]

SHAPE_COMMANDS = [name for name, _, _, _ in _PRIMITIVES]
BUILD_COMMANDS = ["Kids_ToggleHole", "Kids_Group", "Kids_Ungroup"]


class _AddPrimitive:
    def __init__(self, label, type_id, defaults):
        self.label, self.type_id, self.defaults = label, type_id, defaults

    def GetResources(self):
        return {
            "MenuText": self.label,
            "ToolTip": "Add a %s" % self.label.lower(),
            "Pixmap": os.path.join(ICONS, "%s.svg" % self.label.lower()),
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        document = FreeCAD.ActiveDocument
        document.openTransaction("Add %s" % self.label)
        obj = document.addObject(self.type_id, self.label)
        for key, value in self.defaults.items():
            setattr(obj, key, value)
        roles.ensure_role(obj, roles.SOLID)
        if kdoc.level_of(document) is None:
            kdoc.set_level(document, kdoc.DEFAULT_LEVEL)
        document.recompute()
        document.commitTransaction()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)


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
    for name, label, type_id, defaults in _PRIMITIVES:
        FreeCADGui.addCommand(name, _AddPrimitive(label, type_id, defaults))
    FreeCADGui.addCommand("Kids_ToggleHole", _ToggleHole())
    FreeCADGui.addCommand("Kids_Group", _Group())
    FreeCADGui.addCommand("Kids_Ungroup", _Ungroup())
