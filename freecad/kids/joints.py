"""Joining shapes, level 4 (Build): stock Assembly joints. GUI-free.

A child joins two shapes face to face: **Stick** (Fixed), **Hinge**
(Revolute), **Slide** (Slider) or **Ball**. What lands in the file is an
ordinary assembly, the tree a FreeCAD Assembly user builds by hand:

- one ``Assembly::AssemblyObject`` (named Assembly), made on the first join,
  so a file nobody joins anything in stays exactly as levels 1-3 write it;
- the joined shapes inside it as they are (FreeCAD's own Assembly tests put a
  ``Part::Box`` straight in an assembly: no Body or Part around each);
- a ``Joints`` group of stock joints, ``JointObject.Joint`` and
  ``JointObject.GroundedJoint`` proxies on ``App::FeaturePython``, named by
  their type (Fixed, Revolute, Slider, Ball).

Rules kept here, so the solver always has one answer:

- A **cluster** is the shapes joined to each other by any joints. Each has
  exactly one grounded shape: the solver keeps it still and fits the rest.
- Joining moves the second shape (and everything joined to it) to the first:
  its cluster's ground is dropped, the first's kept or made.
- A **piece** is the shapes stuck together by Fixed joints only: what prints
  as one solid (see printing).
- When the last joint goes, a kids-made assembly dissolves again: its shapes
  go back to the top of the document where they were, and the assembly, its
  origin and its joint group are deleted.

The kids-made assembly carries a hidden ``KidsAssembly`` property, like
``KidsRole``: a hand-made assembly is never dissolved.

Measured on 26.3.0 and 1.1.1 (see CONTEXT.md, A6): ``setJointConnectors``
places the second shape face to face; a Slider slides along the joint
frames' z axis, which is the face normal, so Slide turns both frames by the
same offset to put that axis in the face.
"""
import contextlib
import math

import FreeCAD as App

from freecad.kids import roles

STICK, HINGE, SLIDE, BALL = "Stick", "Hinge", "Slide", "Ball"
KINDS = (STICK, HINGE, SLIDE, BALL)
#: A child's word -> the stock joint type.
JOINT_TYPES = {STICK: "Fixed", HINGE: "Revolute", SLIDE: "Slider", BALL: "Ball"}
KIND_OF = {t: k for k, t in JOINT_TYPES.items()}

ASSEMBLY_TYPE = "Assembly::AssemblyObject"
JOINT_GROUP_TYPE = "Assembly::JointGroup"
KIDS_PROP = "KidsAssembly"
_GROUP = "Kids"


class JoinError(ValueError):
    """A join a child asked for that cannot be made; the text says why."""


def _joint_object():
    # Imported late: only a document that joins something needs the Assembly
    # workbench's Python, and importing it costs time at start-up.
    import JointObject
    return JointObject


# --- reading ----------------------------------------------------------------

def is_assembly(obj):
    return obj is not None and obj.TypeId == ASSEMBLY_TYPE


def is_ground(obj):
    """A stock GroundedJoint: holds one shape still."""
    return obj.TypeId == "App::FeaturePython" and "ObjectToGround" in obj.PropertiesList


def is_joint(obj):
    """A stock joint between two shapes (not a ground)."""
    return (obj.TypeId == "App::FeaturePython" and "JointType" in obj.PropertiesList
            and "Reference2" in obj.PropertiesList)


def assembly_of(obj):
    """The assembly a shape sits in, or None."""
    for parent in obj.InList:
        if is_assembly(parent) and obj in parent.Group:
            return parent
    return None


def is_kids_assembly(asm):
    return is_assembly(asm) and KIDS_PROP in asm.PropertiesList


def kids_assembly(doc):
    """The document's kids-made assembly, or None: every join uses the one."""
    for obj in doc.Objects:
        if is_kids_assembly(obj):
            return obj
    return None


def joint_group(asm):
    for obj in asm.Group:
        if obj.TypeId == JOINT_GROUP_TYPE:
            return obj
    return None


