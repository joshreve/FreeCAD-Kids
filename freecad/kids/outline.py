"""Draw & Lift: a flat outline made into a solid, by lifting it or spinning it.

An outline is corners, plus for each side how far it bulges (0 = straight;
a curved side is an arc) and for each corner how much it is rounded (0 =
sharp). What the file gets is what a FreeCAD user would build by hand:

- a ``Sketcher::SketchObject`` on the floor plane, **fully constrained**:
  sharp corners pinned by DistanceX / DistanceY from the sketch origin; a
  curved side is an arc with a Radius; a rounded corner is Sketcher's own
  fillet (tangent arc, Radius, and the corner kept as a construction point
  on both sides, pinned like a sharp one). Every number a later user may want
  is a dimension they can edit in Sketcher;
- either a ``Part::Extrusion`` of it straight up (**lifted**), or a
  ``Part::Revolution`` of it about the sketch's y axis, stood up (**spun**:
  vases, bowls, wheels, rings). The child draws the spin line; the outline
  is stored measured from it, so the line is the sketch's y axis.

The outline is also kept as JSON on the sketch (``KidsOutline``) so kids mode
can rebuild it exactly. It is trusted only while the sketch still matches it:
edit the sketch in Sketcher and kids mode stops reshaping the outline (it can
still move it) rather than undo the edit.

Rules that keep it working with everything else in kids mode:

- The sketch's own Placement stays at the origin; the solid's Placement
  carries all moving and turning (it applies on top, like a group's).
- Lifted: corners are stored from the outline's own corner (x, y >= 0), so
  it is built from its own origin like a Part::Box. Spun: x is measured from
  the spin axis (the outline's nearest point sits ``gap`` mm from it), y
  along it.

No FreeCADGui here.
"""
import json
import math
from dataclasses import dataclass, field

import FreeCAD

from freecad.kids import joints, roles

#: How high a freshly drawn outline is lifted (mm).
LIFT = 10.0
#: Sides shorter than this count as a repeated point (mm).
MIN_SIDE = 0.5
#: Smaller than this is not a shape (mm²).
MIN_AREA = 1.0
#: A rounded corner may use at most this share of each side it touches.
ROUND_SHARE = 0.49
#: Points per arc when checking an outline for crossings.
_ARC_STEPS = 12

SKETCH = "Sketcher::SketchObject"
EXTRUSION = "Part::Extrusion"
REVOLUTION = "Part::Revolution"
DRAWN = (EXTRUSION, REVOLUTION)
PROP = "KidsOutline"

#: A spun shape stands up: its spin axis (the sketch's y) points at the sky.
STAND_UP = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 90)


@dataclass
class Outline:
    corners: list                                   # [(x, y)], anticlockwise
    bulges: list = field(default_factory=list)      # per side i (corner i -> i+1), mm, + = outward
    rounds: list = field(default_factory=list)      # per corner, radius mm

    def __post_init__(self):
        n = len(self.corners)
        self.corners = [(float(x), float(y)) for x, y in self.corners]
        self.bulges = [float(b) for b in self.bulges] + [0.0] * (n - len(self.bulges))
        self.rounds = [max(0.0, float(r)) for r in self.rounds] + [0.0] * (n - len(self.rounds))
        self.bulges, self.rounds = self.bulges[:n], self.rounds[:n]

    def copy(self):
        return Outline(list(self.corners), list(self.bulges), list(self.rounds))

    def to_json(self):
        r = lambda v: round(v, 9)  # noqa: E731
        return json.dumps({"corners": [[r(x), r(y)] for x, y in self.corners],
                           "bulges": [r(b) for b in self.bulges],
                           "rounds": [r(v) for v in self.rounds]})

    @staticmethod
    def from_json(text):
        d = json.loads(text)
        return Outline([tuple(p) for p in d["corners"]], d.get("bulges", []), d.get("rounds", []))


# -- plain geometry on (x, y) tuples --------------------------------------------------

def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n) if n > 1e-12 else (0.0, 0.0)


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


def _simple(poly):
    """True if a closed polyline never touches itself (except neighbours)."""
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue
            if crosses(a, b, poly[j], poly[(j + 1) % n]):
                return False
    return True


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


# -- the pieces an outline is made of -------------------------------------------------

