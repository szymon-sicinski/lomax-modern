"""Henchlemming contact with the hero (FL15): overlap, stomp bounce, hurt, death.

Implements ``docs/file-formats.md`` §2.13.g (contact and death), §2.10.d (hurt
routine ``0x412E30``, death timer) and §2.10.c (hero clip boxes).  Tags: [V]
verified, [M] measured, [H] hypothesis (unread in the original).

There is **no kill** here: a stomp is only a harmless bounce and the enemy is
never modified by contact (the kill is FL15d).  The ``SPIN``/``TUMB`` hero clips,
in which the original makes no contact, do not exist yet; :func:`hero_box` is the
hook where they would return ``None`` [H].  No random number is drawn.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .confetti import start_burst
from .entities import SPIN_BOX, Henchlemming, Input, Player
from .sound import (
    LOOP_HELMET,
    SND_BOUNCE3,
    SND_DIEXPLOS,
    SND_HELMSPN2,
    SND_JINGLE_GAMEOVER,
    SND_OHNO,
    SND_OUCH,
    STOP_LOOP,
)

if TYPE_CHECKING:
    from .state import GameState

# --- hero clip boxes, relative to the feet origin: (left, top, right, bottom) --
# [M, §2.10.c].  A clip with no row falls back to STA1's box [H].
HERO_BOX_FALLBACK_TAG = "STA1"
#: Before the clip tag of a hero who is in another plane (``Player.away``): his box is nowhere.
AWAY, AWAY_PX = "away:", 1 << 24
HERO_BOXES: dict[str, tuple[int, int, int, int]] = {
    "STA1": (-9, -41, 9, -1),
    "WALK": (-9, -42, 9, -1),
    "JMP1": (-11, -31, 11, -4),
    "JMP2": (-10, -33, 12, -2),
    "DUCK": (-11, -19, 15, -1),
    "SPIN": SPIN_BOX,  # [M] not mirrored by facing (symmetric)
    # The hook's clips (§2.60.c): HEL1, the flat flight, tops out 15 px below STA1.
    "HEL0": (-11, -29, 11, -6),
    "HEL1": (-11, -26, 11, -12),
    "HEL4": (-11, -26, 11, -10),
    "HEL5": (-7, -45, 7, -3),
    "HEL8": (-6, -50, 6, -7),
}

# --- enemy clip boxes, relative to ``(e.x, e.y)`` [M, §2.13.e] ------------------
ENEMY_BOXES: dict[str, tuple[int, int, int, int]] = {
    "STAY": (-9, -24, 9, -3),
    "JUMP": (-10, -31, 10, -7),
}

# --- stomp (0x40FFB6-0x410092, effect 0x412D90) --------------------------------
STOMP_VY = -4.0
STOMP_LIFT_PX = 8  # y := previous y - 8
STOMP_MIN_VX = 2.0  # |vx| < 2.0 -> +-2.0 by facing
STOMP_JUMP_HOLD = 0  # 0x59E94C := 0
STOMP_JUMP_LOCKOUT = 0  # 0x59E764 := 0

# --- hurt (0x412E30) -----------------------------------------------------------
DEATH_TIMER = 300
DEATH_HURT_TIMER = 1000
DEATH_VY = -4.0
PIT_VY = -6.0  # [V] §2.22.d: the pit hop, 0x410216-0x410238 (vx is not written)
DEATH_GRAVITY = 0.125  # 0x410B27-0x410B50
DEATH_MAX_VY = 6.0
DEATH_VX_DECAY = 0.09375  # [V] physics row 9, +0x14 (0x40FC1D, §2.26.b): vx goes to 0
DEATH_LIFE_LOST_AT = 250  # 50 ticks after the hit
DEATH_GAME_OVER_AT = 150
DEATH_RESPAWN_AT = 86  # 214 ticks after the hit
DEATH_DISSOLVE_AT = 150  # 0x410272: 100 ticks after the burst, the -64 dissolve starts (§2.22.b)
WATER_PIT_BELOW_VIEW = 240 + 30  # 0x410121: the water state's own threshold (strict), §2.50.a
PIT_BELOW_VIEW = 240 + 60  # 0x4101CD: feet - camera top above this (strict), §2.10.d
HURT_BY_EXPLOSION = 1 << 16  # S0-13: ``hurt_by`` of a death by the balloon's bomb (never an enemy index)
HURT_BY_BLOWFISH = 1 << 17  # LV-06: ``hurt_by`` of a death by the Blowfish (§2.55.e)
HURT_BY_SPIKES = 1 << 18  # LV-08: ``hurt_by`` of a death on a spike strip (§2.56.c)
HURT_BY_BARREL = 1 << 19  # LV-14a: ``hurt_by`` of a death on a walking or waiting ``Barrel``
HURT_BY_BARREL_BLAST = 1 << 20  # LV-14a: ... or in its explosion (§2.57.c)
#: What a ``hurt_by`` that is not an enemy index is called in the reports.
HURT_BY_BOULDERS = 1 << 21  # LV-14b: ``hurt_by`` of a death by a falling rock (§2.57.e)
HURT_BY_AIRSHIP_BOMB = 1 << 22  # LV-31: ``hurt_by`` of a death by an Airship bomb (§2.63.g)
HURT_BY_AIRSHIP_SPIKES = 1 << 23  # ... on the Airship's floor spikes (§2.63.h)
HURT_BY_AIRSHIP_BLAST = 1 << 24  # ... in the blast of its Obstacle (§2.63.g)

HURT_BY_NAMES = {
    HURT_BY_EXPLOSION: "bomb explosion",
    HURT_BY_BLOWFISH: "blowfish contact",
    HURT_BY_SPIKES: "spikes contact",
    HURT_BY_BARREL: "barrel contact",
    HURT_BY_BARREL_BLAST: "barrel explosion",
    HURT_BY_BOULDERS: "falling rock",
    HURT_BY_AIRSHIP_BOMB: "airship bomb",
    HURT_BY_AIRSHIP_SPIKES: "airship spikes",
    HURT_BY_AIRSHIP_BLAST: "airship blast",
}
HELMET_HURT_TIMER = 180
HELMET_VY = -5.0
KNOCKBACK_VX = 2.5  # sign by side; persistence while airborne is [H]
HURT_CLIP_HELMET = "OUCH"
HURT_CLIP_DEATH = "OHNO"
HURT_CLIP_RATES = {HURT_CLIP_HELMET: 34, HURT_CLIP_DEATH: 76}  # 1/256 pose per tick

EFFECT_STOMP = "stomp bounce"
EFFECT_DEATH = "death (no helmet)"
EFFECT_HELMET = "helmet lost, 180-tick hurt window"

RULES_LINE = (
    "contact rules: box overlap -> stomp (bounce, enemy unharmed) / death without helmet "
    "/ helmet lost [V §2.13.g]; hero box = STA1/WALK/JMP1/JMP2/DUCK clip boxes [M], "
    "other clips (incl. THR1/THR2/THR3) STA1 [H]; knockback persistence, overlap edges "
    "[H]; a lost life rebuilds the level (§2.31) [V]; stomp effect PLO2 not drawn [H]; kill by hero attack = FL15d"
)


def hero_box(tag: str, facing: int) -> tuple[int, int, int, int]:
    """The hero's box for clip ``tag``, mirrored about the origin column facing left."""
    away = tag.startswith(AWAY)
    if away:
        tag = tag[len(AWAY) :]
    left, top, right, bottom = HERO_BOXES.get(tag, HERO_BOXES[HERO_BOX_FALLBACK_TAG])
    if facing < 0:
        left, right = -right, -left
    if away:  # the same height, out of reach of everything
        return left - AWAY_PX, top, right - AWAY_PX, bottom
    return left, top, right, bottom


