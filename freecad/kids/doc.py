"""Document-level mode state.

A kids document is an ordinary FreeCAD document. The only thing recording that a
file was authored in kids mode is ``Document.Meta``, a built-in persistent string
dict that survives save and load with no addon code present and is inert in
regular mode.

This module is the only place that knows about modes.
"""

META_LEVEL = "KidsLevel"
META_MODE = "KidsMode"
META_VERSION = "KidsAppVersion"

APP_VERSION = "0.1.0"

#: level -> (mode name, target workbench it graduates into)
LEVELS = {
    1: ("blocks", "Part"),
    2: ("shapes", "Part"),
    3: ("draw-and-lift", "Sketcher"),
    4: ("build", "Assembly"),
}

DEFAULT_LEVEL = 2
#: The level drawing belongs to. Draw & Lift was level 3 of its own until
#: 2026-12-17; it is part of Shapes now (a level that only added one tile
#: was not worth a choice). Files stamped 3 still open, shown as Shapes.
DRAW_LEVEL = 2

#: The levels that ship, with the names a parent or teacher sees.
LEVEL_NAMES = {
    1: "Blocks",
    2: "Shapes",
    4: "Build",
}
#: The highest level kids mode shows.
TOP_LEVEL = max(LEVEL_NAMES)


def ceiling_choices():
    """The level-ceiling settings, in order: ``(value, text)``; 0 is no limit.

    Level 3 (Draw & Lift) is part of Shapes, so it is not offered.
    """
    return [(0, "No limit")] + [
        (level, "Level %d: %s" % (level, name)) for level, name in sorted(LEVEL_NAMES.items())]


def shipping(level, ceiling=None):
    """The level shown for ``level`` under ``ceiling``: the highest level that
    ships at or below both (3, Draw & Lift, shows as Shapes)."""
    if ceiling is not None:
        level = min(level, ceiling)
    below = [lv for lv in LEVEL_NAMES if lv <= level]
    return max(below) if below else min(LEVEL_NAMES)


def _meta(doc):
    # Meta is returned by value; always read-modify-write the whole dict.
    return dict(doc.Meta or {})


def level_of(doc):
    """The level a document was authored in, or None if it is a regular file."""
    raw = _meta(doc).get(META_LEVEL)
    if raw is None:
        return None
    try:
        level = int(raw)
    except (TypeError, ValueError):
        return None
    return level if level in LEVELS else None


def set_level(doc, level):
    """Stamp a document with its authoring level."""
    if level not in LEVELS:
        raise ValueError("unknown kids level: %r" % (level,))
    meta = _meta(doc)
    meta[META_LEVEL] = str(level)
    meta[META_MODE] = LEVELS[level][0]
    meta[META_VERSION] = APP_VERSION
    doc.Meta = meta
    return level


def clear_level(doc):
    """Remove kids stamping. The geometry is untouched and stays valid."""
    meta = _meta(doc)
    for key in (META_LEVEL, META_MODE, META_VERSION):
        meta.pop(key, None)
    doc.Meta = meta


def target_workbench(doc):
    """The standard workbench this document graduates into."""
    level = level_of(doc)
    return LEVELS[level][1] if level else None


def resolve_open_mode(doc, ceiling=None, prefer_kids=True):
    """Decide which interface to open a document in.

    ``ceiling`` caps the level a user may open, so a teacher can pin a class to
    level 2 without touching individual files. Returns ``(use_kids, level)``.
    """
    level = level_of(doc)

    if level is None:
        # A regular file. Kids mode can still open it - foreign solids compose
        # fine - but regular mode is the honest default.
        return (False, None)

    if not prefer_kids:
        return (False, level)

    return (True, shipping(level, ceiling))


#: What to do with the interface when a document is opened.
TO_KIDS = "kids"
TO_REGULAR = "regular"
STAY = None


def open_action(doc, in_kids, ceiling=None, prefer_kids=True, override=None):
    """Decide what opening ``doc`` does to the interface: ``(action, level)``.

    ``action`` is TO_KIDS (switch into kids mode at ``level``), TO_REGULAR
    (leave kids mode) or STAY (keep the current mode; in kids mode, show
    ``level``). ``override`` is an explicit **Open in kids mode** ("kids") or
    **Open in FreeCAD mode** ("regular") for this one document.

    A kids file opens in kids mode. Anything else keeps the current mode: a
    child in kids mode who opens a regular file composes with it there rather
    than being thrown out, and a regular user is never pulled into kids mode
    by a file that is not one.
    """
    if override == TO_KIDS:
        return (STAY if in_kids else TO_KIDS), shown_level(doc, ceiling)
    if override == TO_REGULAR:
        return (TO_REGULAR if in_kids else STAY), None
    use_kids, level = resolve_open_mode(doc, ceiling=ceiling, prefer_kids=prefer_kids)
    if use_kids:
        return (STAY if in_kids else TO_KIDS), level
    return STAY, (shown_level(doc, ceiling) if in_kids else None)


def shown_level(doc, ceiling=None, default=DEFAULT_LEVEL):
    """The level kids mode shows for a document. One not yet stamped (a new
    one, or a regular file) shows ``default``: the level last picked."""
    return shipping((level_of(doc) if doc is not None else None) or default, ceiling)


def stamp(doc, level=DEFAULT_LEVEL):
    """Stamp a document with the level it is being made at, unless it already
    has one: the first thing made in it decides. Returns its level."""
    if level_of(doc) is None:
        set_level(doc, level or DEFAULT_LEVEL)
    return level_of(doc)


def picker_levels(ceiling=None):
    """The levels a child can pick on the shelf: those that ship, up to the
    ceiling."""
    return [level for level in sorted(LEVEL_NAMES) if ceiling is None or level <= ceiling]
