"""``Barrel`` (§2.57.c, LV-14a; ``0x42DFE0``-``0x42E1A7``): a walker that hops and blows up.

It walks at 0.5-0.72 px/tick toward the side the hero is on when it wakes, turns at ledges, steps
and steep slopes (not at gentle ones, §2.57.o), and hurts on touch.  A hero who comes within
80 px sideways and about its own height makes it hop 30 px straight up and play ``WAIT``; 80
ticks later it explodes (``Explosions`` ``EINS``, 10 hero ticks that hurt even a spinning hero)
and throws its own ``BOOM`` pieces.  A ``SPIN`` / ``TUMB``, the helmet or a bomb defeats it before that
(:func:`hits.kill_enemy`, the ``Henchlemming``'s chain).  A hero who lands on it bounces off
(it has the ``0x10000`` flag of the shared contact loop, §2.13.g) and leaves it unharmed.

Order in a tick (§2.13.f): the hit test runs in :func:`hits.step_attack_hits`, just before
:func:`step_barrels` moves the survivors, which is the original's own order.

Grades: [V] an instruction carries it, [M] measured from the data, [H] a guess, named in
:data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .boom import spawn_pieces, update_pieces
from .enemies import _landing_probe, look_ahead_turns
from .level import GENERATOR_SPAWNED_FLAG
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD, _inside
from .rock import in_window
from .sound import SND_EXPLOS1

if TYPE_CHECKING:
    from .ballon import Debris, Explosion
    from .level import Level
    from .state import GameState, Snapshot

WALK, HOP, EXPLODED = 0, 1, 2  # +0x80: 0 walking, 1 hop + fuse; 2 is the engine's own
SPEED_BASE = 0x8000  # [V] vx := 0x8000 + ((x & 7) << 11)
SPEED_MASK, SPEED_SHIFT = 7, 11
LOOKAHEAD_N = 2  # [V] 0x414510(self, 2): columns x, x +- 16, x +- 32
TRIGGER_DX = 80  # [V] |hero_x - x| < 80
TRIGGER_DY = (-20, 60)  # [V] -20 < y - hero_y < 60
HOP_VY16 = -0x40000  # [V] -4.0
GRAVITY16 = 0x4000  # [V] 0.25, added before the position
EXPLODE_DY = -20  # [V] y -= 20 before the clone and the explosion
DESPAWN_CLASS = 1  # [V] +0x62 := 1: margins (160, 110)
NO_GROUP = -1

#: [M] the clip boxes and rates of §2.57.b; the level's own record wins when it resolves.
WALK_BOX, WAIT_BOX = (-9, -40, 8, -9), (-8, -32, 8, -4)
EINS_BOX = (-38, -41, 39, 34)

RULES_LINE = (
    "barrel rules [V §2.57.c]: vx = 0x8000 + ((x & 7) << 11) toward the hero's side at the wake; "
    "floor follow, turns at a ledge / steep slope / step >= 16 px within 32 px ahead; trigger "
    "|dx| < 80 and -20 < y - hero y < 60, not during a Bridge crossing: vy -4.0, gravity 0.25, "
    "WAIT, no sideways motion, never re-created in this life; the wrap of WAIT (80 ticks) "
    "explodes at y - 20: EINS (sound 0x0A) hurts for 10 hero ticks, SPIN / TUMB included, marks no "
    "enemy, no shake, mirrored with the barrel; BOOM pieces from the barrel's own record; "
    "contact: closed boxes, hurt, or a bounce when landed on; defeat = the Henchlemming's chain; "
    "a Generator with flag 1 re-creates a released barrel; a chain of two or more is released "
    "together, when all are outside (160, 110); "
    "[H]: the wake phases, the contact order against other sources, the random streams (own), "
    "the explosion's debris motion (as the balloon bomb's), the zoom-flag planes' wake windows"
)


@dataclass
class Barrel:
    """One ``Barrel`` placement and what it leaves behind (explosion, debris, pieces)."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    walk_box: tuple[int, int, int, int] = WALK_BOX
    wait_box: tuple[int, int, int, int] = WAIT_BOX
    eins_box: tuple[int, int, int, int] = EINS_BOX
    x: int = 0
    y: int = 0
    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    facing_left: bool = False
    state: int = WALK
    pos: int = 0  # the 8.8 clip position of WALK / WAIT
    spawned: bool = False
    released: bool = False
    detached: bool = False  # +0x4 := 0 at the trigger: never re-created in this life
    killed: bool = False  # defeated: likewise
    group: int = NO_GROUP  # the first placement of a Generator chain of two or more
    explosion: Explosion | None = None
    debris: list[Debris] = field(default_factory=list)
    pieces: list[list[int]] = field(default_factory=list)

    @property
    def living(self) -> bool:
        """It can be hit and hurts on touch (walking or on the fuse)."""
        return self.spawned and self.state != EXPLODED

    @property
    def gone(self) -> bool:
        return self.killed or self.detached

    @property
    def box(self) -> tuple[int, int, int, int]:
        """The clip box, mirrored about the origin column when it faces left."""
        return self._faced(self.wait_box if self.state == HOP else self.walk_box)

    @property
    def blast_box(self) -> tuple[int, int, int, int]:
        """The explosion keeps the barrel's mirror bit (``0x42FDA2`` clears only
        ``0x90000``), so its box is mirrored like the barrel's."""
        return self._faced(self.eins_box)

    def _faced(self, box: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        left, top, right, bottom = box
        return (-right, top, -left, bottom) if self.facing_left else box


def new_barrels(level: Level) -> list[Barrel]:
    """One unspawned barrel per ``Barrel`` placement when the art resolved."""
    art = getattr(level, "barrel_art", None)
    if art is None:
        return []
    out: list[Barrel] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "barrel":
            continue
        out.append(
            Barrel(
                index=len(out),
                gnmy_index=gnmy_index,
                place_x=entry.x,
                place_y=entry.y,
                flags=entry.flags,
                walk_box=art.walk_box,
                wait_box=art.wait_box,
                eins_box=art.eins_box,
                x=entry.x,
                y=entry.y,
            )
        )
    return out


def init_barrel(b: Barrel, hero_x: int) -> None:
    """The init ``0x42DFE0``, run at every (re)spawn: it walks toward the hero's side."""
    b.x, b.y = b.place_x, b.place_y
    b.x16, b.y16 = b.x << 16, b.y << 16
    b.vx16 = SPEED_BASE + ((b.x & SPEED_MASK) << SPEED_SHIFT)
    b.vy16 = 0
    b.facing_left = hero_x < b.x
    if b.facing_left:
        b.vx16 = -b.vx16
    b.state, b.pos = WALK, 0
    b.group = NO_GROUP
    b.explosion = None
    b.spawned, b.released = True, False


def _advance(b: Barrel, clip) -> bool:
    """``0x4161B0``: the clip position by its rate; ``True`` when it wrapped."""
    b.pos += clip.rate
    total = len(clip.poses) << 8
    if b.pos < total:
        return False
    b.pos -= total
    return True


def triggered(b: Barrel, hero_x: int, hero_y: int) -> bool:
    """``0x42E15F``-``0x42E17D``: the hero is near enough to light the fuse."""
    low, high = TRIGGER_DY
    return abs(hero_x - b.x) < TRIGGER_DX and low < b.y - hero_y < high


def update_barrel(state: GameState, b: Barrel, hero_x: int, hero_y: int) -> None:
    """The update ``0x42E050`` after its hit test (:func:`hits.step_attack_hits`)."""
    from .bridge import freeze_word

    level, art = state.level, state.level.barrel_art
    wrapped = _advance(b, art.wait if b.state == HOP else art.walk)
    if b.state == HOP:
        b.vy16 += GRAVITY16
        b.y16 += b.vy16
        b.y = b.y16 >> 16
        _landing_probe(level, b)
        if wrapped:
            _explode(state, b)
        return
    b.x16 += b.vx16
    b.x = b.x16 >> 16
    _landing_probe(level, b)  # vy = 0: y follows any floor the probe finds
    if look_ahead_turns(level, b, LOOKAHEAD_N):
        b.vx16 = -b.vx16
        b.facing_left = not b.facing_left
    if not state.player.away and freeze_word(state) == 0 and triggered(b, hero_x, hero_y):
        b.state, b.pos = HOP, 0
        b.vy16 = HOP_VY16
        b.detached = True


def _explode(state: GameState, b: Barrel) -> None:
    """``0x42E0CD``-``0x42E0FF``: 20 px up, the ``BOOM`` clone, then ``0x42FD40(self, 0)``."""
    from .ballon import Explosion, make_debris
    from .lemming import POOL_SLOTS, pool_used

    b.y += EXPLODE_DY
    b.y16 = (b.y << 16) | (b.y16 & 0xFFFF)
    offsets = tuple((pose[0].dx, pose[0].dy) for pose in state.level.barrel_art.boom.poses)
    if pool_used(state) < POOL_SLOTS:  # 0x4129B0: no free slot, no pieces
        # +0x54 is written by a hit only, so a barrel that explodes has 0 there
        b.pieces = spawn_pieces(b.x, b.y, 0, state.boom_rand, offsets)
        # [V] the clone sits in the last slot bank, whose mask 0x40EFC7 reads after the
        # barrel's own update: its first update is in this tick
        update_pieces(b.pieces)
    b.state = EXPLODED
    b.explosion = Explosion(b.x, b.y)
    state.emit_sound(SND_EXPLOS1, (b.x, b.y))
    b.debris = make_debris(state, b.x, b.y)


def _step_leftovers(state: GameState, b: Barrel) -> None:
    from .ballon import advance_debris, advance_explosion

    art, cam = state.level.barrel_art, state.camera
    if b.explosion is not None and not advance_explosion(b.explosion, art.eins):
        b.explosion = None
        b.spawned = False
    b.debris = [d for d in b.debris if advance_debris(d)]
    if b.pieces:
        update_pieces(b.pieces)
        if not any(
            in_window(p[0] >> 16, p[1] >> 16, cam.cam_x, cam.cam_y) for p in b.pieces
        ):
            b.pieces = []


def _release(b: Barrel) -> None:
    """``0x412B80``: the slot is freed; an attached barrel may be created again."""
    b.spawned, b.released = False, True
    b.group = NO_GROUP
    b.explosion = None


def step_barrels(state: GameState) -> None:
    """Spawn -> update -> despawn (§2.13.f), before the hero and after the hit test."""
    barrels = state.entities.barrels
    if not barrels or state.game_over:
        return
    from .state import _feet

    tick = state.tick_count
    hero_x, hero_y = _feet(state.player)
    for b in barrels:
        window = (b.flags >> 8) & 3
        if (
            tick % SPAWN_PERIOD == window  # [H] phase
            and not b.spawned
            and not b.gone
            and not b.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, b.place_x, b.place_y, MEGA_MARGINS[window])
        ):
            init_barrel(b, hero_x)
    for b in barrels:
        _step_leftovers(state, b)
        if b.living:
            update_barrel(state, b, hero_x, hero_y)
    margin = MEGA_MARGINS[DESPAWN_CLASS]
    if tick % DESPAWN_PERIOD == DESPAWN_CLASS:  # [H] phase
        for b in barrels:
            if b.spawned and b.group == NO_GROUP and not _inside(state, b.x, b.y, margin):
                _release(b)
    # 0x42D2B0: the members of a chain are released together, once none is in the window; a
    # defeated member still counts where it ended [H: its slot may have been reused].
    for head in {b.group for b in barrels if b.group != NO_GROUP}:
        members = [b for b in barrels if b.group == head]
        if not any(_inside(state, b.x, b.y, margin) for b in members):
            for b in members:
                _release(b)


