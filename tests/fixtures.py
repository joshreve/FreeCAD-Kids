"""Document fixtures built the way a real user would build them."""


def partdesign_bracket(doc, length=8.0):
    """A parent-made PartDesign part: Body + constrained Sketch + Pad.

    Nothing in here is a type kids mode knows. Creating it also drags in nine
    origin and datum objects, which is exactly the scaffolding kids mode must
    hide, so this doubles as the suppression fixture.
    """
    import Part
    import Sketcher

    import FreeCAD

    body = doc.addObject("PartDesign::Body", "Body")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    body.addObject(sketch)

    corners = [(0, 0), (40, 0), (40, 25), (0, 25)]
    for i in range(4):
        x1, y1 = corners[i]
        x2, y2 = corners[(i + 1) % 4]
        sketch.addGeometry(
            Part.LineSegment(FreeCAD.Vector(x1, y1, 0), FreeCAD.Vector(x2, y2, 0)),
            False,
        )
    for i in range(4):
        sketch.addConstraint(
            Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1)
        )

    pad = doc.addObject("PartDesign::Pad", "Pad")
    body.addObject(pad)
    pad.Profile = sketch
    pad.Length = length

    doc.recompute()
    return body, pad
