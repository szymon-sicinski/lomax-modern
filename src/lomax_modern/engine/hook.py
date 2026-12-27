"""Weapon selection 0 — the stretching hook (LV-21, ``docs/file-formats.md`` §2.60).

The use gate and the head/selector calls live in :func:`lomax_modern.engine.state.step_player`
(as selection 4's do); this module holds the numbers, the hook record, the two updates
(§2.60.e-f), the target search (§2.60.g), the hero's ``HEL*`` clip steps (§2.60.c) and the draw
(§2.60.h).  World space only: nothing here reads the view width.

Positions: the hero is addressed by his feet (``x + width / 2``, ``y + height``), the integers
the original's entity position words hold.  Writes are made on the float ``Player.x`` / ``y``
(exact: every 16.16 value is a binary fraction).  Grades as the spec: [V] read in the
executable, [H] hypothesis (marked where the engine had to choose).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .. import anim_clip
from .entities import Player

if TYPE_CHECKING:
    from .state import GameState

SELECTION = 0  # §2.44.b: the weapon selection that is the hook
#: [V] sounds ``STRETCH1`` / ``STRETCH2`` / ``GRAB1`` (§2.21.a).
SND_STRETCH1 = 0x2D
SND_STRETCH2 = 0x2E
SND_GRAB1 = 0x0E
#: The target masks (``+0x58``): A = a ``Mega`` with ``W_A & 0xF >= 5`` and flag ``0x10``,
#: B = a ``Pole``.
MASK_A = 0x400000
MASK_B = 0x40000
SPEED = 16  # +0x84, px per update
TURN_LEN = 0x90  # 144: ``len > 0x90`` turns the chain
MIN_LEN = 0x10  # ``len < 0x10`` ends a miss
PULL = 6  # px per tick
B_END_LEN = 20  # B's pull ends at ``len < 0x14``
POLE_BOX = (-5, -22, 5, -14)  # ``POLE`` clip box (§2.60.g)
HEAD_BOX = {"A": (-4, -10, 3, -1), "B": (-5, -6, 5, 1)}  # ``HEL6`` / ``HEL2`` (§2.60.g)
FP = 0x10000
B_LATCH_VY = -0x2000  # -0.125 (``0xFFFFE000``)
B_RELEASE_VX = 0x28000  # +2.5
B_RELEASE_VY = -0x50000  # -5.0
A_RELEASE_VY = -0x80000  # -8.0 before the half of the target's vy

HEL0, HEL1, HEL4, HEL5, HEL8 = "HEL0", "HEL1", "HEL4", "HEL5", "HEL8"
RATE = 64  # all nine clips: a pose per 4 ticks
POSES = {HEL0: 3, HEL1: 12, HEL4: 2, HEL5: 1, HEL8: 1}
#: Event keyframe offsets (slot 6 = the hook's callback), before the mirror (§2.60.c).
EVENT_B = (26, -20)
EVENT_A = {HEL5: (1, -53), HEL8: (1, -55)}
HEL1_RELEASE_POS = 0x300  # B's release: pose 3 of ``HEL1``
HEL_PIN_POS = 0x200  # B's pull holds ``HEL1`` on pose 2

#: ``emit(sound id, (x, y))`` — positional at the hook.
Emit = Callable[[int, tuple[int, int]], None]


@dataclass
class Hook:
    """The hook entity (§2.60.d).  ``x``/``y`` are ``+0x3C``/``+0x40``: the hero's position at
    creation, then what the last draw left (the head)."""

    variant: str  # "A" (up) or "B" (side)
    mirror: bool  # the hero faced left at the creation
    ox: int
    oy: int
    x: int
    y: int
    len: int = 0
    spd: int = SPEED
    target: object | None = None
    alive: bool = True
    clip: str = ""  # HEL6 / HEL7 (A) or HEL2 / HEL3 (B)
    locked: bool = False  # the input lock 0x52C52C as this tick's update left it

    def __post_init__(self) -> None:
        if not self.clip:
            self.clip = "HEL6" if self.variant == "A" else "HEL2"


@dataclass
class PoleAnchor:
    """A ``Pole`` placement as a side-hook anchor (§2.60.g): position, box and mask only."""

    x: int
    y: int
    box: tuple[int, int, int, int] = POLE_BOX
    hook_mask: int = MASK_B
    plane_ok: bool = True
    vx16: int = 0
    vy16: int = 0
    index: int = 0

    @property
    def hook_key(self) -> list:
        return ["pole", self.index]


def new_poles(level) -> list[PoleAnchor]:
    """One anchor per ``Pole`` placement, in placement order (their static draw is unchanged)."""
    names = [e for e in level.gnmy if (e.name or "")[:4] == "Pole"]
    return [PoleAnchor(x=e.x, y=e.y, index=i) for i, e in enumerate(names)]


def anchors_of(state: GameState) -> list:
    """The live anchors in slot order: the platforms (up-hook mask), then the poles."""
    ents = state.entities
    live = [m for m in ents.megas if m.spawned and getattr(m, "hook_mask", 0)]
    return [
        *live,
        *new_poles(state.level),
    ]  # static: rebuilt from the placements on demand


def state_bits(player: Player) -> int:
    """The hero's state word as far as the hook touches it (for reports and tests)."""
    return (
        (0x1 if not player.on_ground else 0)
        | (0x2 if player.jump_straight else 0)
        | (0x8000 if player.hook_active else 0)
        | (0x10000 if player.hook_a else 0)
    )


