"""The Kids preference pack: found by FreeCAD, and sets only what it says."""
import os
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NS = {"p": "https://wiki.freecad.org/Package_Metadata"}


def _pack():
    package = ET.parse(os.path.join(ROOT, "package.xml")).getroot()
    (pack,) = package.findall("p:content/p:preferencepack", NS)
    return pack


def _settings():
    """{(group path, name): value} from the pack's .cfg."""
    name = _pack().find("p:name", NS).text
    root = ET.parse(os.path.join(ROOT, name, name + ".cfg")).getroot()
    found = {}

    def walk(element, path):
        for child in element:
            if child.tag == "FCParamGroup":
                walk(child, path + [child.get("Name")])
            else:
                value = child.get("Value") if child.get("Value") is not None else child.text
                found[("/".join(path), child.get("Name"))] = value
    walk(root, [])
    return found


PREFS = "Root/BaseApp/Preferences/"


def test_the_pack_file_sits_where_freecad_looks_for_it():
    # FreeCAD reads <addon>/<pack name>/<pack name>.cfg (measured: listed in
    # Preferences > General > Preference packs, and applied from there).
    name = _pack().find("p:name", NS).text
    assert os.path.isfile(os.path.join(ROOT, name, name + ".cfg"))


def test_the_pack_sets_up_a_computer_for_a_child():
    s = _settings()
    assert s[(PREFS + "General", "AutoloadModule")] == "KidsWorkbench"
    assert s[(PREFS + "Units", "UserSchema")] == "0"                 # millimetres
    assert s[(PREFS + "View", "NavigationStyle")] == "Gui::TinkerCADNavigationStyle"
    assert s[(PREFS + "Document", "AutoSaveEnabled")] == "1"
    assert s[(PREFS + "OutputWindow", "checkShowReportViewOnWarning")] == "0"


def test_the_description_names_every_setting_it_changes():
    text = _pack().find("p:description", NS).text.lower()
    for word in ("kids mode", "millimetres", "tinkercad", "autosave", "warnings"):
        assert word in text
    groups = {group.rsplit("/", 1)[-1] for group, _name in _settings()}
    assert groups == {"General", "Units", "View", "Document", "OutputWindow"}
