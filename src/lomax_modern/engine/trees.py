"""The ``Loose tree`` (§2.40.d) and the ``Falling tree`` (§2.40.e): logic, no art yet.

Only the family code; standing on a tree, the solid box and the side zone are
:func:`lomax_modern.engine.platforms.claim`, :func:`claim_box` and :func:`solid_box`.
Tags as in :mod:`platforms`: [V] an instruction carries it, [M] emulated, [H] a guess; every
[H] is named in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .level import GENERATOR_SPAWNED_FLAG, PlacedSprite
from .megaplatform import (
    DESPAWN_PERIOD,
    MEGA_MARGINS,
    SPAWN_PERIOD,
    _inside,
    _s16,
    _tdiv,
)
from .platforms import (
    Family,
    ObjectSupport,
    Platform,
    _hero_feet,
    claim,
    claim_box,
    register_family,
    solid_box,
)
from .sound import SND_TREECRK1, SND_TREECRK2, SND_TREEFALL

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

#: The Falling tree's initial angle (256 * 100: upright), the stage-1 -> stage-2 speed, the
#: creak debounce, the landing shake, the callback clamp (§2.40.e).
UPRIGHT_ANGLE = 0x6400
FALL_VEL = 100
CREAK_DEBOUNCE = 60
SHAKE_TICKS = 10
CB_CLAMP = 80
#: The Loose tree's creak lock and release speed (§2.40.d).
CREAK_LOCK = 30
RELEASE_STEP = 1000
#: A Falling tree's despawn window is the field-2 one whatever the placement says (§2.40.e).
FALLING_DESPAWN_FIELD = 2

RULES_LINE = (
    "tree rules [V §2.40.d-e, M]: Loose tree = claim before s changes, creak (id 0x46) when "
    "t8c < 0 then lock 30, sag 10 * |relx| per tick while limit > |s|, hero x push "
    "4 * trunc(s / 10) / 65536 px of the new s, release 1000 per tick when unclaimed; Falling "
    "tree = solid box while vel < 100 (each pushing tick vel += 2, angle -= vel, kept when "
    "the push stops), then vel += 3 per tick until angle < end, landing sound 0x4B, shake "
    "counter 10 only if the persistent 'fallen' bit was clear, LINK / RECH claim_box with the "
    "clamp-80 callback; the bit survives a death and a despawn; "
    "[H]: the wake phase (tick % 4 == field spawns, tick % 3 == field despawns) and the "
    "object pass has no pause gate (as the Mega platform); the shake effect (§2.46.d) is "
    "GameState._step_shake / render.shaken_camera (FL97; the rand stream is [H]); the PUSH "
    "pose and sound 0x25 are GameState._step_push (FL97); the "
    "rotated draw: pivot = the placement point, sign (positive = counter-clockwise on "
    "screen), nearest-neighbour sampling (Q93 b; engine.rotate); the hero's resolution order "
    "(platforms.RULES_LINE)"
)


@dataclass
class _Tree(Platform):
    """What both trees share: the placement and the wake state."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    p0: int = 0
    field: int = 0
    spawned: bool = False
    rides: int = 0  # report: ticks on which the hero was claimed
    boxes: dict[str, tuple[int, int, int, int]] = dc_field(default_factory=dict)


@dataclass
class LooseTree(_Tree):
    """``0x429520``: ``s`` swing (x 1000), ``limit`` = p0 * 1000, ``dir`` 1 = bough to the
    left (decreasing ``s``), ``t8c`` creak lock (-1 armed)."""

    s: int = 0
    limit: int = 0
    dir: int = 0
    t8c: int = -1


@dataclass
class FallingTree(_Tree):
    """``0x4292A0``: ``angle`` (x 100, 25600 upright), ``vel``, ``end`` = p0 * 100, ``flag``
    = flags & 1 (0 falls to the right), ``done``, ``t94`` creak debounce, ``fallen`` the
    persistent node bit (survives death and despawn)."""

    angle: int = UPRIGHT_ANGLE
    vel: int = 0
    end: int = 0
    flag: int = 0
    done: int = 0
    t94: int = 0
    fallen: bool = False
    clip: str = "TREE"
    despawn_field: int = FALLING_DESPAWN_FIELD
    #: [H] stand-in for the object's ``+0x4C`` (unmeasured, §2.47.d): |angle change| of this
    #: tick, 0 when the angle did not change.  Transient: reset in ``update_falling``.
    speed: int = 0