@dataclass
class _Line:
    a: tuple
    b: tuple


@dataclass
class _Arc:
    centre: tuple
    radius: float
    a: tuple          # where the outline enters the arc
    b: tuple          # where it leaves
    ccw: bool         # the outline runs anticlockwise round the centre from a to b
    fillet: bool      # a rounded corner (True) or a curved side (False)
    corner: int = -1  # for a fillet: which corner it rounds

    def points(self, steps=_ARC_STEPS):
        a0 = math.atan2(self.a[1] - self.centre[1], self.a[0] - self.centre[0])
        a1 = math.atan2(self.b[1] - self.centre[1], self.b[0] - self.centre[0])
        if self.ccw:
            while a1 <= a0:
                a1 += 2 * math.pi
        else:
            while a1 >= a0:
                a1 -= 2 * math.pi
        return [(self.centre[0] + self.radius * math.cos(a0 + (a1 - a0) * k / steps),
                 self.centre[1] + self.radius * math.sin(a0 + (a1 - a0) * k / steps))
                for k in range(steps)]


def _round_at(ol, i):
    """(t, r) for corner i: how far the rounding reaches along each side, and its
    radius, after fitting it in. (0, 0) for a sharp corner."""
    r = ol.rounds[i]
    n = len(ol.corners)
    if r <= 0 or ol.bulges[i] or ol.bulges[(i - 1) % n]:
        return 0.0, 0.0                       # only between two straight sides
    p, c, q = ol.corners[(i - 1) % n], ol.corners[i], ol.corners[(i + 1) % n]
    u1, u2 = _unit(_sub(p, c)), _unit(_sub(q, c))
    cos_phi = max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))
    phi = math.acos(cos_phi)
    if phi < 1e-3 or phi > math.pi - 1e-3:
        return 0.0, 0.0                       # no corner to round
    t = r / math.tan(phi / 2)
    t_max = ROUND_SHARE * min(_dist(p, c), _dist(q, c))
    if t > t_max:
        t = t_max
        r = t * math.tan(phi / 2)
    return t, r


def pieces(ol):
    """The lines and arcs of the outline, in order round it."""
    n = len(ol.corners)
    rounding = [_round_at(ol, i) for i in range(n)]
    # Where each corner's two sides end: the corner itself, or the fillet's ends.
    enter, leave = [], []
    for i in range(n):
        t, _ = rounding[i]
        c = ol.corners[i]
        if t > 0:
            u1 = _unit(_sub(ol.corners[(i - 1) % n], c))
            u2 = _unit(_sub(ol.corners[(i + 1) % n], c))
            enter.append((c[0] + u1[0] * t, c[1] + u1[1] * t))
            leave.append((c[0] + u2[0] * t, c[1] + u2[1] * t))
        else:
            enter.append(c)
            leave.append(c)
    out = []
    for i in range(n):
        t, r = rounding[i]
        if t > 0:
            c = ol.corners[i]
            u1 = _unit(_sub(ol.corners[(i - 1) % n], c))
            u2 = _unit(_sub(ol.corners[(i + 1) % n], c))
            bis = _unit((u1[0] + u2[0], u1[1] + u2[1]))
            phi = math.acos(max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1])))
            d = r / math.sin(phi / 2)
            centre = (c[0] + bis[0] * d, c[1] + bis[1] * d)
            d1, d2 = _sub(c, ol.corners[(i - 1) % n]), _sub(ol.corners[(i + 1) % n], c)
            left = d1[0] * d2[1] - d1[1] * d2[0] > 0
            out.append(_Arc(centre, r, enter[i], leave[i], left, True, i))
        a, b = leave[i], enter[(i + 1) % n]
        s = ol.bulges[i]
        if abs(s) < 1e-9:
            out.append(_Line(a, b))
            continue
        chord = _dist(a, b)
        d = _unit(_sub(b, a))
        right = (d[1], -d[0])                     # outward, for an anticlockwise outline
        radius = (chord * chord / 4 + s * s) / (2 * abs(s))
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        off = s - math.copysign(radius, s)
        centre = (mid[0] + right[0] * off, mid[1] + right[1] * off)
        out.append(_Arc(centre, radius, a, b, s > 0, False))
    return out


