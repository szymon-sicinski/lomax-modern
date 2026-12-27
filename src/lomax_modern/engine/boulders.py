"""``Boulders`` (§2.57.e, LV-14b; init ``0x428AB0``, update ``0x428B60``, draw ``0x428D40``, the
shower ``0x428DC0`` / ``0x429050``): a warning sign and a spawner of bouncing rocks.

The object sits unseen in the level.  Once the hero is in its plane it is *armed* (a latch) and
counts: for the first 120 updates a pulsing warning sign is drawn on the side the rocks come from
(screen-fixed: 40 px from the left edge, or 40 px from the right edge when they come from the
right), and every ``p1`` updates a **shower** is made: three rocks (``EINS``, ``ZWEI``, ``DREI``,
ground offsets 20 / 15 / 10) that start just outside the screen on the ``side`` the flag names and
roll across it at ``655 * p0`` / 65536 px a tick plus a random extra.  A rock falls (gravity 0.125,
cap 6.0), bounces on any floor within 10 px below its foot without losing speed (sound ``0x61``,
a small random jitter, a camera shake bump), turns the way it rolls, and hurts the hero the tick
its centre lies inside his box (closed test, no stomp, no spin exemption).  It touches nothing
else.  The shower ends when every rock is below the screen or past the far edge.

Order in a tick (§2.57.f): the showers update first, the objects after them (a shower made now
first updates on the next tick [H]), all before the hero.

Grades: [V] an instruction carries it, [M] measured from the data, [H] a guess, named in
:data:`RULES_LINE`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD, _inside
from .sound import SND_ROCKHITX

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

SIGN_TICKS = 120  # [V] +0x9C := 120
PULSE_PERIOD = 31  # [V] n := (n + 1) mod 31
SPEED_UNIT = 655  # [V] +0x84 := 655 * p0 (16.16)
ROCK_COUNT = 3
GROUND_OFFSETS = (20, 15, 10)  # [V] k of EINS, ZWEI, DREI
GRAVITY16 = 0x2000  # [V] 0.125
VY_CAP16 = 0x60000  # [V] 6.0
START_VY16 = -0x1E00  # [V] (rnd & 31) - 0x1E00
BOUNCE_DEPTH = 10  # [V] (y + k) - floor < 10
JITTER_BASE = 0xF00  # [V] ((rnd & 31) << 8) - 0xF00
SPAWN_LEFT_DX = -80  # [V] side 1: cam_x - 80 + (rnd & 31)
SPAWN_RIGHT_DX = 350  # [V] side 0: cam_x + 350 + (rnd & 31), at a 320 px screen
SIDE0_GATE = 100  # [V] no shower once the camera's right edge is past x + 100 (side 0)
SHAKE_MAX = 4  # [V] 0x59E93C += 2 only below 4
SHAKE_STEP = 2
FLOOR_PROBE_ROWS = 4  # [V] 0x413B90(plane, x, y + k, 4)
BOTTOM = 290  # [V] cam_y + 290: a rock below it is dead, a bounce below it shakes nothing
SIGN_X_LEFT, SIGN_X_RIGHT_FROM_EDGE, SIGN_Y = 40, 40, 80  # [V] 40 / 280 of a 320 px screen
SIGN_SCALE_BASE, SIGN_SCALE_STEP = 1000, 10  # [V] 1000 + 10 * |n - 15|
BASE_VIEW_W = 320  # the original's screen width: right-edge numbers move with state.view_w

RULES_LINE = (
    "boulders rules [V §2.57.e]: armed once the hero is in the plane (a latch); a pulsing sign "
    "(scale 1.000-1.150, period 31) at 40 px from the side the rocks come from for 120 updates; "
    "a shower of 3 rocks every p1 updates (flag bit 0: from the left; else from the right, none "
    "once the camera's right edge is past x + 100), vx = 655 * p0 / 65536 + 0-0.48 px/tick, "
    "gravity 0.125 (cap 6.0), a bounce within 10 px of a floor keeps the speed (+-0.059 jitter), "
    "sound 0x61, shake +2 below 4; hurts by a closed point-in-box test (no stomp, SPIN / TUMB "
    "no shield), touches no enemy; [H]: the random stream (the engine's boom stream stands for "
    "0x43AAD0), the wake phases, the pool test, a shower's first update, the sign's scale pivot, "
    "the rotation unit and pivot (Q93 b), the shake bump's y, a widescreen's right edge"
)


@dataclass
class Rock:
    """One rock: 16.16 position and speed, the rotation phase and its step."""

    x16: int
    y16: int
    vx16: int
    vy16: int
    phase: int
    spin: int

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class Boulders:
    """One ``Boulders`` placement; its showers are separate entities the window never releases."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    speed16: int = 0  # 655 * p0
    period: int = 0  # p1
    side: int = 0  # flags & 1: 1 = the rocks come from the left
    spawned: bool = False
    released: bool = False
    armed: bool = False  # +0x98
    n: int = 0  # +0x94: the sign's pulse phase
    sign_timer: int = SIGN_TICKS  # +0x9C
    counter: int = 0  # +0x80
    showers: list[list[Rock]] = field(default_factory=list)

    @property
    def window(self) -> int:
        """The spawn / despawn class: the field of flag bits 8-9 (``+0x62``)."""
        return (self.flags >> 8) & 3

    @property
    def sign_visible(self) -> bool:
        """``+0x58`` bit ``0x4`` clear: armed and the timer not yet run out."""
        return self.spawned and self.armed and self.sign_timer > 0

    @property
    def sign_scale(self) -> int:
        return SIGN_SCALE_BASE + SIGN_SCALE_STEP * abs(self.n - 15)


