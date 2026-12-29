"""The ``ROCK`` burst of a ``Generator``-spawned pot (FL40) and the ground-clip blit helper.

Implements ``docs/file-formats.md`` §2.25.d/e/h.3.  Grades: [V] read from the exe in §2.25,
[derived] exact fixed-point arithmetic, [H] hypothesis.  All motion is 16.16 integers.

The burst is gameplay-neutral: it draws from its **own** MSVC LCG stream
(``state.rock_rand``), never ``GameState.rand``.  The seed is [H]: the original's ``0x43AAD0``
stream is not ported.  A burst takes one slot of the shared 61-slot child pool
(:func:`lemming.pool_used`); a full pool makes no burst and no sound [H: the original's own
32-block particle pool ``0x499778`` is not modelled separately].
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..renderer import derived
from .confetti import MsvcRand
from .sound import SND_ZOMBIE1

if TYPE_CHECKING:
    from .entities import Pot
    from .state import GameState, Snapshot

ROCK_SEED = 0x2E0C  # [H] any deterministic seed; 0x43AAD0 is not ported
PARTICLES = 16  # [V] 0x42BC7A
ORIGIN_DX = -12  # [V]
VX_BASE = -0x20000  # [V] ((r & 15) << 14) - 0x20000
VY_MUL = 5 * 1024  # [V] (-50 - (r & 31)) * 5 * 1024
VX_STEP = 0x200  # [V] vx approaches 0 by 1/128
GRAVITY = 0x3000  # [V] 0.1875 (0x4000 only if 0x46441C != 0, which is 0 in the file)
WINDOW_X = (-32, 352)  # [V] 0x40AD53-0x40AD72
WINDOW_Y = (-32, 272)
ROCK_POSES = 4  # [M] clip ROCK: 20x15, 16x14, 12x9, 8x8


@dataclass
class RockBurst:
    """One burst: ``particles`` are ``[x, y, vx, vy]`` in 16.16; ``line`` is the placement y."""

    line: int
    particles: list[list[int]] = field(default_factory=list)
    age: int = 0


def spawn_particles(px: int, py: int, rand) -> list[list[int]]:
    """§2.25.e: 16 particles, four draws each in the order x, y, vx, vy."""
    out = []
    for _ in range(PARTICLES):
        x = (px + ORIGIN_DX + (rand() & 15)) << 16
        y = (py + (rand() & 15)) << 16
        vx = ((rand() & 15) << 14) + VX_BASE
        vy = (-50 - (rand() & 31)) * VY_MUL
        out.append([x, y, vx, vy])
    return out


def update_particles(particles: list[list[int]]) -> None:
    """``0x42BD40``: vx toward 0 by 0x200, vy += gravity, then move."""
    for p in particles:
        if p[2] > 0:
            p[2] = max(0, p[2] - VX_STEP)
        elif p[2] < 0:
            p[2] = min(0, p[2] + VX_STEP)
        p[3] += GRAVITY
        p[0] += p[2]
        p[1] += p[3]


def in_window(x: int, y: int, cam_x: int, cam_y: int) -> bool:
    return (
        WINDOW_X[0] <= x - cam_x <= WINDOW_X[1]
        and WINDOW_Y[0] <= y - cam_y <= WINDOW_Y[1]
    )


def spawn_rock(state: GameState, pot: Pot) -> bool:
    """Create the burst of a flag-``0x2000`` pot; ``False`` (no sound) when the pool is full."""
    from .lemming import POOL_SLOTS, pool_used

    if pool_used(state) >= POOL_SLOTS:
        return False
    particles = spawn_particles(pot.x, pot.y, state.rock_rand)
    state.rock_bursts.append(RockBurst(line=pot.y, particles=particles))
    state.rock_tick = state.tick_count
    state.emit_sound(SND_ZOMBIE1, (pot.x, pot.y))  # 0x42BC03
    return True


def step_rocks(state: GameState) -> None:
    """One update of every burst; a burst ends on the first tick no chunk is on the screen."""
    cam = state.camera
    keep = []
    for burst in state.rock_bursts:
        update_particles(burst.particles)
        burst.age += 1
        if any(
            in_window(p[0] >> 16, p[1] >> 16, cam.cam_x, cam.cam_y)
            for p in burst.particles
        ):
            keep.append(burst)
    state.rock_bursts = keep


# --- drawing -----------------------------------------------------------------------------------


def _top_rows(layer, height: int):
    """The layer's first ``height`` rows, one object per ``(layer, height)``."""
    indices, stop = layer.indices, layer.width * height
    return derived(indices, ("to", stop), lambda: indices[:stop])


def blit_layers_clipped(fb, layers, palette, x: int, y: int, line: int | None) -> None:
    """``_blit_layers`` with every row whose screen y is below ``line`` removed (``None``: none)."""
    for layer in layers:
        ly, h = y + layer.dy, layer.height
        if line is not None:
            h = min(h, line - ly + 1)
            if h <= 0:
                continue
        fb.blit_sprite(_top_rows(layer, h), layer.width, h, palette, x + layer.dx, ly)


def draw_rocks(fb, level, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """Each chunk is pose ``i mod 4`` of ``ROCK`` with its top-left at the position (no keyframe
    offset, §2.25.e); clipped at the placement y while it rises, whole once vy >= 0."""
    clip = level.rock_clip
    if clip is None or not clip.poses or not state.rock_bursts:
        return
    if callable(palette):
        palette = palette(clip.palette_slot)
    for burst in state.rock_bursts:
        line = burst.line - cam_y
        for i, p in enumerate(burst.particles):
            for layer in clip.poses[i % len(clip.poses)]:
                lh = layer.height
                top = (p[1] >> 16) - cam_y
                if p[3] < 0:
                    lh = min(lh, line - top + 1)
                    if lh <= 0:
                        continue
                fb.blit_sprite(
                    _top_rows(layer, lh),
                    layer.width,
                    lh,
                    palette,
                    (p[0] >> 16) - cam_x,
                    top,
                )


# --- report and snapshot -----------------------------------------------------------------------


def rock_report(state: GameState) -> str:
    """``rock: 16 particles at tick N`` or ``rock: none`` (the first burst of the slice)."""
    if state.rock_tick < 0:
        return "rock: none"
    return f"rock: {PARTICLES} particles at tick {state.rock_tick}"


def capture_rocks(state: GameState) -> dict:
    return {
        "rock_bursts": tuple(
            (b.line, b.age, tuple(tuple(p) for p in b.particles))
            for b in state.rock_bursts
        ),
        "rock_rng": state.rock_rand.state,
        "rock_tick": state.rock_tick,
    }


def restore_rocks(state: GameState, snapshot: Snapshot) -> None:
    state.rock_bursts = [
        RockBurst(
            line=int(line), age=int(age), particles=[[int(v) for v in p] for p in parts]
        )
        for line, age, parts in snapshot.rock_bursts
    ]
    state.rock_rand = MsvcRand(snapshot.rock_rng)
    state.rock_tick = snapshot.rock_tick