def enemy_box(e: Henchlemming) -> tuple[int, int, int, int]:
    left, top, right, bottom = ENEMY_BOXES[e.clip]
    if e.facing_left:
        left, right = -right, -left
    return left, top, right, bottom


def boxes_overlap(
    a: tuple[int, int, int, int], a_origin: tuple[int, int],
    b: tuple[int, int, int, int], b_origin: tuple[int, int],
) -> bool:
    """Open-interval overlap (strict ``<``).

    The original's hero contact loop is **closed** (``<=``/``>=``, [V] §2.56.i, Q59): this test
    is one pixel short at each edge.  It is kept for every existing source (``Henchlemming``,
    the pickups, the hit tests) so that their recorded behaviour does not move; :func:`boxes_touch`
    is the closed test, used by the ``Spikes`` contact path.  Aligning the other sources is
    Q59 / Q109 (open question: whether their own loops share the closed test)."""
    return (
        a_origin[0] + a[0] < b_origin[0] + b[2]
        and b_origin[0] + b[0] < a_origin[0] + a[2]
        and a_origin[1] + a[1] < b_origin[1] + b[3]
        and b_origin[1] + b[1] < a_origin[1] + a[3]
    )


def boxes_touch(
    a: tuple[int, int, int, int], a_origin: tuple[int, int],
    b: tuple[int, int, int, int], b_origin: tuple[int, int],
) -> bool:
    """Closed-interval overlap: no contact only when one box is strictly beyond the other
    (``0x41000C``-``0x41004F``, [V] §2.56.c / §2.56.i); boxes whose edges touch are in contact."""
    return not (
        a_origin[0] + a[0] > b_origin[0] + b[2]
        or b_origin[0] + b[0] > a_origin[0] + a[2]
        or a_origin[1] + a[3] < b_origin[1] + b[1]
        or b_origin[1] + b[3] < a_origin[1] + a[1]
    )