def _all(doc, test):
    return [o for o in doc.Objects if test(o)]


def joints(doc):
    """Every joint between two shapes in the document."""
    return _all(doc, is_joint)


def parts(asm):
    """The shapes in an assembly, outermost only: a group's operands sit in it
    too (adding a group pulls them in) but are not shapes of their own."""
    inside = [o for o in asm.Group if _solid(o)]
    return [o for o in inside if not any(p in inside for p in o.InList)]


def parts_of(joint):
    """The two shapes a joint connects (either may be None if it is broken)."""
    # Both 26.3 and 1.1.1 store a reference as (moving part, [element, ...]).
    out = []
    for ref in (joint.Reference1, joint.Reference2):
        out.append(ref[0] if ref and len(ref) == 2 else None)
    return tuple(out)


def kind_of(joint):
    """Stick, Hinge, Slide or Ball; None for a type kids mode does not make."""
    return KIND_OF.get(joint.JointType)


def joints_of(obj):
    """The joints touching a shape."""
    return [j for j in joints(obj.Document) if obj in parts_of(j)]


def grounds_of(obj):
    return [g for g in _all(obj.Document, is_ground) if g.ObjectToGround == obj]


def is_joined(obj):
    return bool(joints_of(obj))


def _connected(obj, keep):
    seen, todo = {obj.Name: obj}, [obj]
    every = [j for j in joints(obj.Document) if not getattr(j, "Suppressed", False) and keep(j)]
    while todo:
        here = todo.pop()
        for j in every:
            a, b = parts_of(j)
            if here in (a, b):
                for other in (a, b):
                    if other is not None and other.Name not in seen:
                        seen[other.Name] = other
                        todo.append(other)
    return list(seen.values())


def cluster(obj):
    """The shapes joined to this one by any joints, itself included."""
    return _connected(obj, lambda j: True)


def piece(obj):
    """The shapes stuck to this one (Fixed joints only): one solid to print."""
    return _connected(obj, lambda j: j.JointType == "Fixed")


# --- checking ---------------------------------------------------------------

def _solid(obj):
    try:
        return bool(obj.Shape.Solids)
    except Exception:
        return False


def why_not(obj):
    """Why this one shape cannot be joined to anything, or None."""
    if not _solid(obj):
        return "Only solid shapes can be joined."
    if roles.role_of(obj) == roles.HOLE:
        return "A hole can't be joined. Make it solid first."
    return None


def problem(a, b, kind=STICK):
    """Why ``a`` and ``b`` cannot be joined, in a child's words, or None."""
    if kind not in KINDS:
        return "That is not a way to join shapes."
    if a is None or b is None or a == b:
        return "Pick two different shapes."
    why = why_not(a) or why_not(b)
    if why:
        return why
    if b in cluster(a):
        return "These are already joined."
    asm_a, asm_b = assembly_of(a), assembly_of(b)
    if asm_a is not None and asm_b is not None and asm_a != asm_b:
        return "These are in two different assemblies."
    return None


# --- changing ---------------------------------------------------------------

def _make_assembly(doc):
    asm = doc.addObject(ASSEMBLY_TYPE, "Assembly")
    asm.addProperty("App::PropertyBool", KIDS_PROP, _GROUP,
                    "Made by kids mode: dissolves when nothing in it is joined")
    setattr(asm, KIDS_PROP, True)
    asm.setEditorMode(KIDS_PROP, 2)
    asm.newObject(JOINT_GROUP_TYPE, "Joints")
    return asm


