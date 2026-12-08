"""Rope (FL17): grab, climb, release and the rope clips.

Implements ``docs/file-formats.md`` §2.15.a-e and §2.15.i.  Tags: [V] verified in the exe,
[M] measured, [H] hypothesis, [derived] computed.  Each ``[H]`` below is named in
:data:`RULES_LINE`, which the slice report prints.

Order, as in the original (§2.13.f): the rope objects update *before* the hero, so
:func:`step_ropes` runs first in :meth:`GameState.tick` and the hero then runs either
:func:`step_hero_on_rope` (held) or :func:`~lomax_modern.engine.state.step_player`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .entities import (
    JUMP_HOLD_RELEASED,
    ROPE_BOTTOM_EXTRA,
    ROPE_CLIMB_SPEED,
    ROPE_CLIP_POSES,
    ROPE_CLIP_RATES,
    ROPE_GRAB_DX,
    ROPE_REGRAB_DELAY,
    ROPE_RELEASE_VX,
    ROPE_TOP_OFFSET,
    Input,
    Player,
    Rope,
)
from .level import (
    PLAYER_CLIMB_ANIM,
    PLAYER_CLIMB_HANG_ANIM,
    PLAYER_CLIMB_SETTLE_ANIM,
    PLAYER_CLIMB_START_ANIM,
    PLAYER_THROW_CLIMB_ANIM,
)
from .sound import SND_ROPECLIM

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

#: Pose position unit: 256 per pose (the 8.8 position of ``0x4161B0``; ``state.POSE_PHASE``).
_POSE = 256
#: The CLIM pose positions at which the climb requests ``ROPECLIM`` (§2.21.e) [V].
ROPE_CLIMB_SOUND_POSITIONS = (0x300, 0xB00)

RULES_LINE = (
    "rope rules [V §2.15]: grab = airborne, not hurt/dying, |feet x - rope x| <= 2, rope y + 20 "
    "<= feet y <= rope y + 32*p1 + 20, then feet x := rope x, vx = vy = 0, SPIN cancelled; "
    "Up/Down 1 px/tick inside the span (Up stops at rope y + 20), jump press releases with "
    "vx +-2.0 and a -2.0 hop, leaving the bottom or being hurt releases; 10-tick re-grab "
    "delay per rope; clips CLI4/CLI3 still, CLI2 then CLIM (+-128) moving, THR3 for a throw; "
    "[H]: feet point = (int(x + 6), int(y + 14)) of the engine's 12x14 box; a hurt window "
    "(hurt timer > 0) blocks a grab until it ends (the landing negation is not modelled); the "
    "leftover 0x1000 after a hurt release is dropped (no hop quirk, no CLI4 in the air); no "
    "slope touchdown while held; ropes are always live (spawn/despawn class 1/2 windows not "
    "applied) and idle ropes are not tested while held; the Exit freeze is not modelled (the "
    "grab clears the Jumppad flag); sounds: hop 0x16 and climb 0x27 at CLIM 0x300/0xB00 are "
    "logged as events, the grab has none; tick convention: a newly set clip draws pose 0, the next "
    "tick advances it; ropes are drawn by the placed-sprite layer (keyframe 0 stacked p1 "
    "times at 32 px, then keyframe 1, 0x42A280)"
)


def new_ropes(level: Level) -> list[Rope]:
    """One :class:`Rope` per ``Rope`` placement (span ``p1 * 32``, §2.12.b)."""
    out: list[Rope] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "rope":
            continue
        p1 = entry.params[0] if entry.params else 0
        out.append(Rope(len(out), gnmy_index, entry.x, entry.y, p1))
    return out


def _facing_from_keys(player: Player, inp: Input) -> None:
    """Left held -> mirrored, Right held -> not; Right wins when both [V] 0x42A096-0x42A0AF."""
    if inp.left:
        player.facing = -1
    if inp.right:
        player.facing = 1


def _set_clip(player: Player, tag: str, rate: int | None = None) -> None:
    """Set-if-different (``0x416110``): a new clip starts at pose 0, position 0."""
    if tag != player.rope_clip:
        player.rope_clip = tag
        player.rope_frame = 0
        player.rope_phase = 0
        player.rope_rate = ROPE_CLIP_RATES.get(tag, 0) if rate is None else rate


def _release(state: GameState, rope: Rope, reason: str) -> None:
    player = state.player
    rope.delay = ROPE_REGRAB_DELAY  # [V] +0x80 := 10
    player.rope = -1
    player.rope_clip = ""
    player.rope_frame = player.rope_phase = player.rope_rate = 0
    player.rope_up = player.rope_down = False
    state.rope_log.append(f"rope: released at tick {state.tick_count}: {reason}")


def _try_grab(state: GameState, rope: Rope) -> bool:
    """``0x413D60``: the grab test; on success the hero is moved onto the rope."""
    from .state import _feet

    player = state.player
    # [V] blocked by death, a running hurt timer (here the engine's hurt window [H]) and
    # a hero standing on the ground (state bit 0x1 clear): it has to jump or walk off.
    if player.on_ground or state.death_timer > 0 or state.hurt_timer > 0:
        return False
    feet_x, feet_y = _feet(player)
    if abs(feet_x - rope.x) > ROPE_GRAB_DX:
        return False
    if (
        not rope.y + ROPE_TOP_OFFSET
        <= feet_y
        <= rope.y + rope.length + ROPE_BOTTOM_EXTRA
    ):
        return False
    player.x = rope.x - player.width / 2.0  # feet x := rope x
    player.vx = player.vy = 0.0
    player.rope = rope.index
    player.rope_clip = ""
    player.rope_frame = player.rope_phase = player.rope_rate = 0
    player.jump_hold = JUMP_HOLD_RELEASED  # 0x59E94C := -1
    player.on_pad = False  # [V] the grab clears state 0x400 (FL18)
    player.cancel_spin()
    gx, gy = _feet(player)
    state.rope_log.append(f"rope: grabbed at tick {state.tick_count} ({gx}, {gy})")
    return True


def step_ropes(state: GameState, inp: Input) -> bool:
    """The rope objects' update, before the hero.  Returns True when a jump released the
    hero this tick (the hero then launches the same tick with the rope hop)."""
    from .state import _feet

    player = state.player
    ropes = state.entities.ropes
    if not ropes:
        return False
    hop = False
    just_released = -1
    if player.on_rope:
        rope = ropes[player.rope]
        player.rope_up = player.rope_down = False
        player.throw_started = player.throw_release_now = False
        if state.hurt_timer > 0:  # [V] 0x42A00C-0x42A04F (also a death: timer 1000)
            _release(state, rope, "hurt")
            _facing_vx(player)
            just_released = rope.index
        elif inp.jump and not player.prev_jump:  # [V] 0x42A06E-0x42A0C9
            _facing_from_keys(player, inp)
            _release(state, rope, "jump")
            _facing_vx(player)
            just_released = rope.index
            hop = True
        else:
            if inp.up and _feet(player)[1] > rope.y + ROPE_TOP_OFFSET:  # [V] 0x42A0D3
                player.y -= ROPE_CLIMB_SPEED
                player.rope_up = True
            if inp.down:  # [V] 0x42A109-0x42A161
                player.rope_down = True
                player.y += ROPE_CLIMB_SPEED
                if _feet(player)[1] > rope.y + rope.length + ROPE_BOTTOM_EXTRA:
                    _release(state, rope, "bottom")  # falls from rest: vx = vy = 0
                    player.vx = player.vy = 0.0
                    just_released = rope.index
            if (
                just_released < 0
                and inp.throw
                and not player.prev_throw
                and state.helmet
                and not player.throw_active
            ):  # [V] 0x42A16B-0x42A1B0: THR3, no hop
                _facing_from_keys(player, inp)
                player.throw_active = player.throw_started = True
                player.throw_clip = PLAYER_THROW_CLIMB_ANIM
                player.throw_phase, player.throw_released = 0, False
                _set_clip(player, PLAYER_THROW_CLIMB_ANIM, 0)
    if not player.on_rope:
        for rope in ropes:
            if rope.index == just_released:
                continue
            if (
                rope.delay > 0
            ):  # [V] 0x429FC5-0x429FD7: no grab test while counting down
                rope.delay -= 1
                continue
            if _try_grab(state, rope):
                break
    return hop


def _facing_vx(player: Player) -> None:
    player.vx = ROPE_RELEASE_VX * player.facing  # [V] -2.0 facing left, else +2.0
    player.vy = 0.0


def _advance_clip(player: Player) -> bool:
    """Advance the playing rope clip one tick; True when it wrapped (``[esp+0x24]``)."""
    poses = ROPE_CLIP_POSES.get(player.rope_clip)
    if poses is None:
        return False
    span = poses * _POSE
    pos = player.rope_frame * _POSE + player.rope_phase + player.rope_rate
    wrapped = False
    if pos >= span:
        pos -= span
        wrapped = True
    elif pos < 0:  # a backward CLIM leaving the range wraps to the top (0x4161E6)
        pos += span
        wrapped = True
    player.rope_frame, player.rope_phase = divmod(pos, _POSE)
    return wrapped


def _select_clip(player: Player, wrapped: bool) -> None:
    """Selector row 13 (``0x4117B1``-``0x411939``, §2.15.c)."""
    tag = player.rope_clip
    if player.rope_up:  # state 0x2000
        if tag == PLAYER_CLIMB_ANIM:
            return
        if tag == PLAYER_CLIMB_START_ANIM and wrapped:
            _set_clip(player, PLAYER_CLIMB_ANIM, ROPE_CLIP_RATES[PLAYER_CLIMB_ANIM])
        else:
            _set_clip(player, PLAYER_CLIMB_START_ANIM)
    elif player.rope_down:  # state 0x4000
        if tag == PLAYER_CLIMB_ANIM:
            player.rope_rate = -abs(player.rope_rate)  # rate := -|rate|
        elif tag == PLAYER_CLIMB_START_ANIM and wrapped:
            _set_clip(player, PLAYER_CLIMB_ANIM, -ROPE_CLIP_RATES[PLAYER_CLIMB_ANIM])
        else:
            _set_clip(player, PLAYER_CLIMB_START_ANIM)
    elif tag == PLAYER_CLIMB_HANG_ANIM:
        return
    elif tag in (PLAYER_CLIMB_SETTLE_ANIM, PLAYER_THROW_CLIMB_ANIM) and wrapped:
        _set_clip(player, PLAYER_CLIMB_HANG_ANIM)
    else:
        _set_clip(player, PLAYER_CLIMB_SETTLE_ANIM)


def step_hero_on_rope(state: GameState, inp: Input) -> None:
    """The hero's tick while held (§2.15.b): no input of its own, no motion.

    Gravity is added and then vx = vy = 0 are forced, so nothing moves; the floor probe is
    not modelled [H].  The rope update (:func:`step_ropes`) already moved y and started a
    throw; here the throw clip advances, the rope clip is chosen and the edge memories are
    kept so a later release sees the right "newly pressed".
    """
    from .state import _update_idle, _update_throw

    player = state.player
    player.vx = player.vy = 0.0
    player.on_ground = False
    player.jump_hold = JUMP_HOLD_RELEASED
    player.knockback_vx = 0.0
    if player.jump_lockout > 0:
        player.jump_lockout -= 1
    throw_was_active = player.throw_active
    if (
        player.throw_active and not player.throw_started
    ):  # the press tick does not advance
        _update_throw(player)
    throw_ended = throw_was_active and not player.throw_active
    player.prev_jump = inp.jump
    player.prev_throw = inp.throw
    player.duck_shown = player.tumb_active = player.lnd1_shown = False
    player.edge_shown = player.edge_spent = False  # airborne (§2.33.b)
    _update_idle(player, state.rand)
    if player.throw_active:
        return  # row 4 (THR3) outranks row 13
    wrapped = throw_ended or _advance_clip(player)
    if (
        player.rope_clip == PLAYER_CLIMB_ANIM
        and (player.rope_up or player.rope_down)
        and player.rope_frame * _POSE + player.rope_phase in ROPE_CLIMB_SOUND_POSITIONS
    ):
        state.emit_sound(SND_ROPECLIM, 0)  # 0x4117F1 (up) / 0x411894 (down)
    _select_clip(player, wrapped)


def ropes_report(state: GameState) -> str:
    """The ``ropes:`` block of the slice report; event lines are unindented."""
    log = state.rope_log
    grabs = sum(line.startswith("rope: grabbed") for line in log)
    counts = {
        r: sum(line.endswith(f": {r}") for line in log)
        for r in ("jump", "bottom", "hurt")
    }
    head = (
        f"ropes: {len(state.entities.ropes)} placements, {grabs} grabs, "
        f"{sum(counts.values())} releases (jump {counts['jump']}, bottom {counts['bottom']}, "
        f"hurt {counts['hurt']})"
    )
    return "\n".join([head, *log, f"  {RULES_LINE}"])


def capture_ropes(state: GameState) -> dict:
    """The FL17 fields of a :class:`Snapshot`."""
    p = state.player
    return {
        "facing": p.facing,
        "rope": p.rope,
        "rope_delays": tuple(r.delay for r in state.entities.ropes),
        "rope_clip": p.rope_clip,
        "rope_frame": p.rope_frame,
        "rope_phase": p.rope_phase,
        "rope_rate": p.rope_rate,
    }


def restore_ropes(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild the ropes from the level, then apply the snapshot's FL17 fields."""
    ents = state.entities
    ents.ropes = new_ropes(state.level)
    if len(snapshot.rope_delays) == len(ents.ropes):
        for rope, delay in zip(ents.ropes, snapshot.rope_delays):
            rope.delay = delay
    p = state.player
    p.facing = snapshot.facing
    p.rope = snapshot.rope if snapshot.rope < len(ents.ropes) else -1
    p.rope_clip = snapshot.rope_clip
    p.rope_frame = snapshot.rope_frame
    p.rope_phase = snapshot.rope_phase
    p.rope_rate = snapshot.rope_rate
    p.rope_up = p.rope_down = False