# --- init ------------------------------------------------------------------------------------


def init_loose(t: LooseTree) -> None:
    """``0x429520``-``0x429581``: clip ``TREE``, ``s := 0``, ``limit``, ``dir``, ``t8c := -1``."""
    t.x16, t.y16 = t.place_x << 16, t.place_y << 16
    t.vx16 = t.vy16 = 0
    t.box = t.boxes["TREE"]
    t.s = 0
    t.limit = t.p0 * 1000
    t.dir = 1 if (t.flags & 1) == 0 else 0
    t.t8c = -1


def init_falling(t: FallingTree) -> None:
    """``0x4292A0``-``0x42932C``; the persistent bit makes the tree born fallen."""
    t.x16, t.y16 = t.place_x << 16, t.place_y << 16
    t.vx16, t.vy16 = 1, 0  # the frozen-x sentinel (0x429323)
    t.clip = "TREE"
    t.box = t.boxes["TREE"]
    t.angle, t.vel = UPRIGHT_ANGLE, 0
    t.end = t.p0 * 100
    t.flag = t.flags & 1
    t.done = 0
    t.t94 = 0
    t.despawn_field = FALLING_DESPAWN_FIELD  # +0x62 := 2
    if t.fallen:
        t.vel, t.angle = FALL_VEL, t.end


def _placement(level: Level, role: str, needed: tuple[str, ...]):
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.tree_art.get(gnmy_index)
        if placement_role(entry.name) != role or art is None:
            continue
        if any(tag not in art.boxes for tag in needed):
            continue  # nothing is invented
        raw = tuple(entry.params)[:1]
        p0 = _s16(raw[0]) if raw else 0
        yield gnmy_index, entry, art, p0


def new_loose_trees(level: Level) -> list[LooseTree]:
    """One tree per ``Loose tree`` placement whose art resolved (``level.tree_art``)."""
    out: list[LooseTree] = []
    for gnmy_index, entry, art, p0 in _placement(level, "loose_tree", ("TREE",)):
        t = LooseTree(
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            p0=p0,
            field=(entry.flags >> 8) & 3,
            boxes=dict(art.boxes),
        )
        init_loose(t)
        out.append(t)
    return out


def new_falling_trees(level: Level) -> list[FallingTree]:
    """One tree per ``Falling tree`` placement whose ``TREE``, ``LINK`` and ``RECH`` resolved."""
    out: list[FallingTree] = []
    for gnmy_index, entry, art, p0 in _placement(
        level, "falling_tree", ("TREE", "LINK", "RECH")
    ):
        t = FallingTree(
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            p0=p0,
            field=(entry.flags >> 8) & 3,
            boxes=dict(art.boxes),
        )
        init_falling(t)
        out.append(t)
    return out


# --- surface callbacks -------------------------------------------------------------------------


def loose_cb(tree: LooseTree, relx: int) -> int:
    """``0x429590``: ``trunc((trunc(s / 1000) - k) * relx / 124)``, ``k`` = +3 (``dir`` 0) / -3."""
    k = -3 if tree.dir else 3
    return _tdiv((_tdiv(tree.s, 1000) - k) * relx, 124)


def falling_cb(tree: FallingTree, relx: int) -> int:
    """``0x429330``: ``trunc(-+ min(trunc(angle / 100), 80) * relx / 150)``, - when flag 0."""
    a = min(_tdiv(tree.angle, 100), CB_CLAMP)
    v = _tdiv(a * relx, 150)
    return v if tree.flag else -v


# --- update ----------------------------------------------------------------------------------


