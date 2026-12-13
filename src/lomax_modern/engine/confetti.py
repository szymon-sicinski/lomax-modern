"""The hero's death burst (FL35): the ``PLOP`` sprite and the 96 confetti particles.

Implements ``docs/file-formats.md`` §2.22.c (the burst ``0x42FFB0``, its children's
updates ``0x42FD20``/``0x430180`` and draw ``0x430210``) and the §2.22.g builder list.
Tags: [V] verified, [M] measured, [derived], [H] hypothesis.

The burst is gameplay-neutral: it reads nothing the hero or the enemies use and it
draws from its **own** random stream (:class:`MsvcRand`), never ``GameState.rand``, so
the gameplay stream is identical with or without a death.  The art (``MAIN`` ``Hero``
``PLOP`` and ``Confetti`` ``CON1``-``CON8``) is read from the user's ``MAIN.WLD`` at run
time only (:func:`lomax_modern.engine.level.load_burst_clips`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..art import PALETTE_SLOT_COUNT
from ..renderer import cached_head_palette565

if TYPE_CHECKING:
    from ..renderer import Framebuffer
    from .state import GameState, Snapshot

# --- the random source (0x43AAD0, MSVC rand()) [V] ------------------------------------
RAND_MUL = 214013
RAND_ADD = 2531011
#: [H] the original's seed is unknown (Q66); 1 is the C runtime's value before any
#: ``srand`` call.  Any deterministic seed is acceptable (§2.22.g item 3).
CONFETTI_SEED = 1

# --- the burst (0x42FFB0) [V] ---------------------------------------------------------
BLOCKS = 6  # 0x430037
PARTICLES_PER_BLOCK = 16  # 0x43007D
ORIGIN_DX = -12  # 0x43003F
ORIGIN_DY = -10  # 0x430049
FRAME_COUNTERS = 16  # words at +0xA4, shared by particle k of every block
VY_BASE = 0x14000  # 1.25 px/tick in 16.16
VY_STEP_SHIFT = 13  # (rand & 63) << 13: steps of 0.125
VX_SHIFT = 13  # vx_raw << 13: steps of 0.125
SLOW_VX_LIMIT = 10  # vx_raw < 10 and vy > -3.0 -> vy -= 2.0 (0x4300E0-0x4300F6)
SLOW_VY_LIMIT = -0x30000
SLOW_VY_KICK = 0x20000
GRAVITY = 0x1000  # 1/16 px/tick^2, applied before the move (0x430186)
FRAME_CYCLE = 10  # counters 0..9 (0x4301ED-0x4301FC); pose = counter >> 1
CONFETTI_CLIPS = 8  # CON1..CON8
CONFETTI_RECORD = "Confetti"
PLOP_RECORD = "Hero"
PLOP_TAG = "PLOP"
PLOP_RATE = 70  # [M] clips.py
PLOP_POSES = 5  # [M] clips.py; released on the wrap (0x42FD20)
POSE_UNIT = 256
#: Sound ``0x43`` ``DIEXPLOS`` at the burst (0x430017-0x43001B) [V].
#: Emitted by contact.step_dying through ``state.emit_sound(SND_DIEXPLOS, 0)`` (FL34).
SOUND_DIEXPLOS = 0x43
#: [H] the view the end rule tests (§2.22.c item 8: "no particle drawn on screen").
VIEW_W, VIEW_H = 320, 240

Rand = Callable[[], int]


@dataclass
class MsvcRand:
    """The C runtime's ``rand()``: state * 214013 + 2531011, result (state >> 16) & 0x7FFF."""

    state: int = CONFETTI_SEED

    def __call__(self) -> int:
        self.state = (self.state * RAND_MUL + RAND_ADD) & 0xFFFFFFFF
        return (self.state >> 16) & 0x7FFF


