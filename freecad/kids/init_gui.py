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
        from freecad.kids import commands, gallery, modes, printui, ruler, walkthrough
        from freecad.kids.shell import KIDS_TOOLBARS
        commands.register()
        walkthrough.register()
        printui.register()
        gallery.register()
        ruler.register()
        (build,) = KIDS_TOOLBARS
        self.appendToolbar(build, [gallery.COMMAND, "Separator"] + commands.BUILD_COMMANDS
                           + [ruler.COMMAND, "Separator", printui.COMMAND,
                                                             "Separator", modes.SWITCH_TO_FREECAD])
        self.appendMenu("Kids", [gallery.COMMAND, "Separator"] + commands.SHAPE_COMMANDS
                        + commands.BUILD_COMMANDS
                        + [ruler.COMMAND, "Separator", printui.COMMAND, "Separator",
                           walkthrough.COMMAND,
                           modes.SWITCH_TO_FREECAD])

    def Activated(self):
        """Take over the UI shell.

        The shell must restore everything it hides on deactivation; a bug here
        leaves the user's FreeCAD looking broken, so the restore path is
        snapshot-based rather than reconstructed.
        """
        from freecad.kids import actionbar, gallery, grid, shelf, shell, style, walkthrough
        shell.activate()
        shelf.show()  # after the takeover, so it is never recorded as hidden
        style.apply()
        actionbar.start()
        grid.start()
        gallery.show_if_empty()
        walkthrough.show_first_time()        # waits for the gallery, if it shows

    def Deactivated(self):
        from freecad.kids import actionbar, gallery, grid, ruler, shelf, shell, walkthrough
        ruler.stop()
        gallery.hide()
        walkthrough.close()
        grid.stop()
        actionbar.stop()
        shelf.hide()
        shell.restore()

    def GetClassName(self):
        return "Gui::PythonWorkbench"


def _recover_after_exit_in_kids_mode():
    """FreeCAD closed while in kids mode saves the takeover as the user's own
    toolbar and dock preferences, and its window layout. If the next session
    starts in any other workbench, nothing would undo that, so undo it here.

    Deferred until the event loop runs: during startup FreeCAD restores the
    saved window layout *after* activating the first workbench, which would
    re-hide the docks straight after an earlier repair.
    """
    from freecad.kids import shell

    if not shell.has_pending_record():
        return

    def check():
        from freecad.kids import modes
        if modes.active_workbench() == modes.KIDS_WORKBENCH:
            return  # still in kids mode; leaving it restores as usual
        if shell.restore_from_disk():
            FreeCAD.Console.PrintMessage(
                "Kids: restored toolbars and panels left hidden by the last session.\n"
            )

    from PySide6 import QtCore
    QtCore.QTimer.singleShot(0, check)


FreeCADGui.addWorkbench(KidsWorkbench())
_recover_after_exit_in_kids_mode()


def _start_modes():
    """Kids files open in kids mode; File > Open in kids / FreeCAD mode."""
    try:
        from freecad.kids import modes
        modes.start()
    except Exception as exc:  # never stop FreeCAD starting
        FreeCAD.Console.PrintError("Kids: open-time modes not started: %r\n" % (exc,))


_start_modes()


def _add_settings():
    """The Kids page in Edit > Preferences."""
    try:
        from freecad.kids import settings
        settings.register()
    except Exception as exc:  # never stop FreeCAD starting
        FreeCAD.Console.PrintError("Kids: settings page not added: %r\n" % (exc,))


_add_settings()