def dress(doc):
    """With a GUI, give joints and grounds the stock view providers, as the
    Assembly workbench's own commands do: its markers (a padlock on what
    stays still, a joint's frame) and its editing, in kids mode and out.
    Without a GUI (or for objects already dressed) nothing changes."""
    if not App.GuiUp:
        return
    jo = _joint_object()
    for obj in doc.Objects:
        vo = getattr(obj, "ViewObject", None)
        # A file saved without a GUI brings its joints back with a Proxy of 0.
        if vo is None or callable(getattr(getattr(vo, "Proxy", None), "attach", None)):
            continue
        if is_joint(obj):
            jo.ViewProviderJoint(vo)
        elif is_ground(obj):
            jo.ViewProviderGroundedJoint(vo)
        else:
            continue
        # Replacing a Proxy of 0, FreeCAD 1.1 does not attach the new one
        # (26.3 does): attach it, or its markers are missing and it errors.
        if not hasattr(vo.Proxy, "app_obj"):
            vo.Proxy.attach(vo)


def _ground(obj, asm):
    group = joint_group(asm)
    g = group.newObject("App::FeaturePython", "GroundedJoint")
    _joint_object().GroundedJoint(g, obj)
    return g


def _slide_offset(joint, a, direction):
    """The offset that turns the slide axis from the face normal into the face,
    pointing along ``direction`` (a world vector) as near as the face allows."""
    frame = a.getGlobalPlacement().multiply(joint.Placement1)
    local = frame.Rotation.inverted().multVec(App.Vector(*direction))
    angle = math.degrees(math.atan2(local.y, local.x))
    turn = App.Rotation(App.Vector(0, 0, 1), angle).multiply(App.Rotation(App.Vector(0, 1, 0), 90))
    return App.Placement(App.Vector(), turn)


_FLIP = App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), 180))


def _outward(obj, name):
    """A flat face's outward normal in the world, or None for a curved face."""
    try:
        face = obj.Shape.getElement(name)
    except Exception:
        return None
    if face.Surface.TypeId != "Part::GeomPlane":
        return None
    u, v = face.Surface.parameter(face.CenterOfMass)
    return face.normalAt(u, v)


def join(a, face_a, b, face_b, kind=STICK, direction=None):
    """Join ``b`` to ``a``, face to face, and return the joint.

    ``b`` (with everything already joined to it) moves to ``a``. ``direction``
    is the way a Slide slides, a world vector along ``a``'s face; without one
    it slides along the face's own x. Raises ``JoinError`` with a child's
    reason when it cannot be done; the caller's transaction then undoes any
    half-made change.
    """
    why = problem(a, b, kind)
    if why:
        raise JoinError(why)
    doc = a.Document
    asm = assembly_of(a) or assembly_of(b) or kids_assembly(doc) or _make_assembly(doc)
    for obj in (a, b):
        if assembly_of(obj) is None:
            asm.addObject(obj)

    # One ground per cluster: b's cluster gives its up, a's keeps or gets one.
    moving = cluster(b)
    for part in moving:
        for g in grounds_of(part):
            doc.removeObject(g.Name)
    if not any(grounds_of(part) for part in cluster(a)):
        _ground(a, asm)

    jo = _joint_object()
    joint = joint_group(asm).newObject("App::FeaturePython", JOINT_TYPES[kind])
    jo.Joint(joint, jo.JointTypes.index(JOINT_TYPES[kind]))
    joint.Proxy.setJointConnectors(joint, [[a, [face_a, face_a]], [b, [face_b, face_b]]])
    offset = App.Placement()
    if kind == SLIDE:
        offset = _slide_offset(joint, a, direction or a.getGlobalPlacement().Rotation.multVec(
            App.Vector(1, 0, 0)))
        joint.Offset1 = offset
        joint.Offset2 = offset
    if asm.solve() != 0:
        raise JoinError("They won't fit together that way.")
    # The solver lines the faces' own frames up, and a flat face's frame can
    # point either way: two faces facing the same way would put b inside a.
    # The faces a child picks always touch, so turn b's frame round.
    na, nb = _outward(a, face_a), _outward(b, face_b)
    if na is not None and nb is not None and na.dot(nb) > 0:
        # Turned over by hand first: starting half a turn away, the solver is
        # at a dead point and leaves it where it is.
        frame = a.getGlobalPlacement().multiply(joint.Placement1)
        across = frame.Rotation.multVec(App.Vector(1, 0, 0))
        over = App.Placement(App.Vector(), App.Rotation(across, 180), frame.Base)
        for part in moving:
            part.Placement = over.multiply(part.Placement)
        joint.Offset2 = _FLIP.multiply(offset)
        if asm.solve() != 0:
            raise JoinError("They won't fit together that way.")
    dress(doc)
    doc.recompute()
    return joint