def _signed16(word: int) -> int:
    return (int(word) ^ 0x8000) - 0x8000


def new_boulders(level: Level) -> list[Boulders]:
    """One unspawned object per ``Boulders`` placement when the art resolved."""
    if getattr(level, "boulders_art", None) is None:
        return []
    out: list[Boulders] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "boulders":
            continue
        params = [_signed16(w) for w in tuple(entry.params)[:2]] + [0, 0]
        out.append(
            Boulders(
                index=len(out),
                gnmy_index=gnmy_index,
                place_x=entry.x,
                place_y=entry.y,
                flags=entry.flags,
                speed16=SPEED_UNIT * params[0],
                period=params[1],
                side=entry.flags & 1,
            )
        )
    return out


def init_boulders(b: Boulders) -> None:
    """The init ``0x428AB0``, run at every (re)spawn: disarmed, the sign timer full."""
    b.spawned, b.released = True, False
    b.armed = False
    b.n = 0
    b.sign_timer = SIGN_TICKS
    b.counter = b.period


def _right_edge(state: GameState) -> int:
    return state.camera.cam_x + state.view_w


def make_shower(state: GameState, b: Boulders) -> list[Rock]:
    """The three rocks of ``0x428B60``: five draws of the shared stream each, in this order."""
    cam, rnd = state.camera, state.boom_rand
    rocks: list[Rock] = []
    for _ in range(ROCK_COUNT):
        if b.side:
            x = cam.cam_x + SPAWN_LEFT_DX + (rnd() & 31)
        else:
            x = _right_edge(state) + (SPAWN_RIGHT_DX - BASE_VIEW_W) + (rnd() & 31)
        y = cam.cam_y + (rnd() & 127)
        extra = rnd() & 0x7C00
        vx = extra + b.speed16 if b.side else -(extra + b.speed16)
        vy = (rnd() & 31) + START_VY16
        spin = 12 + (rnd() & 7)
        rocks.append(Rock(x << 16, y << 16, vx, vy, 0, spin))
    return rocks


def update_boulders(state: GameState, b: Boulders) -> None:
    """The update ``0x428B60``: arm, count, and every ``p1`` updates make a shower."""
    from .lemming import POOL_SLOTS, pool_used

    if not state.player.away:
        b.armed = True  # [V] 0x428B79: the hero in its plane; it stays armed after he leaves
    if not b.armed:
        return
    b.n = (b.n + 1) % PULSE_PERIOD
    if b.sign_timer > 0:
        b.sign_timer -= 1
    b.counter -= 1
    if b.counter != 0:
        return
    b.counter = b.period
    if not b.side and _right_edge(state) > b.place_x + SIDE0_GATE:
        return
    if pool_used(state) >= POOL_SLOTS:  # 0x412800 finds no slot: no shower, silently [H]
        return
    b.showers.append(make_shower(state, b))


