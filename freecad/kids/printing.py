"""Export for printing: what you see is what prints, sized for the printer.

What prints is every visible, top-level solid: kids shapes and groups, and
foreign solids too. A hole on its own is a ghost and prints nothing: holes
cut only when grouped.

The print is centred on the bed and stood on it (its lowest point at z = 0).
If it is bigger than the bed, ``fit_scale`` says how much smaller it must be
to fit; the document itself never changes.

A joined toy (level 4) prints **apart**, as the pieces that move against each
other (``pieces``, ``arranged``): shapes stuck together (Stick) or touching
are one piece, but two parts of one toy never fuse just by touching (a wheel
on its axle). Each piece stands on the bed, a piece with no flat bottom laid
on its biggest flat face, in rows ``GAP`` apart. Shapes not joined to
anything stay as they are, one piece, so a model with no joints prints as
it stands.

Two formats:

- **3MF, one part per colour.** The colour you paint is the colour that
  prints: shapes are grouped by their palette colour and each colour becomes
  one named part, coloured in the file, all in place: one object made of
  the parts, so a slicer loads one model with a part per colour. Where two colours
  overlap, the shape made later wins (it is cut out of the earlier ones), so
  no space belongs to two parts. A slicer then needs only a filament picked
  per part. FreeCAD's own 3MF export writes no colour at all (measured on
  26.3), so this module writes the 3MF itself.
- **STL**, one fused solid, for printers and slicers that want it.

GUI-free: colours come in as a function (they live in the view), so this
runs headless in tests.
"""
import contextlib
import math
import os
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import quoteattr

import FreeCAD

from freecad.kids import colours, joints, reference, roles, tiers

#: A common bed (Prusa MK4, Bambu A1/P1, Ender 3 class), in mm: width, depth, height.
DEFAULT_BED = (220.0, 220.0, 250.0)
#: Mesh fineness in mm: smooth enough to print, small enough to slice quickly.
DEFLECTION = 0.05
ANGLE = 0.3   # radians

NOTHING = "There is nothing to print yet. Put a shape down first."

#: Room between pieces laid out apart, mm (scaled with the print).
GAP = 5.0
#: Shapes this close (mm) touch, and print as one piece.
TOUCH = 0.01


@dataclass
class PrintPart:
    name: str        # the colour's name, which a slicer shows
    rgb: tuple       # 0..1
    shape: object    # a Part.Shape, already placed on the bed


def printable(doc):
    """The objects that print: visible top-level solids, not holes nor size references."""
    out = []
    for obj in tiers.visible(doc):
        if roles.role_of(obj) == roles.HOLE or not getattr(obj, "Visibility", True):
            continue
        if reference.is_reference(obj):           # a banana for scale never prints
            continue
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull() or not shape.Solids:
            continue
        out.append(obj)
    return out


# -- pieces --------------------------------------------------------------------

def _touch(a, b):
    box = a.Shape.BoundBox
    box.enlarge(TOUCH)
    if not box.intersect(b.Shape.BoundBox):
        return False
    try:
        return a.Shape.distToShape(b.Shape)[0] <= TOUCH
    except Exception:
        return False


def pieces(objects):
    """The objects as pieces that print apart: lists, in document order.

    Shapes stuck (a Stick joint) or touching are one piece, except two parts
    of one toy, which only a Stick joint holds together: a hinged wheel
    touches its axle but turns on it. Shapes in no piece with a joined part
    stay together as one piece, as they stand.
    """
    index = {o.Name: i for i, o in enumerate(objects)}
    root = list(range(len(objects)))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    def union(i, k):
        root[find(i)] = find(k)

    toy = {}
    for o in objects:
        if joints.is_joined(o):
            toy[o.Name] = min(p.Name for p in joints.cluster(o))
    if not toy:
        return [list(objects)] if objects else []
    for j in joints.joints(objects[0].Document):
        a, b = joints.parts_of(j)
        if (j.JointType == "Fixed" and not getattr(j, "Suppressed", False)
                and a is not None and b is not None and a.Name in index and b.Name in index):
            union(index[a.Name], index[b.Name])
    for i, a in enumerate(objects):
        for k in range(i + 1, len(objects)):
            b = objects[k]
            if a.Name in toy and toy.get(b.Name) == toy[a.Name]:
                continue                      # one toy: only Stick holds it
            if _touch(a, b):
                union(i, k)
    groups = {}
    for i in range(len(objects)):
        groups.setdefault(find(i), []).append(objects[i])
    loose = [g for g in groups.values() if not any(o.Name in toy for o in g)]
    out = [g for g in groups.values() if any(o.Name in toy for o in g)]
    if loose:
        out.append(sorted((o for g in loose for o in g), key=lambda o: index[o.Name]))
    return sorted(out, key=lambda g: min(index[o.Name] for o in g))


def _outward(face):
    u, v = face.Surface.parameter(face.CenterOfMass)
    return face.normalAt(u, v)


