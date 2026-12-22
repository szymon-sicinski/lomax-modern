"""Pots in play (FL38): the pre-hit hop, the lid flight and their slice lines.

Implements ``docs/file-formats.md`` §2.24.a/b.  Grades: [V] exe, [derived] exact fixed-point
arithmetic from [V] numbers, [H] hypothesis, [M] maintainer ground truth.  All motion is
16.16 integers; a pose offset in pixels is ``value >> 16`` (floor).

CLAY pose numbering (§2.25.g, FL40; corrects §2.24.a): ``hop_pose`` is a *pose* number and
``pot_clip.poses[hop_pose]`` is drawn.  Pose 0 is the open pot (36x28), not "nothing"; the
lid-bearing art is poses 1-3, 5, 6 and the squashed 8-10, the open art also appears in pose 7.
"""

from __future__ import annotations

from .boom import boom_report
from .entities import Lid, Pot
from .rock import rock_report
from .sound import SND_POTBNCE0

ONE = 1 << 16
HOP_START_VY = -4 * ONE  # [V] 0x42C03C
HOP_BOUNCE_VY = -5 * ONE  # [V] 0x42C1CD-0x42C1F3
HOP_GRAVITY = 0x4000  # [V] 0.25
HOP_LAND_TIMER = 24  # [V] +0x80
RISE_START_PX = 40  # [V] 0x42C00C-0x42C020 (flag 0x2000)
HOP_CYCLE = 63  # [derived] ticks from bounce to bounce

#: timer value -> CLAY pose (other timer values keep the pose), [V] table 0x42C224.
TIMER_POSES = {24: 7, 20: 8, 16: 9, 12: 10, 8: 0, 4: 1}

# --- lid (0x42C0C9-0x42C132, 0x42C5F0) ----------------------------------------------
LID_DY = -8  # [V] spawn y = pot y - 8
LID_VY = -6 * ONE  # [V] 0xFFFA0000
LID_VX = 2 * ONE  # [V] +-2.0
LID_VX_STEP = 0x200  # [V] 0x413A80: vx approaches 0
LID_GRAVITY = 0x3800  # [V] 0.21875
LID_POSE_STEP = 96  # [H] the clip rate; pose = (96 * n >> 8) % poses
LID_MARGIN = 80  # [V] despawn class 0 window, §2.13.f
VIEW_W, VIEW_H = 320, 240


def pose_for_vy(vy: int) -> int:
    """CLAY keyframe from the vertical velocity (``0x42C1A4``-``0x42C1C5``)."""
    if vy < -3 * ONE:
        return 2
    if vy < 0:
        return 3
    if vy < 2 * ONE:
        return 5
    return 6


def start_hop(pot: Pot) -> None:
    """The init values of ``0x42BEE0``: v0 -4.0, 40 px below the line for a flag-0x2000 pot."""
    if not pot.hop_started:
        pot.hop_started = True
        pot.hop_dy = RISE_START_PX * ONE if pot.rising else 0
        pot.hop_vy, pot.hop_timer, pot.hop_pose = HOP_START_VY, 0, 2


def step_hop(pot: Pot) -> bool:
    """One tick of the hop; ``True`` on the tick the pot lands (the bounce sound)."""
    start_hop(pot)
    pot.hop_age += 1
    if pot.hop_timer > 0:  # landed: no motion, the pose follows the timer
        pot.hop_pose = TIMER_POSES.get(pot.hop_timer, pot.hop_pose)
        pot.hop_timer -= 1
        return False
    # Gravity only while at or above the placement; a rising pot (below it) has none.  The
    # doc words this "y >= rest" in the exe's own y sense; the known answers fix this one.
    if pot.hop_dy <= 0:
        pot.hop_vy += HOP_GRAVITY
    pot.hop_dy += pot.hop_vy
    pot.hop_pose = pose_for_vy(pot.hop_vy)
    if pot.hop_vy > 0 and pot.hop_dy >= 0:
        pot.hop_dy, pot.hop_vy, pot.hop_timer = 0, HOP_BOUNCE_VY, HOP_LAND_TIMER
        if pot.last_bounce >= 0 and pot.hop_age - pot.last_bounce != HOP_CYCLE:
            pot.bad_gap = pot.hop_age - pot.last_bounce
        pot.last_bounce = pot.hop_age
        pot.bounces += 1
        return True
    return False


def pot_offset(pot: Pot) -> int:
    """The pot's drawn y offset from its placement, in px (before the hop starts: the rise)."""
    if not pot.hop_started:
        return RISE_START_PX if pot.rising else 0
    return pot.hop_dy >> 16


def pot_art(pot: Pot, pose_count: int) -> tuple[int | None, int]:
    """``(index into pot_clip.poses or None, y offset px)`` for a live pot.

    A closed pot draws ``poses[hop_pose]`` at the hop y; an opened one (state 1/2) draws pose 0,
    the open pot, at the y it has kept moving to since the hit (§2.25.c; 0 once released).
    """
    if pot.state != 0:
        return (0 if pose_count else None), pot_offset(pot)
    k = pot.hop_pose
    return (k if 0 <= k < pose_count else None), pot_offset(pot)