def polyline(ol):
    """The outline as points close together (arcs broken into short lines)."""
    pts = []
    for p in pieces(ol):
        pts.extend(p.points() if isinstance(p, _Arc) else [p.a])
    return pts


def outline_problem(ol):
    """None if this outline (with its curves and roundings) is good, else why."""
    reason = problem(ol.corners)
    if reason:
        return reason
    poly = polyline(ol)
    if not _simple(poly):
        return "Lines can't cross."
    if abs(area(poly)) < MIN_AREA:
        return "That outline is too thin."
    return None


def problem(points):
    """None if the corners make a good outline, else why not."""
    pts = tidy(points)
    if len(pts) < 3:
        return "An outline needs at least 3 corners."
    if not _simple(pts):
        return "Lines can't cross."
    if abs(area(pts)) < MIN_AREA:
        return "That outline is too thin."
    return None


# -- dragging a side (freecad.kids.outline_edit) -----------------------------------

def side_middle(ol, i):
    """The middle of side i on the real (maybe curved) outline."""
    n = len(ol.corners)
    a, b = ol.corners[i], ol.corners[(i + 1) % n]
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    s = ol.bulges[i]
    if not s:
        return mid
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    return (mid[0] + dy / length * s, mid[1] - dx / length * s)


def bulge_through(ol, i, at, step):
    """How far side i bulges to pass through ``at`` (outward +), snapped. Near
    the straight line it snaps straight."""
    n = len(ol.corners)
    a, b = ol.corners[i], ol.corners[(i + 1) % n]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    s = (at[0] - mid[0]) * dy / length - (at[1] - mid[1]) * dx / length
    snapped = round(s / step) * step if step else s
    return 0.0 if abs(snapped) < max(step, 0.5) * 0.5 else snapped


# -- the sketch ---------------------------------------------------------------------

def _ensure_prop(sketch):
    if PROP not in sketch.PropertiesList:
        sketch.addProperty("App::PropertyString", PROP, "Kids",
                           "The outline kids mode drew (corners, curves, roundings)")
        sketch.setEditorMode(PROP, 2)          # not shown in the property editor


def write(sketch, ol):
    """Make the sketch exactly this outline, fully constrained, and remember it."""
    import Part
    import Sketcher

    V = FreeCAD.Vector
    sketch.deleteAllGeometry()                 # constraints go with it
    parts = pieces(ol)
    ends = []                                  # (geometry index, point id) at a and at b
    radii = []
    for p in parts:
        if isinstance(p, _Line):
            g = sketch.addGeometry(Part.LineSegment(V(p.a[0], p.a[1], 0), V(p.b[0], p.b[1], 0)),
                                   False)
            ends.append(((g, 1), (g, 2)))
            continue
        # Sketcher arcs run anticlockwise: start where the outline enters if it
        # runs anticlockwise, else where it leaves.
        s, e = (p.a, p.b) if p.ccw else (p.b, p.a)
        a0 = math.atan2(s[1] - p.centre[1], s[0] - p.centre[0])
        a1 = math.atan2(e[1] - p.centre[1], e[0] - p.centre[0])
        while a1 <= a0:
            a1 += 2 * math.pi
        circle = Part.Circle(V(p.centre[0], p.centre[1], 0), V(0, 0, 1), p.radius)
        g = sketch.addGeometry(Part.ArcOfCircle(circle, a0, a1), False)
        ends.append(((g, 1), (g, 2)) if p.ccw else ((g, 2), (g, 1)))
        radii.append((g, p.radius))
    cons = []
    m = len(parts)
    for k in range(m):                         # join each piece to the next
        (ga, pa), (gb, pb) = ends[k][1], ends[(k + 1) % m][0]
        fillet = any(isinstance(parts[j], _Arc) and parts[j].fillet for j in (k, (k + 1) % m))
        cons.append(Sketcher.Constraint("Tangent" if fillet else "Coincident", ga, pa, gb, pb))
    for g, r in radii:
        cons.append(Sketcher.Constraint("Radius", g, r))
    n = len(ol.corners)
    fillet_at = {p.corner: k for k, p in enumerate(parts) if isinstance(p, _Arc) and p.fillet}
    for i, (x, y) in enumerate(ol.corners):
        if i in fillet_at:
            k = fillet_at[i]
            before, after = parts[(k - 1) % m], parts[(k + 1) % m]
            pt = sketch.addGeometry(Part.Point(V(x, y, 0)), True)    # construction
            cons.append(Sketcher.Constraint("PointOnObject", pt, 1,
                                            ends[(k - 1) % m][0][0]))
            cons.append(Sketcher.Constraint("PointOnObject", pt, 1,
                                            ends[(k + 1) % m][0][0]))
            assert isinstance(before, _Line) and isinstance(after, _Line)
            gi, pid = pt, 1
        else:
            # The piece that starts at this corner (after any fillet before it).
            k = _piece_starting_at(parts, ol, i, n)
            gi, pid = ends[k][0]
        cons.append(Sketcher.Constraint("DistanceX", -1, 1, gi, pid, x))
        cons.append(Sketcher.Constraint("DistanceY", -1, 1, gi, pid, y))
    sketch.addConstraint(cons)
    _ensure_prop(sketch)
    setattr(sketch, PROP, ol.to_json())
    joints.after_redraw(sketch)       # a joined drawing stays joined