def _flat_faces(shape):
    return [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomPlane"]


def lay_flat(shape):
    """The turn that lays a piece on the bed: none if it already stands on a
    flat face (or has none), else onto its biggest flat face."""
    flat = _flat_faces(shape)
    down = FreeCAD.Vector(0, 0, -1)
    bottom = shape.BoundBox.ZMin
    for f in flat:
        if _outward(f).isEqual(down, 1e-6) and abs(f.BoundBox.ZMax - bottom) < 1e-6:
            return FreeCAD.Rotation()
    if not flat:
        return FreeCAD.Rotation()
    most = max(f.Area for f in flat)
    big = [f for f in flat if f.Area >= most * 0.99]
    face = min(big, key=lambda f: _outward(f).z)        # the one facing most down
    return FreeCAD.Rotation(_outward(face), down)


def arranged(objects, bed=DEFAULT_BED):
    """Each object's shape where it prints, before centring and scaling:
    a list in the order of ``objects``. One piece stays exactly as it is."""
    import Part
    groups = pieces(objects)
    if len(groups) <= 1:
        return [o.Shape for o in objects]
    loose = [g for g in groups if not any(joints.is_joined(o) for o in g)]
    items = []
    for g in groups:
        shapes = [o.Shape.copy() for o in g]
        if g not in loose:
            turn = lay_flat(Part.makeCompound(shapes))
            if not turn.isIdentity():
                for s in shapes:
                    s.rotate(FreeCAD.Vector(), turn.Axis, math.degrees(turn.Angle))
        items.append((g, shapes, Part.makeCompound(shapes).BoundBox))
    # Rows across the bed, the deepest pieces first.
    order = sorted(items, key=lambda it: -it[2].YLength)
    x = y = row = 0.0
    placed = {}
    for g, shapes, box in order:
        if x > 0 and x + box.XLength > bed[0]:
            x, y, row = 0.0, y + row + GAP, 0.0
        shift = FreeCAD.Vector(x - box.XMin, y - box.YMin, -box.ZMin)
        for o, s in zip(g, shapes, strict=True):
            s.translate(shift)
            placed[o.Name] = s
        x += box.XLength + GAP
        row = max(row, box.YLength)
    return [placed[o.Name] for o in objects]


def apart(objects, bed=DEFAULT_BED):
    """How many separate things land on the bed when a joined toy prints
    apart; 0 when nothing is joined (it prints as it stands)."""
    if len(pieces(objects)) < 2:
        return 0
    return len(_fuse([s for p in arranged(objects, bed) for s in p.Solids]).Solids)


def _bounds(shapes):
    import Part
    return Part.makeCompound(shapes).BoundBox


def fit_scale(shapes, bed=DEFAULT_BED):
    """1.0 if the shapes fit the bed, else the scale (< 1) that makes them fit."""
    box = _bounds(shapes)
    size = (box.XLength, box.YLength, box.ZLength)
    worst = max(s / b for s, b in zip(size, bed, strict=True) if b > 0)
    return 1.0 if worst <= 1.0 else 1.0 / worst


def _on_bed(shapes, bed, scale):
    """Copies scaled about the print's own corner, centred on the bed, standing on it."""
    box = _bounds(shapes)
    corner = FreeCAD.Vector(box.XMin, box.YMin, box.ZMin)
    out = []
    for shape in shapes:
        copy = shape.copy()
        copy.translate(-corner)
        if scale != 1.0:
            copy.scale(scale)
        out.append(copy)
    size = FreeCAD.Vector(box.XLength, box.YLength, 0) * scale
    offset = FreeCAD.Vector(bed[0] / 2, bed[1] / 2, 0) - size * 0.5
    for copy in out:
        copy.translate(offset)
    return out


def _fuse(shapes):
    if len(shapes) == 1:
        return shapes[0]
    fused = shapes[0].fuse(shapes[1:])
    with contextlib.suppress(Exception):     # a tidier solid; the fuse alone is fine
        fused = fused.removeSplitter()
    return fused


def parts(objects, colour_of, bed=DEFAULT_BED, scale=1.0):
    """The print as one PrintPart per colour, placed on the bed.

    ``colour_of(obj)`` gives (r, g, b), 0..1. Colours are grouped by palette
    name, in the order they first appear among ``objects`` (document order);
    a later colour is cut out of every earlier one where they overlap.
    """
    if not objects:
        raise ValueError(NOTHING)
    placed = _on_bed(arranged(objects, bed), bed, scale)
    groups = {}
    for obj, shape in zip(objects, placed, strict=True):
        name = colours.name_of(colour_of(obj))
        groups.setdefault(name, []).extend(shape.Solids)
    rgb = dict(colours.PALETTE)
    names = list(groups)
    out = []
    for index, name in enumerate(names):
        shape = _fuse(groups[name])
        later = [s for other in names[index + 1:] for s in groups[other]]
        if later:
            shape = shape.cut(_fuse(later))
        if shape.Solids:
            out.append(PrintPart(name, rgb[name], shape))
    return out


def mesh_of(shape):
    import MeshPart
    return MeshPart.meshFromShape(Shape=shape, LinearDeflection=DEFLECTION,
                                  AngularDeflection=ANGLE, Relative=False)


def write_stl(path, objects, bed=DEFAULT_BED, scale=1.0):
    """One fused solid (a joined toy: its pieces, apart). Returns the path."""
    if not objects:
        raise ValueError(NOTHING)
    shape = _fuse([s for p in _on_bed(arranged(objects, bed), bed, scale) for s in p.Solids])
    mesh_of(shape).write(path)
    return path


def _hex(rgb):
    return "#%02X%02X%02XFF" % tuple(max(0, min(255, round(c * 255))) for c in rgb)


#: PrusaSlicer's own description of an object's parts: which triangles make
#: each part, its name, and the extruder (filament) it prints with.
PRUSA_CONFIG = "Metadata/Slic3r_PE_model.config"


def write_3mf(path, print_parts, title="Kids model"):
    """A 3MF: one object whose parts are the colours, each named and coloured.

    The object is one mesh: every part's triangles, each carrying its colour
    (``pid``/``p1``), and PrusaSlicer's config names the triangles of each part
    and gives it an extruder of its own. Measured: PrusaSlicer reads that as
    one object of a part per colour on extruders 1, 2, ... (it read an object
    made of components as separate objects), and OrcaSlicer reads the same
    parts from it.
    """
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
             ' <metadata name="Application">FreeCAD Kids</metadata>',
             ' <metadata name="Title">%s</metadata>' % _text(title),
             ' <resources>',
             '  <basematerials id="1">']
    for part in print_parts:
        lines.append('   <base name=%s displaycolor="%s" />'
                     % (quoteattr(part.name), _hex(part.rgb)))
    lines.append('  </basematerials>')
    vertices, triangles, ranges = [], [], []
    for index, part in enumerate(print_parts):
        points, facets = mesh_of(part.shape).Topology
        offset, first = len(vertices), len(triangles)
        vertices.extend(points)
        triangles.extend((a + offset, b + offset, c + offset, index) for a, b, c in facets)
        ranges.append((first, len(triangles) - 1))
    lines.append('  <object id="2" type="model" name=%s pid="1" pindex="0">' % quoteattr(title))
    lines.append('   <mesh>')
    lines.append('    <vertices>')
    lines.extend('     <vertex x="%.4f" y="%.4f" z="%.4f" />' % (p.x, p.y, p.z) for p in vertices)
    lines.append('    </vertices>')
    lines.append('    <triangles>')
    lines.extend('     <triangle v1="%d" v2="%d" v3="%d" pid="1" p1="%d" />' % t
                 for t in triangles)
    lines.append('    </triangles>')
    lines.append('   </mesh>')
    lines.append('  </object>')
    lines.append(' </resources>')
    lines.append(' <build>')
    lines.append('  <item objectid="2" />')
    lines.append(' </build>')
    lines.append('</model>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("3D/3dmodel.model", "\n".join(lines))
        z.writestr(PRUSA_CONFIG, _prusa_config(print_parts, ranges, title))
    return path


def _prusa_config(print_parts, ranges, title):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<config>',
             ' <object id="2" instances_count="1">',
             '  <metadata type="object" key="name" value=%s/>' % quoteattr(title)]
    for index, (part, (first, last)) in enumerate(zip(print_parts, ranges, strict=True)):
        lines += ['  <volume firstid="%d" lastid="%d">' % (first, last),
                  '   <metadata type="volume" key="name" value=%s/>' % quoteattr(part.name),
                  '   <metadata type="volume" key="volume_type" value="ModelPart"/>',
                  '   <metadata type="volume" key="extruder" value="%d"/>' % (index + 1),
                  '  </volume>']
    lines += [' </object>', '</config>']
    return "\n".join(lines)


def _text(value):
    return quoteattr(value)[1:-1]


_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />
 <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />
 <Default Extension="config" ContentType="text/xml" />
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Target="/3D/3dmodel.model" Id="rel0"
  Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" />
</Relationships>"""


def default_name(doc):
    """A file name from the document: its label, or "my model"."""
    label = (doc.Label or "").strip() if doc is not None else ""
    base = label if label and label != "Unnamed" else "my model"
    return "".join(c for c in base if c not in '<>:"/\\|?*').strip() or "my model"


def default_dir(doc):
    path = getattr(doc, "FileName", "") if doc is not None else ""
    if path and os.path.isdir(os.path.dirname(path)):
        return os.path.dirname(path)
    documents = os.path.join(os.path.expanduser("~"), "Documents")
    return documents if os.path.isdir(documents) else os.path.expanduser("~")
