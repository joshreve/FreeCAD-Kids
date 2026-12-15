"""What each level's shelf offers.

Every entry is a **native** Part primitive with ordinary parameters, so a
placed shape is indistinguishable from one made in the Part workbench. Shapes
FreeCAD only offers as Python features (``Part::Tube``, for one) are left out
on purpose: opened without this addon, a Python feature goes silently frozen.

No FreeCADGui here; the shelf, the menu commands and the tests all read this.
"""
from dataclasses import dataclass, field

#: Tinkercad's default footprint, so shapes arrive at a size worth handling.
SIZE = 20.0


@dataclass(frozen=True)
class Shape:
    key: str                 # stable id: command names and icon files derive from it
    label: str               # what a child reads under the tile
    type_id: str             # the native FreeCAD type created
    params: dict = field(default_factory=dict)
    #: (axis, degrees) applied before resting on the ground. Part::Wedge builds
    #: along +Y; this stands it up so its apex points at the sky.
    rotation: tuple = None
    levels: frozenset = frozenset({2})
    tip: str = ""

    @property
    def command(self):
        return "Kids_" + self.key

    @property
    def icon(self):
        return self.key.lower() + ".svg"


_S = SIZE
_STAND_UP = ((1, 0, 0), 90)

SHAPES = (
    Shape("Box", "Box", "Part::Box",
          {"Length": _S, "Width": _S, "Height": _S}, tip="A box"),
    Shape("Cylinder", "Cylinder", "Part::Cylinder",
          {"Radius": _S / 2, "Height": _S}, tip="A round tower"),
    Shape("Ball", "Ball", "Part::Sphere",
          {"Radius": _S / 2}, tip="A ball"),
    Shape("Cone", "Cone", "Part::Cone",
          {"Radius1": _S / 2, "Radius2": 0, "Height": _S}, tip="A cone with a point"),
    Shape("Ring", "Ring", "Part::Torus",
          {"Radius1": _S / 2, "Radius2": _S / 8}, tip="A ring, like a doughnut"),
    Shape("Roof", "Roof", "Part::Wedge",
          {"Xmin": 0, "Xmax": _S, "Ymin": 0, "Ymax": _S * 0.75, "Zmin": 0, "Zmax": _S,
           "X2min": _S / 2, "X2max": _S / 2, "Z2min": 0, "Z2max": _S},
          rotation=_STAND_UP, tip="A roof shape with a sloping top"),
    Shape("Pyramid", "Pyramid", "Part::Wedge",
          {"Xmin": 0, "Xmax": _S, "Ymin": 0, "Ymax": _S, "Zmin": 0, "Zmax": _S,
           "X2min": _S / 2, "X2max": _S / 2, "Z2min": _S / 2, "Z2max": _S / 2},
          rotation=_STAND_UP, tip="A pyramid with a square bottom"),
    Shape("Prism", "Polygon Prism", "Part::Prism",
          {"Polygon": 6, "Circumradius": _S / 2, "Height": _S},
          tip="A tower with flat sides: 3 to 12 of them"),
    # A cone the other way up and cut short: a frustum. Any cone can become one
    # by changing its Top size, so this is a starting point, not a new type.
    Shape("Cup", "Cup", "Part::Cone",
          {"Radius1": _S * 0.375, "Radius2": _S / 2, "Height": _S},
          tip="A cup shape, wider at the top"),
    # Part::Ellipsoid: Radius1 runs up (z), Radius2 along x, Radius3 along y.
    Shape("Egg", "Egg", "Part::Ellipsoid",
          {"Radius1": _S * 0.6, "Radius2": _S * 0.4, "Radius3": _S * 0.4},
          tip="An egg, or any oval ball"),
)

BY_KEY = {s.key: s for s in SHAPES}

#: Every type a shelf can create. tiers treats these as kids-authored.
TYPE_IDS = tuple(sorted({s.type_id for s in SHAPES}))


def shapes_for_level(level):
    """The shelf contents for a level, in display order."""
    return [s for s in SHAPES if level in s.levels]
