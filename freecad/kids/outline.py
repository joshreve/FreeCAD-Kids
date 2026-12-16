"""Draw & Lift: a flat outline lifted into a solid.

What the file gets is what a FreeCAD user would build by hand:

- a ``Sketcher::SketchObject`` on the floor plane, one line per side, corners
  joined (Coincident) and pinned by a horizontal and vertical distance from
  the sketch origin (DistanceX / DistanceY), so it is **fully constrained**
  and every corner is a dimension a later user can edit in Sketcher;
- a ``Part::Extrusion`` of it straight up, as a solid.

Rules that keep it working with everything else in kids mode:

- The sketch's own Placement stays at the origin; the extrusion's Placement
  carries all moving and turning (it applies on top, like a group's). So
  Move, Turn, Align, Drop and Mirror treat a lifted shape like any other.
- Corners are stored from the outline's own corner (x, y >= 0), so the shape
  is built from its own origin like a Part::Box, and Resize can scale it the
  same way.

No FreeCADGui here.
"""
import FreeCAD
from freecad.kids import roles

#: How high a freshly drawn outline is lifted (mm).
LIFT = 10.0
#: Sides shorter than this count as a repeated point (mm).
MIN_SIDE = 0.5
#: Smaller than this is not a shape (mm²).
MIN_AREA = 1.0

SKETCH = "Sketcher::SketchObject"
EXTRUSION = "Part::Extrusion"


# -- the outline itself (plain (x, y) tuples, no FreeCAD) ----------------------

def _dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def area(points):
    """Signed area (positive when the corners go anticlockwise)."""
    n = len(points)
    return sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1]
               for i in range(n)) / 2.0


def _orient(a, b, c):
    v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return 0 if abs(v) < 1e-9 else (1 if v > 0 else -1)


def _on(a, b, p):
    return (min(a[0], b[0]) - 1e-9 <= p[0] <= max(a[0], b[0]) + 1e-9
            and min(a[1], b[1]) - 1e-9 <= p[1] <= max(a[1], b[1]) + 1e-9)


def crosses(a, b, c, d):
    """True if segment ab touches or crosses segment cd."""
    o1, o2, o3, o4 = _orient(a, b, c), _orient(a, b, d), _orient(c, d, a), _orient(c, d, b)
    if o1 != o2 and o3 != o4:
        return True
    return ((o1 == 0 and _on(a, b, c)) or (o2 == 0 and _on(a, b, d))
            or (o3 == 0 and _on(c, d, a)) or (o4 == 0 and _on(c, d, b)))


def tidy(points):
    """Drop repeated corners, and a last corner that repeats the first."""
    out = []
    for p in points:
        p = (float(p[0]), float(p[1]))
        if not out or _dist(out[-1], p) >= MIN_SIDE:
            out.append(p)
    while len(out) > 1 and _dist(out[0], out[-1]) < MIN_SIDE:
        out.pop()
    return out


def can_add(points, p):
    """None if p can be the next corner, else why not (words for a child)."""
    if points and _dist(points[-1], p) < MIN_SIDE:
        return "That corner is already there."
    if len(points) >= 2:
        a = points[-1]
        for i in range(len(points) - 2):          # not the side it starts from
            if crosses(points[i], points[i + 1], a, p):
                return "Lines can't cross."
    return None


def problem(points):
    """None if the corners make a good outline, else why not."""
    pts = tidy(points)
    if len(pts) < 3:
        return "An outline needs at least 3 corners."
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue                          # neighbours share a corner
            if crosses(a, b, pts[j], pts[(j + 1) % n]):
                return "Lines can't cross."
    if abs(area(pts)) < MIN_AREA:
        return "That outline is too thin."
    return None


# -- the sketch ---------------------------------------------------------------

def set_points(sketch, points):
    """Make the sketch exactly this outline: one line per side, fully
    constrained. Rebuilt from scratch, so any corner count works."""
    import Part
    import Sketcher

    V = FreeCAD.Vector
    pts = [(float(x), float(y)) for x, y in points]
    n = len(pts)
    sketch.deleteAllGeometry()        # constraints go with it
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)
    cons = [Sketcher.Constraint("Coincident", i, 2, (i + 1) % n, 1) for i in range(n)]
    for i, (x, y) in enumerate(pts):
        cons.append(Sketcher.Constraint("DistanceX", -1, 1, i, 1, x))
        cons.append(Sketcher.Constraint("DistanceY", -1, 1, i, 1, y))
    sketch.addConstraint(cons)


def points(sketch):
    """The outline's corners, in order, in the sketch's own frame."""
    return [(g.StartPoint.x, g.StartPoint.y) for g in sketch.Geometry]


def is_lifted(obj):
    base = getattr(obj, "Base", None)
    return obj.TypeId == EXTRUSION and base is not None and base.TypeId == SKETCH


def make(doc, world_points, height=LIFT, label="Drawing"):
    """Lift an outline drawn on the floor (world (x, y) corners) into a solid
    standing on the floor. Returns the extrusion. The caller owns the
    transaction. Raises ValueError (changing nothing) for a bad outline."""
    reason = problem(world_points)
    if reason:
        raise ValueError(reason)
    pts = tidy(world_points)
    if area(pts) < 0:
        pts.reverse()                             # anticlockwise, as Sketcher likes
    x0 = min(p[0] for p in pts)
    y0 = min(p[1] for p in pts)
    sketch = doc.addObject(SKETCH, "Outline")
    sketch.Label = label + " outline"
    set_points(sketch, [(x - x0, y - y0) for x, y in pts])
    lifted = doc.addObject(EXTRUSION, "Drawing")
    lifted.Label = label
    lifted.Base = sketch
    lifted.DirMode = "Normal"
    lifted.LengthFwd = height
    lifted.Solid = True
    lifted.Placement = FreeCAD.Placement(FreeCAD.Vector(x0, y0, 0), FreeCAD.Rotation())
    roles.ensure_role(lifted, roles.SOLID)
    doc.recompute()
    return lifted


def scale(lifted, axis, factor):
    """Stretch the outline along its own x or y about its own origin."""
    i = "xy".index(axis)
    pts = [list(p) for p in points(lifted.Base)]
    for p in pts:
        p[i] *= factor
    set_points(lifted.Base, pts)


def flip(lifted):
    """Mirror the outline across its own middle (x). Returns the middle x."""
    pts = points(lifted.Base)
    lo = min(p[0] for p in pts)
    hi = max(p[0] for p in pts)
    set_points(lifted.Base, [(lo + hi - x, y) for x, y in reversed(pts)])
    return (lo + hi) / 2.0