@dataclass
class DeathBurst:
    """The two children of ``0x42FFB0``: the ``PLOP`` sprite and the confetti set."""

    origin: tuple[int, int]
    #: 8.8 pose position of ``PLOP``; ``None`` once released (on its wrap).
    plop_pos: int | None = 0
    #: ``BLOCKS`` lists of ``PARTICLES_PER_BLOCK`` ``[x, y, vx, vy]`` in 16.16.
    particles: list[list[list[int]]] = field(default_factory=list)
    frames: list[int] = field(default_factory=lambda: [0] * FRAME_COUNTERS)
    #: The confetti set is still live (cleared by the end rule).
    alive: bool = True
    #: Updates run so far; nothing is drawn before the first (a child created during the
    #: hero update is first updated and drawn on the next tick, §2.22.c item 1) [derived].
    age: int = 0

    @property
    def particle_count(self) -> int:
        return sum(len(block) for block in self.particles)

    @property
    def plop_visible(self) -> bool:
        return self.age > 0 and self.plop_pos is not None


def spawn_burst(origin: tuple[int, int], rand: Rand) -> DeathBurst:
    """§2.22.c item 4: 496 draws of ``rand`` in the original's order."""
    ox, oy = origin[0] + ORIGIN_DX, origin[1] + ORIGIN_DY
    particles: list[list[list[int]]] = []
    for _b in range(BLOCKS):
        block: list[list[int]] = []
        for _k in range(PARTICLES_PER_BLOCK):
            x = (ox + (rand() & 15)) << 16
            y = (oy - (rand() & 15)) << 16
            vx_raw = rand() & 31
            vy = VY_BASE - ((rand() & 63) << VY_STEP_SHIFT)
            if vx_raw < SLOW_VX_LIMIT and vy > SLOW_VY_LIMIT:
                vy -= SLOW_VY_KICK
            if rand() & 1:
                vx_raw = -vx_raw
            block.append([x, y, vx_raw << VX_SHIFT, vy])
        particles.append(block)
    frames = [rand() & 7 for _ in range(FRAME_COUNTERS)]
    return DeathBurst(origin=(int(origin[0]), int(origin[1])), particles=particles, frames=frames)


def _in_view(x: int, y: int, cam_x: int, cam_y: int, view_w: int = VIEW_W) -> bool:
    return cam_x <= x < cam_x + view_w and cam_y <= y < cam_y + VIEW_H


def update_burst(burst: DeathBurst, cam_x: int, cam_y: int, view_w: int = VIEW_W) -> None:
    """One tick of both children (``0x42FD20``, ``0x430180``) and the end rule [H]."""
    burst.age += 1
    if burst.plop_pos is not None:
        burst.plop_pos += PLOP_RATE
        if burst.plop_pos >= PLOP_POSES * POSE_UNIT:
            burst.plop_pos = None
    if not burst.alive:
        return
    seen = False
    for block in burst.particles:
        for p in block:
            p[3] += GRAVITY
            p[0] += p[2]
            p[1] += p[3]
            if not seen and _in_view(p[0] >> 16, p[1] >> 16, cam_x, cam_y, view_w):
                seen = True
    frames = burst.frames
    for k in range(len(frames)):
        frames[k] = frames[k] + 1 if frames[k] < FRAME_CYCLE - 1 else 0
    if not seen:
        burst.alive = False
        burst.particles = []


def step_burst(state: GameState) -> None:
    """Advance ``state.death_burst`` (called before the hero update); drop it when done."""
    burst = state.death_burst
    if burst is None:
        return
    cam = state.camera
    update_burst(burst, cam.cam_x, cam.cam_y, state.view_w)
    if not burst.alive and burst.plop_pos is None:
        state.death_burst = None


def start_burst(state: GameState, origin: tuple[int, int]) -> None:
    """Spawn the burst at ``origin`` from the state's own confetti stream."""
    state.death_burst = spawn_burst(origin, state.confetti_rand)
    state.burst_tick = state.tick_count


def clip_number(block: int, k: int) -> int:
    """``CON``(1 + (5 - b - k) mod 8) for particle ``k`` of block ``b`` [V]."""
    return 1 + (5 - block - k) % CONFETTI_CLIPS


# --- snapshot ---------------------------------------------------------------------------