def feet(player: Player) -> tuple[int, int]:
    return int(player.x + player.width / 2), int(player.y + player.height)


# --- the target search (§2.60.g) ------------------------------------------------------------


def search(hook: Hook, anchors: Iterable, mask: int):
    """``0x414280``: the first anchor (slot order) with a bit of ``mask``, the same plane and an
    **inclusive** box overlap with the hook's own box at (``hook.x``, ``hook.y``)."""
    hx1, hy1, hx2, hy2 = HEAD_BOX[hook.variant]
    hx1, hy1, hx2, hy2 = hx1 + hook.x, hy1 + hook.y, hx2 + hook.x, hy2 + hook.y
    for a in anchors:
        if not getattr(a, "hook_mask", 0) & mask or not getattr(a, "plane_ok", True):
            continue
        x1, y1, x2, y2 = a.box
        if hx1 <= a.x + x2 and hx2 >= a.x + x1 and hy1 <= a.y + y2 and hy2 >= a.y + y1:
            return a
    return None


# --- the hero's clip (§2.60.c) --------------------------------------------------------------


def head_advance(player: Player) -> None:
    """The head of the hero's tick advances the ``HEL*`` clip: ``pos += 64``; a one-shot reports
    "finished" on update ``4 * poses`` (``HEL0`` 12, ``HEL1`` 48, ``HEL4`` 8) and holds."""
    player.hook_fin = False
    poses = POSES.get(player.hook_tag)
    if not poses:
        return
    player.hook_pos += RATE
    if player.hook_pos >= poses << 8:
        player.hook_pos = (poses << 8) - 1
        player.hook_fin = True


def set_clip(player: Player, tag: str) -> None:
    """``0x416110`` with the one-shot flag: restart at pose 0 (also for the same tag)."""
    player.hook_tag, player.hook_pos, player.hook_fin = tag, 0, False


def select_row(player: Player, outranked: bool) -> None:
    """Selector row 3 (``0x4114C9``-``0x41157E``), above the throw and ``BUI1``.

    A (``0x10000``): ``HEL8`` airborne else ``HEL5``, held (set, not restarted, while the tag
    is the same).  B: any tag but ``HEL0``/``HEL4``/``HEL1`` becomes ``HEL0`` (one-shot); a
    finished ``HEL4`` / ``HEL1`` clears the state, a finished ``HEL0`` nothing.
    """
    if outranked or not player.hook_active:
        player.hook_tag = ""
        return
    if player.hook_a:
        want = HEL5 if player.on_ground else HEL8
        if player.hook_tag != want:
            set_clip(player, want)
    elif player.hook_tag not in (HEL0, HEL4, HEL1):
        set_clip(player, HEL0)
    elif player.hook_fin and player.hook_tag in (HEL4, HEL1):
        player.hook_active = False


def idle_tick(player: Player) -> None:
    """The clip's steps in a tick whose hero branch is not :func:`step_player` (hurt, rope)."""
    head_advance(player)
    select_row(player, outranked=False)


