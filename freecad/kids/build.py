"""Building actions, shared by the action bar and the toolbar commands.

Hole, Group, Ungroup, Duplicate, Drop, Mirror, Align, Spin, Lift, Join and
Unjoin: each is
one undo step, keeps the view in step (a hole looks see-through, a copy keeps
its colour, parts come back into view when a group is split) and leaves the
result selected, so the action bar follows it. The document work itself is in
roles, placement, mirror, align, outline and joints (GUI-free).
"""
import contextlib

import FreeCAD
import FreeCADGui

from freecad.kids import align, joints, mirror, outline, placement, reference, roles

HOLE_TRANSPARENCY = 70      # percent: a hole is a ghost of a shape, never colour alone

_VIEW_PROPS = ("ShapeColor", "Transparency", "Visibility")


def show_role(obj):
    """Make a hole look see-through and a solid look solid."""
    vo = getattr(obj, "ViewObject", None)
    if vo is not None:
        vo.Transparency = HOLE_TRANSPARENCY if roles.role_of(obj) == roles.HOLE else 0


def _select(objects):
    selection = getattr(FreeCADGui, "Selection", None)    # none without a GUI (tests)
    if selection is None:
        return
    selection.clearSelection()
    for obj in objects:
        selection.addSelection(obj)


@contextlib.contextmanager
def _step(doc, name):
    doc.openTransaction(name)
    try:
        yield
    except Exception:
        doc.abortTransaction()
        doc.recompute()
        raise
    doc.commitTransaction()


def is_hole(obj):
    return roles.role_of(obj) == roles.HOLE


def set_hole(objects, hole):
    """Make every object a hole (True) or a solid (False)."""
    objects = reference.without(objects)
    if not objects:
        return
    doc = objects[0].Document
    with _step(doc, "Hole" if hole else "Solid"):
        for obj in objects:
            if hole and joints.is_joined(obj):
                joints.forget(obj)                # a hole is never joined
            roles.ensure_role(obj, roles.HOLE if hole else roles.SOLID)
            show_role(obj)
        doc.recompute()


def toggle_hole(objects):
    """Holes become solids; otherwise everything becomes a hole."""
    set_hole(objects, not all(is_hole(o) for o in objects))


def group(objects):
    """Join the shapes, cutting out the holes. Returns the group, or None."""
    objects = reference.without(objects)
    if len(objects) < 2:
        return None
    doc = objects[0].Document
    solids = [o for o in objects if not is_hole(o)]
    if not solids:
        FreeCAD.Console.PrintWarning("A group needs at least one solid shape.\n")
        return None
    with _step(doc, "Group"):
        for obj in objects:                       # a group is a new shape: join it anew
            if joints.is_joined(obj):
                joints.forget(obj)
        result = roles.group(doc, objects)
        result.Label = "Group"                    # FreeCAD numbers repeats: Group001
        vo = getattr(result, "ViewObject", None)
        first = getattr(solids[0], "ViewObject", None)
        if vo is not None and first is not None:
            vo.ShapeColor = first.ShapeColor      # the group takes its first solid's colour
            vo.Transparency = 0
        for obj in objects:                       # parts live on inside the group
            if getattr(obj, "ViewObject", None) is not None:
                obj.ViewObject.Visibility = False
    _select([result])
    return result


def can_ungroup(obj):
    from freecad.kids import tiers
    return obj.TypeId in tiers.GROUPS


def ungroup(objects):
    """Split groups back into their parts. Returns the parts."""
    groups = [o for o in objects if can_ungroup(o)]
    if not groups:
        return []
    doc = groups[0].Document
    parts = []
    with _step(doc, "Ungroup"):
        for g in groups:
            if joints.is_joined(g):
                joints.forget(g)
            for part in roles.ungroup(doc, g):
                if getattr(part, "ViewObject", None) is not None:
                    part.ViewObject.Visibility = True
                    show_role(part)
                parts.append(part)
        doc.recompute()
    _select(parts)
    return parts


def can_drop(objects):
    """True if any of the shapes is off the floor (above it or sunk into it).
    A joined shape is part of a toy: the toy's lowest point counts."""
    return any(not placement.on_floor_all(toy) for toy in joints.toys(objects))


def drop(objects):
    """Put each shape down on the floor, straight down (or up). One undo step,
    and none at all when everything is already on the floor. A joined shape
    takes its whole toy down with it."""
    lifted = [toy for toy in joints.toys(objects) if not placement.on_floor_all(toy)]
    if not lifted:
        return []
    with _step(lifted[0][0].Document, "Drop to floor"):
        for toy in lifted:
            placement.drop_all(toy)
    return [o for toy in lifted for o in toy]


#: The three flips, in the words the bar uses.
FLIPS = (
    ("x", "Flip left \u2194 right"),
    ("y", "Flip front \u2194 back"),
    ("z", "Flip upside down"),
)


_UNDO_FLIP = {"x": "Flip left-right", "y": "Flip front-back", "z": "Flip upside down"}