@dataclass(frozen=True)
class HurtSource:
    """One hurting box of the hero's contact loop (§2.10.d, §2.56.c).

    ``ignores_spin_exemption`` is the entity flag ``0x200000``: the hero's ``SPIN`` / ``TUMB``
    clip does not protect against it (every other source keeps the exemption).  ``closed``
    selects :func:`boxes_touch` (the original's test) over :func:`boxes_overlap`; ``stompable``
    is the ``0x10000`` flag (a landing from above bounces instead of hurting)."""

    box: tuple[int, int, int, int]
    origin: tuple[int, int]
    ignores_spin_exemption: bool
    closed: bool
    stompable: bool
    label: str
    hurt_by: int
    source: object = None


def hurt_sources(state: GameState):
    """The hurting boxes in visiting order: the living ``Henchlemming``s, the ``Barrel``s and
    their explosions, then the spike strips [H: the original visits one entity list in slot
    order; with one effect per tick the order only matters when the hero touches both on the
    same tick]."""
    for e in state.entities.enemies:
        if not e.spawned or e.static_fallback:
            continue
        yield HurtSource(
            enemy_box(e), (e.x, e.y), False, False, True, f"henchlemming {e.index}", e.index, e
        )
    for b in getattr(state.entities, "barrels", ()):
        if b.living:  # 0x20 + 0x10000: closed boxes, a landing from above bounces
            yield HurtSource(
                b.box, (b.x, b.y), False, True, True, f"barrel {b.index}", HURT_BY_BARREL, b
            )
        elif b.explosion is not None and b.explosion.hurting:  # 0x200020, no 0x10000
            yield HurtSource(
                b.blast_box, (b.x, b.y), True, True, False,
                f"barrel {b.index} explosion", HURT_BY_BARREL_BLAST, b,
            )  # fmt: skip
    for sp in getattr(state.entities, "spikes", ()):
        yield HurtSource(
            sp.box, (sp.x, sp.y), sp.ignores_spin_exemption, True, False,
            f"spikes {sp.index}", HURT_BY_SPIKES, sp,
        )  # fmt: skip
    from .airship import airship_hurt_sources  # LV-31: the Airship's bombs, spikes and blast

    yield from airship_hurt_sources(state)


def is_stomp(player: Player, feet_y: int, hero_bottom: int, top: int) -> bool:
    """Airborne, descending, and last tick's box bottom at or above the enemy's ``top``."""
    if player.on_ground or player.vy <= 0:
        return False
    previous_feet_y = feet_y - player.vy
    return previous_feet_y + hero_bottom <= top


def _apply_stomp(player: Player) -> None:
    previous_y = player.y - player.vy
    player.vy = STOMP_VY
    player.y = previous_y - STOMP_LIFT_PX
    if abs(player.vx) < STOMP_MIN_VX:
        player.vx = STOMP_MIN_VX * player.facing
    player.jump_hold = STOMP_JUMP_HOLD
    player.jump_lockout = STOMP_JUMP_LOCKOUT
    player.on_ground = False


def _knockback_from(feet_x: int, source_x: int) -> float:
    return -KNOCKBACK_VX if source_x > feet_x else KNOCKBACK_VX


