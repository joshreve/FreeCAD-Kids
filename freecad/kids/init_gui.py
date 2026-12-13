"""Workbench registration for kids mode.

The classname here must match <classname> in package.xml.

Nothing in this module may be imported on the App side: it touches FreeCADGui.
"""
import os

import FreeCADGui

import FreeCAD

ICONS = os.path.join(os.path.dirname(__file__), "resources", "icons")
TRANSLATE = FreeCAD.Qt.translate


class KidsWorkbench(FreeCADGui.Workbench):
    """A children's interface over standard FreeCAD objects."""

    MenuText = "Kids"
    ToolTip = TRANSLATE(
        "Kids", "A simplified interface for children. Files stay ordinary FreeCAD files."
    )
    Icon = os.path.join(ICONS, "kids.svg")

    def Initialize(self):
        """Build toolbars and menus. Called once, on first activation."""
        from freecad.kids import commands
        commands.register()
        self.appendToolbar("Kids Shapes", commands.SHAPE_COMMANDS)
        self.appendToolbar("Kids Build", commands.BUILD_COMMANDS)
        self.appendMenu("Kids", commands.SHAPE_COMMANDS + commands.BUILD_COMMANDS)

    def Activated(self):
        """Take over the UI shell.

        The shell must restore everything it hides on deactivation; a bug here
        leaves the user's FreeCAD looking broken, so the restore path is
        snapshot-based rather than reconstructed.
        """
        from freecad.kids import shell
        shell.activate()

    def Deactivated(self):
        from freecad.kids import shell
        shell.restore()

    def GetClassName(self):
        return "Gui::PythonWorkbench"


FreeCADGui.addWorkbench(KidsWorkbench())