def _hurt_by_rock(state: GameState, x: int, y: int) -> None:
    """``0x412E30`` when the rock's centre is inside the hero's box (closed, no exemption)."""
    from .contact import (
        HURT_BY_BOULDERS,
        boxes_touch,
        hero_box,
        hero_hurtable,
        hurt_hero,
    )
    from .state import _feet, select_clip

    if not hero_hurtable(state):  # death, hurt timer, freeze word, plane: §2.57.e's gate
        return
    player = state.player
    feet = _feet(player)
    box = hero_box(select_clip(player)[0], player.facing)
    if not boxes_touch(box, feet, (0, 0, 0, 0), (x, y)):
        return
    effect = hurt_hero(state, feet, x, (x, y), HURT_BY_BOULDERS)
    state.contacts.append(f"contact at tick {state.tick_count}: falling rock, effect {effect}")


def update_shower(state: GameState, b: Boulders, rocks: list[Rock]) -> bool:
    """The shower's update ``0x428DC0``; ``True`` while any rock is alive."""
    level, cam, rnd = state.level, state.camera, state.boom_rand
    view_w = state.view_w
    alive = False
    for rock, k in zip(rocks, GROUND_OFFSETS):
        rock.vy16 = min(rock.vy16 + GRAVITY16, VY_CAP16)
        rock.x16 += rock.vx16
        rock.y16 += rock.vy16
        x, y = rock.x, rock.y
        _hurt_by_rock(state, x, y)
        found = level.floor_probe(x, y + k, FLOOR_PROBE_ROWS)
        if found is not None and found[0] <= y + k and (y + k) - found[0] < BOUNCE_DEPTH:
            state.emit_sound(SND_ROCKHITX, (x, y), lock=10)
            rock.y16 = (found[0] - k) << 16
            rock.vy16 = -rock.vy16  # the whole speed back: no damping
            rock.vx16 += ((rnd() & 31) << 8) - JITTER_BASE
            rock.vy16 += ((rnd() & 31) << 8) - JITTER_BASE
            reach = 200 + (view_w - BASE_VIEW_W) // 2
            if (
                abs(x - cam.cam_x - view_w // 2) < reach
                and cam.cam_y + BOTTOM > y + k
                and state.shake < SHAKE_MAX
            ):
                state.shake += SHAKE_STEP
        rock.phase += rock.spin if rock.vx16 < 0 else -rock.spin
        far = x < _right_edge(state) + 80 if b.side else x > cam.cam_x - 80
        alive |= y + k < cam.cam_y + BOTTOM and far
    return alive


def step_boulders(state: GameState) -> None:
    """Showers, then spawn -> update -> despawn of the objects (§2.13.f)."""
    objects = state.entities.boulders
    if not objects or state.game_over:
        return
    tick = state.tick_count
    for b in objects:
        b.showers = [r for r in b.showers if update_shower(state, b, r)]
    for b in objects:
        if (
            tick % SPAWN_PERIOD == b.window  # [H] phase
            and not b.spawned
            and _inside(state, b.place_x, b.place_y, MEGA_MARGINS[b.window])
        ):
            init_boulders(b)
    for b in objects:
        if b.spawned:
            update_boulders(state, b)
    for b in objects:
        if (
            b.spawned
            and b.window < DESPAWN_PERIOD  # field 3 never despawns
            and tick % DESPAWN_PERIOD == b.window  # [H] phase
            and not _inside(state, b.place_x, b.place_y, MEGA_MARGINS[b.window])
        ):
            b.spawned, b.released = False, True  # a respawn re-runs the init: disarmed again


# --- draw --------------------------------------------------------------------------------------


def _scaled(layer, scale: int):
    """``(indices, width, height, dx, dy)`` of ``layer`` at ``scale`` / 1000, about its origin
    (nearest neighbour; the pivot of the original's scale is not read [H])."""
    width = max(1, (layer.width * scale + 500) // 1000)
    height = max(1, (layer.height * scale + 500) // 1000)
    cols = [min(layer.width - 1, (c * 1000) // scale) for c in range(width)]
    rows = [min(layer.height - 1, (r * 1000) // scale) for r in range(height)]
    indices = tuple(layer.indices[r * layer.width + c] for r in rows for c in cols)
    return indices, width, height, (layer.dx * scale) // 1000, (layer.dy * scale) // 1000


def draw_boulder_signs(fb, state: GameState, palettes) -> None:
    """Depth ``-1`` (in front of everything): the pulsing sign, screen-fixed."""
    art = getattr(state.level, "boulders_art", None)
    if art is None:
        return
    for b in state.entities.boulders:
        if not b.sign_visible:
            continue
        sx = SIGN_X_LEFT if b.side else state.view_w - SIGN_X_RIGHT_FROM_EDGE
        for layer in art.warn.poses[0]:
            slot = art.warn.palette_slot if layer.palette_slot is None else layer.palette_slot
            indices, w, h, dx, dy = _scaled(layer, b.sign_scale)
            fb.blit_sprite(indices, w, h, palettes(slot), sx + dx, SIGN_Y + dy)


def draw_boulder_rocks(fb, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Depth index 2 (152): each rock turned about its centre, at its integer position."""
    from .rotate import draw_rotated

    art = getattr(state.level, "boulders_art", None)
    if art is None:
        return
    for b in state.entities.boulders:
        for rocks in b.showers:
            for rock, clip in zip(rocks, art.rocks):
                pivot = (rock.x - cam_x, rock.y - cam_y)
                for layer in clip.poses[0]:
                    slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
                    draw_rotated(
                        fb, palettes(slot), layer.indices, layer.width, layer.height,
                        pivot, layer.dx, layer.dy, rock.phase,
                    )  # fmt: skip


def turn_ahead(art, palettes) -> Iterator[None]:
    """Turn the rocks to one more angle per step, so that a shower finds them ready."""
    from .rotate import ROT_UNITS_PER_TURN, turned

    for angle in range(ROT_UNITS_PER_TURN):
        for clip in art.rocks:
            for layer in clip.poses[0]:
                slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
                size = layer.width, layer.height, layer.dx, layer.dy
                turned(palettes(slot), layer.indices, *size, angle)
                yield


# --- report and snapshot -----------------------------------------------------------------------


def boulders_report(state: GameState) -> str:
    """The ``boulders:`` block of the slice report; empty without a ``Boulders`` object."""
    objects = state.entities.boulders
    if not objects:
        return ""
    awake = sum(b.spawned for b in objects)
    falling = sum(len(b.showers) for b in objects)
    lines = [f"boulders: {len(objects)} placements, {awake} awake, {falling} showers falling"]
    for b in objects:
        what = "armed" if b.spawned and b.armed else "awake" if b.spawned else "not awake"
        lines.append(
            f"  boulders {b.index}: ({b.place_x}, {b.place_y}) from the "
            f"{'left' if b.side else 'right'}, every {b.period} ticks, {what}"
        )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


_FIELDS = ("spawned", "released", "armed", "n", "sign_timer", "counter")
_BOOLS = frozenset({"spawned", "released", "armed"})


def boulders_to_tuple(b: Boulders) -> tuple:
    """:data:`_FIELDS` as integers, then the showers, each a tuple of rock tuples."""
    return (
        *(int(getattr(b, name)) for name in _FIELDS),
        tuple(
            tuple((r.x16, r.y16, r.vx16, r.vy16, r.phase, r.spin) for r in rocks)
            for rocks in b.showers
        ),
    )


def capture_boulders(state: GameState) -> dict:
    return {"boulders": tuple(boulders_to_tuple(b) for b in state.entities.boulders)}


def restore_boulders(state: GameState, snapshot: Snapshot) -> None:
    objects = state.entities.boulders = new_boulders(state.level)
    if len(snapshot.boulders) != len(objects):
        return
    for b, data in zip(objects, snapshot.boulders):
        n = len(_FIELDS)
        for name, value in zip(_FIELDS, data[:n]):
            setattr(b, name, bool(value) if name in _BOOLS else value)
        b.showers = [[Rock(*rock) for rock in rocks] for rocks in data[n]]