# --- the Generator (§2.12.b) -------------------------------------------------------------------


def spawn_by_generator(state: GameState, gnmy_index: int) -> bool:
    """``0x42D228``-``0x42D258``: create the barrel of this placement unless it exists or has
    been used up (defeated / triggered: its node keeps the spawned bit)."""
    from .state import _feet

    for b in state.entities.barrels:
        if b.gnmy_index == gnmy_index and not b.spawned and not b.gone:
            init_barrel(b, _feet(state.player)[0])
            return True
    return False


def group_chain(state: GameState, target: int, created: list[int]) -> None:
    """``0x42D1E0``-``0x42D25C``: a target that names a successor gets a group object, which
    takes over the release of every member this firing created."""
    if state.level.gnmy[target].extra is None:
        return
    for b in state.entities.barrels:
        if b.gnmy_index in created and b.spawned:
            b.group = target


# --- draw --------------------------------------------------------------------------------------


def draw_barrels(fb, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Depth index 1 (148), behind the hero: every layer of the pose through its own slot."""
    from .lemming import _blit_pose

    art = getattr(state.level, "barrel_art", None)
    if art is None:
        return
    for b in state.entities.barrels:
        if b.living:
            clip = art.wait if b.state == HOP else art.walk
            _blit_pose(
                fb, clip, b.pos >> 8, palettes, b.x - cam_x, b.y - cam_y, b.facing_left
            )


def draw_barrel_blasts(fb, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Depth index 2 (152), in front of the hero: the explosion, its debris, then the pieces
    (slot order, the clone's bank last [H inside one bucket])."""
    from .lemming import _blit_pose

    art = getattr(state.level, "barrel_art", None)
    if art is None:
        return
    for b in state.entities.barrels:
        ex = b.explosion
        if ex is not None and art.eins is not None:
            _blit_pose(
                fb, art.eins, ex.pos >> 8, palettes, ex.x - cam_x, ex.y - cam_y, b.facing_left
            )
        for d in b.debris:
            clip = art.deb[d.kind]
            if clip is not None and clip.poses:
                pose = (d.pos >> 8) % len(clip.poses)
                x, y = (d.x16 >> 16) - cam_x, (d.y16 >> 16) - cam_y
                _blit_pose(fb, clip, pose, palettes, x, y, False)
        for p, (piece,) in zip(b.pieces, art.boom.poses):
            fb.blit_sprite(
                piece.indices,
                piece.width,
                piece.height,
                palettes(piece.palette_slot),
                (p[0] >> 16) - cam_x,
                (p[1] >> 16) - cam_y,
            )


# --- report and snapshot -----------------------------------------------------------------------


def barrels_report(state: GameState) -> str:
    """The ``barrels:`` block of the slice report; empty without a barrel."""
    barrels = state.entities.barrels
    if not barrels:
        return ""
    head = (
        f"barrels: {len(barrels)} placements, {sum(b.living for b in barrels)} awake, "
        f"{sum(b.detached for b in barrels)} triggered, {sum(b.killed for b in barrels)} defeated"
    )
    lines = [head]
    for b in barrels:
        if b.killed:
            what = "defeated"
        elif b.detached:
            what = "on the fuse" if b.living else "exploded or released"
        elif b.living:
            what = f"walking {'left' if b.facing_left else 'right'}"
        elif b.released:
            what = "released"
        else:
            what = "not yet spawned"
        lines.append(
            f"  barrel {b.index}: ({b.place_x}, {b.place_y}) -> ({b.x}, {b.y}), {what}"
        )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


_FIELDS = (
    "x", "y", "x16", "y16", "vx16", "vy16", "facing_left", "state", "pos",
    "spawned", "released", "detached", "killed", "group",
)  # fmt: skip
_BOOLS = frozenset({"facing_left", "spawned", "released", "detached", "killed"})


def barrel_to_tuple(b: Barrel) -> tuple:
    """:data:`_FIELDS` as integers, then the explosion ``(age, pos)`` or ``()``, the debris and
    the pieces."""
    ex = b.explosion
    return (
        *(int(getattr(b, name)) for name in _FIELDS),
        () if ex is None else (ex.age, ex.pos),
        tuple((d.kind, d.x16, d.y16, d.vx16, d.vy16, d.pos, d.age) for d in b.debris),
        tuple(tuple(p) for p in b.pieces),
    )


def capture_barrels(state: GameState) -> dict:
    return {"barrels": tuple(barrel_to_tuple(b) for b in state.entities.barrels)}


def restore_barrels(state: GameState, snapshot: Snapshot) -> None:
    from .ballon import Debris, Explosion

    barrels = state.entities.barrels = new_barrels(state.level)
    if len(snapshot.barrels) != len(barrels):
        return
    for b, data in zip(barrels, snapshot.barrels):
        n = len(_FIELDS)
        for name, value in zip(_FIELDS, data[:n]):
            setattr(b, name, bool(value) if name in _BOOLS else value)
        ex, debris, pieces = data[n:]
        b.explosion = Explosion(b.x, b.y, 0, *ex) if ex else None
        b.debris = [Debris(*d) for d in debris]
        b.pieces = [list(p) for p in pieces]
