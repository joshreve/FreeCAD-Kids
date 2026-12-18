"""A shape's bounding box, measured tightly enough to rest shapes on the floor.

Two FreeCAD boxes fall short:

- ``Shape.BoundBox`` is quick but padded on curves (a 25 mm ring reads 27)
  and lopsided on an ellipsoid (an egg at x = 0 reads -16 .. 8).
- ``Shape.optimalBoundingBox()`` with no arguments measures the display mesh
  once the shape has been drawn, and is then off by up to about 0.08 mm on a
  turned egg (measured on 26.3). Called as ``optimalBoundingBox(False)`` it
  ignores the mesh, and is exact to about 1e-7 mm on planes, cylinders,
  cones, tori and extruded curves.
- But on a B-spline surface, such as an egg's, it can come up short and never
  long: an egg 13 mm long read 12.94, 13.3 read 13.24 (26.3, measured). So
  each such face's extremes are found again by sampling it and climbing to
  the highest point from the best sample (``_spline_extremes``), and the box
  takes in what that finds.

So: ``optimalBoundingBox(False)``, widened on B-spline faces. The shape is
measured in its own frame and carried into the world axis by axis wherever
the turn keeps a world axis on one of the shape's own axes (quarter turns; z
for a shape spun about z), which is cheaper; other axes are measured in the
world.

No FreeCADGui here.
"""
import FreeCAD


def _rows(rotation):
    m = rotation.toMatrix()
    return ((m.A11, m.A12, m.A13), (m.A21, m.A22, m.A23), (m.A31, m.A32, m.A33))


def _unit_axis(row):
    """(local axis index, sign) if this matrix row picks out one local axis."""
    for j, v in enumerate(row):
        if abs(abs(v) - 1.0) < 1e-9:
            return j, (1.0 if v > 0 else -1.0)
    return None


#: Samples a side when looking for a B-spline face's extremes.
SAMPLES = 16
#: Climbing stops when a step is this fraction of the face's parameter range.
SETTLE = 1e-9


def _natural(face):
    """True if the face is its whole surface: every edge a seam or a pole."""
    return all(edge.Degenerated or edge.isSeam(face) for edge in face.Edges)


def _spline_extremes(face):
    """((xmin, ymin, zmin), (xmax, ymax, zmax)) of a B-spline face."""
    u0, u1, v0, v1 = face.ParameterRange
    whole = _natural(face)

    def inside(u, v):
        return u0 <= u <= u1 and v0 <= v <= v1 and (whole or face.isPartOfDomain(u, v))

    samples = [(u, v, face.valueAt(u, v))
               for u in (u0 + (u1 - u0) * i / SAMPLES for i in range(SAMPLES + 1))
               for v in (v0 + (v1 - v0) * j / SAMPLES for j in range(SAMPLES + 1))]
    low, high = [], []
    for axis in range(3):
        for sign, out in ((1.0, high), (-1.0, low)):
            ranked = sorted(samples, key=lambda t, a=axis, s=sign: -s * t[2][a])
            start = next((t for t in ranked if whole or face.isPartOfDomain(t[0], t[1])), None)
            if start is None:
                continue
            u, v, point = start
            best = sign * point[axis]
            du, dv = (u1 - u0) / SAMPLES, (v1 - v0) / SAMPLES
            while du > (u1 - u0) * SETTLE or dv > (v1 - v0) * SETTLE:
                for a, b in ((du, 0.0), (-du, 0.0), (0.0, dv), (0.0, -dv)):
                    uu, vv = u + a, v + b
                    if not (u0 <= uu <= u1 and v0 <= vv <= v1):
                        continue
                    value = sign * face.valueAt(uu, vv)[axis]
                    if value > best and inside(uu, vv):
                        u, v, best = uu, vv, value
                        break
                else:
                    du, dv = du / 2, dv / 2
            out.append((axis, sign * best))
    return low, high


def _widened(shape, box):
    """``box`` taking in the true extremes of the shape's B-spline faces."""
    import Part
    for face in shape.Faces:
        if not isinstance(face.Surface, Part.BSplineSurface):
            continue
        low, high = _spline_extremes(face)
        for axis, value in low + high:
            point = [box.XMin, box.YMin, box.ZMin]
            point[axis] = value
            box.add(FreeCAD.Vector(*point))
    return box


def _optimal(shape):
    return _widened(shape, shape.optimalBoundingBox(False))   # False: not the display mesh


def local(shape):
    """Tight box in the shape's own frame (before its Placement)."""
    copy = shape.copy()
    copy.Placement = FreeCAD.Placement()
    return _optimal(copy)


def tight(shape):
    """Tight box in world coordinates.

    Each world axis the shape's turn leaves lined up with one of its own axes
    (z, for a shape only spun about z) is measured exactly in the shape's own
    frame. Only the others come from FreeCAD's tight box.
    """
    placement = shape.Placement
    rows = _rows(placement.Rotation)
    picks = [_unit_axis(r) for r in rows]
    box = local(shape)
    own = ((box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))
    world = _optimal(shape) if None in picks else None
    base = placement.Base
    ranges = []
    for i, pick in enumerate(picks):
        if pick is None:
            ranges.append(((world.XMin, world.XMax), (world.YMin, world.YMax),
                           (world.ZMin, world.ZMax))[i])
            continue
        j, sign = pick
        lo, hi = own[j]
        a, b = sign * lo + base[i], sign * hi + base[i]
        ranges.append((min(a, b), max(a, b)))
    (x0, x1), (y0, y1), (z0, z1) = ranges
    return FreeCAD.BoundBox(x0, y0, z0, x1, y1, z1)
