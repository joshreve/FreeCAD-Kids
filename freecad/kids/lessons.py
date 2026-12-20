"""Lessons, and what the start gallery knows about files.

A lesson is a ready-started kids file plus steps. The file is made by
``build`` through the same code a child's clicks run (so it is a real kids
file at its level, under the same output contract), saved once by
``tools/make_lessons.py`` into ``resources/lessons``, and stamped
``Meta['KidsLesson']`` with the lesson's key. The steps stay here, not in
the file, so improving the words reaches files already made. In kids mode
the shelf shows the steps of a lesson file (freecad.kids.shelf).

Starting a lesson copies its file into the child's own folder first, so the
shipped file is never changed.

Files are read without opening them: a FreeCAD file is a zip whose
``Document.xml`` holds ``Meta`` and ``Label``, with an optional
``thumbnails/Thumbnail.png``. That keeps the gallery quick, and opening a
file never has a side effect there.
"""
import os
import shutil
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass

META_LESSON = "KidsLesson"
FOLDER = "FreeCAD Kids"         # in Documents: where lessons are copied to
HERE = os.path.dirname(os.path.abspath(__file__))
LESSON_DIR = os.path.join(HERE, "resources", "lessons")


@dataclass(frozen=True)
class Lesson:
    key: str
    title: str
    level: int
    icon: str
    blurb: str          # one line under the tile
    steps: tuple        # what to do, one short instruction each


LESSONS = (
    Lesson("tower", "Block tower", 1, "blocks.svg", "Stack blocks up high", (
        "Here are four blocks. Let's build a tower!",
        "Click Blocks, then click the top of a block to stack another on it.",
        "Keep going until your tower is 5 blocks tall.",
        "Right-click a block to take it away. Press Esc when you have finished.",
        "Click your tower and pick a Colour on the bar next to it.",
        "Press Print to save it for a 3D printer.",
    )),
    Lesson("house", "House with a door", 2, "roof.svg", "Cut a door with a hole", (
        "Here is a house with a roof. Let's give it a door.",
        "Click Box on the shelf, then click the floor in front of the house.",
        "Click Resize. Make the box 10 wide, 5 deep and 18 high: a door.",
        "Click Move and slide the door into the front of the house, half in.",
        "Click Hole. The door turns see-through.",
        "Hold Ctrl and click the house too, then click Group. The door is cut out!",
        "Paint the roof any colour you like, then press Print.",
    )),
    Lesson("vase", "Spin a vase", 2, "spin.svg", "Draw a side, spin it round", (
        "Let's draw half a vase and spin it into a whole one.",
        "Click Draw. Click corners on the floor: the shape of one side of a vase.",
        "Click your first corner again to finish, then click Spin.",
        "Click two points along the vase's straight side: the spin line. It spins into a vase!",
        "Click Outline and drag the dots to change its shape.",
        "Pick a Colour, then press Print.",
    )),
    Lesson("car", "Car with wheels", 4, "car.svg", "Join wheels that turn", (
        "Here is a car with one wheel on. Drag that wheel round: it turns!",
        "Click a loose wheel, then Join on the bar. Pick Hinge on the row below.",
        "Click the wheel's flat top, then the end of an axle. On it goes!",
        "Right-drag to turn round the car. Put the last two wheels on the far side.",
        "Click the car and Move it. The wheels come too.",
        "Give the car and each wheel a Colour.",
    )),
)
BY_KEY = {lesson.key: lesson for lesson in LESSONS}


def offered(ceiling=None):
    """The lessons a child may start: none above the level ceiling (a car
    lesson opened at Shapes would have no Join)."""
    return [lesson for lesson in LESSONS if ceiling is None or lesson.level <= ceiling]


def template_path(key):
    return os.path.join(LESSON_DIR, key + ".FCStd")


def lesson_of(doc):
    """The Lesson a document is, or None."""
    if doc is None:
        return None
    return BY_KEY.get(dict(doc.Meta or {}).get(META_LESSON))


# -- the lesson files (tools/make_lessons.py) ---------------------------------------------


