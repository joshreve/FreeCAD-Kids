"""Solid / Hole duality, and the grouping that compiles it to real booleans.

Every shape is a solid or a hole. Grouping is the only boolean a child learns.
The result is an ordinary ``Part::MultiFuse`` / ``Part::Cut`` tree, so regular
FreeCAD sees nothing unusual.

``KidsRole`` is a hidden dynamic property on a standard object - never a custom
object type, and never a visible structural device.
"""

SOLID = "Solid"
HOLE = "Hole"
ROLE_PROP = "KidsRole"
_GROUP = "Kids"


def ensure_role(obj, role=SOLID):
    """Attach KidsRole to a standard object, idempotently."""
    if ROLE_PROP not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyEnumeration", ROLE_PROP, _GROUP,
            "Whether this shape adds material or removes it",
        )
        setattr(obj, ROLE_PROP, [SOLID, HOLE])
        # Hidden: structure belongs in the tree, not in a child-facing property.
        obj.setEditorMode(ROLE_PROP, 2)
    setattr(obj, ROLE_PROP, role)
    return obj


def role_of(obj):
    """A shape with no explicit role adds material."""
    return getattr(obj, ROLE_PROP, SOLID) if ROLE_PROP in obj.PropertiesList else SOLID


def group(doc, objects, name="KidsGroup"):
    """Compile a child's selection into a real boolean tree.

    Solids fuse; holes are then cut from the result. Returns the outermost
    object, or ``None`` if the selection cannot form a group.
    """
    solids = [o for o in objects if role_of(o) == SOLID]
    holes = [o for o in objects if role_of(o) == HOLE]

    if not solids:
        return None

    if len(solids) == 1:
        base = solids[0]
    else:
        base = doc.addObject("Part::MultiFuse", name + "Fuse")
        base.Shapes = solids

    if not holes:
        doc.recompute()
        return base

    if len(holes) == 1:
        tool = holes[0]
    else:
        tool = doc.addObject("Part::MultiFuse", name + "Holes")
        tool.Shapes = holes

    cut = doc.addObject("Part::Cut", name)
    cut.Base = base
    cut.Tool = tool
    doc.recompute()
    return cut


def ungroup(doc, obj):
    """Dissolve one grouping level, returning the objects it was built from."""
    if obj.TypeId == "Part::Cut":
        children = [c for c in (obj.Base, obj.Tool) if c is not None]
    elif obj.TypeId == "Part::MultiFuse":
        children = list(obj.Shapes)
    else:
        return [obj]

    # A group's Placement applies on top of its parts' (moving a group moves
    # only the group). Hand it down, or the parts jump back when it goes.
    if not obj.Placement.isIdentity():
        for child in children:
            child.Placement = obj.Placement.multiply(child.Placement)
    doc.removeObject(obj.Name)
    doc.recompute()
    return children
