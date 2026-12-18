"""The Kids preferences page: FreeCAD's Reset buttons reach its settings."""
import pytest


@pytest.fixture
def page():
    from PySide6 import QtWidgets
    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from freecad.kids import settings
    made = settings.KidsPreferences()
    yield made
    made.form.deleteLater()


def test_every_setting_is_bound_to_the_parameter_it_shows(page):
    """Reset Page removes the parameters named by prefEntry / prefPath (measured)."""
    from PySide6 import QtWidgets

    from freecad.kids import printui, settings
    inputs = page.form.findChildren(QtWidgets.QComboBox) \
        + page.form.findChildren(QtWidgets.QCheckBox) \
        + page.form.findChildren(QtWidgets.QDoubleSpinBox)
    entries = {w.property("prefEntry") for w in inputs}
    assert all(w.property("prefPath") == settings.PREF_PATH for w in inputs)
    assert entries == {"LevelCeiling", "OpenKidsFilesInKids", *printui._BED_KEYS}


def test_the_page_reads_where_the_settings_live():
    from freecad.kids import modes, settings
    assert modes.PREFS.endswith("/Preferences/" + settings.PREF_PATH)