def _members(asm, obj):
    """``obj`` and what it is built from, as far as they sit in ``asm``."""
    out = [obj]
    for dep in obj.OutListRecursive:
        if dep in asm.Group and not is_joint(dep) and not is_ground(dep):
            out.append(dep)
    return out


def _tidy(asm):
    """After joints went: a ground per cluster, lone shapes out, dissolve if empty."""
    doc = asm.Document
    shapes = parts(asm)
    done = set()
    for obj in shapes:
        if obj.Name in done:
            continue
        group = cluster(obj)
        done.update(o.Name for o in group)
        grounds = [g for part in group for g in grounds_of(part)]
        if len(group) > 1:
            for extra in grounds[1:]:
                doc.removeObject(extra.Name)
            if not grounds:
                _ground(group[0], asm)
        else:
            for g in grounds:
                doc.removeObject(g.Name)
    if not is_kids_assembly(asm):
        return
    if any(is_joint(o) for o in joint_group(asm).Group):
        # Lone shapes still leave a kids assembly: they are plain shapes again.
        for obj in shapes:
            if len(cluster(obj)) == 1:
                for m in _members(asm, obj):
                    asm.removeObject(m)
        return
    _dissolve(asm)


def _dissolve(asm):
    doc = asm.Document
    group = joint_group(asm)
    keep = [o for o in asm.Group if o != group and not is_ground(o) and not is_joint(o)
            and o.TypeId != "App::Origin"]
    for o in keep:
        asm.removeObject(o)
    for g in list(group.Group) if group else []:
        doc.removeObject(g.Name)
    # Names, not objects: removing the assembly may take its origin with it.
    origin = getattr(asm, "Origin", None)
    names = [group.Name] if group else []
    if origin is not None:
        names += [f.Name for f in origin.OriginFeatures] + [origin.Name]
    doc.removeObject(asm.Name)
    for name in names:
        if doc.getObject(name) is not None:
            doc.removeObject(name)
    doc.recompute()


def unjoin(joint):
    """Take one joint away; what it held stays where it is."""
    asm = assembly_of(parts_of(joint)[0] or parts_of(joint)[1]) if any(parts_of(joint)) else None
    doc = joint.Document
    doc.removeObject(joint.Name)
    if asm is not None:
        name = asm.Name            # _tidy may dissolve it
        _tidy(asm)
        if doc.getObject(name) is not None:
            asm.solve()
    dress(doc)
    doc.recompute()


def forget(obj):
    """Take away every joint (and ground) of a shape, before it is deleted,
    made a hole or grouped. Returns how many joints went."""
    asm = assembly_of(obj)
    gone = joints_of(obj)
    doc = obj.Document
    for j in gone:
        doc.removeObject(j.Name)
    for g in grounds_of(obj):
        doc.removeObject(g.Name)
    if asm is not None:
        name = asm.Name            # _tidy may dissolve it
        _tidy(asm)
        if doc.getObject(name) is not None:
            asm.solve()
    dress(doc)
    doc.recompute()
    return len(gone)


# --- moving -----------------------------------------------------------------
#
# A child drags a joined part and it moves the way its joint lets it: a hinged
# part turns round the hinge, a sliding one slides along its line, a ball one
# tilts about the ball's centre. What moves is everything on the far side of
# that joint from the grounded part (a wheel and the hubcap stuck to it);
# a stuck part (only Stick joints back to the ground) moves the joint nearer
# the ground that can (dragging a door handle turns the door).

