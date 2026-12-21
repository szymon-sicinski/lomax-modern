"""The ``BOOM`` debris of a shattered pot (FL47).

Implements ``docs/file-formats.md`` §2.29.  Grades: [V] read from the exe in §2.29, [derived]
exact fixed-point arithmetic, [H] hypothesis.  All motion is 16.16 integers.

The debris is gameplay-neutral: it draws from its **own** MSVC LCG stream
(``state.boom_rand``), never ``GameState.rand``.  The seed is [H].  A burst takes one slot of
the shared 61-slot child pool (:func:`lemming.pool_used`); a full pool makes no debris [H: the
original's own 32-block particle pool is not modelled separately].
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .confetti import MsvcRand
from .rock import in_window

if TYPE_CHECKING:
    from .entities import Pot
    from .state import GameState, Snapshot

BOOM_SEED = 0x1B0D  # [H] any deterministic seed; 0x43AAD0 is not ported
PIECES = 7  # [V] BOOM pose 0
#: [M] (dx, dy) of the 7 keyframes in keyframe order (§2.29.a): top-left of a piece from the pot.
OFFSETS = (
    (-2, -14),
    (-12, -17),
    (1, -27),
    (-14, -16),
    (-16, -27),
    (-15, -13),
    (-4, -11),
)
VX_BASE = -0x20000  # [V] ((r & 31) << 13) - 0x20000 + hvx / 3
VY_MUL = 5120  # [V] (-50 - (r & 31)) * 0x1400
VX_STEP = 0x100  # [V] vx approaches 0 by 1/256
GRAVITY = 0x3000  # [V] 0.1875


def trunc_div(a: int, b: int) -> int:
    """C ``idiv``: the quotient truncated toward zero."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


@dataclass
class BoomBurst:
    """One shattered pot: ``pieces`` are ``[x, y, vx, vy]`` in 16.16, in keyframe order."""

    pieces: list[list[int]] = field(default_factory=list)


def spawn_pieces(
    px: int,
    py: int,
    hvx16: int,
    rand,
    offsets: tuple[tuple[int, int], ...] = OFFSETS,
    vy_mul: int = VY_MUL,
) -> list[list[int]]:
    """§2.29.a: one piece per keyframe, two draws each in the order vx, vy.

    ``offsets`` / ``vy_mul``: the pot's table and scale by default; the bubble's pop (§2.45.h)
    passes the ``Hero`` ``BOOM`` pose-0 offsets and ``0xE00`` scale (3584).
    """
    out = []
    for dx, dy in offsets:
        vx = ((rand() & 31) << 13) + VX_BASE + trunc_div(hvx16, 3)
        vy = (-50 - (rand() & 31)) * vy_mul
        out.append([(px + dx) << 16, (py + dy) << 16, vx, vy])
    return out


def spawn_boom(state: GameState, pot: Pot, hvx16: int) -> bool:
    """Create the debris of a shattered pot; ``False`` when the pool is full."""
    from .lemming import POOL_SLOTS, pool_used

    if pool_used(state) >= POOL_SLOTS:
        return False
    state.boom_bursts.append(
        BoomBurst(spawn_pieces(pot.x, pot.y, hvx16, state.boom_rand))
    )
    return True


def update_pieces(pieces: list[list[int]]) -> None:
    """``0x430840``: vx toward 0 by 0x100, vy += gravity, then move."""
    for p in pieces:
        if p[2] > 0:
            p[2] = max(0, p[2] - VX_STEP)
        elif p[2] < 0:
            p[2] = min(0, p[2] + VX_STEP)
        p[3] += GRAVITY
        p[0] += p[2]
        p[1] += p[3]


def step_booms(state: GameState) -> None:
    """One update of every burst; it ends on the first tick no piece is on the screen."""
    cam = state.camera
    keep = []
    for burst in state.boom_bursts:
        update_pieces(burst.pieces)
        if any(
            in_window(p[0] >> 16, p[1] >> 16, cam.cam_x, cam.cam_y)
            for p in burst.pieces
        ):
            keep.append(burst)
    state.boom_bursts = keep


# --- drawing -----------------------------------------------------------------------------------


def draw_booms(fb, level, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """Piece ``i`` is keyframe ``i`` of ``BOOM``, whole (no ground clip), its top-left at the
    position: the keyframe offset is already part of the start position."""
    clip = level.boom_clip
    if clip is None or not clip.poses or not state.boom_bursts:
        return
    if callable(palette):
        palette = palette(clip.palette_slot)
    for burst in state.boom_bursts:
        for i, p in enumerate(burst.pieces):
            for layer in clip.poses[i % len(clip.poses)]:
                fb.blit_sprite(
                    layer.indices,
                    layer.width,
                    layer.height,
                    palette,
                    (p[0] >> 16) - cam_x,
                    (p[1] >> 16) - cam_y,
                )


# --- report and snapshot -----------------------------------------------------------------------


def boom_report(state: GameState) -> str:
    """The break and coin lines of the first shattered pot of the slice."""
    if state.boom_tick < 0:
        return "pot: not broken\npot: no coin"
    coin = "pot: coin on odd x" if state.boom_coined else "pot: no coin (even x)"
    return f"pot: broken at tick {state.boom_tick}, {PIECES} pieces\n{coin}"


def capture_booms(state: GameState) -> dict:
    return {
        "boom_bursts": tuple(
            tuple(tuple(p) for p in b.pieces) for b in state.boom_bursts
        ),
        "boom_rng": state.boom_rand.state,
        "boom_tick": state.boom_tick,
        "boom_coined": state.boom_coined,
        "pot_hit_vx": tuple(p.hit_vx for p in state.entities.pots),
    }


def restore_booms(state: GameState, snapshot: Snapshot) -> None:
    """Call after ``restore_hits``, which rebuilds the pots."""
    state.boom_bursts = [
        BoomBurst([[int(v) for v in p] for p in pieces])
        for pieces in snapshot.boom_bursts
    ]
    state.boom_rand = MsvcRand(snapshot.boom_rng)
    state.boom_tick = snapshot.boom_tick
    state.boom_coined = snapshot.boom_coined
    if len(snapshot.pot_hit_vx) == len(state.entities.pots):
        for pot, vx in zip(state.entities.pots, snapshot.pot_hit_vx):
            pot.hit_vx = vx
