"""The Print button: save the model as a file a 3D printer can use.

One click asks where to save (3MF with a part per colour, or STL), checks the
model fits the printer bed set on the Kids preferences page, offers to make
the print smaller if it does not (the model itself keeps its size), and says
what it saved. The export itself is freecad.kids.printing.
"""
import os

import FreeCAD
import FreeCADGui
from PySide6 import QtWidgets

from freecad.kids import colours, printing

COMMAND = "Kids_Print"
PREFS = "User parameter:BaseApp/Preferences/Mod/Kids"
_BED_KEYS = ("BedWidth", "BedDepth", "BedHeight")

THREE_MF = "3D print file, one part per colour (*.3mf)"
STL = "STL, one colour (*.stl)"


def bed():
    """The printer bed, (width, depth, height) in mm."""
    params = FreeCAD.ParamGet(PREFS)
    return tuple(params.GetFloat(key, default) or default
                 for key, default in zip(_BED_KEYS, printing.DEFAULT_BED, strict=True))


def set_bed(size):
    params = FreeCAD.ParamGet(PREFS)
    for key, value in zip(_BED_KEYS, size, strict=True):
        params.SetFloat(key, float(value))


def _say(window, text, title="Print"):
    QtWidgets.QMessageBox.information(window, title, text)


def export(doc, path, scale=1.0):
    """Write ``doc``'s print to ``path`` (.3mf or .stl). Returns the parts' names."""
    objects = printing.printable(doc)
    size = bed()
    if path.lower().endswith(".stl"):
        printing.write_stl(path, objects, size, scale)
        return ["one colour"]
    parts = printing.parts(objects, colours.current, size, scale)
    printing.write_3mf(path, parts, printing.default_name(doc))
    return [p.name for p in parts]


def print_model():
    """The button: ask, check the fit, save, and say what happened."""
    window = FreeCADGui.getMainWindow()
    doc = FreeCAD.ActiveDocument
    objects = printing.printable(doc) if doc is not None else []
    if not objects:
        _say(window, printing.NOTHING)
        return None
    size = bed()
    scale = printing.fit_scale(printing.arranged(objects, size), size)
    count = printing.apart(objects, size)
    if scale < 1.0:
        box = QtWidgets.QMessageBox(window)
        box.setWindowTitle("Print")
        box.setText("This is bigger than the printer (%g x %g x %g mm)." % size)
        box.setInformativeText("Print it smaller so it fits? Your model here stays the same size.")
        smaller = box.addButton("Print it smaller", QtWidgets.QMessageBox.AcceptRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is not smaller:
            return None
    start = os.path.join(printing.default_dir(doc), printing.default_name(doc) + ".3mf")
    path, chosen = QtWidgets.QFileDialog.getSaveFileName(
        window, "Save for printing", start, ";;".join((THREE_MF, STL)))
    if not path:
        return None
    if not os.path.splitext(path)[1]:
        path += ".stl" if chosen == STL else ".3mf"
    try:
        names = export(doc, path, scale)
    except Exception as exc:
        FreeCAD.Console.PrintError("Kids print: %r\n" % (exc,))
        _say(window, "That did not work: %s" % (exc,))
        return None
    what = ("in %d colours: %s" % (len(names), ", ".join(names)) if len(names) > 1
            else "as " + names[0])
    smaller = "" if scale >= 1.0 else " It is %d%% of its size, to fit." % round(scale * 100)
    apart = ("" if count < 2 else
             " It prints in %d pieces, laid out apart: put them together after." % count)
    _say(window, "Saved %s, %s.%s%s Open it in your printer's app (the slicer) to print it."
         % (os.path.basename(path), what, smaller, apart))
    return path


class _Print:
    def GetResources(self):
        from freecad.kids.init_gui import ICONS
        return {"MenuText": "Print",
                "ToolTip": "Save your model as a file for a 3D printer",
                "Pixmap": os.path.join(ICONS, "print.svg")}

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        print_model()


def register():
    FreeCADGui.addCommand(COMMAND, _Print())