def ground_of(obj):
    """The grounded part of a shape's cluster, or None."""
    for part in cluster(obj):
        if grounds_of(part):
            return part
    return None


def _live(doc):
    return [j for j in joints(doc) if not getattr(j, "Suppressed", False)]


def _tree(root):
    """name -> (joint, parent part), walking out from ``root`` (breadth first)."""
    every = _live(root.Document)
    parent, todo = {root.Name: (None, None)}, [root]
    while todo:
        here = todo.pop(0)
        for j in every:
            a, b = parts_of(j)
            if here not in (a, b):
                continue
            other = b if here == a else a
            if other is not None and other.Name not in parent:
                parent[other.Name] = (j, here)
                todo.append(other)
    return parent


def _side(start, cut):
    """The shapes joined to ``start`` without crossing the joint ``cut``."""
    return _connected(start, lambda j: j != cut)


class Drive:
    """How a dragged part moves: ``joint`` turns, slides or tilts ``parts``
    (the moving side) against ``anchor`` (the side that stays)."""

    def __init__(self, joint, anchor, mover):
        self.joint = joint
        self.anchor = anchor
        self.mover = mover
        self.kind = kind_of(joint)
        self.parts = _side(mover, joint)

    def frame(self):
        """The joint's frame in the world, on the side that stays: a hinge
        turns about its z axis, a slide runs along it, a ball's centre is its
        origin. Each Placement already includes its Offset."""
        a, _b = parts_of(self.joint)
        plc = self.joint.Placement1 if self.anchor == a else self.joint.Placement2
        return self.anchor.getGlobalPlacement().multiply(plc)

    def axis(self):
        f = self.frame()
        return f.Base, f.Rotation.multVec(App.Vector(0, 0, 1))

    def moving_frame(self):
        """The joint's frame on the moving side, in the world."""
        a, _b = parts_of(self.joint)
        plc = self.joint.Placement2 if self.anchor == a else self.joint.Placement1
        return self.mover.getGlobalPlacement().multiply(plc)

    def position(self):
        """How far it has turned (Hinge, degrees, -180 to 180) or slid (Slide,
        mm) from where it was joined: the two frames meet there. None for a
        Ball, which turns three ways."""
        rel = self.frame().inverse().multiply(self.moving_frame())
        if self.kind == HINGE:
            x = rel.Rotation.multVec(App.Vector(1, 0, 0))
            return _tidy_angle(math.degrees(math.atan2(x.y, x.x)))
        if self.kind == SLIDE:
            return rel.Base.z
        return None


def _tidy_angle(degrees):
    """-180 < degrees <= 180, and no -0."""
    d = math.fmod(degrees, 360.0)
    if d <= -180.0:
        d += 360.0
    elif d > 180.0:
        d -= 360.0
    return d + 0.0


def set_position(d, value):
    """Turn or slide ``d`` (a Hinge or Slide Drive) to ``value`` (see
    ``Drive.position``). False if it cannot get there (it stays put). The
    caller owns the transaction."""
    now = d.position()
    if now is None:
        return False
    m = Motion(d)
    if d.kind == HINGE:
        return m.turn(_tidy_angle(value - now))
    return m.slide(value - now)


def drive(obj):
    """The Drive a drag on ``obj`` moves, or None: it is not joined, it is
    stuck all the way to the ground, or it is the grounded part."""
    root = ground_of(obj)
    if root is None or root == obj:
        return None
    tree = _tree(root)
    here = obj
    while here is not None and here.Name in tree:
        joint, up = tree[here.Name]
        if joint is None:
            return None
        if kind_of(joint) in (HINGE, SLIDE, BALL):
            d = Drive(joint, up, here)
            # A loop back to the ground (two joints holding one part) locks it.
            return None if root in d.parts else d
        here = up
    return None


