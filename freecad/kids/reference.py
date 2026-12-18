"""Size references: a banana, an apple, a ruler, a die, a toy brick, a coin,
a bank card and an AA battery.

Something every child knows the size of, put beside a model so its size
means something: is the rocket longer than a banana? A reference is drawn
see-through, at its usual real size, and can only be moved (or switched to
another kind). It is not part of the model: it never prints, groups, cuts,
copies or lines up.

In the file it is an ordinary ``Part::Feature`` (a fixed shape, no addon
needed to open it) carrying a hidden ``KidsReference`` property naming its
kind, labelled "Size reference: Banana". No FreeCADGui here, except for its
look (``style_view``), which skips headless documents.
"""
import math
from dataclasses import dataclass

import FreeCAD

PROP = "KidsReference"
PREFS = "User parameter:BaseApp/Preferences/Mod/Kids"
#: How see-through a reference is drawn (FreeCAD's Transparency, 0-100).
TRANSPARENCY = 50


@dataclass(frozen=True)
class Kind:
    key: str
    label: str
    size: str           # the real size, as the menu says it
    rgb: tuple          # 0..1
    build: object       # () -> Part.Shape, standing on z = 0


# -- the shapes, in mm, each standing on the floor ---------------------------------


def _banana():
    """About 20 cm along its curve, 3.6 cm across at the middle."""
    import Part
    bend, sweep = 140.0, math.radians(80)            # radius and angle of its curve
    profile = (4.0, 9.0, 14.0, 17.0, 18.0, 17.0, 15.0, 11.0, 6.5)
    rings = []
    for i, r in enumerate(profile):
        a = -sweep / 2 + sweep * i / (len(profile) - 1)
        centre = FreeCAD.Vector(bend * math.sin(a), bend * (1 - math.cos(a)), 18.0)
        tangent = FreeCAD.Vector(math.cos(a), math.sin(a), 0)
        rings.append(Part.Wire(Part.Circle(centre, tangent, r).toShape()))
    body = Part.makeLoft(rings, True)
    a = sweep / 2
    end = FreeCAD.Vector(bend * math.sin(a), bend * (1 - math.cos(a)), 18.0)
    stalk = Part.makeCylinder(4.0, 16.0, end, FreeCAD.Vector(math.cos(a), math.sin(a), 0))
    return body.fuse(stalk).removeSplitter()


def _apple():
    """8 cm across, 7.5 cm tall, with a stalk."""
    import Part
    points = [(0, 4), (14, 1), (30, 6), (39, 22), (40, 38), (36, 56), (26, 70),
              (12, 72), (5, 66), (0, 63)]
    side = Part.BSplineCurve()
    side.interpolate([FreeCAD.Vector(r, 0, z) for r, z in points])
    axis = Part.LineSegment(FreeCAD.Vector(0, 0, 63), FreeCAD.Vector(0, 0, 4))
    face = Part.Face(Part.Wire([side.toShape(), axis.toShape()]))
    body = face.revolve(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 360)
    stalk = Part.makeCylinder(1.5, 15.0, FreeCAD.Vector(0, 0, 60), FreeCAD.Vector(0.25, 0, 1))
    return Part.makeSolid(body).fuse(stalk).removeSplitter()


def _ruler():
    """A 30 cm ruler: 31 cm by 3 cm, 2 mm thick, with a mark every half centimetre."""
    import Part
    body = Part.makeBox(310.0, 30.0, 2.0)
    marks = []
    for n in range(61):                               # 0 to 30 cm, every 5 mm
        long = 8.0 if n % 2 == 0 else 5.0
        marks.append(Part.makeBox(0.6, long, 0.6,
                                  FreeCAD.Vector(5.0 + n * 5.0 - 0.3, 30.0 - long, 1.4)))
    return body.cut(Part.makeCompound(marks))


def _die():
    """A 16 mm die with rounded edges; opposite sides add up to seven."""
    import Part
    s = 16.0
    cube = Part.makeBox(s, s, s)
    cube = cube.makeFillet(1.6, cube.Edges)
    c, d = s / 2, 4.2
    spots = {1: [(0, 0)], 2: [(-d, -d), (d, d)], 3: [(-d, -d), (0, 0), (d, d)],
             4: [(-d, -d), (-d, d), (d, -d), (d, d)],
             5: [(-d, -d), (-d, d), (0, 0), (d, -d), (d, d)],
             6: [(-d, -d), (-d, 0), (-d, d), (d, -d), (d, 0), (d, d)]}
    # side: (number, the face's centre, its two in-face directions)
    X, Y, Z = FreeCAD.Vector(1, 0, 0), FreeCAD.Vector(0, 1, 0), FreeCAD.Vector(0, 0, 1)
    middle = FreeCAD.Vector(c, c, c)
    sides = ((1, Z * c, X, Y), (6, Z * -c, X, Y), (2, X * c, Y, Z), (5, X * -c, Y, Z),
             (3, Y * c, X, Z), (4, Y * -c, X, Z))
    pips = []
    for number, out, u, v in sides:
        centre = middle + out
        for a, b in spots[number]:
            pips.append(Part.makeSphere(1.5, centre + u * a + v * b + out.normalize() * 0.7))
    return cube.cut(Part.makeCompound(pips))