def update_loose(state: GameState, support: ObjectSupport, t: LooseTree) -> None:
    """``0x4295D0`` in its exact order (§2.40.d)."""
    if t.t8c > 0:
        t.t8c -= 1
    if claim(support, state, t, loose_cb):  # before s changes
        t.rides += 1
        if t.t8c < 0:
            state.emit_sound(SND_TREECRK1, (t.x, t.y))
            t.t8c = CREAK_LOCK
        if t.limit > abs(t.s):
            d = 10 * abs(_hero_feet(state)[0] - t.x)
            t.s = t.s - d if t.dir else t.s + d
        state.player.x += 4 * _tdiv(t.s, 10) / 65536  # hero.x16 += ..., the new s
    else:
        if t.t8c == 0:
            t.t8c = -1
        if t.s > 0:
            t.s = max(t.s - RELEASE_STEP, 0)
        elif t.s < 0:
            t.s = min(t.s + RELEASE_STEP, 0)


def update_falling(state: GameState, support: ObjectSupport, t: FallingTree) -> None:
    """``0x429370`` (§2.40.e)."""
    if t.t94 > 0:
        t.t94 -= 1
    t.speed = 0
    if t.vel < FALL_VEL:  # stage 1: the solid box, the TREE clip
        if solid_box(support, state, t):
            if t.t94 == 0:
                state.emit_sound(SND_TREECRK2, (t.x, t.y))
                t.t94 = CREAK_DEBOUNCE
            t.vel += 2
            before = t.angle
            t.angle -= t.vel
            t.angle = max(t.angle, t.end)
            t.speed = abs(before - t.angle)
        return
    if not t.done:  # stage 2
        t.clip = "LINK" if t.flag else "RECH"
        t.box = t.boxes[t.clip]
        t.vel += 3
        before = t.angle
        t.angle -= t.vel
        if t.angle < t.end:
            t.angle, t.done = t.end, 1
            if not t.fallen:
                state.shake = SHAKE_TICKS
            t.fallen = True
            state.emit_sound(SND_TREEFALL, (t.x, t.y))
        t.speed = abs(before - t.angle)
    if claim_box(support, state, t, falling_cb):
        t.rides += 1


def _step(state, support, trees, update, despawn_field) -> None:
    if not trees:
        return
    tick = state.tick_count
    for t in trees:
        if (
            tick % SPAWN_PERIOD == t.field  # [H] phase
            and not t.spawned
            and not t.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, t.place_x, t.place_y, MEGA_MARGINS[t.field])
        ):
            _spawn(t)
    for t in trees:
        if t.spawned:
            update(state, support, t)
    for t in trees:
        field_ = despawn_field(t)
        if (
            t.spawned
            and field_ != 3
            and tick % DESPAWN_PERIOD == field_  # [H] phase
            and not _inside(state, t.x, t.y, MEGA_MARGINS[field_])
        ):
            t.spawned = False  # a despawn re-runs the init at the next spawn
            if support.rider is t:
                support.rider = None  # [H] as the Mega platform (Q92 i)
            if support.pushed is t:
                support.pushed = None


def _spawn(t: _Tree) -> None:
    if isinstance(t, FallingTree):
        init_falling(t)
    else:
        init_loose(t)  # type: ignore[arg-type]
    t.spawned = True


def step_loose_trees(state: GameState, support: ObjectSupport) -> None:
    _step(state, support, state.entities.loose_trees, update_loose, lambda t: t.field)


def step_falling_trees(state: GameState, support: ObjectSupport) -> None:
    _step(
        state,
        support,
        state.entities.falling_trees,
        update_falling,
        lambda t: t.despawn_field,
    )


def spawn_by_generator(state: GameState, gnmy_index: int) -> None:
    """The ``Generator`` hook (``hits._spawn_placement``): init and spawn."""
    ents = state.entities
    for t in (*ents.loose_trees, *ents.falling_trees):
        if t.gnmy_index == gnmy_index:
            _spawn(t)


register_family(
    Family("loose_tree", step_loose_trees, lambda s: s.entities.loose_trees)
)
register_family(
    Family("falling_tree", step_falling_trees, lambda s: s.entities.falling_trees)
)


# --- draw (§2.40.d-e) ------------------------------------------------------------------------


def loose_rot(t: LooseTree) -> int:
    """The Loose tree's ``0x40C270`` argument: ``trunc(s / -1000)`` (§2.40.d)."""
    return -_tdiv(t.s, 1000)