class Motion:
    """One drag: every move is measured from where the parts were at the start.

    ``to(delta)`` puts the moving parts at ``delta`` (a world Placement) times
    their start, solves, and keeps the last good spot when the solver cannot
    fit it. The caller owns the transaction."""

    def __init__(self, d):
        self.drive = d
        self.asm = assembly_of(d.mover)
        self.start = {p.Name: App.Placement(p.Placement) for p in d.parts}
        self.good = dict(self.start)
        frame = self.asm.getGlobalPlacement() if self.asm is not None else App.Placement()
        self._in, self._out = frame.inverse(), frame

    def _put(self, placements):
        for p in self.drive.parts:
            p.Placement = placements[p.Name]

    def to(self, delta):
        local = self._in.multiply(delta).multiply(self._out)
        wanted = {n: local.multiply(s) for n, s in self.start.items()}
        self._put(wanted)
        if self.asm is not None and self.asm.solve() != 0:
            self._put(self.good)
            self.asm.solve()
            return False
        self.good = {p.Name: App.Placement(p.Placement) for p in self.drive.parts}
        return True

    def turn(self, degrees):
        """Hinge: turn about the hinge's axis."""
        origin, axis = self.drive.axis()
        return self.to(App.Placement(App.Vector(), App.Rotation(axis, degrees), origin))

    def slide(self, mm):
        """Slide: move along the slide's line."""
        _origin, axis = self.drive.axis()
        return self.to(App.Placement(axis * mm, App.Rotation()))

    def tilt(self, rotation):
        """Ball: turn by ``rotation`` (world) about the ball's centre."""
        origin, _axis = self.drive.axis()
        return self.to(App.Placement(App.Vector(), rotation, origin))

    def cancel(self):
        self._put(self.start)
        if self.asm is not None:
            self.asm.solve()


def unlock(obj):
    """Let FreeCAD's own move tool (Move) take ``obj``; returns what locks it
    again. FreeCAD 26.3's grounded joint makes its part's Placement read-only,
    and that tool then closes at once (measured; 1.1 does not lock it). Move
    moves the whole toy, so the ground stays where it was relative to it."""
    if "ReadOnly" not in obj.getPropertyStatus("Placement"):
        return lambda: None
    obj.setPropertyStatus("Placement", "-ReadOnly")

    def lock():
        with contextlib.suppress(Exception):    # deleted meanwhile: nothing to lock
            if grounds_of(obj):
                obj.setPropertyStatus("Placement", "ReadOnly")
    return lock


def move_together(obj, delta):
    """Move ``obj``'s whole cluster but ``obj`` by ``delta`` (a world
    Placement), after ``obj`` itself was moved by it: Move moves the toy."""
    others = [p for p in cluster(obj) if p != obj]
    if not others:
        return []
    asm = assembly_of(obj)
    frame = asm.getGlobalPlacement() if asm is not None else App.Placement()
    local = frame.inverse().multiply(delta).multiply(frame)
    for p in others:
        p.Placement = local.multiply(p.Placement)
    return others


# --- other tools --------------------------------------------------------------
#
# What other tools do to joined shapes (A6d):
#
# - Resize keeps the joints: a joint's frames follow its faces on recompute,
#   and recomputing the assembly solves it, so the parts move to fit.
#   Letters and drawings are drawn again from scratch (new words, Resize,
#   Round, Gap), which renames every face: ``after_redraw`` puts the joint
#   back on the face it was on (``_rehook``).
# - Hole, Group, Ungroup, Spin and Lift drop the shape's joints first (build):
#   the result is a different shape, or one that cannot be joined.
# - Delete, by any route (FreeCAD's own Delete removes a deleted part's
#   joints in the GUI; a script's removeObject does not): ``Keeper`` repairs
#   and tidies the kids assembly before the transaction closes, so it is
#   part of the same undo step.
# - Drop and Align move whole toys (``toys``, ``carry``), as Move does.
# - Mirror is not offered for joined shapes (build.can_mirror): a mirrored
#   part's faces keep their names, so its joint puts it back; a whole toy
#   mirrored solves, but its hinges swing to other angles.