def build(doc, key):
    """Fill ``doc`` with lesson ``key``'s starting point, stamped as a kids file."""
    import FreeCAD

    from freecad.kids import blocks, catalog, placement
    from freecad.kids import doc as kdoc

    lesson = BY_KEY[key]
    kdoc.set_level(doc, lesson.level)
    if key == "tower":
        build_ = blocks.start(doc, (0, 0, 0), lesson.level)
        for cell in ((1, 0, 0), (0, 1, 0), (1, 1, 0)):
            build_ = blocks.add(build_, cell)
        build_.Label = "Tower"
    elif key == "house":
        house = placement.create(doc, catalog.BY_KEY["Box"], at=(0, 0), level=lesson.level)
        house.Length, house.Width, house.Height = 40, 30, 25
        house.Label = "House"
        roof = placement.create(doc, catalog.BY_KEY["Roof"], at=(0, 0), level=lesson.level)
        doc.recompute()
        from freecad.kids import bbox
        box = bbox.tight(house.Shape)
        sizing_roof(roof, box)
        roof.Label = "Roof"
        doc.recompute()
        top = bbox.tight(roof.Shape)
        roof.Placement.Base += FreeCAD.Vector(
            box.Center.x - top.Center.x, box.Center.y - top.Center.y, box.ZMax - top.ZMin)
    elif key == "car":
        build_car(doc, lesson.level)
    doc.Meta = dict(doc.Meta or {}, **{META_LESSON: key})
    doc.recompute()
    return doc


def sizing_roof(roof, house_box, height=15.0):
    """Make the roof cover the house, through the same Resize a child uses:
    each handle set by the world direction it points in."""
    from freecad.kids import sizing
    for handle in sizing.handles_for(roof):
        d = sizing.axis_direction(roof, handle)
        if abs(d.z) > 0.9:
            target = height
        elif abs(d.x) > 0.9:
            target = house_box.XLength
        else:
            target = house_box.YLength
        sizing.set_length(roof, handle, target)
        roof.Document.recompute()


def _shape(doc, key, label, level, at=(0, 0), **sizes):
    from freecad.kids import catalog, placement
    obj = placement.create(doc, catalog.BY_KEY[key], at=at, level=level)
    for name, value in sizes.items():
        setattr(obj, name, value)
    obj.Label = label
    doc.recompute()
    return obj


def build_car(doc, level):
    """A car (a box grouped with two axles through it) with one wheel hinged
    on an axle end and three loose wheels in front, all made as a child
    would: shelf shapes, Hole, Group, Join. A wheel is a cylinder with a
    notch cut either side, so it can be seen turning; the notches are
    opposite, so its flat side's middle is still the wheel's middle (where
    the hinge goes)."""
    import FreeCAD
    from FreeCAD import Vector

    from freecad.kids import build, joints

    body = _shape(doc, "Box", "Body", level, Length=60, Width=30, Height=14)
    body.Placement.Base = Vector(0, 0, 5)
    axles = []
    for x in (12, 48):
        axle = _shape(doc, "Cylinder", "Axle", level, Radius=3, Height=40)
        axle.Placement = FreeCAD.Placement(Vector(x, -5, 8), FreeCAD.Rotation(Vector(1, 0, 0), -90))
        axles.append(axle)
    doc.recompute()
    car = build.group([body] + axles)
    car.Label = "Car"
    wheels = [_wheel(doc, level, (x, -40), "Wheel %d" % n)
              for n, x in enumerate((12, 5, 30, 55), 1)]
    joints.join(car, axle_end(car, 12, -1), wheels[0], flat_top(wheels[0]), joints.HINGE)
    doc.recompute()
    return car, wheels


def _wheel(doc, level, at, label):
    from FreeCAD import Vector

    from freecad.kids import build
    wheel = _shape(doc, "Cylinder", "Tyre", level, at=at, Radius=8, Height=6)
    middle = wheel.Shape.BoundBox.Center
    notches = []
    for side in (-1, 1):
        notch = _shape(doc, "Box", "Notch", level, Length=4, Width=4, Height=8)
        notch.Placement.Base = Vector(middle.x - 2, middle.y + side * 8 - 2, -1)
        notches.append(notch)
    doc.recompute()
    build.set_hole(notches, True)
    group = build.group([wheel] + notches)
    group.Label = label
    doc.recompute()
    return group


