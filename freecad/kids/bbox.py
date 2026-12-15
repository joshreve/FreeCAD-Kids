"""A shape's bounding box, measured tightly enough to rest shapes on the floor.

Two FreeCAD boxes fall short:

- ``Shape.BoundBox`` is quick but padded on curves (a 25 mm ring reads 27)
  and lopsided on an ellipsoid (an egg at x = 0 reads -16 .. 8).
- ``Shape.optimalBoundingBox()`` with no arguments measures the display mesh
  once the shape has been drawn, and is then off by up to about 0.08 mm on a
  turned egg (measured on 26.3). Called as ``optimalBoundingBox(False)`` it
  ignores the mesh and is exact (to 1e-7 mm on 100 randomly turned eggs).

So: always ``optimalBoundingBox(False)``. The shape is measured in its own
frame and carried into the world axis by axis wherever the turn keeps a world
axis on one of the shape's own axes (quarter turns; z for a shape spun about
z), which is cheaper; other axes are measured in the world.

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


def local(shape):
    """Tight box in the shape's own frame (before its Placement)."""
    copy = shape.copy()
    copy.Placement = FreeCAD.Placement()
    return copy.optimalBoundingBox(False)     # False: not the display mesh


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
    world = shape.optimalBoundingBox(False) if None in picks else None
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
