"""The floor grid in every 3D view while kids mode is on.

Plain Coin lines on the floor (layout from freecad.kids.workplane), drawn just
under z = 0 so a shape standing on the floor hides the lines beneath it, and
unpickable so clicks go to the shapes and the shelf's click-to-place. It is
view decoration only: nothing is added to the document, so files stay as they
were.

A timer keeps it right as things change: it follows the snap step, grows to
cover the build, and appears in views opened later. Shown or hidden with the
Grid button; the choice is remembered (pref ``ShowGrid``).
"""
import contextlib

import FreeCADGui
from pivy import coin
from PySide6 import QtCore

import FreeCAD
from freecad.kids import resize, tiers, workplane

PREFS = resize.PREFS
Z = -0.02            # mm: just under the floor, so shape bottoms cover it cleanly

STYLE = {            # kind: (colour, line width)
    "fine": ((0.24, 0.25, 0.27), 1.0),
    "strong": ((0.52, 0.54, 0.60), 1.5),
    "x_axis": ((0.80, 0.25, 0.25), 2.0),
    "y_axis": ((0.30, 0.68, 0.30), 2.0),
}


def shown():
    return FreeCAD.ParamGet(PREFS).GetBool("ShowGrid", True)


def set_shown(on):
    FreeCAD.ParamGet(PREFS).SetBool("ShowGrid", bool(on))
    if _manager is not None:
        _manager.tick()


def _build(half, fine, strong):
    root = coin.SoSeparator()
    root.setName("KidsGrid")
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    root.addChild(pick)
    root.addChild(light)
    for kind, segments in workplane.lines(half, fine, strong).items():
        if not segments:
            continue
        colour, width = STYLE[kind]
        sep = coin.SoSeparator()
        base = coin.SoBaseColor()
        base.rgb.setValue(*colour)
        style = coin.SoDrawStyle()
        style.lineWidth = width
        coords = coin.SoCoordinate3()
        points = []
        for (x0, y0), (x1, y1) in segments:
            points += [(x0, y0, Z), (x1, y1, Z)]
        coords.point.setValues(0, len(points), points)
        lineset = coin.SoLineSet()
        lineset.numVertices.setValues(0, len(segments), [2] * len(segments))
        for node in (base, style, coords, lineset):
            sep.addChild(node)
        root.addChild(sep)
    return root


def _views():
    """(document, view) for every open 3D view."""
    for name in FreeCAD.listDocuments():
        gui_doc = FreeCADGui.getDocument(name)
        if gui_doc is None:
            continue
        with contextlib.suppress(Exception):
            for view in gui_doc.mdiViewsOfType("Gui::View3DInventor"):
                yield gui_doc.Document, view


def _layout(doc):
    boxes = []
    for obj in tiers.visible(doc):
        with contextlib.suppress(Exception):
            b = obj.Shape.BoundBox
            if b.isValid():
                boxes.append((b.XMin, b.YMin, b.XMax, b.YMax))
    half = workplane.half_size(boxes)
    fine, strong = workplane.spacing(resize.snap_step(), half)
    return half, fine, strong


class Manager(QtCore.QObject):
    def __init__(self):
        super().__init__()
        self.placed = []          # [root, node, layout] per view
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(500)
        self.tick()

    def tick(self):
        try:
            self._tick()
        except Exception as exc:          # decoration must never break the session
            FreeCAD.Console.PrintError("Kids grid: %r\n" % (exc,))

    def _tick(self):
        if not shown():
            self.clear()
            return
        live = []
        for doc, view in _views():
            try:
                root = view.getSceneGraph()
            except Exception:
                continue
            layout = _layout(doc)
            # pivy wrappers are new objects each call: ask the scene, not ==.
            entry = next((e for e in self.placed if root.findChild(e[1]) >= 0), None)
            if entry is None or entry[2] != layout:
                if entry is not None:
                    root.removeChild(entry[1])
                node = _build(*layout)
                root.insertChild(node, 0)                 # first: under everything
                entry = [root, node, layout]
            live.append(entry)
        # Views that closed: their roots go with them.
        self.placed = live

    def clear(self):
        for root, node, _ in self.placed:
            with contextlib.suppress(Exception):
                root.removeChild(node)
        self.placed = []

    def stop(self):
        self.timer.stop()
        self.clear()


_manager = None


def start():
    global _manager
    if _manager is None:
        _manager = Manager()


def stop():
    global _manager
    if _manager is not None:
        _manager.stop()
        _manager = None


def manager():
    return _manager