def pose_of(player: Player) -> int:
    return min(player.hook_pos >> 8, POSES.get(player.hook_tag, 1) - 1)


def event_offset(player: Player) -> tuple[int, int] | None:
    """The slot-6 keyframe offset of the hero's drawn pose, mirrored in x; ``None`` = no event."""
    tag, pose = player.hook_tag, pose_of(player)
    if tag in EVENT_A:
        dx, dy = EVENT_A[tag]
    elif (tag == HEL0 and pose >= 2) or (tag == HEL1 and pose <= 2):
        dx, dy = EVENT_B
    else:
        return None
    return (-dx if player.facing < 0 else dx), dy


# --- the use (§2.60.b) ----------------------------------------------------------------------


def press_gate(player: Player, *, rope_hop: bool = False) -> bool:
    """Rows 5 of the gate: not throwing (``0x100``), not a hook (``0x8000``), not ``BUI1``."""
    return not (
        rope_hop or player.throw_active or player.hook_active or player.bui1_active
    )


def start(player: Player, up_held: bool) -> None:
    """The effect: state ``0x8000``; A iff Up is held and the hero is on the ground.  No sound, no
    count, no hop."""
    player.hook_active = True
    player.hook_a = bool(up_held and player.on_ground)
    player.hook_flag = False  # ``[0x46AB74]`` := 0


# --- creation and the updates (§2.60.d-f) ---------------------------------------------------


def make(player: Player, emit: Emit) -> Hook:
    """``0x42EC70``: the entity, on the hero, with the origin the keyframe stored."""
    hx, hy = feet(player)
    off = event_offset(player)
    assert off is not None
    hook = Hook(
        variant="A" if player.hook_a else "B",
        mirror=player.facing < 0,
        ox=hx + off[0],
        oy=hy + off[1],
        x=hx,
        y=hy,
    )
    player.hook, player.hook_flag = hook, True
    hook.locked = hook.variant == "B"
    emit(SND_STRETCH1, (hook.x, hook.y))
    return hook


def _free(player: Player, hook: Hook, *, end_flag: bool = True) -> None:
    hook.alive = False
    player.hook = None
    if end_flag:
        player.hook_flag = False


def update(
    hook: Hook,
    player: Player,
    anchors: Iterable,
    counts: list[int],
    emit: Emit,
    *,
    harmed: bool = False,
) -> bool:
    """One update of the entity (``0x42EDD0`` A / ``0x42F0F0`` B).  Returns the input lock
    ``0x52C52C`` for this tick (B: every update that does not release by harm)."""
    if hook.variant == "A":
        return _update_a(hook, player, anchors, counts, emit, harmed)
    return _update_b(hook, player, anchors, counts, emit, harmed)


def _extend(hook: Hook, emit: Emit) -> bool:
    """Extend / retract: ``len += spd``, the turn, the end of a miss (returns ``True``)."""
    hook.len += hook.spd
    if hook.len > TURN_LEN and hook.spd > 0:
        hook.spd = -SPEED
        emit(SND_STRETCH2, (hook.x, hook.y))
    return hook.len < MIN_LEN


def _update_a(hook, player, anchors, counts, emit, harmed) -> bool:
    if hook.spd > 0:
        target = search(hook, anchors, MASK_A)
        if target is not None:
            emit(SND_GRAB1, (hook.x, hook.y))
            emit(SND_STRETCH2, (hook.x, hook.y))
            hook.target, hook.spd = target, 0
            player.vx = player.vy = 0.0
            player.on_ground = False  # state |= 0x1
            delta = hook.y - target.y - 8
            hook.y += delta
            hook.len += delta  # the head sits at target.y + 8 whichever side it was on
            hook.clip = "HEL7"
            counts[SELECTION] -= 1  # 0x42EE64: the charge is spent here
    if hook.spd != 0 and _extend(hook, emit):  # the end of a miss
        _free(player, hook)
        player.hook_active = False  # 0x10000 is left set (the stale bit)
        return False
    if harmed:
        _free(player, hook)
        player.hook_active = False
        return False
    if hook.spd == 0:
        target = hook.target
        player.x += target.vx16 / FP
        player.y += target.vy16 / FP
        player.vx = player.vy = 0.0
        player.y -= PULL
        hook.len -= PULL
        if hook.len < 0:
            _free(player, hook)
            player.hook_active = False
            player.on_ground = False
            player.jump_straight = True  # state |= 0x1 | 0x2
            half = int(target.vy16 / 2)  # truncating
            player.vy = (half + A_RELEASE_VY) / FP
            player.vx = int(target.vx16 / 2) / FP
            player.jump_hold = 0
    return False