def _toy_brick():
    """A 2 x 4 building brick: 31.8 x 15.8 x 9.6 mm, studs 4.8 mm across."""
    import Part
    length, width, height, wall, top = 31.8, 15.8, 9.6, 1.5, 1.0
    shell = Part.makeBox(length, width, height).cut(
        Part.makeBox(length - 2 * wall, width - 2 * wall, height - top,
                     FreeCAD.Vector(wall, wall, 0)))
    parts = [shell]
    for i in range(4):
        for j in range(2):
            parts.append(Part.makeCylinder(2.4, 1.7, FreeCAD.Vector(3.9 + 8 * i, 3.9 + 8 * j,
                                                                    height)))
    for i in range(3):                                   # the tubes underneath
        centre = FreeCAD.Vector(7.9 + 8 * i, width / 2, 0)
        parts.append(Part.makeCylinder(3.255, height - top, centre).cut(
            Part.makeCylinder(2.4, height - top, centre)))
    return parts[0].fuse(parts[1:]).removeSplitter()


def _coin():
    """A coin 24.26 mm across, 1.75 mm thick (a US quarter; a euro is 23.25),
    with a raised rim on both faces."""
    import Part
    radius, thick, rim, sink = 24.26 / 2, 1.75, 1.2, 0.2
    coin = Part.makeCylinder(radius, thick)
    for z in (thick - sink, 0.0):
        coin = coin.cut(Part.makeCylinder(radius - rim, sink, FreeCAD.Vector(0, 0, z)))
    return coin


def _card():
    """A bank card: 85.60 x 53.98 x 0.76 mm with 3.18 mm round corners (ISO 7810)."""
    import Part
    card = Part.makeBox(85.60, 53.98, 0.76)
    upright = [e for e in card.Edges
               if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 0.5]
    return card.makeFillet(3.18, upright)


def _aa_battery():
    """An AA battery lying down: 50.5 mm long with its + end, 14.5 mm across."""
    import Part
    x = FreeCAD.Vector(1, 0, 0)
    centre = FreeCAD.Vector(0, 0, 14.5 / 2)
    body = Part.makeCylinder(14.5 / 2, 49.5, centre, x)
    nub = Part.makeCylinder(5.5 / 2, 1.0, centre + x * 49.5, x)
    return body.fuse(nub).removeSplitter()


KINDS = (
    Kind("Banana", "Banana", "about 20 cm long", (0.98, 0.85, 0.22), _banana),
    Kind("Apple", "Apple", "about 8 cm across", (0.80, 0.12, 0.12), _apple),
    Kind("Ruler", "30 cm ruler", "30 cm", (0.95, 0.93, 0.80), _ruler),
    Kind("Die", "Die", "16 mm", (0.96, 0.96, 0.96), _die),
    Kind("ToyBrick", "Toy brick (2 x 4)", "32 mm long", (0.15, 0.40, 0.85), _toy_brick),
    Kind("Coin", "Coin", "24 mm across", (0.78, 0.78, 0.80), _coin),
    Kind("Card", "Bank card", "86 x 54 mm", (0.20, 0.62, 0.45), _card),
    Kind("Battery", "AA battery", "50 mm long", (0.85, 0.55, 0.20), _aa_battery),
)
BY_KEY = {k.key: k for k in KINDS}
DEFAULT = "Banana"


# -- the reference object ------------------------------------------------------------


def is_reference(obj):
    return obj is not None and PROP in getattr(obj, "PropertiesList", ())


def kind_of(obj):
    return BY_KEY.get(getattr(obj, PROP, None)) if is_reference(obj) else None


def without(objects):
    """The objects that are part of the model: all but the references."""
    return [o for o in objects if not is_reference(o)]


def last_kind():
    key = FreeCAD.ParamGet(PREFS).GetString("ReferenceKind", DEFAULT)
    return key if key in BY_KEY else DEFAULT


def _label(kind):
    return "Size reference: " + kind.label


def make(doc, key=None, at=None):
    """Add a reference beside the model (or centred on ``at``). The caller owns
    the transaction. Returns the new object."""
    from freecad.kids import placement
    kind = BY_KEY[key or last_kind()]
    obj = doc.addObject("Part::Feature", "SizeReference")
    obj.addProperty("App::PropertyString", PROP, "Kids", "What this size reference is")
    obj.setEditorMode(PROP, 2)
    setattr(obj, PROP, kind.key)
    obj.Label = _label(kind)
    obj.Shape = kind.build()
    if at is None:
        box = obj.Shape.BoundBox
        at = placement.free_spot(doc, (box.XLength, box.YLength), exclude=(obj,))
    placement.rest_on_ground(obj, at)
    doc.recompute()
    style_view(obj)
    return obj


def set_kind(obj, key):
    """Make the reference another kind, standing where it stood. The caller owns
    the transaction."""
    from freecad.kids import bbox
    kind = BY_KEY[key]
    before = bbox.tight(obj.Shape)
    obj.Shape = kind.build()
    setattr(obj, PROP, kind.key)
    obj.Label = _label(kind)
    after = bbox.tight(obj.Shape)
    placement = obj.Placement
    placement.Base = placement.Base + FreeCAD.Vector(
        (before.XMin + before.XMax - after.XMin - after.XMax) / 2,
        (before.YMin + before.YMax - after.YMin - after.YMax) / 2,
        before.ZMin - after.ZMin)
    obj.Placement = placement
    obj.Document.recompute()
    style_view(obj)
    FreeCAD.ParamGet(PREFS).SetString("ReferenceKind", kind.key)
    return obj


def style_view(obj):
    """See-through, in the kind's colour. Nothing to do without a GUI."""
    view = getattr(obj, "ViewObject", None)
    kind = kind_of(obj)
    if view is None or kind is None:
        return
    view.ShapeColor = kind.rgb
    view.Transparency = TRANSPARENCY
