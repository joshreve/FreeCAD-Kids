"""What each level's shelf offers.

Every entry is a **native** Part primitive with ordinary parameters, so a
placed shape is indistinguishable from one made in the Part workbench. Some
entries are ready-made **outlines** instead (A3c), and one is words
(freecad.kids.letters): a fully constrained sketch
lifted or spun (freecad.kids.outline), reshaped afterwards like any drawing. Shapes
FreeCAD only offers as Python features (``Part::Tube``, for one) are left out
on purpose: opened without this addon, a Python feature goes silently frozen.

No FreeCADGui here; the shelf, the menu commands and the tests all read this.
"""
import math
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
    #: The first level whose shelf shows it. Shelves are cumulative: every
    #: higher level keeps it.
    level: int = 2
    tip: str = ""
    #: A ready-made outline instead of params: corners (anticlockwise), and
    #: optionally "bulges", "rounds", "height" (lifted) or "gap" (spun), and
    #: "size": scale it so its bigger side across the floor is exactly that.
    outline: dict = None
    #: Words instead (freecad.kids.letters): "text", "size" (letter height),
    #: "height" (how high they are lifted).
    text: dict = None

    @property
    def command(self):
        return "Kids_" + self.key

    @property
    def icon(self):
        return self.key.lower() + ".svg"


_S = SIZE
_STAND_UP = ((1, 0, 0), 90)

def _star(points=5, outer=_S / 2, inner=_S / 5):
    corners = []
    for k in range(2 * points):
        r = outer if k % 2 == 0 else inner
        a = math.pi / 2 + k * math.pi / points
        corners.append((round(_S / 2 + r * math.cos(a), 6), round(_S / 2 + r * math.sin(a), 6)))
    return corners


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
    # Ready-made outlines (A3c). Each is a drawing: Outline moves its corners
    # and bends its sides, Spin and Lift work, Round rounds it.
    Shape("Star", "Star", "Part::Extrusion",
          outline={"corners": _star(), "height": _S / 4, "size": _S},
          tip="A star. Pull its points about with Outline"),
    Shape("Heart", "Heart", "Part::Extrusion",
          outline={"corners": [(_S / 2, 0), (_S, _S * 0.45), (_S / 2, _S * 0.7), (0, _S * 0.45)],
                   "bulges": [0, _S * 0.27, _S * 0.27, 0], "height": _S / 4, "size": _S},
          tip="A heart"),
    Shape("Arrow", "Arrow", "Part::Extrusion",
          outline={"corners": [(0, _S * 0.3), (_S * 0.6, _S * 0.3), (_S * 0.6, 0), (_S, _S / 2),
                               (_S * 0.6, _S), (_S * 0.6, _S * 0.7), (0, _S * 0.7)],
                   "height": _S / 4},
          tip="An arrow"),
    Shape("RoundedBox", "Rounded Box", "Part::Extrusion",
          outline={"corners": [(0, 0), (_S, 0), (_S, _S), (0, _S)], "rounds": [_S / 5] * 4,
                   "height": _S},
          tip="A box with round corners. Change how round in Resize"),
    Shape("Tube", "Tube", "Part::Revolution",
          outline={"corners": [(0, 0), (_S * 0.15, 0), (_S * 0.15, _S), (0, _S)],
                   "gap": _S * 0.35},
          tip="A tube, round with a hole through it. Change the hole with Gap"),
    Shape("Text", "Letters", "Part::Extrusion",
          text={"text": "ABC", "size": _S / 2, "height": _S * 0.15},
          tip="Letters and numbers. Type your own words in Resize"),
)

BY_KEY = {s.key: s for s in SHAPES}

#: Every type a shelf can create. tiers treats these as kids-authored.
TYPE_IDS = tuple(sorted({s.type_id for s in SHAPES}))


def shapes_for_level(level):
    """The shapes on a level's shelf, in display order."""
    return [s for s in SHAPES if s.level <= level]


#: The shelf's tools (not shapes), with the first level that shows each:
#: Blocks is level 1 on its own, Draw is what makes level 3 Draw & Lift.
TOOL_LEVELS = {"Draw": 3, "Blocks": 1}


def tools_for_level(level):
    """The tool tiles on a level's shelf, in display order."""
    return [name for name, first in TOOL_LEVELS.items() if first <= level]


#: The action bar's tools, with the first level that offers each, cumulative
#: like the shelf. Blocks (level 1) moves, colours, copies and drops what it
#: builds; Shapes (level 2) adds the rest of building with solids and holes;
#: Draw & Lift (level 3) adds changing an outline and spinning or lifting it.
ACTION_LEVELS = {
    "Move": 1, "Colour": 1, "Duplicate": 1, "Drop": 1,
    "Resize": 2, "Hole": 2, "Group": 2, "Ungroup": 2, "Align": 2, "Mirror": 2,
    "Outline": 3, "Spin": 3, "Lift": 3,
}


def actions_for_level(level):
    """The action bar tools a level offers."""
    return {name for name, first in ACTION_LEVELS.items() if first <= level}