def _update_b(hook, player, anchors, counts, emit, harmed) -> bool:
    sign = -1 if hook.mirror else 1
    if hook.spd > 0:
        target = search(hook, anchors, MASK_B)
        if target is not None:
            emit(SND_STRETCH2, (hook.x, hook.y))
            emit(SND_GRAB1, (hook.x, hook.y))
            hook.target, hook.spd = target, 0
            set_clip(player, HEL1)
            player.vy, player.vx = B_LATCH_VY / FP, 0.0
            player.on_ground = False
            delta = (
                target.x - hook.x
            )  # the same sign for a left-facing hook (the original's quirk)
            hook.x += delta
            hook.len += delta
            hook.clip = "HEL3"
            counts[SELECTION] -= 1  # 0x42F1A8
    if hook.spd != 0 and _extend(hook, emit):  # the end of a miss
        _free(player, hook)
        set_clip(player, HEL4)
        return True
    if harmed:
        _free(player, hook)
        player.hook_active = False
        return False
    if hook.spd == 0:
        player.vy, player.vx = B_LATCH_VY / FP, 0.0
        player.x += sign * PULL
        hook.len -= PULL
        if hook.len < B_END_LEN:
            _free(player, hook, end_flag=False)  # 0x46AB74 stays 1 until the next use
            player.vx = sign * B_RELEASE_VX / FP
            player.vy = B_RELEASE_VY / FP
            player.jump_hold = 0
            player.on_ground = False
            player.jump_straight = False  # state |= 0x1, &= ~0x2
            player.hook_pos = HEL1_RELEASE_POS
            return True
        if player.hook_tag == HEL1 and pose_of(player) == 2:
            player.hook_pos = HEL_PIN_POS  # HEL1 is pinned on pose 2 during the pull
    return True


def draw_update(hook: Hook, player: Player) -> None:
    """The positions the hook's draw writes back (``+0x3C`` / ``+0x40``, §2.60.h)."""
    if hook.variant == "A":
        hook.x, hook.y = hook.ox, hook.oy - hook.len + 4
    else:
        hook.x = hook.ox + (-hook.len if hook.mirror else hook.len)
        hook.y = hook.oy + 2


# --- the tick (called by GameState.tick) ---------------------------------------------------


def step_hook(state: GameState, inp):
    """The entity phase (before the hero): the update, the release by harm, and the two input
    locks (B while the entity lives; A zeroes the pad from the tick after the press)."""
    player = state.player
    hook = player.hook
    lock = False
    if hook is not None:
        harmed = state.hurt_timer != 0 or state.death_timer != 0
        lock = update(
            hook,
            player,
            anchors_of(state),
            state.weapon_counts,
            lambda sound, where: state.emit_sound(sound, where),
            harmed=harmed,
        )
        hook.locked = lock
    if lock or (player.hook_active and player.hook_a):
        return type(inp)()
    return inp


def after_hero(state: GameState) -> None:
    """The hero's draw: the event keyframe refreshes the origin, the hook's draw writes the head,
    then (state on, flag clear, event pose) the hook is made — its first update is next tick."""
    player = state.player
    hook = player.hook
    off = event_offset(player) if player.hook_active else None
    if hook is not None:
        if off is not None:
            hx, hy = feet(player)
            hook.ox, hook.oy = hx + off[0], hy + off[1]
        draw_update(hook, player)
        return
    if off is not None and not player.hook_flag:
        make(player, lambda sound, where: state.emit_sound(sound, where))


def hook_report(state: GameState) -> str:
    """Numbers only: ``hook: state, variant, len, spd, head, target, count`` (one line)."""
    p = state.player
    h = p.hook
    count = state.weapon_counts[SELECTION]
    if h is None:
        return f"hook: none active {int(p.hook_active)} clip {p.hook_tag or '-'} count {count}"
    return (
        f"hook: {h.variant} len {h.len} spd {h.spd} head ({h.x}, {h.y}) "
        f"target {'-' if h.target is None else 'latched'} count {count}"
    )


