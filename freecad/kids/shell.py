"""UI takeover, and the guaranteed way back out.

This is the highest-risk component in the project. If it hides chrome it cannot
restore, the user's FreeCAD looks broken and no amount of good modelling UX makes
up for that. Three defences:

1. **Snapshot, never reconstruct.** Restore replays recorded visibility rather
   than guessing what "normal" looked like.
2. **Persisted snapshot.** The snapshot is also written to disk, so a crash or a
   hard kill mid-session can still be undone on next start.
3. **An escape hatch that does not need this module to be healthy** - see
   ``restore_from_disk``, callable from the Python console.
"""
import json
import os

import FreeCAD

_STATE_FILE = os.path.join(FreeCAD.getUserAppDataDir(), "kids_shell_state.json")

#: Dock widgets worth keeping even in kids mode.
_KEEP_DOCKS = {"Python console", "Report view"}

_snapshot = None


def _main_window():
    import FreeCADGui
    return FreeCADGui.getMainWindow()


def _capture(window):
    from PySide6 import QtWidgets

    state = {"toolbars": {}, "docks": {}, "menubar": True}

    for bar in window.findChildren(QtWidgets.QToolBar):
        name = bar.objectName()
        if name:
            state["toolbars"][name] = bar.isVisible()

    for dock in window.findChildren(QtWidgets.QDockWidget):
        name = dock.objectName() or dock.windowTitle()
        if name:
            state["docks"][name] = dock.isVisible()

    bar = window.menuBar()
    state["menubar"] = bar.isVisible() if bar else True
    return state


def _write(state):
    try:
        with open(_STATE_FILE, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
    except OSError as exc:
        FreeCAD.Console.PrintWarning(
            "Kids: could not persist UI snapshot (%s). Use View > Panels to "
            "restore manually if needed.\n" % exc
        )


def _apply(window, state):
    from PySide6 import QtWidgets

    for bar in window.findChildren(QtWidgets.QToolBar):
        name = bar.objectName()
        if name in state.get("toolbars", {}):
            bar.setVisible(state["toolbars"][name])

    for dock in window.findChildren(QtWidgets.QDockWidget):
        name = dock.objectName() or dock.windowTitle()
        if name in state.get("docks", {}):
            dock.setVisible(state["docks"][name])

    menu_bar = window.menuBar()
    if menu_bar is not None:
        menu_bar.setVisible(state.get("menubar", True))


def activate():
    """Hide regular chrome, after recording exactly what was visible."""
    global _snapshot
    from PySide6 import QtWidgets

    window = _main_window()
    if window is None:
        return

    if _snapshot is None:
        _snapshot = _capture(window)
        _write(_snapshot)

    for bar in window.findChildren(QtWidgets.QToolBar):
        if bar.objectName():
            bar.setVisible(False)

    for dock in window.findChildren(QtWidgets.QDockWidget):
        title = dock.windowTitle()
        if title not in _KEEP_DOCKS:
            dock.setVisible(False)


def restore():
    """Put every piece of chrome back exactly as it was."""
    global _snapshot

    window = _main_window()
    if window is None:
        return

    state = _snapshot
    if state is None:
        state = _read_disk()
    if state is None:
        # Nothing recorded: show everything rather than leave things hidden.
        _show_all(window)
    else:
        _apply(window, state)

    _snapshot = None
    try:
        if os.path.exists(_STATE_FILE):
            os.remove(_STATE_FILE)
    except OSError:
        pass


def _read_disk():
    try:
        with open(_STATE_FILE, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _show_all(window):
    from PySide6 import QtWidgets

    for bar in window.findChildren(QtWidgets.QToolBar):
        if bar.objectName():
            bar.setVisible(True)
    menu_bar = window.menuBar()
    if menu_bar is not None:
        menu_bar.setVisible(True)


def restore_from_disk():
    """Escape hatch. Paste into the Python console if the UI is ever stuck:

        from freecad.kids.shell import restore_from_disk; restore_from_disk()
    """
    window = _main_window()
    if window is None:
        return False
    state = _read_disk()
    if state is None:
        _show_all(window)
    else:
        _apply(window, state)
    return True