def broken(joint):
    """True if a joint lost a shape (deleted) or the element it was on."""
    doc = joint.Document
    for ref in (joint.Reference1, joint.Reference2):
        if not ref or len(ref) != 2 or ref[0] is None:
            return True
        obj, subs = ref
        if doc.getObject(obj.Name) is not obj:
            return True
        for sub in subs or []:
            if "?" in sub:
                return True
            try:
                obj.Shape.getElement(sub.split(".")[-1])
            except Exception:
                return True
    return False


def _local_faces(obj):
    """(name, face) of obj's shape in its own coordinates, as a joint frame is."""
    shape = obj.Shape.copy()
    shape.Placement = App.Placement()
    return [("Face%d" % i, f) for i, f in enumerate(shape.Faces, 1)]


def _flat_along(face, axis):
    """True for a flat face whose own axis is ``axis`` (a joint's frame
    points along the plane's axis, which is not always its outward side)."""
    try:
        return face.Surface.TypeId == "Part::GeomPlane" and face.Surface.Axis.dot(axis) > 0.999
    except Exception:
        return False


def _rehook(joint):
    """Put a joint whose shape was redrawn (new letters, a resized drawing)
    back on that shape, on the flat face nearest to where it was that lies
    the same way and still faces the other part (a top and a bottom share
    an axis). Face numbers can't be trusted: FreeCAD 1.1 and 26.3 number a
    redrawn shape's faces differently. Returns False when a side can't be
    put back."""
    # Each Placement is the face's frame times its Offset (a slide's turn, a
    # flipped join's half turn): take the Offset off to get the face back.
    sides = (("Reference1", joint.Placement1.multiply(joint.Offset1.inverse())),
             ("Reference2", joint.Placement2.multiply(joint.Offset2.inverse())))
    for k, (prop, frame) in enumerate(sides):
        obj, subs = getattr(joint, prop)
        if not any("?" in s for s in subs or []):
            continue
        name = subs[0].lstrip("?")
        if "." in name or not name.startswith("Face"):
            return False
        if obj is None or joint.Document.getObject(obj.Name) is not obj:
            return False
        axis = frame.Rotation.multVec(App.Vector(0, 0, 1))
        flat = [(n, f) for n, f in _local_faces(obj) if _flat_along(f, axis)]
        other, other_subs = getattr(joint, sides[1 - k][0])
        facing = None
        if kind_of(joint) != BALL and other_subs and "?" not in other_subs[0]:
            facing = _outward(other, other_subs[0])      # a ball part may be tilted
        if facing is not None:
            out = {n: _outward(obj, n) for n, _f in flat}
            flat = [(n, f) for n, f in flat
                    if out[n] is not None and out[n].dot(facing) < -0.999]
        if not flat:
            return False
        new = min(flat, key=lambda nf: (nf[1].CenterOfMass - frame.Base).Length)[0]
        setattr(joint, prop, [obj, [new, new]])
    joint.recompute()
    return not broken(joint)


def _try_rehook(joint):
    try:
        return _rehook(joint)
    except Exception:
        return False


def after_redraw(sketch):
    """After kids mode wrote a sketch again (new letters, a resized or rounded
    drawing), keep the joints of the shapes made from it. The face a joint was
    on gets a new name when its sketch is drawn again, so the joint loses it;
    ``repair`` finds it again. The caller owns the transaction."""
    if any(is_joined(o) for o in sketch.InList):
        sketch.Document.recompute()
        repair(sketch.Document)


