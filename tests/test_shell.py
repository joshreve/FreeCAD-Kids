"""The UI takeover restores exactly what it hid.

A stand-in main window mimics FreeCAD 26.3's workbench switching as measured in
the real GUI:

- Activated() runs after the Kids toolbars are shown, Deactivated() after the
  next workbench's toolbars are shown;
- a toolbar belonging to an inactive workbench is hidden along with its toggle
  action;
- leaving a workbench saves every toolbar's and dock's visibility to user
  parameters before Deactivated(), and re-applies the toolbar values shortly
  after.

Parameters go to a test-only group, never the real preference groups.
"""
import json
import os

import pytest

import FreeCAD

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402

from freecad.kids import shell  # noqa: E402

GLOBAL = ["File", "Edit", "View", "Workbench", "Macro", "Help", "Structure"]
USER_HIDDEN = ["Clipboard"]  # a global toolbar the user switched off
PD = ["Part Design Helper Features", "Part Design Modeling Features"]
KIDS = list(shell.KIDS_TOOLBARS)
DOCKS = ["Tree view", "Property view", "Python console", "Report view", "Tasks"]
DOCKS_VISIBLE = ["Tree view", "Property view", "Python console", "Report view"]


class FakeFreeCAD:
    def __init__(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.window = QtWidgets.QMainWindow()
        self.bars = {}
        for name in GLOBAL + USER_HIDDEN + PD + KIDS:
            bar = QtWidgets.QToolBar(name, self.window)
            bar.setObjectName(name)
            self.window.addToolBar(bar)
            self.bars[name] = bar
        self.docks = {}
        for name in DOCKS:
            dock = QtWidgets.QDockWidget(name.title(), self.window)  # titles differ
            dock.setObjectName(name)
            self.window.addDockWidget(Qt.LeftDockWidgetArea, dock)
            self.docks[name] = dock
        self.window.show()
        for name in USER_HIDDEN:
            self.bars[name].setVisible(False)
        self.docks["Tasks"].setVisible(False)
        self.switch_to(PD)
        self.save_params()

    def params(self, key):
        return FreeCAD.ParamGet(shell._PARAM_GROUPS[key])

    def save_params(self):
        """FreeCAD records visibility as the user's preference on every switch."""
        for name, bar in self.bars.items():
            self.params("toolbars").SetBool(name, bar.isVisible())
        for name, dock in self.docks.items():
            self.params("docks").SetBool(name, dock.isVisible())

    def reapply_params(self):
        """...and re-applies the toolbar preferences a moment later."""
        group = self.params("toolbars")
        for name, bar in self.bars.items():
            if bar.toggleViewAction().isVisible() and name in group.GetBools():
                bar.setVisible(group.GetBool(name))

    def param_snapshot(self):
        return {k: {n: self.params(k).GetBool(n) for n in self.params(k).GetBools()}
                for k in shell._PARAM_GROUPS}

    def switch_to(self, workbench_bars):
        """What FreeCAD's toolbar manager does before calling Deactivated()."""
        self.save_params()
        for name in PD + KIDS:
            owned = name in workbench_bars
            self.bars[name].toggleViewAction().setVisible(owned)
            self.bars[name].setVisible(owned)

    def visible_bars(self):
        return sorted(n for n, b in self.bars.items() if b.isVisible())

    def visible_docks(self):
        return sorted(n for n, d in self.docks.items() if d.isVisible())


@pytest.fixture
def fc(tmp_path, monkeypatch):
    monkeypatch.setattr(shell, "_LEGACY_FILE", str(tmp_path / "kids_shell_state.json"))
    monkeypatch.setattr(shell, "_main_window", lambda: fake.window)
    monkeypatch.setattr(shell, "_hidden", None)
    root = "User parameter:BaseApp/Preferences/Mod/KidsShellTest"
    monkeypatch.setattr(shell, "_RECORD_GROUP", root)
    monkeypatch.setattr(shell, "_PARAM_GROUPS", {
        "toolbars": root + "/Toolbars", "docks": root + "/DockWindows",
        "output": root + "/OutputWindow",
    })
    fake = FakeFreeCAD()
    yield fake
    fake.window.close()
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod").RemGroup("KidsShellTest")


def enter_kids(fc):
    fc.switch_to(KIDS)
    shell.activate()


def leave_kids_for(fc, workbench_bars):
    fc.switch_to(workbench_bars)
    shell.restore()
    fc.app.processEvents()  # run restore's deferred second pass
    fc.reapply_params()


def test_kids_mode_shows_only_kids_toolbars_and_kept_docks(fc):
    enter_kids(fc)
    assert fc.visible_bars() == sorted(KIDS)
    assert fc.visible_docks() == sorted(shell.KEEP_DOCKS & set(DOCKS))


def test_leaving_kids_restores_the_window_exactly(fc):
    before_bars, before_docks = fc.visible_bars(), fc.visible_docks()
    enter_kids(fc)
    leave_kids_for(fc, PD)
    assert fc.visible_bars() == before_bars
    assert fc.visible_docks() == before_docks
    assert not shell.has_pending_record()


def test_the_report_view_does_not_pop_up_in_kids_mode(fc):
    """FreeCAD shows it on a warning when these are on; kids mode turns them
    off and puts back exactly what was there: a value, or no key at all."""
    output = fc.params("output")
    output.SetBool("checkShowReportViewOnWarning", True)
    enter_kids(fc)
    assert [output.GetBool(n, True) for n in shell.REPORT_POPUPS] == [False, False]
    leave_kids_for(fc, PD)
    assert output.GetBool("checkShowReportViewOnWarning") is True
    assert "checkShowReportViewOnError" not in output.GetBools()


def test_leaving_for_another_workbench_does_not_resurrect_old_toolbars(fc):
    enter_kids(fc)
    leave_kids_for(fc, [])  # a workbench with no toolbars of its own
    assert fc.visible_bars() == sorted(GLOBAL)


def test_a_toolbar_the_user_had_off_stays_off(fc):
    enter_kids(fc)
    leave_kids_for(fc, PD)
    assert not fc.bars["Clipboard"].isVisible()
    assert not fc.docks["Tasks"].isVisible()


def test_record_is_persisted_while_in_kids_mode(fc):
    enter_kids(fc)
    saved = json.loads(FreeCAD.ParamGet(shell._RECORD_GROUP).GetString(shell._RECORD_KEY))
    # PD toolbars were already hidden by FreeCAD before Activated(): not ours.
    assert set(saved["toolbars"]) == set(GLOBAL)
    assert set(saved["docks"]) == {"Tree view", "Property view", "Python console", "Report view"}


def test_escape_hatch_after_a_crash(fc, monkeypatch):
    enter_kids(fc)
    monkeypatch.setattr(shell, "_hidden", None)  # a fresh session: memory is gone
    fc.switch_to(PD)
    assert shell.restore_from_disk() is True
    assert fc.visible_bars() == sorted(GLOBAL + PD)
    assert fc.visible_docks() == sorted(DOCKS_VISIBLE)


def test_reentering_after_a_crash_keeps_the_old_record(fc, monkeypatch):
    enter_kids(fc)
    monkeypatch.setattr(shell, "_hidden", None)  # crashed; chrome still hidden
    enter_kids(fc)  # nothing visible to hide this time
    leave_kids_for(fc, PD)
    assert fc.visible_bars() == sorted(GLOBAL + PD)


def test_format_1_record_in_the_old_file_is_still_honoured(fc):
    enter_kids(fc)
    FreeCAD.ParamGet(shell._RECORD_GROUP).RemString(shell._RECORD_KEY)
    old = {"toolbars": dict.fromkeys(GLOBAL + PD, True) | {"Clipboard": False},
           "docks": {"Tree view": True, "Tasks": False}, "menubar": True}
    with open(shell._LEGACY_FILE, "w", encoding="utf-8") as handle:
        json.dump(old, handle)
    shell._hidden = None
    assert shell.has_pending_record()
    fc.switch_to(PD)
    shell.restore_from_disk()
    assert fc.visible_bars() == sorted(GLOBAL + PD)
    assert fc.docks["Tree view"].isVisible()
    assert not fc.docks["Tasks"].isVisible()
    assert not os.path.exists(shell._LEGACY_FILE)
    assert not shell.has_pending_record()


def test_record_lives_in_user_parameters_not_a_shared_file(fc):
    # A FreeCAD started with -u other.cfg must not see (and consume) the record
    # of the user's real session, so nothing may go to a file in the profile.
    enter_kids(fc)
    assert FreeCAD.ParamGet(shell._RECORD_GROUP).GetString(shell._RECORD_KEY)
    assert not os.path.exists(shell._LEGACY_FILE)


def test_preferences_are_put_back_so_freecad_does_not_rehide(fc):
    before = fc.param_snapshot()
    enter_kids(fc)
    leave_kids_for(fc, PD)
    assert fc.param_snapshot() == before
    assert fc.visible_bars() == sorted(GLOBAL + PD)


def test_escape_hatch_repairs_preferences_saved_on_exit(fc, monkeypatch):
    before = fc.param_snapshot()
    enter_kids(fc)
    fc.save_params()  # FreeCAD closed in kids mode: the takeover is saved
    monkeypatch.setattr(shell, "_hidden", None)
    assert shell.has_pending_record()
    shell.restore_from_disk()
    assert fc.param_snapshot() == before
    assert not shell.has_pending_record()


def test_preference_keys_added_during_kids_mode_are_removed(fc):
    before = fc.param_snapshot()
    enter_kids(fc)
    fc.params("toolbars").SetBool("Toolbar Born In Kids Mode", False)
    leave_kids_for(fc, PD)
    assert fc.param_snapshot() == before


def test_freecad_reapplying_preferences_does_not_undo_the_takeover(fc):
    # Measured on 26.3 with a fresh profile: a moment after kids mode starts,
    # FreeCAD re-applies the saved toolbar preferences, which said "visible".
    enter_kids(fc)
    fc.reapply_params()
    assert fc.visible_bars() == sorted(KIDS)
    leave_kids_for(fc, PD)
    assert fc.visible_bars() == sorted(GLOBAL + PD)


def test_starting_freecad_in_kids_mode_hides_the_regular_toolbars(fc):
    # FreeCAD set to start in kids mode activates it before the main window is
    # shown, when no toolbar is "visible" yet (measured on 26.3).
    fc.window.hide()
    for name in PD + KIDS:       # the first workbench is set up: nothing saved yet
        owned = name in KIDS
        fc.bars[name].toggleViewAction().setVisible(owned)
        fc.bars[name].setVisible(owned)
    shell.activate()
    fc.window.show()
    fc.reapply_params()
    assert fc.visible_bars() == sorted(KIDS)
    assert fc.visible_docks() == sorted(shell.KEEP_DOCKS & set(DOCKS))
    leave_kids_for(fc, PD)
    assert "File" in fc.visible_bars() and "Tree view" in fc.visible_docks()
