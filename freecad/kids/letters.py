"""Letters and numbers: words lifted into a solid. GUI-free.

Draft's ShapeString is a Python feature, so a file using it goes frozen in a
FreeCAD without Draft's Python. Instead the letters are drawn once, by
FreeCAD's own font reader (``Part.makeWireString``), into an ordinary
sketch, and lifted like a drawing:

- a ``Sketcher::SketchObject`` holding each letter's lines and curves, every
  one held in place by Sketcher's **Block** constraint, so the sketch is
  fully constrained (what a person gets from Sketcher's own "Block" tool);
- a ``Part::Extrusion`` of it straight up.

What was typed, the letter size and the font file's name are kept as JSON on
the sketch (``KidsText``) so kids mode can write the words again in a new
size or with new letters. The file itself does not need the font: the
letters are in the sketch.

Rules shared with drawings (freecad.kids.outline): the sketch Placement stays
at the origin and the letters start at (0, 0); the extrusion carries the
Placement. Letters grow from their own corner, so making them bigger is a
plain scale about the origin.
"""
import glob
import json
import os

import FreeCAD

from freecad.kids import joints, roles

SKETCH = "Sketcher::SketchObject"
EXTRUSION = "Part::Extrusion"
PROP = "KidsText"

#: Letter size (mm, the size the font is drawn at) and lift for new words.
SIZE = 10.0
LIFT = 3.0
MIN_SIZE = 2.0
MAX_CHARS = 40

EMPTY = "Type some letters first."
TOO_LONG = "That's a lot of letters. Try fewer than %d." % MAX_CHARS
NO_FONT = "No font was found for letters."
NOTHING = "Those letters have no shape to make."

#: Fonts tried in order, by file name: bold and plain shapes print well.
FONT_NAMES = ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf",
              "DejaVuSans.ttf", "arial.ttf", "Arial.ttf")


def _font_dirs():
    here = os.path.dirname(os.path.abspath(__file__))
    dirs = [os.path.join(here, "resources", "fonts")]
    home = FreeCAD.getHomePath()
    # The FreeCAD bundle's own copy of DejaVu (matplotlib ships it).
    dirs += glob.glob(os.path.join(home, "bin", "Lib", "site-packages", "matplotlib",
                                   "mpl-data", "fonts", "ttf"))
    dirs += glob.glob(os.path.join(home, "lib", "python3*", "site-packages", "matplotlib",
                                   "mpl-data", "fonts", "ttf"))
    windir = os.environ.get("WINDIR")
    if windir:
        dirs.append(os.path.join(windir, "Fonts"))
    dirs += ["/Library/Fonts", "/System/Library/Fonts/Supplemental",
             "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/TTF",
             "/usr/share/fonts/dejavu", "/usr/share/fonts/truetype/liberation"]
    return dirs


def font_path(name=None):
    """A font file to draw letters with: ``name`` if it can be found, else the
    first of FONT_NAMES that can. None when there is no font at all."""
    names = ((name,) if name else ()) + FONT_NAMES
    dirs = _font_dirs()
    for n in names:
        for d in dirs:
            path = os.path.join(d, n)
            if os.path.isfile(path):
                return path
    return None


def problem(text):
    """Why these letters can't be made, or None."""
    if not text or not text.strip():
        return EMPTY
    if len(text) > MAX_CHARS:
        return TOO_LONG
    return None


# -- the sketch --------------------------------------------------------------------


def _curves(text, size, font):
    """Each letter's lines and curves, moved so the words start at (0, 0)."""
    import Part  # after FreeCAD, which sets up its path
    chars = Part.makeWireString(text, font, float(size), 0.0)
    edges = [e for ch in chars for wire in ch for e in wire.Edges]
    if not edges:
        raise ValueError(NOTHING)
    box = Part.Compound(edges).BoundBox
    shift = FreeCAD.Vector(-box.XMin, -box.YMin, 0)
    out = []
    for e in edges:
        if isinstance(e.Curve, Part.Line):
            a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
            if (a - b).Length < 1e-9:
                continue
            c = Part.LineSegment(a, b)
        else:
            c = e.Curve.copy()
            first, last = e.ParameterRange
            if hasattr(c, "segment") and (abs(first - c.FirstParameter) > 1e-12
                                          or abs(last - c.LastParameter) > 1e-12):
                c.segment(first, last)
        c.translate(shift)
        out.append(c)
    return out


