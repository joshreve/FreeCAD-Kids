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

    if ceiling is not None:
        level = min(level, ceiling)

    return (True, level)