def spawn_lid(state, pot: Pot) -> None:
    """The lid child of the hit that opens a closed pot (``0x42C0C9``), once per pot."""
    if pot.lid_tick >= 0:
        return
    pot.lid_tick = state.tick_count
    vx = LID_VX if state.player.vx >= 0 else -LID_VX
    state.entities.lids.append(
        Lid(x=pot.x << 16, y=(pot.y + pot_offset(pot) + LID_DY) << 16, vx=vx, vy=LID_VY)
    )


def step_lid(lid: Lid) -> None:
    """``0x42C5F0``: vx toward 0, vy += gravity, then move; the clip counter advances."""
    if lid.vx > 0:
        lid.vx = max(0, lid.vx - LID_VX_STEP)
    elif lid.vx < 0:
        lid.vx = min(0, lid.vx + LID_VX_STEP)
    lid.vy += LID_GRAVITY
    lid.x += lid.vx
    lid.y += lid.vy
    lid.age += 1


def lid_pose(lid: Lid, pose_count: int) -> int:
    """[H] ``(96 * n >> 8) % poses`` at tick ``n`` after the spawn."""
    return ((LID_POSE_STEP * lid.age) >> 8) % max(pose_count, 1)


def _lid_gone(state, lid: Lid) -> bool:
    cam = state.camera
    x, y = lid.x >> 16, lid.y >> 16
    return (
        x < cam.cam_x - LID_MARGIN
        or x > cam.cam_x + state.view_w + LID_MARGIN
        or y < cam.cam_y - LID_MARGIN
        or y > cam.cam_y + VIEW_H + LID_MARGIN
        or y > state.level.height_px + LID_MARGIN
    )


def step_pots_in_play(state) -> None:
    """Lids first, then the hop of every live closed pot (a hit stops the hop, §2.24.a)."""
    ents = state.entities
    for lid in ents.lids:
        step_lid(lid)
    ents.lids = [lid for lid in ents.lids if not _lid_gone(state, lid)]
    for pot in ents.pots:
        if pot.exists and pot.state == 0:
            first = not pot.hop_started
            if step_hop(pot):
                state.emit_sound(SND_POTBNCE0, (pot.x, pot.y))
            if first and pot.rising:
                pot.grow_tick = state.tick_count  # rows first drawn (13 of the 49 at n = 1)


def draw_lids(fb, level, state, palette, cam_x: int, cam_y: int) -> None:
    """Blit the flying lids (depth plane + 4: in front of the pots, behind the hero)."""
    clip = level.lid_clip
    if clip is None or not clip.poses or not state.entities.lids:
        return
    if callable(palette):
        palette = palette(clip.palette_slot)
    from .entry import _blit_layers

    for lid in state.entities.lids:
        _blit_layers(
            fb,
            clip.poses[lid_pose(lid, len(clip.poses))],
            palette,
            (lid.x >> 16) - cam_x,
            (lid.y >> 16) - cam_y,
        )


# --- slice lines and snapshot ----------------------------------------------------------


def pots_report(state) -> str:
    """``pots: pose p, hop cycle ok`` and ``lid: spawned at tick N`` / ``lid: none``."""
    pots = state.entities.pots
    live = next((p for p in pots if p.exists and p.state == 0), None)
    pose = "none" if live is None else str(live.hop_pose)
    bad = next((p for p in pots if p.bad_gap), None)
    cycle = (
        "hop cycle ok"
        if bad is None
        else f"hop cycle MISMATCH (pots {bad.index}: {bad.bad_gap} ticks, expected {HOP_CYCLE})"
    )
    ticks = [p.lid_tick for p in pots if p.lid_tick >= 0]
    lid = f"lid: spawned at tick {min(ticks)}" if ticks else "lid: none"
    grow = [p.grow_tick for p in pots if p.grow_tick >= 0]
    rel = [p.release_tick for p in pots if p.release_tick >= 0]
    return "\n".join(
        (
            f"pots: pose {pose}, {cycle}",
            lid,
            f"pot: grows at tick {min(grow)}" if grow else "pot: no rise",
            rock_report(state),
            boom_report(state),
            f"pot: released at tick {min(rel)}" if rel else "pot: not released",
        )
    )


def capture_pot_hops(state) -> dict:
    ents = state.entities
    return {
        "pot_hops": tuple(
            (
                int(p.hop_started),
                p.hop_dy,
                p.hop_vy,
                p.hop_timer,
                p.hop_pose,
                p.hop_age,
                p.bounces,
                p.last_bounce,
                p.bad_gap,
                p.lid_tick,
                p.grow_tick,
                p.release_tick,
            )
            for p in ents.pots
        ),
        "lids": tuple((lid.x, lid.y, lid.vx, lid.vy, lid.age) for lid in ents.lids),
    }


def restore_pot_hops(state, snapshot) -> None:
    ents = state.entities
    if len(snapshot.pot_hops) == len(ents.pots):
        for pot, h in zip(ents.pots, snapshot.pot_hops):
            if len(h) == 10:  # saves from before FL40
                h = (*h, -1, -1)
            (
                started,
                pot.hop_dy,
                pot.hop_vy,
                pot.hop_timer,
                pot.hop_pose,
                pot.hop_age,
                pot.bounces,
                pot.last_bounce,
                pot.bad_gap,
                pot.lid_tick,
                pot.grow_tick,
                pot.release_tick,
            ) = h
            pot.hop_started = bool(started)
    ents.lids = [Lid(*lid) for lid in snapshot.lids]