def _piece_starting_at(parts, ol, i, n):
    """Index of the side piece that leaves sharp corner i."""
    k = 0
    for j in range(i):
        k += 2 if any(isinstance(p, _Arc) and p.fillet and p.corner == j for p in parts) else 1
    return k


def _matches(sketch, ol):
    """The sketch still is this outline (nobody reshaped it in Sketcher)."""
    try:
        edges = sketch.Shape.Edges
    except Exception:
        return False
    parts = pieces(ol)
    if len(edges) != len(parts):
        return False
    have = [v.Point for v in sketch.Shape.Vertexes]
    for p in parts:
        for q in (p.a, p.b):
            if min((math.hypot(h.x - q[0], h.y - q[1]) for h in have), default=1) > 1e-5:
                return False
    return True


def read(sketch):
    """The outline this sketch holds, or None if kids mode no longer knows it."""
    text = getattr(sketch, PROP, "") if PROP in sketch.PropertiesList else ""
    if text:
        try:
            ol = Outline.from_json(text)
        except (ValueError, KeyError, TypeError):
            return None
        return ol if _matches(sketch, ol) else None
    # A plain outline from before KidsOutline: straight lines only.
    geo = list(sketch.Geometry)
    if not geo or any(type(g).__name__ != "LineSegment" for g in geo):
        return None
    ol = Outline([(g.StartPoint.x, g.StartPoint.y) for g in geo])
    return ol if _matches(sketch, ol) else None


def set_points(sketch, points):
    """Straight sides through these corners (keeps nothing else)."""
    write(sketch, Outline(list(points)))


def points(sketch):
    """The outline's corners, in order, in the sketch's own frame."""
    ol = read(sketch)
    return list(ol.corners) if ol else []


# -- the solids ------------------------------------------------------------------------

def sketch_of(obj):
    """The outline sketch under a drawn solid, else None."""
    t = getattr(obj, "TypeId", None)
    base = getattr(obj, "Base", None) if t == EXTRUSION else (
        getattr(obj, "Source", None) if t == REVOLUTION else None)
    return base if base is not None and base.TypeId == SKETCH else None


def is_lifted(obj):
    return obj.TypeId == EXTRUSION and sketch_of(obj) is not None


def is_spun(obj):
    return obj.TypeId == REVOLUTION and sketch_of(obj) is not None


def is_drawn(obj):
    return sketch_of(obj) is not None


def editable(obj):
    """The outline of a drawn solid, if kids mode can still reshape it."""
    sk = sketch_of(obj)
    return read(sk) if sk is not None else None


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
    return make_from(doc, Outline(pts), height, label)


def make_from(doc, ol, height=LIFT, label="Drawing", name="Drawing"):
    """Lift an outline (anticlockwise, in world x, y on the floor), curves and
    roundings included. Returns the extrusion; the caller owns the transaction."""
    reason = outline_problem(ol)
    if reason:
        raise ValueError(reason)
    if area(ol.corners) < 0:
        raise ValueError("An outline must go anticlockwise")
    poly = polyline(ol)
    x0 = min(p[0] for p in poly)
    y0 = min(p[1] for p in poly)
    own = ol.copy()
    own.corners = [(x - x0, y - y0) for x, y in ol.corners]
    sketch = doc.addObject(SKETCH, "Outline" if name == "Drawing" else name + "Outline")
    sketch.Label = label + " outline"
    write(sketch, own)
    lifted = doc.addObject(EXTRUSION, name)
    lifted.Label = label
    _lift_settings(lifted, sketch, height)
    lifted.Placement = FreeCAD.Placement(FreeCAD.Vector(x0, y0, 0), FreeCAD.Rotation())
    roles.ensure_role(lifted, roles.SOLID)
    doc.recompute()
    return lifted


