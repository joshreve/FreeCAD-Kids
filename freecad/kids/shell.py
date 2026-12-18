"""UI takeover, and the guaranteed way back out.

This is the highest-risk component in the project. If it hides chrome it cannot
restore, the user's FreeCAD looks broken and no amount of good modelling UX makes
up for that. Three defences:

1. **Record what we hid, never reconstruct.** Restore re-shows exactly the
   toolbars and docks this module hid, and nothing else.
2. **Persisted record.** It is also kept in FreeCAD's user parameters
   (``user.cfg``), so quitting in kids mode can still be undone on next start.
   Parameters, not a file of our own: FreeCAD writes ``user.cfg`` at exit, the
   same moment it saves the hidden toolbars, so the record and the damage it
   undoes always land on disk together (a crash saves neither). And a FreeCAD
   started with ``-u other.cfg`` gets its own record. A shared file let a test
   instance consume, and clear, the record of the user's real session.
3. **An escape hatch that does not need this module to be healthy** - see
   ``restore_from_disk``, callable from the Python console. Kids mode hides
   the console, but the menus stay: View > Panels > Python console.

Two facts about FreeCAD's workbench switching, measured on 26.3, shape this:

- ``Activated()`` runs after the Kids toolbars are already shown, and
  ``Deactivated()`` runs after the *next* workbench's toolbars are already
  shown. A full visibility snapshot taken at either point records the wrong
  "before", which is what broke the first version of this module.
- FreeCAD hides a toolbar that belongs to an inactive workbench *and* hides its
  toggle action. So a toolbar whose toggle action is visible is one FreeCAD
  currently offers: a global toolbar or one from the active workbench. Restore
  only re-shows those, and leaves every other workbench's toolbars to FreeCAD's
  own toolbar manager.

- When leaving a workbench, FreeCAD saves every toolbar's and dock's
  visibility to user parameters, *before* ``Deactivated()`` runs, and re-applies
  them a moment later. Left alone, it records the takeover as the user's own
  preference: the toolbars are hidden again right after restore, and the docks
  stay hidden from the next start onwards. So the takeover also records both
  parameter groups while they still hold the user's real preferences, and
  writes them back on restore.
- The same re-apply happens a moment after *entering* kids mode: with a fresh
  profile (every toolbar saved as visible) the global toolbars came straight
  back. So the takeover also marks each toolbar it hid as hidden in those
  preferences until restore puts the recorded ones back. Toolbar preferences
  are keyed by objectName; dock preferences are not (``Std_ComboView`` for the
  "Model" dock), so docks are left to the hiding alone.

Docks are matched by ``objectName``, which is stable. Their window titles are
user-visible text that changes between releases and translations.
"""
import json
import os

import FreeCAD

#: Where the takeover record lives: a JSON string in user parameters.
_RECORD_GROUP = "User parameter:BaseApp/Preferences/Mod/Kids"
_RECORD_KEY = "ShellRecord"
#: Where versions before 0.1 kept the record. Read once, then removed.
_LEGACY_FILE = os.path.join(FreeCAD.getUserAppDataDir(), "kids_shell_state.json")
_FORMAT = 2

#: Where FreeCAD persists toolbar and dock visibility.
_PARAM_GROUPS = {
    "toolbars": "User parameter:BaseApp/MainWindow/Toolbars",
    "docks": "User parameter:BaseApp/MainWindow/DockWindows",
    "output": "User parameter:BaseApp/Preferences/OutputWindow",
}

#: FreeCAD's "show the Report view on a warning / an error" preferences. Off
#: in kids mode (a child sees no red log text), recorded with the rest and put
#: back on leaving, so they are never lost. FreeCAD shows the view through its
#: toggle action, as View > Panels does, so it cannot be told apart and
#: re-hidden afterwards (measured on 26.3); a grown-up can still open it.
REPORT_POPUPS = ("checkShowReportViewOnWarning", "checkShowReportViewOnError")

#: Toolbars the Kids workbench creates. Never hidden by the takeover. Shapes
#: live on the shelf, so only the build actions need a toolbar.
KIDS_TOOLBARS = ("Kids Build",)

#: objectName of the shelf dock (freecad.kids.shelf).
SHELF_DOCK = "Kids shelf"

#: Docks kept visible in kids mode, by objectName. The Python console and
#: Report view go too (A3, 2026-12-15): they took a third of the screen.
KEEP_DOCKS = frozenset({SHELF_DOCK})

#: What activate() hid and restore() must bring back. None when not in kids mode.
_hidden = None


def _main_window():
    import FreeCADGui
    return FreeCADGui.getMainWindow()


def _empty():
    return {"format": _FORMAT, "toolbars": [], "docks": []}


def _merge(earlier, later):
    merged = {
        "format": _FORMAT,
        "toolbars": sorted(set(earlier["toolbars"]) | set(later["toolbars"])),
        "docks": sorted(set(earlier["docks"]) | set(later["docks"])),
    }
    # The earliest record holds the preferences from before kids mode began.
    params = earlier.get("params") or later.get("params")
    if params:
        merged["params"] = params
    return merged


def _read_params():
    """The visibility preferences FreeCAD will save over and later re-apply."""
    out = {}
    for key, path in _PARAM_GROUPS.items():
        group = FreeCAD.ParamGet(path)
        out[key] = {name: group.GetBool(name) for name in group.GetBools()}
    return out


def _write_params(params):
    """Put both groups back exactly: recorded values, and no keys added since."""
    for key, path in _PARAM_GROUPS.items():
        if key not in params:
            continue
        group = FreeCAD.ParamGet(path)
        recorded = params[key]
        for name in group.GetBools():
            if name not in recorded:
                group.RemBool(name)
        for name, value in recorded.items():
            group.SetBool(name, bool(value))