def write(sketch, text, size, font_name=None):
    """Put the letters in the sketch, replacing what was there. Raises
    ValueError (changing nothing) when they can't be made."""
    reason = problem(text)
    if reason:
        raise ValueError(reason)
    font = font_path(font_name)
    if font is None:
        raise ValueError(NO_FONT)
    curves = _curves(text, max(MIN_SIZE, float(size)), font)
    import Sketcher
    sketch.deleteAllGeometry()
    first = sketch.GeometryCount
    sketch.addGeometry(curves, False)
    sketch.addConstraint([Sketcher.Constraint("Block", first + i) for i in range(len(curves))])
    if PROP not in sketch.PropertiesList:
        sketch.addProperty("App::PropertyString", PROP, "Kids", "The letters kids mode wrote")
        sketch.setEditorMode(PROP, 2)
    setattr(sketch, PROP, json.dumps({"text": text, "size": max(MIN_SIZE, float(size)),
                                      "font": os.path.basename(font)}))
    joints.after_redraw(sketch)       # joined letters stay joined


def sketch_of(obj):
    base = getattr(obj, "Base", None) if getattr(obj, "TypeId", None) == EXTRUSION else None
    return base if base is not None and base.TypeId == SKETCH else None


def spec(obj):
    """{"text", "size", "font"} for words kids mode made, else None. Trusted
    only while the sketch still holds exactly the curves kids mode wrote:
    after an edit in Sketcher, kids mode leaves the letters alone."""
    sk = sketch_of(obj)
    raw = getattr(sk, PROP, "") if sk is not None and PROP in sk.PropertiesList else ""
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    blocked = sum(1 for c in sk.Constraints if c.Type == "Block")
    if blocked != sk.GeometryCount or len(sk.Constraints) != blocked:
        return None
    return data


def is_text(obj):
    return spec(obj) is not None


def text_of(obj):
    data = spec(obj)
    return data["text"] if data else None


def size_of(obj):
    data = spec(obj)
    return float(data["size"]) if data else None


# -- making and changing words -------------------------------------------------------


def make(doc, text, size=SIZE, height=LIFT, name="Text"):
    """Words standing on the floor at the origin. Returns the extrusion; the
    caller owns the transaction. Raises ValueError (changing nothing)."""
    reason = problem(text)
    if reason:
        raise ValueError(reason)
    if font_path() is None:
        raise ValueError(NO_FONT)
    sketch = doc.addObject(SKETCH, name + "Letters")
    sketch.Label = text + " letters"
    try:
        write(sketch, text, size)
    except Exception:
        doc.removeObject(sketch.Name)
        raise
    lifted = doc.addObject(EXTRUSION, name)
    lifted.Label = text
    lifted.Base = sketch
    lifted.DirMode = "Normal"
    lifted.LengthFwd = height
    lifted.Solid = True
    roles.ensure_role(lifted, roles.SOLID)
    doc.recompute()
    return lifted


def set_text(obj, text):
    """New letters, same size and font. The Label follows the words while it
    still matches the old ones. Raises ValueError (changing nothing)."""
    data = spec(obj)
    if data is None:
        raise ValueError("These letters can't be changed here")
    write(sketch_of(obj), text, data["size"], data.get("font"))
    if obj.Label == data["text"]:
        obj.Label = text
    sketch_of(obj).Label = text + " letters"
    obj.Document.recompute()


def set_size(obj, size):
    """Draw the same letters at another size (they grow from their corner)."""
    data = spec(obj)
    if data is None:
        raise ValueError("These letters can't be changed here")
    write(sketch_of(obj), data["text"], size, data.get("font"))
    obj.Document.recompute()