def repair(doc):
    """Put back joints whose shape was redrawn, take broken joints and grounds
    out of the kids assembly and tidy it. Returns how many joints went. The
    caller owns the transaction."""
    asm = kids_assembly(doc)
    if asm is None:
        return 0
    group = joint_group(asm)
    gone, keep = 0, []
    for obj in list(group.Group) if group is not None else []:
        if is_joint(obj) and broken(obj):
            # A hinge or slide is free to move, and the solver uses that
            # freedom when a face moves: put it back where it was after.
            was = _where(obj)
            if _try_rehook(obj):
                keep.append((obj.Name, was))
            else:
                doc.removeObject(obj.Name)
                gone += 1
        elif is_ground(obj):
            target = obj.ObjectToGround
            if target is None or doc.getObject(target.Name) is not target:
                doc.removeObject(obj.Name)
    name = asm.Name
    _tidy(asm)
    if doc.getObject(name) is not None:
        asm.solve()
        for joint_name, (d, value) in ((n, w) for n, w in keep if w is not None):
            if doc.getObject(joint_name) is not None:
                set_position(d, value)
    dress(doc)
    return gone


def _drive_of(joint):
    """The Drive of one joint: its side nearer the ground stays. None for a
    joint with no ground."""
    a, b = parts_of(joint)
    root = ground_of(a) if a is not None else None
    if root is None or b is None:
        return None
    tree = _tree(root)
    for mover, anchor in ((b, a), (a, b)):
        if tree.get(mover.Name, (None, None))[0] is joint:
            return Drive(joint, anchor, mover)
    return None


def _where(joint):
    """(drive, position) of a hinge or slide as it is now, else None."""
    if kind_of(joint) not in (HINGE, SLIDE):
        return None
    try:
        d = _drive_of(joint)
        value = d.position() if d is not None else None
    except Exception:
        return None
    return None if value is None else (d, value)


class Keeper:
    """A document observer that repairs the kids assembly whenever something
    was deleted, just before that transaction closes (one undo step)."""

    def __init__(self):
        self.pending = set()
        self.busy = False

    def slotDeletedObject(self, obj):  # noqa: N802 (FreeCAD API)
        if not self.busy:
            with contextlib.suppress(Exception):
                self.pending.add(obj.Document.Name)

    def slotBeforeCloseTransaction(self, abort):  # noqa: N802 (FreeCAD API)
        names, self.pending = self.pending, set()
        if abort or self.busy:
            return
        self.busy = True
        try:
            for name in names:
                doc = App.listDocuments().get(name)
                if doc is not None:
                    repair(doc)
        except Exception as exc:
            App.Console.PrintError("Kids joints: %r\n" % (exc,))
        finally:
            self.busy = False

    def start(self):
        App.addDocumentObserver(self)
        return self

    def stop(self):
        with contextlib.suppress(Exception):
            App.removeDocumentObserver(self)


def toys(objects):
    """The objects as whole toys: each joined one with its cluster, once."""
    out, seen = [], set()
    for obj in objects:
        if obj.Name in seen:
            continue
        group = cluster(obj) if is_joined(obj) else [obj]
        seen.update(o.Name for o in group)
        out.append(group)
    return out


def placements(objects):
    """name -> global Placement, for ``carry`` after a tool moves them."""
    return {o.Name: o.getGlobalPlacement() for o in objects}


def carry(doc, before):
    """After a tool moved some shapes (``before``: ``placements`` of them
    before), move the rest of each toy with them. A toy with one moved part
    moves with it whole; with several moved differently, the solver decides
    (the grounded part wins). Returns the parts carried."""
    moved = {}
    for name, was in before.items():
        obj = doc.getObject(name)
        if obj is None:
            continue
        now = obj.getGlobalPlacement()
        if not now.isSame(was, 1e-9) and is_joined(obj):
            moved[name] = (obj, now.multiply(was.inverse()))
    carried, done = [], set()
    for name, (obj, delta) in moved.items():
        if name in done:
            continue
        group = cluster(obj)
        done.update(o.Name for o in group)
        movers = [o for o in group if o.Name in moved]
        if len(movers) == 1:
            carried += move_together(obj, delta)
        asm = assembly_of(obj)
        if asm is not None:
            asm.solve()
    return carried