def hurt_hero(
    state: GameState,
    feet: tuple[int, int],
    source_x: int,
    source_pos: tuple[int, int],
    hurt_by: int,
) -> str:
    """The hurt routine ``0x412E30`` for a hurt that is not a stomp: the helmet is lost (180 ticks
    of immunity, knockback away from ``source_x``) or, without it, the death sequence; returns
    the effect label.  ``source_pos`` is where the sound is made, ``hurt_by`` the index kept for
    the report."""
    player = state.player
    if state.helmet or state.helmet_flying:  # 0x52C570 or 0x59E944 [V]
        if state.helmet_flying:  # 0x42E884-0x42E89A: the helmet's hum stops
            state.emit_sound(SND_HELMSPN2, 0, key=LOOP_HELMET, action=STOP_LOOP)
        state.emit_sound(SND_OUCH, 0)  # 0x412EE4
        player.cancel_spin()
        player.cancel_throw()
        state.helmet = False
        state.helmet_flying = False  # the projectile is released, the helmet is lost
        state.projectile = None
        state.hurt_timer = HELMET_HURT_TIMER
        if not player.in_water:  # 0x412F0F-0x412F23: no -5.0 hop and no knockback in 0x200
            player.vy = HELMET_VY
        player.on_ground = False
        player.jump_straight = True  # [V] 0x412F05: state |= 0x3, touchdown arms LND1 (§2.27)
        player.hurt_clip, player.hurt_phase = HURT_CLIP_HELMET, 0
        state.hurt_log.append([state.tick_count, None, None])
        player.knockback_vx = (
            0.0 if player.in_water else _knockback_from(feet[0], source_x)
        )
        return EFFECT_HELMET
    state.emit_sound(SND_OHNO, source_pos)  # 0x412ECC, E = the toucher
    player.cancel_spin()
    player.cancel_throw()
    state.death_timer = DEATH_TIMER
    state.hurt_timer = DEATH_HURT_TIMER
    state.hurt_by = hurt_by
    player.vy = DEATH_VY
    player.on_ground = False
    player.in_water = False  # 0x412E9F: a hurt without helmet clears state 0x200
    player.hurt_clip, player.hurt_phase = HURT_CLIP_DEATH, 0
    player.knockback_vx = _knockback_from(feet[0], source_x)
    return EFFECT_DEATH


def hero_hurtable(state: GameState) -> bool:
    """The gates of the contact loop before the SPIN/TUMB exemption (§2.13.g, §2.38.b/c, §2.20.c)."""
    if state.hurt_timer != 0 or state.death_timer > 0 or state.game_over:
        return False
    if state.crossing is not None:  # 0x52C568 != 0: the contact loop skips (§2.57.d)
        return False
    if state.complete or state.hurt_immune:  # 0x412E4C: a hurt is ignored (§2.38.b/c)
        return False
    return not (state.entry is not None and state.entry.holding)  # [V] 0x42B24A-0x42B279


def step_contact(state: GameState) -> None:
    """Test the hero against every hurting box; at most one effect per tick."""
    from .state import _feet, select_clip

    if not hero_hurtable(state):
        return
    # [V] 0x40FF28-0x40FF3C: SPIN skips the contact loop; TUMB the same (§2.14.g) -- per source:
    # an entity with 0x200000 (Spikes) is not exempted (§2.56.c)
    exempt = state.spin_seen_by_targets or state.tumb_seen_by_targets
    player = state.player
    feet = _feet(player)
    box = hero_box(select_clip(player)[0], player.facing)
    for src in hurt_sources(state):
        if exempt and not src.ignores_spin_exemption:
            continue
        test = boxes_touch if src.closed else boxes_overlap
        if not test(box, feet, src.box, src.origin):
            continue
        if src.stompable and is_stomp(
            player, feet[1], box[3], src.origin[1] + src.box[1]
        ):
            _apply_stomp(player)
            state.emit_sound(SND_BOUNCE3, 0)  # 0x412E10
            effect = EFFECT_STOMP
        else:
            effect = hurt_hero(state, feet, src.origin[0], src.origin, src.hurt_by)
        state.contacts.append(
            f"contact at tick {state.tick_count}: {src.label}, effect {effect}"
        )
        return


def advance_hurt_pose(player: Player) -> None:
    rate = HURT_CLIP_RATES.get(player.hurt_clip, 0)
    player.hurt_phase += rate


def step_hurt(state: GameState) -> None:
    """One tick of the helmet-lost window: input cleared, normal physics."""
    from .state import step_player

    step_player(
        state.level, state.player, Input(), rand=state.rand, emit=state._hero_sound
    )
    advance_hurt_pose(state.player)