def _planes(obj):
    for i, f in enumerate(obj.Shape.Faces, 1):
        if f.Surface.__class__.__name__ == "Plane":
            yield "Face%d" % i, f


def flat_top(obj):
    """The biggest face of ``obj`` that faces straight up."""
    return max(((name, f) for name, f in _planes(obj) if f.normalAt(0, 0).z > 0.99),
               key=lambda nf: nf[1].Area)[0]


def axle_end(car, x, side):
    """The car's axle end at ``x`` on the ``side`` (-1 front, 1 back)."""
    for name, f in _planes(car):
        n = f.normalAt(0, 0)
        if abs(f.CenterOfMass.x - x) < 1e-6 and n.y * side > 0.99:
            return name
    raise ValueError("no axle end at x=%s" % x)


def to_show(doc):
    """What a child sees in a lesson file: its shapes (not a group's
    operands), and the assembly with its joints. The files are made
    headless, so they carry no view; FreeCAD 1.1 then opens a file with an
    assembly in it with everything hidden (measured), and 26.3 does not."""
    from freecad.kids import joints, tiers
    out = [o for o in tiers.visible(doc) if hasattr(o, "Shape")]
    for obj in doc.Objects:
        if (obj.TypeId in tiers.CONTAINER_TYPES or joints.is_joint(obj)
                or joints.is_ground(obj)) and obj not in out:
            out.append(obj)
    return out


# -- starting one ------------------------------------------------------------------------


def documents_folder():
    home = os.path.expanduser("~")
    documents = os.path.join(home, "Documents")
    return os.path.join(documents if os.path.isdir(documents) else home, FOLDER)


def start(key, folder=None):
    """Copy lesson ``key`` into the child's folder. Returns the new file's path.

    Never overwrites: a second house is "House with a door 2".
    """
    lesson = BY_KEY[key]
    folder = folder or documents_folder()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, lesson.title + ".FCStd")
    number = 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s %d.FCStd" % (lesson.title, number))
        number += 1
    shutil.copyfile(template_path(key), path)
    return path


# -- reading files without opening them -------------------------------------------------


@dataclass(frozen=True)
class FileInfo:
    path: str
    label: str
    level: int          # None for a regular FreeCAD file
    lesson: str         # a lesson key, or None
    thumbnail: bytes    # PNG, or None


def file_info(path):
    """What the gallery shows for a FreeCAD file, or None if it cannot be read."""
    try:
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("Document.xml"))
            names = set(z.namelist())
            thumbnail = (z.read("thumbnails/Thumbnail.png")
                         if "thumbnails/Thumbnail.png" in names else None)
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError):
        return None
    meta, label = {}, None
    properties = root.find("Properties")
    for prop in properties if properties is not None else ():
        if prop.get("name") == "Meta":
            meta = {item.get("key"): item.get("value") for item in prop.iter("Item")}
        elif prop.get("name") == "Label":
            string = prop.find("String")
            label = string.get("value") if string is not None else None
    try:
        level = int(meta.get("KidsLevel"))
    except (TypeError, ValueError):
        level = None
    base = os.path.splitext(os.path.basename(path))[0]
    return FileInfo(path, label if label and label != "Unnamed" else base, level,
                    meta.get(META_LESSON) if meta.get(META_LESSON) in BY_KEY else None,
                    thumbnail)


def remembered(paths, path, limit=10):
    """``paths`` with ``path`` first and no repeats (case-blind, as Windows is)."""
    key = os.path.normcase(os.path.abspath(path))
    rest = [p for p in paths if p and os.path.normcase(os.path.abspath(p)) != key]
    return [path] + rest[:limit - 1]


def recent_files(paths, limit=4):
    """The kids files among FreeCAD's recent files, newest first, that still exist."""
    out = []
    for path in paths:
        if len(out) >= limit:
            break
        if not path or not path.lower().endswith(".fcstd") or not os.path.isfile(path):
            continue
        if any(os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(f.path))
               for f in out):
            continue
        info = file_info(path)
        if info is not None and info.level is not None:
            out.append(info)
    return out