# --- draw (§2.60.h) -------------------------------------------------------------------------


def _blit(
    fb,
    level,
    tag: str,
    pose_i: int,
    palettes,
    sprite_palette,
    x: int,
    y: int,
    left: bool = False,
    *,
    link: bool = False,
):
    """An entity draw adds the keyframe's offsets (mirrored about the origin); a chain ``link``
    goes to the bare draw primitive, which adds the frame's own hot spot and never mirrors."""
    pose = level.clip_pose(tag, pose_i)
    if pose is None:
        return
    pixels = pose.pixels
    dx, dy = pose.hot if link else (pose.dx, pose.dy)
    if left:
        pixels = anim_clip.mirrored(pixels)
        dx = 1 - pixels.width - dx
    slot = pose.palette_slot
    fb.blit_sprite(
        pixels.indices,
        pixels.width,
        pixels.height,
        sprite_palette if slot is None else palettes(slot),
        x + dx,
        y + dy,
    )


def draw_hook(
    fb, level, state: GameState, palettes, sprite_palette, cam_x: int, cam_y: int
) -> None:
    """Links (depth 1) then the head (depth 2); only B's head is mirrored (A never sets the
    flip bit, §2.60.d).  Clips come from the user's install."""
    h = state.player.hook
    if h is None:
        return
    link_clip = "HEL6" if h.variant == "A" else "HEL2"
    k = 0
    while h.len > 16 * k:
        if h.variant == "A":  # [V] 0x42F020: y = oy - 16 k - 4
            x, y = h.ox, h.oy - 16 * k - 4
        else:  # [V] 0x42F350: x = ox + 16 k - 16 (right) / ox - 16 k (left), y = oy - 8
            x = h.ox - 16 * k if h.mirror else h.ox + 16 * k - 16
            y = h.oy - 8
        _blit(
            fb,
            level,
            link_clip,
            1,
            palettes,
            sprite_palette,
            x - cam_x,
            y - cam_y,
            link=True,
        )
        k += 1
    if h.len >= 16:
        _blit(
            fb,
            level,
            h.clip,
            0,
            palettes,
            sprite_palette,
            h.x - cam_x,
            h.y - cam_y,
            h.mirror and h.variant == "B",
        )


# --- snapshot -------------------------------------------------------------------------------


def capture_hook(player: Player) -> dict:
    h = player.hook
    return {
        "active": player.hook_active,
        "a": player.hook_a,
        "tag": player.hook_tag,
        "pos": player.hook_pos,
        "fin": player.hook_fin,
        "flag": player.hook_flag,
        "entity": None
        if h is None
        else {
            "variant": h.variant,
            "mirror": h.mirror,
            "ox": h.ox,
            "oy": h.oy,
            "x": h.x,
            "y": h.y,
            "len": h.len,
            "spd": h.spd,
            "target": _target_key(h.target),
            "clip": h.clip,
            "locked": h.locked,
        },
    }


def _target_key(target) -> list | None:
    """The anchor's identity for a restore: ``[kind, index]`` (the anchors are rebuilt)."""
    return getattr(target, "hook_key", None) if target is not None else None


def restore_hook(state: GameState, data: dict) -> None:
    player = state.player
    player.hook_active = bool(data.get("active", False))
    player.hook_a = bool(data.get("a", False))
    player.hook_tag = data.get("tag", "")
    player.hook_pos = data.get("pos", 0)
    player.hook_fin = bool(data.get("fin", False))
    player.hook_flag = bool(data.get("flag", False))
    e = data.get("entity")
    player.hook = None
    if e:
        hook = Hook(
            variant=e["variant"], mirror=e["mirror"], ox=e["ox"], oy=e["oy"], x=e["x"], y=e["y"],
            len=e["len"], spd=e["spd"], clip=e["clip"], locked=e.get("locked", False),
        )  # fmt: skip
        key = e.get("target")
        if key is not None:
            for a in anchors_of(state):
                if getattr(a, "hook_key", None) == list(key):
                    hook.target = a
        player.hook = hook
