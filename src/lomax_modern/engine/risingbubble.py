"""``Bubble`` (LV-24): a spawner of rising bubbles the airborne hero rides and pops.

Implements ``docs/file-formats.md`` §2.61.a, e, f, g (record 46, ``0x421CA0``-``0x4221B8``).  Not
the ``BUI1`` platform of §2.45 (:mod:`bubble`: the hero's weapon 4) and not the water's ``BUBL``
droplets (:mod:`water`).  Tags: [V] verified in the exe, [M] measured / emulated, [H] hypothesis,
[derived] computed.  Each ``[H]`` is named in :data:`RULES_LINE`, which the slice report prints.

Order, as in the original: the entities update (the object pass) *before* the hero, so
:func:`step_rising_bubbles` runs in :meth:`GameState.tick` next to the Magic boxes.  A carried
hero is held like a rope hero (state ``0x10``, :attr:`Player.in_bubble`: no input of his own, no
motion of his own); the bubble writes his position and the ``DROW`` clip is drawn.  The bubble
is never a platform (``0x413510`` is not called).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from ..renderer import derived
from .ballon import scaled_layer
from .boom import trunc_div
from .confetti import MsvcRand
from .entities import VIEW_H, BubbleSpawner, Input, RisingBubble
from .lemming import PLOP_POSES, PLOP_RATE, POOL_SLOTS, _blit_pose, pool_used
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD
from .sound import SND_HUP
from .water import surface

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

SPAWNER_FIELD = (
    0  # [derived] +0x62 is not written: the placement's 2-bit field (0 for all four)
)
BUBBLE_FIELD = 1  # [V] the child's +0x62 := 1: margins 160 x 110
SPAWN_DY = 0x118  # [V] y := the plane's camera y + 280 (40 px below the screen)
SPAWN_X_MASK = 0x3F  # [V] x := spawner x + ((v ^ ...) & 0x3F) - 0x20
SPAWN_X_BIAS = 0x20
RISE16 = -0x10000  # [V] vy := -1.0
SWAY_MASK = 0x40  # [V] target vx = +1.0 when age & 0x40, else -1.0
SWAY_TARGET16 = 0x10000
SWAY_STEP16 = 0x800  # [V] approach(vx, target, 0x800)
CAPTURE_DX = 12  # [V] |hero x - x| < 12
CAPTURE_DY = 16  # [V] |hero y - y - 20| < 16
HERO_DY = 20  # [V] the hero's feet ride 20 px below the bubble's y
CARRY_VX_STEP16 = 0x80  # [V] approach(vx, 0, 0x80)
CARRY_G16 = 0x800  # [V] vy += 1/32 per carried tick
POP_PROBE_DY = 25  # [V] the landing probe and the water test use y + 25
POP_VY_HELD = -6.0  # [V] the pop with the jump held
POP_HOLD_HELD = 0x9800  # [V] 0x59E94C := 0x9800 (held pop only)
POP_VY = -5.0  # [V] the pop without the jump
POP_HOLD = 0  # [V] 0x59E94C := 0
SCALE_BASE = 1000  # [V] draw scale = 1000 + S[(age & 31) * 32] / 128 (872 ... 1128)
SCALE_DIV = 128
SCALE_PHASE = 16  # [V] the y scale runs 16 ticks behind
DROW_POSE_TICKS = (
    8  # [H] the DROW clip's pose step (the rate is not read); as the water's
)

RULES_LINE = (
    "bubble rules [V §2.61.e, M]: the spawner (class 0, 80 x 80 window, one child at its first "
    "update and every p0 updates after) makes a child at x +-32 and camera y + 280 (40 px below "
    "the view), vy -1.0, sway to +-1.0 by age & 0x40 (step 1/32); the airborne hero with "
    "|dx| < 12, |dy - 20| < 16, hurt timer <= 0 and no death timer is captured before the move "
    "(the capture tick does not move the bubble), carried with his offsets stepping 1 toward 0, "
    "bubble vx toward 0 by 1/512, vy += 1/32 (it rises 16.5 px, then sinks), the DROW clip; "
    "pop on a new jump press, a hurt timer > 0, a floor probe at y + 25 (only while vy >= 0) or "
    "the water surface <= y + 25: vy -6.0 / hold 0x9800 / sound HUP with the jump held, else vy "
    "-5.0 / hold 0; never a platform; the bubble's window is 160 x 110; a popped bubble becomes "
    "the Lemming PLOP star where it was (5 poses at rate 92, 14 draws), a bubble leaving its "
    "window has none; "
    "[H, Q114 e-g]: the x offset uses the engine's own stream (range -32 ... +31, the original's "
    "seed is shared), the spawn / despawn phases (tick % 4 == 0 / tick % 3 == 0 for the "
    "spawner, % 3 == 1 for the bubble) as the Mega platform's, a child is made only while the "
    "shared 61-slot pool has room, a bubble's age does not count while it carries (the draw "
    "scale holds), the DROW pose step is 8 ticks, a carried hero keeps the water state he "
    "had (no clear at the pop), a dying hero is released with the puff but no launch, the "
    "puff holds no pool slot and is not saved, the draw depth is in front of the hero, the "
    "sine table is read "
    "from LOMAX.EXE (no table = scale 1000)"
)


def new_bubble_spawners(level: Level) -> list[BubbleSpawner]:
    """One :class:`BubbleSpawner` per ``Bubble`` placement (``p0`` is the period, §2.61.e)."""
    out: list[BubbleSpawner] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) == "risingbubble":
            period = entry.params[0] if getattr(entry, "params", None) else 0
            out.append(
                BubbleSpawner(
                    len(out),
                    gnmy_index,
                    entry.x,
                    entry.y,
                    period,
                    rng_state=len(out) + 1,
                )
            )
    return out


def _approach(value: int, target: int, step: int) -> int:
    """``0x413A80``: move ``value`` toward ``target`` by at most ``step``."""
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


def _feet_int(state: GameState) -> tuple[int, int]:
    p = state.player
    return int(p.x + p.width / 2.0), int(p.y + p.height)


def _inside(state: GameState, x: int, y: int, field: int) -> bool:
    cam = state.camera
    mx, my = MEGA_MARGINS[field]
    return (
        cam.cam_x - mx <= x <= cam.cam_x + state.view_w + mx
        and cam.cam_y - my <= y <= cam.cam_y + VIEW_H + my
    )


def make_bubble(state: GameState, spawner: BubbleSpawner) -> RisingBubble | None:
    """``0x412800`` + ``0x421D06``-``0x421DDA``; ``None`` (nothing made) when the pool is full."""
    if pool_used(state) + len(state.entities.rising_bubbles) >= POOL_SLOTS:  # [H]
        return None
    rng = MsvcRand(spawner.rng_state)
    offset = (rng() & SPAWN_X_MASK) - SPAWN_X_BIAS
    spawner.rng_state = rng.state
    spawner.children += 1
    bubble = RisingBubble(
        (spawner.x + offset) << 16,
        (state.camera.cam_y + SPAWN_DY) << 16,
        0,
        RISE16,
        spawner=spawner.index,
    )
    state.entities.rising_bubbles.append(bubble)
    return bubble


def update_spawner(state: GameState, spawner: BubbleSpawner) -> None:
    """``0x421CD0``: the countdown; a child at the first update and every ``p0`` after."""
    if spawner.countdown > 0:
        spawner.countdown -= 1
    if spawner.countdown != 0:
        return
    if make_bubble(state, spawner) is not None:
        spawner.countdown = spawner.period


def _can_capture(state: GameState, b: RisingBubble, fx: int, fy: int) -> bool:
    p = state.player
    return (
        abs(fx - b.x) < CAPTURE_DX
        and abs(fy - b.y - HERO_DY) < CAPTURE_DY
        and not p.on_ground
        and not p.on_rope
        and not p.in_box
        and not p.in_bubble
        and state.death_timer == 0
        and state.hurt_timer <= 0
        and not state.forced_run
        and state.crossing is None
    )


def _capture(state: GameState, b: RisingBubble, fx: int, fy: int) -> None:
    p = state.player
    b.carried = True
    b.vx16 = trunc_div(round(p.vx * 65536), 2)  # the hero's vx / 2, toward 0
    b.off_x = fx - b.x
    b.off_y = fy - b.y - HERO_DY
    p.in_bubble = True
    p.bubble_age = 0
    p.cancel_spin()  # 0x59F164 := 0x498F70 := 0
    p.hurt_clip, p.hurt_phase, p.knockback_vx = "", 0, 0.0


def _step_toward_zero(v: int) -> int:
    return v - 1 if v > 0 else v + 1 if v < 0 else 0


def _write_hero(state: GameState, b: RisingBubble) -> None:
    p = state.player
    p.x = (b.x + b.off_x) - p.width / 2.0
    p.y = float((b.y + b.off_y + HERO_DY) - p.height)


def release_hero(state: GameState) -> None:
    p = state.player
    p.in_bubble = False
    p.bubble_age = 0


def _burst(state: GameState, b: RisingBubble) -> None:
    """``0x42203D``-``0x422069``: the bubble becomes ``Lemming`` ``PLOP`` where it is (update
    ``0x42FD20``, draw 0).  ``[x, y, 8.8 pose position]``; cosmetic, not in the snapshot."""
    state.entities.bubble_puffs.append([b.x, b.y, 0])


def _update_puffs(state: GameState) -> None:
    """``0x42FD20``: advance the clip, release at the wrap."""
    puffs = state.entities.bubble_puffs
    for puff in puffs:
        puff[2] += PLOP_RATE
    puffs[:] = [puff for puff in puffs if puff[2] < PLOP_POSES << 8]


def _pop(state: GameState, b: RisingBubble, inp: Input) -> None:
    """``0x421FE1``-``0x42206B``: the hero's state and launch, then the bubble's burst."""
    p = state.player
    _burst(state, b)
    release_hero(state)
    p.on_ground = False
    p.jump_straight = True
    p.on_pad = False
    if inp.jump:  # the jump mask and the held word
        p.vy = POP_VY_HELD
        p.jump_hold = POP_HOLD_HELD
        state.emit_sound(SND_HUP, None)
    else:
        p.vy = POP_VY
        p.jump_hold = POP_HOLD


def _floor_pops(state: GameState, b: RisingBubble) -> bool:
    from .bubble import floor_at, pops

    y = b.y + POP_PROBE_DY
    return pops(b.vy16, y, floor_at(state, b.x, y))


def _update_carried(state: GameState, b: RisingBubble, inp: Input) -> bool:
    """§2.61.e *Carried* and *Pop*; ``False`` when the bubble popped."""
    p = state.player
    b.x16 += b.vx16
    b.y16 += b.vy16
    b.off_x = _step_toward_zero(b.off_x)
    b.off_y = _step_toward_zero(b.off_y)
    _write_hero(state, b)
    b.vx16 = _approach(b.vx16, 0, CARRY_VX_STEP16)
    b.vy16 += CARRY_G16
    p.bubble_age += 1
    if state.death_timer > 0:  # [H] not in the original: released, no launch
        _burst(state, b)  # the original pops here too (a death sets the hurt timer)
        release_hero(state)
        return False
    locked = state.exit_run is not None or state.forced_run
    press = inp.jump and not p.prev_jump and not locked
    if (
        _floor_pops(state, b)
        or surface(state) <= b.y + POP_PROBE_DY
        or state.hurt_timer > 0
        or press
    ):
        _pop(state, b, inp)
        return False
    return True


def _update_free(state: GameState, b: RisingBubble) -> bool:
    """§2.61.e *Free bubble*; ``False`` when released outside its window."""
    fx, fy = _feet_int(state)
    if _can_capture(state, b, fx, fy):
        _capture(state, b, fx, fy)  # before the move; this tick does nothing else
        return True
    b.age += 1
    b.x16 += b.vx16
    b.y16 += b.vy16
    target = SWAY_TARGET16 if b.age & SWAY_MASK else -SWAY_TARGET16
    b.vx16 = _approach(b.vx16, target, SWAY_STEP16)
    return not (
        state.tick_count % DESPAWN_PERIOD == BUBBLE_FIELD  # [H] phase
        and not _inside(state, b.x, b.y, BUBBLE_FIELD)
    )


def step_rising_bubbles(state: GameState, inp: Input) -> None:
    """The spawners' and bubbles' update, before the hero: bubbles in slot order, then the
    spawners (a child made on tick K first updates on K + 1)."""
    ents = state.entities
    if state.camera is None or not (
        ents.bubble_spawners or ents.rising_bubbles or ents.bubble_puffs
    ):
        return
    tick = state.tick_count
    _update_puffs(state)  # first: a burst made on tick K first updates on K + 1
    kept = []
    for b in ents.rising_bubbles:
        alive = _update_carried(state, b, inp) if b.carried else _update_free(state, b)
        if alive:
            kept.append(b)
    ents.rising_bubbles[:] = kept
    for s in ents.bubble_spawners:
        if (
            tick % SPAWN_PERIOD == SPAWNER_FIELD  # [H] phase
            and not s.spawned
            and _inside(state, s.x, s.y, SPAWNER_FIELD)
        ):
            s.spawned, s.countdown = True, 0
    for s in ents.bubble_spawners:
        if s.spawned:
            update_spawner(state, s)
    for s in ents.bubble_spawners:
        if (
            s.spawned
            and tick % DESPAWN_PERIOD == SPAWNER_FIELD  # [H] phase
            and not _inside(state, s.x, s.y, SPAWNER_FIELD)
        ):
            s.spawned = False


def draw_scales(table, age: int) -> tuple[int, int]:
    """The draw's per-mille scale (x, y): ``1000 + S[(age & 31) * 32] / 128`` and the y scale 16
    ticks behind; ``(1000, 1000)`` without the sine table [H]."""
    if not table:
        return SCALE_BASE, SCALE_BASE
    sx = SCALE_BASE + trunc_div(table[(age & 31) * 32], SCALE_DIV)
    sy = SCALE_BASE + trunc_div(table[((age + SCALE_PHASE) & 31) * 32], SCALE_DIV)
    return sx, sy


def scaled_xy(layer, sx: int, sy: int):
    """``(indices, width, height, dx, dy)`` of ``layer`` scaled by ``sx`` / ``sy`` per mille,
    nearest neighbour, about the entity's origin (the isotropic case is :func:`scaled_layer`)."""
    if sx == sy:
        return scaled_layer(layer, sx)
    w = max(1, layer.width * sx // 1000)
    h = max(1, layer.height * sy // 1000)
    px = layer.indices

    def scale() -> tuple:
        rows = [min(layer.height - 1, j * 1000 // sy) * layer.width for j in range(h)]
        cols = [min(layer.width - 1, i * 1000 // sx) for i in range(w)]
        return tuple(px[r + c] for r in rows for c in cols)

    # once per (art, scale), as in scaled_layer: a new tuple every frame rebuilds its stamp
    out = derived(px, ("per-mille-xy", sx, sy, layer.width, layer.height), scale)
    return out, w, h, layer.dx * sx // 1000, layer.dy * sy // 1000


def draw_rising_bubbles(fb, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Every bubble, in front of the hero [H depth]: the ``EINS`` pose, each layer through its
    own slot, scaled about the origin by the age's sine.  Then the bursts, unscaled."""
    plop = state.level.lemming_clips.get("Lemming.PLOP")
    if plop is not None:
        for x, y, pos in state.entities.bubble_puffs:
            _blit_pose(fb, plop, pos >> 8, palettes, x - cam_x, y - cam_y, False)
    bubbles = state.entities.rising_bubbles
    if not bubbles:
        return
    spawners = state.entities.bubble_spawners
    table = state.level.wheel_sine or state.level.sine_table  # the same exe table
    for b in bubbles:
        art = state.level.bubble_art.get(spawners[b.spawner].gnmy_index)
        if art is None or not art.fish.poses:
            continue
        sx, sy = draw_scales(table, b.age)
        for layer in art.fish.poses[0]:
            slot = (
                art.fish.palette_slot
                if layer.palette_slot is None
                else layer.palette_slot
            )
            indices, w, h, dx, dy = scaled_xy(layer, sx, sy)
            fb.blit_sprite(
                indices, w, h, palettes(slot), b.x - cam_x + dx, b.y - cam_y + dy
            )


def rising_bubbles_report(state: GameState) -> str:
    """The ``bubbles:`` block of the slice report; empty without a ``Bubble`` placement."""
    spawners = state.entities.bubble_spawners
    if not spawners:
        return ""
    head = (
        f"bubbles: {len(spawners)} spawners, {sum(s.spawned for s in spawners)} spawned, "
        f"{sum(s.children for s in spawners)} bubbles made, "
        f"{sum(b.carried for b in state.entities.rising_bubbles)} carrying"
    )
    return f"{head}\n  {RULES_LINE}"


def capture_rising_bubbles(state: GameState) -> dict:
    """The LV-24 fields of a :class:`Snapshot`; the carried hero's pose age rides with his bubble."""
    ents = state.entities
    age = state.player.bubble_age
    return {
        "bubble_spawners": tuple(
            (int(s.spawned), s.countdown, s.children, s.rng_state)
            for s in ents.bubble_spawners
        ),
        "rising_bubbles": tuple(
            (
                b.x16,
                b.y16,
                b.vx16,
                b.vy16,
                b.age,
                int(b.carried),
                b.off_x,
                b.off_y,
                b.spawner,
                age if b.carried else 0,
            )
            for b in ents.rising_bubbles
        ),
    }


def restore_rising_bubbles(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild the spawners from the level, then apply the snapshot's fields (none: all fresh)."""
    ents = state.entities
    ents.bubble_spawners = new_bubble_spawners(state.level)
    ents.rising_bubbles = []
    ents.bubble_puffs = []  # cosmetic: not saved, a restored run has none
    state.player.in_bubble = False
    state.player.bubble_age = 0
    if len(snapshot.bubble_spawners) == len(ents.bubble_spawners):
        for s, (spawned, s.countdown, s.children, s.rng_state) in zip(
            ents.bubble_spawners, snapshot.bubble_spawners
        ):
            s.spawned = bool(spawned)
    for data in snapshot.rising_bubbles:
        b = RisingBubble(*data[:5], bool(data[5]), *data[6:9])
        ents.rising_bubbles.append(b)
        if b.carried:
            state.player.in_bubble = True
            state.player.bubble_age = data[9]