def falling_rot(t: FallingTree) -> int:
    """The Falling tree's argument: ``0x100 - a`` (flag set) or ``a - 0x100``, ``a`` =
    ``trunc(angle / 100)`` (§2.40.e)."""
    a = _tdiv(t.angle, 100)
    return 0x100 - a if t.flag else a - 0x100


def tree_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites with every tree placement replaced by its live tree.

    Each layer of the ``TREE`` pose is turned about the placement point and drawn through
    its own palette slot; an unspawned tree is not drawn.  ``cam_y`` is unused; the
    signature matches :func:`mega_draw_sprites`.
    """
    ents = state.entities
    trees = (*ents.loose_trees, *ents.falling_trees)
    if not trees:
        return sprites
    hidden = {id(level.gnmy[t.gnmy_index]) for t in trees}
    out = [sp for sp in sprites if id(sp.entry) not in hidden]
    for t in trees:
        if not t.spawned:
            continue
        entry = level.gnmy[t.gnmy_index]
        rot = loose_rot(t) if isinstance(t, LooseTree) else falling_rot(t)
        pivot = (t.x, t.y)
        for lay in level.tree_art[t.gnmy_index].layers:
            out.append(
                PlacedSprite(
                    entry,
                    t.x + lay.dx,
                    t.y + lay.dy,
                    lay.width,
                    lay.height,
                    lay.indices,
                    lay.palette_slot,
                    rot,
                    pivot,
                )
            )
    return out


# --- report and snapshot -------------------------------------------------------------------


def trees_report(state: GameState) -> str:
    """The ``trees:`` block of the slice report; empty without a tree placement."""
    loose, falling = state.entities.loose_trees, state.entities.falling_trees
    if not loose and not falling:
        return ""
    head = (
        f"trees: {len(loose)} loose, {len(falling)} falling placements, "
        f"{sum(t.spawned for t in (*loose, *falling))} spawned, "
        f"{sum(t.rides for t in (*loose, *falling))} ride ticks, shake {state.shake}"
    )
    lines = [head]
    for t in loose:
        if t.rides:
            lines.append(
                f"loose tree {t.index}: at ({t.x}, {t.y}), {t.rides} ride ticks, s {t.s}"
            )
    for t in falling:
        if t.rides or t.vel:
            lines.append(
                f"falling tree {t.index}: at ({t.x}, {t.y}), vel {t.vel}, angle {t.angle}, "
                f"{'landed' if t.done else 'standing' if t.vel < FALL_VEL else 'falling'}"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


_CLIPS = ("TREE", "LINK", "RECH")


def capture_trees(state: GameState) -> dict:
    ents = state.entities
    return {
        "loose_trees": tuple(
            (int(t.spawned), t.s, t.t8c, t.rides) for t in ents.loose_trees
        ),
        "falling_trees": tuple(
            (
                int(t.spawned),
                t.angle,
                t.vel,
                t.done,
                t.t94,
                int(t.fallen),
                _CLIPS.index(t.clip),
                t.rides,
            )
            for t in ents.falling_trees
        ),
        "shake": state.shake,
        "shake_y": state.shake_y,
    }


def restore_trees(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.loose_trees = new_loose_trees(state.level)
    ents.falling_trees = new_falling_trees(state.level)
    state.shake = snapshot.shake
    state.shake_y = snapshot.shake_y
    if len(snapshot.loose_trees) == len(ents.loose_trees):
        for t, d in zip(ents.loose_trees, snapshot.loose_trees):
            t.spawned, t.s, t.t8c, t.rides = bool(d[0]), d[1], d[2], d[3]
    if len(snapshot.falling_trees) == len(ents.falling_trees):
        for t, d in zip(ents.falling_trees, snapshot.falling_trees):
            t.spawned, t.angle, t.vel, t.done, t.t94 = (
                bool(d[0]),
                d[1],
                d[2],
                d[3],
                d[4],
            )
            t.fallen, t.clip, t.rides = bool(d[5]), _CLIPS[d[6]], d[7]
            t.box = t.boxes[t.clip]