def _offered(bar):
    """True if FreeCAD currently offers this toolbar (global or active workbench)."""
    return bar.toggleViewAction().isVisible()


def _hide_chrome(window):
    """Hide regular chrome. Returns the names of everything actually hidden."""
    from PySide6 import QtWidgets

    # isVisibleTo, not isVisible: FreeCAD set to start in kids mode activates
    # it before the main window is shown, when nothing is "visible" yet and a
    # takeover by isVisible hid nothing at all (measured on 26.3).
    hidden = _empty()
    for bar in window.findChildren(QtWidgets.QToolBar):
        name = bar.objectName()
        if not name or name in KIDS_TOOLBARS or not bar.isVisibleTo(window):
            continue
        bar.setVisible(False)
        hidden["toolbars"].append(name)

    for dock in window.findChildren(QtWidgets.QDockWidget):
        name = dock.objectName()
        if not name or name in KEEP_DOCKS or not dock.isVisibleTo(window):
            continue
        dock.setVisible(False)
        hidden["docks"].append(name)
    return hidden


def _unhide(window, hidden):
    """Re-show what was hidden, skipping toolbars FreeCAD no longer offers."""
    from PySide6 import QtWidgets

    toolbars = set(hidden.get("toolbars", ()))
    docks = set(hidden.get("docks", ()))
    for bar in window.findChildren(QtWidgets.QToolBar):
        if bar.objectName() in toolbars and _offered(bar):
            bar.setVisible(True)
    for dock in window.findChildren(QtWidgets.QDockWidget):
        if dock.objectName() in docks:
            dock.setVisible(True)
    menu_bar = window.menuBar()
    if menu_bar is not None:
        menu_bar.setVisible(True)


def _show_offered(window):
    """Last resort with no record at all: show every toolbar FreeCAD offers."""
    from PySide6 import QtWidgets

    names = [b.objectName() for b in window.findChildren(QtWidgets.QToolBar) if b.objectName()]
    _unhide(window, {"toolbars": names, "docks": []})


def _write(hidden):
    FreeCAD.ParamGet(_RECORD_GROUP).SetString(_RECORD_KEY, json.dumps(hidden))


def _load_legacy():
    try:
        with open(_LEGACY_FILE, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _read_disk():
    """The persisted record, or None. Accepts the format-1 full snapshot too."""
    text = FreeCAD.ParamGet(_RECORD_GROUP).GetString(_RECORD_KEY, "")
    try:
        state = json.loads(text) if text else _load_legacy()
    except ValueError:
        state = None
    if not isinstance(state, dict):
        return None
    if state.get("format") == _FORMAT:
        return state
    # Format 1 stored {name: was_visible}; whatever was visible is what got hidden.
    return {
        "format": _FORMAT,
        "toolbars": sorted(n for n, v in state.get("toolbars", {}).items() if v),
        "docks": sorted(n for n, v in state.get("docks", {}).items() if v),
    }


def _clear_disk():
    FreeCAD.ParamGet(_RECORD_GROUP).RemString(_RECORD_KEY)
    try:
        if os.path.exists(_LEGACY_FILE):
            os.remove(_LEGACY_FILE)
    except OSError:
        pass


def has_pending_record():
    """True if a takeover record is pending: kids mode was not exited cleanly."""
    if FreeCAD.ParamGet(_RECORD_GROUP).GetString(_RECORD_KEY, ""):
        return True
    return os.path.exists(_LEGACY_FILE)


def activate():
    """Hide regular chrome, recording exactly what was hidden."""
    global _hidden

    window = _main_window()
    if window is None:
        return

    params = _read_params()
    hidden = _hide_chrome(window)
    hidden["params"] = params
    toolbars = FreeCAD.ParamGet(_PARAM_GROUPS["toolbars"])
    for name in hidden["toolbars"]:
        toolbars.SetBool(name, False)        # so FreeCAD's re-apply keeps them hidden
    for name in KIDS_TOOLBARS:
        toolbars.SetBool(name, True)         # ...and keeps ours showing
    # Keep anything recorded earlier: a second activation, or a record left on
    # disk by a session that crashed in kids mode.
    earlier = _hidden if _hidden is not None else _read_disk()
    _hidden = _merge(earlier, hidden) if earlier else hidden
    _write(_hidden)
    output = FreeCAD.ParamGet(_PARAM_GROUPS["output"])
    for name in REPORT_POPUPS:
        output.SetBool(name, False)


def restore():
    """Put back everything activate() hid."""
    global _hidden

    window = _main_window()
    if window is None:
        return

    hidden = _hidden if _hidden is not None else _read_disk()
    if hidden is None:
        _show_offered(window)
    else:
        # Preferences first: FreeCAD re-applies them shortly after the switch.
        _write_params(hidden.get("params", {}))
        _unhide(window, hidden)
        # Second pass once the event loop turns, in case a FreeCAD release calls
        # Deactivated() before the next workbench has set up its toolbars.
        from PySide6 import QtCore
        QtCore.QTimer.singleShot(0, lambda: _unhide(window, hidden))

    _hidden = None
    _clear_disk()


def restore_from_disk():
    """Escape hatch. Paste into the Python console (View > Panels > Python
    console, if kids mode hid it) if the UI is ever stuck:

        from freecad.kids.shell import restore_from_disk; restore_from_disk()
    """
    global _hidden

    window = _main_window()
    if window is None:
        return False
    hidden = _read_disk()
    if hidden is None:
        _show_offered(window)
    else:
        _write_params(hidden.get("params", {}))
        _unhide(window, hidden)
    _hidden = None
    _clear_disk()
    return True