def hero_blink_hidden(blink_frames: int, fps: float = 60.0) -> bool:
    """Whether the blink skips the hero sprite on render-frame count ``blink_frames``.

    [V code, §2.27.a] ``0x40C2FA``-``0x40C314``: at >= 30 fps hidden when bit 0x2 of
    the count is set (2 shown / 2 hidden), below 30 fps when bit 0x1 is set.
    """
    if blink_frames <= 0:
        return False
    return bool(blink_frames & (2 if fps >= 30.0 else 1))


def touch_down_hurt(state: GameState) -> None:
    """Touchdown ends the input lock and the OUCH clip: the timer is negated (§2.27.a)."""
    player = state.player
    state.hurt_timer = -state.hurt_timer
    player.hurt_clip, player.hurt_phase, player.knockback_vx = "", 0, 0.0
    if state.hurt_log and state.hurt_log[-1][1] is None:
        # the end-of-tick count-up follows: 0 is reached at tick + |timer| - 1
        state.hurt_log[-1][1:] = [state.tick_count, state.tick_count - state.hurt_timer - 1]


def end_hurt_tick(state: GameState) -> None:
    """Count the hurt window by one: down while > 0, up while < 0 (§2.27.a)."""
    state.hurt_timer += 1 if state.hurt_timer < 0 else -1
    if state.hurt_timer == 0:
        player = state.player
        player.hurt_clip, player.hurt_phase, player.knockback_vx = "", 0, 0.0


def step_dying(state: GameState) -> None:
    """One tick of the death sequence; the pit rule is suppressed meanwhile."""
    from .state import _feet, _resolve_x

    player = state.player
    state.death_timer -= 1
    advance_hurt_pose(player)
    if state.death_timer >= DEATH_LIFE_LOST_AT:
        player.vy = min(player.vy + DEATH_GRAVITY, DEATH_MAX_VY)
        player.y += player.vy  # no terrain collision
        if state.hurt_by < 0:  # Q128; a contact's knockback should slow down too: Q145
            speed = max(0.0, abs(player.knockback_vx) - DEATH_VX_DECAY)
            player.knockback_vx = speed if player.knockback_vx > 0 else -speed
        player.vx = player.knockback_vx
        player.x += player.vx
        _resolve_x(state.level, player)
    if state.death_timer == DEATH_LIFE_LOST_AT:
        # FL35 (§2.22.b): the burst tick.  The engine counts from the tick after the
        # contact, so this lands on T+50 against the original's T+49 (recorded, not changed).
        state.emit_sound(SND_DIEXPLOS, 0)  # the death burst, 0x43001B (§2.22)
        player.vx = player.vy = player.knockback_vx = 0.0  # the body freezes
        # a pit death (FIX-T) has hurt_by -1: the event carries no contact note
        if state.hurt_by in HURT_BY_NAMES:
            state._take_life(f" ({HURT_BY_NAMES[state.hurt_by]})")
        else:
            state._take_life(
                f" (henchlemming {state.hurt_by} contact)" if state.hurt_by >= 0 else ""
            )
        player.hidden = True  # entity flag 0x4: no hero sprite until the respawn
        player.hurt_clip, player.hurt_phase = "", 0  # no OHNO pose after the burst
        state.hidden_tick = state.tick_count
        start_burst(state, _feet(player))
    if state.death_timer == DEATH_GAME_OVER_AT and state.lives <= 0:
        state.game_over = True
        state.events.append(f"game over at tick {state.tick_count}")
        state.emit_sound(SND_JINGLE_GAMEOVER, None)  # §2.34.f, banner kind 2
    elif state.death_timer == DEATH_RESPAWN_AT and state.lives > 0 and state.hurt_by >= 0:
        state.respawn()  # a pit death (hurt_by -1) respawns when its dissolve ends instead


def contact_report(state: GameState) -> str:
    """The ``contacts:`` block of the slice report."""
    if state.contacts:
        lines = [f"contacts: {len(state.contacts)}"]
        lines += [f"  {c}" for c in state.contacts]
    else:
        lines = [f"contacts: none in {state.tick_count} ticks"]
    for contact_tick, landed, until in state.hurt_log:
        if landed is None:
            lines.append(f"  hurt: ouch at tick {contact_tick}, landed at tick -")
        else:
            lines.append(
                f"  hurt: ouch at tick {contact_tick}, landed at tick {landed}, "
                f"control at tick {landed + 1}, invulnerable until tick {until}"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)
