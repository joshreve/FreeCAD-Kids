"""Classify every object in a document from kids mode's point of view.

Three tiers, covering any FreeCAD file:

``NATIVE``       kids mode authored it - full edit.
``FOREIGN``      a solid it did not author - compose with it, never reshape it.
``SCAFFOLDING``  origins, datums, body-owned sketches - hidden entirely.

Suppressing SCAFFOLDING is a hard requirement, not polish: one PartDesign body
drags in nine origin and datum objects, and that is most of what makes a real
file look terrifying to a child.
"""
from freecad.kids.catalog import TYPE_IDS as _SHELF_TYPES

NATIVE = "native"
FOREIGN = "foreign"
SCAFFOLDING = "scaffolding"

#: Primitives kids mode authors directly: whatever a shelf can create.
PRIMITIVES = _SHELF_TYPES

#: Boolean containers kids mode compiles groups into.
GROUPS = (
    "Part::MultiFuse",
    "Part::Cut",
)

#: A drawn outline lifted into a solid (freecad.kids.outline).
LIFTED = (
    "Part::Extrusion",
    "Part::Revolution",
)

NATIVE_TYPES = PRIMITIVES + GROUPS + LIFTED

#: Containers whose Shape is only the shapes inside them (level 4's assembly):
#: never a thing of their own, and never hiding what is inside.
CONTAINER_TYPES = (
    "Assembly::AssemblyObject",
    "Assembly::JointGroup",
)

#: Datum and origin furniture that must never reach a child's screen.
SCAFFOLDING_TYPES = (
    "App::Origin",
    "App::Plane",
    "App::Line",
    "App::Point",
    "App::OriginGroup",
    "PartDesign::CoordinateSystem",
    "PartDesign::Plane",
    "PartDesign::Line",
    "PartDesign::Point",
)


def _has_solid(obj):
    shape = getattr(obj, "Shape", None)
    try:
        return bool(shape) and len(shape.Solids) > 0
    except Exception:
        return False


def _is_body_owned_sketch(obj):
    """A sketch consumed by a feature is scaffolding; a loose one is not."""
    if not obj.isDerivedFrom("Sketcher::SketchObject"):
        return False
    return bool(getattr(obj, "InList", None))


def classify(obj):
    """Return the tier of a single document object."""
    type_id = obj.TypeId

    if type_id in SCAFFOLDING_TYPES or type_id in CONTAINER_TYPES or _is_body_owned_sketch(obj):
        return SCAFFOLDING

    # Origin furniture is sometimes typed loosely; catch it by provenance too.
    for parent in getattr(obj, "InList", []) or []:
        if parent.TypeId == "App::Origin":
            return SCAFFOLDING

    if type_id in NATIVE_TYPES:
        return NATIVE

    if _has_solid(obj):
        return FOREIGN

    # Sketches, drawings, analyses: nothing a child can act on.
    return SCAFFOLDING


def visible(doc):
    """Objects a child should see, outermost solids only.

    An object consumed by another solid-producing object is hidden, so a boolean
    shows as one thing rather than as its operands.
    """
    out = []
    for obj in doc.Objects:
        if classify(obj) == SCAFFOLDING:
            continue
        if any(_has_solid(p) and p.TypeId not in CONTAINER_TYPES
               for p in (getattr(obj, "InList", []) or [])):
            continue
        out.append(obj)
    return out


def editable(doc):
    """Objects a child can reshape, as opposed to merely compose with."""
    return [o for o in visible(doc) if classify(o) == NATIVE]


def summary(doc):
    """Tier counts. Used by tests and the diagnostics panel."""
    counts = {NATIVE: 0, FOREIGN: 0, SCAFFOLDING: 0}
    for obj in doc.Objects:
        counts[classify(obj)] += 1
    return counts