def can_mirror(objects):
    """Not for joined shapes: a mirrored part keeps its faces' names, so its
    joint would put it straight back (joints, "other tools")."""
    objects = reference.without(objects)
    return bool(objects) and all(mirror.can_mirror(o) and not joints.is_joined(o)
                                 for o in objects)


def flip(objects, axis):
    """Mirror the shapes as one arrangement about their middle. One undo step.
    The shapes keep their place and size; on the floor they stay on it."""
    objects = reference.without(objects)
    if not can_mirror(objects):
        FreeCAD.Console.PrintWarning("Kids: this shape cannot be flipped.\n")
        return False
    with _step(objects[0].Document, _UNDO_FLIP[axis]):
        mirror.mirror(objects, axis)
    return True


def line_up(objects, axis, where):
    """Line the shapes up (align.align) as one undo step, named for what
    happened ("Align left edges"). Nothing to do: no step."""
    objects = reference.without(objects)
    if len(objects) < 2 or align.lined_up(objects, axis, where):
        return []
    name = align.NAMES[axis][align.WHERE.index(where)].lower()
    if where == "mid" and axis != "z":      # "centres" both ways: say which
        name += " left-right" if axis == "x" else " front-back"
    doc = objects[0].Document
    with _step(doc, "Align " + name):
        before = joints.placements(objects)
        moved = align.align(objects, axis, where)
        joints.carry(doc, before)                 # joined shapes take their toy along
        doc.recompute()
        return moved


def can_spin(obj):
    return outline.is_lifted(obj) and outline.editable(obj) is not None


def can_lift(obj):
    return outline.is_spun(obj) and outline.editable(obj) is not None


def _remake(obj, name, change):
    """Swap a drawing for its spun or lifted twin, looking the same."""
    vo = getattr(obj, "ViewObject", None)
    looks = {p: getattr(vo, p) for p in _VIEW_PROPS if vo is not None and hasattr(vo, p)}
    with _step(obj.Document, name):
        if joints.is_joined(obj):                 # remade: a new shape, joined anew
            joints.forget(obj)
        new = change(obj)
        nvo = getattr(new, "ViewObject", None)
        if nvo is not None:
            for prop, value in looks.items():
                with contextlib.suppress(Exception):
                    setattr(nvo, prop, value)
    _select([new])
    return new


def spin(obj, axis=None):
    """Spin a lifted drawing round a spin line, standing up. ``axis``: two
    points in the drawing's own frame (outline.spin); without one, its left
    edge. A spin line through the outline changes nothing (returns None)."""
    if not can_spin(obj):
        return None
    if axis is not None and outline.axis_problem(outline.editable(obj), *axis):
        return None
    return _remake(obj, "Spin", lambda o: outline.spin(o, axis=axis))


def lift(obj):
    """Lay a spun drawing back down as a lifted one."""
    return _remake(obj, "Lift", outline.lift) if can_lift(obj) else None


def duplicate(objects):
    """Copy each shape (a group with all its parts) beside itself."""
    objects = reference.without(objects)
    if not objects:
        return []
    doc = objects[0].Document
    copies = []
    with _step(doc, "Duplicate"):
        for obj in objects:
            copy = placement.duplicate(doc, obj)
            for a, b in placement.pairs(obj, copy):
                va, vb = getattr(a, "ViewObject", None), getattr(b, "ViewObject", None)
                if va is None or vb is None:
                    continue
                for prop in _VIEW_PROPS:
                    with contextlib.suppress(Exception):
                        setattr(vb, prop, getattr(va, prop))
            copies.append(copy)
    _select(copies)
    return copies


def can_join(obj):
    """A shape that can be joined to another (level 4): solid, not a hole."""
    return (obj is not None and not reference.is_reference(obj)
            and not joints.is_assembly(obj) and joints.why_not(obj) is None)


def join(mover, mover_face, target, target_face, kind, direction=None):
    """Put ``mover`` (and what is joined to it) on ``target``, face to face,
    joined as ``kind`` (joints.KINDS). Raises joints.JoinError with a child's
    reason, and then nothing has changed. Returns the joint."""
    doc = target.Document
    with _step(doc, "Join"):
        joint = joints.join(target, target_face, mover, mover_face, kind, direction)
    _select([mover])
    return joint


def can_unjoin(objects):
    return any(joints.is_joined(o) for o in objects)


def unjoin(objects):
    """Take each shape off everything it is joined to. It stays where it is."""
    objects = [o for o in objects if joints.is_joined(o)]
    if not objects:
        return
    with _step(objects[0].Document, "Unjoin"):
        for obj in objects:
            joints.forget(obj)
    _select(objects)


def add_reference(doc=None, key=None):
    """Put a size reference beside the model, selected. One undo step."""
    doc = doc or FreeCAD.ActiveDocument or FreeCAD.newDocument()
    with _step(doc, "Add size reference"):
        obj = reference.make(doc, key)
    _select([obj])
    return obj


def switch_reference(obj, key):
    """Make a size reference another kind, where it stands. One undo step."""
    if not reference.is_reference(obj) or reference.kind_of(obj).key == key:
        return obj
    with _step(obj.Document, "Size reference: " + reference.BY_KEY[key].label):
        reference.set_kind(obj, key)
    _select([obj])
    return obj