def make_spun(doc, world_points, a, b, label="Drawing"):
    """Spin an outline drawn on the floor round the spin line through the
    floor points a and b (world (x, y)). Returns the Part::Revolution. The
    caller owns the transaction. Raises ValueError (changing nothing) for a
    bad outline or a spin line through it."""
    reason = problem(world_points)
    if reason:
        raise ValueError(reason)
    pts = tidy(world_points)
    if area(pts) < 0:
        pts.reverse()
    reason = axis_problem(Outline(pts), a, b)
    if reason:
        raise ValueError(reason)
    lifted = make_from(doc, Outline(pts), LIFT, label)
    axis = tuple(own_point(lifted, FreeCAD.Vector(x, y, 0)) for x, y in (a, b))
    spun = spin(lifted, axis=axis)
    spun.Label = label
    return spun


def uniform(ol, factor):
    """The outline made bigger or smaller, every part alike (exact, curves too)."""
    return Outline([(x * factor, y * factor) for x, y in ol.corners],
                   [b * factor for b in ol.bulges], [r * factor for r in ol.rounds])


def preset(doc, spec, key, label):
    """A shelf's ready-made outline (catalog.Shape.outline): lifted, or spun
    when it has a gap. With a "size", it is scaled so its bigger side across
    the floor is exactly that. Returns the solid, on the floor near the origin."""
    from freecad.kids import bbox
    ol = Outline(spec["corners"], spec.get("bulges", []), spec.get("rounds", []))
    solid = make_from(doc, ol, spec.get("height", LIFT), label, key)
    if "size" in spec:
        box = bbox.local(solid.Shape)
        reshape(solid, uniform(editable(solid), spec["size"] / max(box.XLength, box.YLength)))
    if "gap" in spec:
        solid = spin(solid)
        solid.Label = label
        set_gap(solid, spec["gap"])
    return solid


def _lift_settings(lifted, sketch, height):
    lifted.Base = sketch
    lifted.DirMode = "Normal"
    lifted.LengthFwd = height
    lifted.Solid = True


def reshape(obj, ol):
    """Give a drawn solid a new outline (one the caller has checked). For a
    lifted shape the outline's own corner stays at its origin, for a spun one
    its distance from the spin axis is kept; the Placement makes up for any
    shift so the shape does not jump. The caller owns the transaction."""
    sk = sketch_of(obj)
    ol = ol.copy()
    if is_lifted(obj):
        poly = polyline(ol)
        x0 = min(p[0] for p in poly)
        y0 = min(p[1] for p in poly)
        old = polyline(read(sk)) if read(sk) else poly
        ox0 = min(p[0] for p in old)
        oy0 = min(p[1] for p in old)
        # Keep the new outline's own corner at the origin, measured on its real
        # (curved) edge, and move the solid so nothing jumps.
        ol.corners = [(x - x0, y - y0) for x, y in ol.corners]
        p = obj.Placement
        p.Base = p.Base + p.Rotation.multVec(FreeCAD.Vector(x0 - ox0, y0 - oy0, 0))
        write(sk, ol)
        obj.Placement = p
    else:
        write(sk, ol)
    obj.Document.recompute()


def scaled(ol, axis, factor):
    """The outline stretched along its own x or y about its origin. Curved sides
    keep their shape as best a circle can; roundings keep their radius."""
    i = "xy".index(axis)
    out = ol.copy()
    out.corners = [tuple(c * factor if k == i else c for k, c in enumerate(p)) for p in ol.corners]
    n = len(ol.corners)
    for s in range(n):
        if out.bulges[s]:
            a, b = ol.corners[s], ol.corners[(s + 1) % n]
            d = _unit(_sub(b, a))
            normal = (d[1], -d[0])
            stretch = math.hypot(normal[0] * (factor if i == 0 else 1.0),
                                 normal[1] * (factor if i == 1 else 1.0))
            out.bulges[s] = ol.bulges[s] * stretch
    return out


