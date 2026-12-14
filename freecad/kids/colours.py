"""Colours a child can paint a shape with.

A shape's colour is its ordinary view colour, saved in the file like any
colour set in stock FreeCAD. Each colour has a name, shown as a tooltip, so a
choice never rests on colour alone.

Kept as named, distinct colours (not a full colour picker) because a later
"export for printing" can then give each colour its own part, one filament
each.
"""
PALETTE = (
    ("Red", (0.86, 0.15, 0.15)),
    ("Orange", (0.96, 0.50, 0.10)),
    ("Yellow", (0.98, 0.82, 0.10)),
    ("Green", (0.20, 0.70, 0.25)),
    ("Teal", (0.10, 0.65, 0.65)),
    ("Blue", (0.20, 0.45, 0.90)),
    ("Purple", (0.55, 0.30, 0.80)),
    ("Pink", (0.95, 0.45, 0.70)),
    ("Brown", (0.55, 0.35, 0.20)),
    ("White", (0.95, 0.95, 0.95)),
    ("Grey", (0.55, 0.55, 0.55)),
    ("Black", (0.12, 0.12, 0.12)),
)


def current(obj):
    """The shape's colour as (r, g, b), 0..1; grey if it has no view."""
    vo = getattr(obj, "ViewObject", None)
    if vo is None:
        return (0.8, 0.8, 0.8)
    return tuple(vo.ShapeColor[:3])


def apply(obj, rgb):
    """Paint the whole shape one colour (every face, as stock FreeCAD does)."""
    vo = getattr(obj, "ViewObject", None)
    if vo is not None:
        vo.ShapeColor = tuple(rgb)


def name_of(rgb):
    """The palette name closest to a colour."""
    return min(PALETTE, key=lambda e: sum((a - b) ** 2 for a, b in zip(e[1], rgb, strict=True)))[0]
