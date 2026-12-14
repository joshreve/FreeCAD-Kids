"""A shape's bounding box, measured tightly enough to rest shapes on the floor.

Two FreeCAD boxes fall short:

- ``Shape.BoundBox`` is quick but padded on curves (a 25 mm ring reads 27)
  and lopsided on an ellipsoid (an egg at x = 0 reads -16 .. 8).
- ``Shape.optimalBoundingBox()`` is tight in the shape's own frame, but on a
  moved or turned ellipsoid it can be off by about 0.07 mm (measured on 26.3).

So: measure in the shape's own frame, then carry the box into the world. When
the shape is square to the axes (every shelf shape, stood up or turned in
quarter turns) that is exact. At any other angle the corners of the turned box
would overstate a round shape, so fall back to FreeCAD's tight box.

No FreeCADGui here.
"""
import FreeCAD


def _square(rotation):
    """True when the rotation only swaps or flips the axes."""
    m = rotation.toMatrix()
    rows = ((m.A11, m.A12, m.A13), (m.A21, m.A22, m.A23), (m.A31, m.A32, m.A33))
    return all(abs(abs(v) - round(abs(v))) < 1e-9 for row in rows for v in row)


def local(shape):
    """Tight box in the shape's own frame (before its Placement)."""
    copy = shape.copy()
    copy.Placement = FreeCAD.Placement()
    return copy.optimalBoundingBox()


def tight(shape):
    """Tight box in world coordinates."""
    placement = shape.Placement
    if not _square(placement.Rotation):
        return shape.optimalBoundingBox()
    box = local(shape)
    world = FreeCAD.BoundBox()
    for x in (box.XMin, box.XMax):
        for y in (box.YMin, box.YMax):
            for z in (box.ZMin, box.ZMax):
                world.add(placement.multVec(FreeCAD.Vector(x, y, z)))
    return world