def scale(obj, axis, factor):
    """Stretch a drawn solid's outline along its own x or y about its origin."""
    ol = editable(obj)
    if ol is not None:
        write(sketch_of(obj), scaled(ol, axis, factor))


def flipped(ol):
    """The outline mirrored across its own middle (x), still anticlockwise."""
    poly = polyline(ol)
    lo = min(p[0] for p in poly)
    hi = max(p[0] for p in poly)
    n = len(ol.corners)
    corners = [(lo + hi - x, y) for x, y in reversed(ol.corners)]
    bulges = [ol.bulges[(n - 2 - k) % n] for k in range(n)]
    rounds = [ol.rounds[n - 1 - k] for k in range(n)]
    return Outline(corners, bulges, rounds), (lo + hi) / 2.0


def flip(obj):
    """Mirror a drawn solid's outline across its own middle. Returns the middle x."""
    ol = editable(obj)
    out, middle = flipped(ol)
    write(sketch_of(obj), out)
    return middle


def middle_x(obj):
    poly = polyline(editable(obj))
    return (min(p[0] for p in poly) + max(p[0] for p in poly)) / 2.0


# -- roundings, and spinning --------------------------------------------------------------

def get_round(obj):
    ol = editable(obj)
    return max(ol.rounds) if ol and ol.rounds else 0.0


def set_round(obj, radius):
    """Round every corner between two straight sides by ``radius`` mm (0 = sharp).
    Corners too small for it get as much as fits."""
    ol = editable(obj)
    if ol is None:
        return
    ol.rounds = [max(0.0, float(radius))] * len(ol.corners)
    reshape(obj, ol)


def gap(obj):
    """How far a spun outline's nearest point is from the spin axis."""
    ol = editable(obj)
    return min(p[0] for p in polyline(ol)) if ol else 0.0


def set_gap(obj, value):
    """Move a spun outline so its nearest point is ``value`` mm from the axis
    (0: it touches, a solid; more: a ring)."""
    ol = editable(obj)
    if ol is None:
        return
    shift = max(0.0, float(value)) - min(p[0] for p in polyline(ol))
    ol.corners = [(x + shift, y) for x, y in ol.corners]
    write(sketch_of(obj), ol)
    obj.Document.recompute()


def _replace(obj, new):
    """Swap a drawn solid for another made from the same outline: same label,
    role, colour and place in any group."""
    doc = obj.Document
    new.Label = obj.Label
    roles.ensure_role(new, roles.role_of(obj))
    for parent in list(obj.InList):
        for prop in ("Base", "Tool", "Shapes", "Source"):
            value = getattr(parent, prop, None)
            if value is obj:
                setattr(parent, prop, new)
            elif isinstance(value, list) and obj in value:
                setattr(parent, prop, [new if v is obj else v for v in value])
    name = obj.Name
    # The outline sketch is shared: unhook it before the old solid goes.
    if obj.TypeId == EXTRUSION:
        obj.Base = None
    else:
        obj.Source = None
    doc.removeObject(name)
    doc.recompute()
    return new


#: Shorter than this is not a spin line (mm).
MIN_AXIS = 1.0
#: A spin line may pass this far into the outline and still count as touching (mm).
_AXIS_TOL = 1e-6


def axis_problem(ol, a, b):
    """None if the outline can spin round the line through a and b (in the
    outline's frame), else why not. The line may run along a side or beside
    the outline, never through it: spinning it would turn the shape into itself."""
    if _dist(a, b) < MIN_AXIS:
        return "Click a second point further away to make the spin line."
    up = _unit(_sub(b, a))
    side = [(p[0] - a[0]) * up[1] - (p[1] - a[1]) * up[0] for p in polyline(ol)]
    if min(side) < -_AXIS_TOL and max(side) > _AXIS_TOL:
        return "The spin line can't go through the shape. Put it along a side or beside it."
    return None