def capture_burst(state: GameState) -> dict:
    burst = state.death_burst
    data = None
    if burst is not None:
        data = {
            "origin": list(burst.origin),
            "plop_pos": burst.plop_pos,
            "particles": [[list(p) for p in block] for block in burst.particles],
            "frames": list(burst.frames),
            "alive": burst.alive,
            "age": burst.age,
        }
    return {
        "death_burst": data,
        "confetti_rng": state.confetti_rand.state,
        "hidden": state.player.hidden,
        "burst_tick": state.burst_tick,
        "hidden_tick": state.hidden_tick,
    }


def restore_burst(state: GameState, snapshot: Snapshot) -> None:
    data = snapshot.death_burst
    state.death_burst = None
    if data:
        state.death_burst = DeathBurst(
            origin=(int(data["origin"][0]), int(data["origin"][1])),
            plop_pos=data.get("plop_pos"),
            particles=[[[int(v) for v in p] for p in block] for block in data["particles"]],
            frames=[int(f) for f in data["frames"]],
            alive=bool(data.get("alive", True)),
            age=int(data.get("age", 1)),
        )
    state.confetti_rand = MsvcRand(snapshot.confetti_rng)
    state.player.hidden = snapshot.hidden
    state.burst_tick = snapshot.burst_tick
    state.hidden_tick = snapshot.hidden_tick


def death_report(state: GameState) -> str:
    """The ``death:`` lines of the slice report; empty when no burst happened."""
    if state.burst_tick < 0:
        return ""
    count = BLOCKS * PARTICLES_PER_BLOCK
    return "\n".join(
        (
            f"death: burst at tick {state.burst_tick}, {count} particles",
            f"death: hero hidden at tick {state.hidden_tick}",
        )
    )


# --- draw ---------------------------------------------------------------------------------


def _blit_layers(fb, layers, palette, x: int, y: int) -> None:
    for layer in layers:
        fb.blit_sprite(
            layer.indices, layer.width, layer.height, palette, x + layer.dx, y + layer.dy
        )


def draw_burst(fb: Framebuffer, state: GameState, sprite_palette, cam_x: int, cam_y: int) -> None:
    """``PLOP`` at the origin and each particle at (x >> 16, y >> 16), in the hero's slot.

    Each clip is drawn through its own ``HEAD`` palette slot when it has one (the
    ``Lorock`` ``STAR`` mechanism), else the global sprite palette.  Nothing is drawn
    before the first update or when the clips did not resolve.
    """
    burst = state.death_burst
    clips = state.level.burst_clips
    if burst is None or burst.age <= 0 or not clips:
        return
    palettes: dict[int, object] = {}

    def palette_of(clip):
        slot = clip.palette_slot
        if slot is None or slot >= PALETTE_SLOT_COUNT:
            return sprite_palette
        pal = palettes.get(slot)
        if pal is None:
            pal = palettes[slot] = cached_head_palette565(
                state.level.sections[state.level.playfield].head, slot
            )
        return pal

    plop = clips.get(PLOP_TAG)
    if burst.plop_pos is not None and plop is not None and plop.poses:
        pose = (burst.plop_pos >> 8) % len(plop.poses)
        _blit_layers(
            fb, plop.poses[pose], palette_of(plop), burst.origin[0] - cam_x, burst.origin[1] - cam_y
        )
    if not burst.alive:
        return
    resolved = []
    for n in range(1, CONFETTI_CLIPS + 1):
        clip = clips.get(f"CON{n}")
        resolved.append((clip, palette_of(clip)) if clip is not None and clip.poses else None)
    frames = burst.frames
    for b, block in enumerate(burst.particles):
        for k, p in enumerate(block):
            entry = resolved[clip_number(b, k) - 1]
            if entry is None:
                continue
            clip, pal = entry
            pose = clip.poses[(frames[k] >> 1) % len(clip.poses)]
            _blit_layers(fb, pose, pal, (p[0] >> 16) - cam_x, (p[1] >> 16) - cam_y)