def about_axis(ol, a, b):
    """The outline measured from the spin line through a and b: x is the
    distance from the line, y the distance along it from a to b. Still
    anticlockwise (a shape beside the line on its other side is mirrored over
    it, which spins into the same solid). Corners on the line land on x = 0."""
    up = _unit(_sub(b, a))
    across = (up[1], -up[0])
    def frame(p):
        d = _sub(p, a)
        return (d[0] * across[0] + d[1] * across[1], d[0] * up[0] + d[1] * up[1])
    out = Outline([frame(p) for p in ol.corners], list(ol.bulges), list(ol.rounds))
    if min(p[0] for p in polyline(out)) < -_AXIS_TOL:       # beside it on the other side
        out.corners = [(-x, y) for x, y in out.corners]
    return out if area(out.corners) > 0 else _reversed(out)


def own_point(obj, point):
    """A world point (FreeCAD.Vector) as (x, y) in a drawing's own frame: the
    frame its outline is stored in (the sketch sits at the solid's origin)."""
    p = obj.Placement.inverse().multVec(point)
    return (p.x, p.y)


def _reversed(ol):
    """The same outline walked the other way round (mirrored outlines need it)."""
    n = len(ol.corners)
    return Outline(list(reversed(ol.corners)),
                   [ol.bulges[(n - 2 - k) % n] for k in range(n)],
                   [ol.rounds[n - 1 - k] for k in range(n)])


def spin(obj, angle=360.0, axis=None):
    """Turn a lifted drawing into a spun one, standing up, centred where the
    drawing was and on the floor. ``axis`` is the spin line, two points (x, y)
    in the drawing's own frame (see own_point); without one the outline spins
    about its left edge (the shelf's ready-made rings). Returns the new
    Part::Revolution. The caller owns the transaction. Raises ValueError for
    a spin line through the outline."""
    from freecad.kids import bbox
    sk = sketch_of(obj)
    ol = editable(obj)
    if ol is None or not is_lifted(obj):
        raise ValueError("Only a lifted drawing can be spun")
    centre = bbox.tight(obj.Shape).Center
    if axis is None:
        x0 = min(p[0] for p in polyline(ol))
        axis = ((x0, 0.0), (x0, 1.0))
    reason = axis_problem(ol, *axis)
    if reason:
        raise ValueError(reason)
    ol = about_axis(ol, *axis)
    poly = polyline(ol)
    x0, y0 = min(p[0] for p in poly), min(p[1] for p in poly)
    dx = x0 if abs(x0) < _AXIS_TOL else 0.0      # touching: exactly on the axis
    ol.corners = [(x - dx, y - y0) for x, y in ol.corners]   # x: distance from the axis
    doc = obj.Document
    rev = doc.addObject(REVOLUTION, "Spun")
    write(sk, ol)
    rev.Source = sk
    rev.Base = FreeCAD.Vector(0, 0, 0)
    rev.Axis = FreeCAD.Vector(0, 1, 0)
    rev.Angle = angle
    rev.Solid = True
    rev.Placement = FreeCAD.Placement(FreeCAD.Vector(), STAND_UP)
    rev = _replace(obj, rev)
    _settle(rev, centre)
    return rev


def lift(obj, height=LIFT):
    """Turn a spun drawing back into a lifted one, lying where it stood.
    Returns the new Part::Extrusion. The caller owns the transaction."""
    from freecad.kids import bbox
    sk = sketch_of(obj)
    ol = editable(obj)
    if ol is None or not is_spun(obj):
        raise ValueError("Only a spun drawing can be lifted")
    centre = bbox.tight(obj.Shape).Center
    poly = polyline(ol)
    x0, y0 = min(p[0] for p in poly), min(p[1] for p in poly)
    ol.corners = [(x - x0, y - y0) for x, y in ol.corners]
    doc = obj.Document
    ext = doc.addObject(EXTRUSION, "Drawing")
    write(sk, ol)
    _lift_settings(ext, sk, height)
    ext = _replace(obj, ext)
    _settle(ext, centre)
    return ext


def _settle(obj, centre):
    """Centre the solid over (centre.x, centre.y), resting on the floor."""
    from freecad.kids import bbox
    obj.Document.recompute()
    box = bbox.tight(obj.Shape)
    p = obj.Placement
    p.Base = p.Base + FreeCAD.Vector(centre.x - box.Center.x, centre.y - box.Center.y, -box.ZMin)
    obj.Placement = p
    obj.Document.recompute()
