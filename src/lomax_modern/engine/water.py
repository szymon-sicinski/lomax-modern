"""``Water``: the water level, the hero's breath, the splashes (§2.41, S0-10b).

One ``Water`` placement per sub-level (flag ``0x4000``, spawned at the level build) publishes
its y - 20 as the **surface** ``S``.  Every tick it (1) makes the flagged entities (coins, pot
items and lids, freed lemmings) splash and sink, (2) runs the hero part: three splash blocks,
the terminal speed and the **capture** at ``S + 32`` (state ``0x201``), after which the breath
runs down, a held Jump bounces the hero out once and a drowned hero sinks until the existing
pit rule (§2.10.d) takes the life.  It draws three layers across the whole view (§2.41.g).

Grades: [V] = an instruction carries it (§2.41), [H] = a guess, named in :data:`RULES_LINE`.
Not built: the ``+0x11C`` second crest pair (``Vissekop``/``SPL4``/``BUB `` are S0-11's, :mod:`vissekop`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .confetti import MsvcRand
from .entities import BREATH_MAX, JUMP_HOLD_RELEASED, Input
from .pot_items import WEAPON
from .sound import SND_DROWN, SND_HELP2, SND_HUP, SND_SPLASH3

if TYPE_CHECKING:
    from .level import Level, SpriteClip
    from .state import GameState, Snapshot

SPAWN_AT_BUILD_FLAG = 0x4000  # [V] §2.41.c
SURFACE_DY = -20  # [V] +0x40 -= 20 (0x431862)
NO_WATER = 20000  # [V] 0x4E20, the global before a Water exists
CAPTURE_DEPTH = 32  # [V] hero y >= S + 32
TERMINAL_VY = 3.0  # [V] 0x431BFD
TERMINAL_DEPTH = 24  # [V] S + 24 < P
SPLASH_COOLDOWN = 30  # [V] +0xF8
SPLASH_DY = 5  # [V] splash y = S + 5 (0x4320E0)
SPLASH_TICKS = 60  # [V] 15 poses at rate 64
SPLASH_POSES = 15
BLOCK2_HEIGHT = 16  # [V] the point 16 px above the feet (block 2 and 3, entity rule 2)
BLOCK3_HEIGHT = 18  # [V] P - 18 <= S
ENTITY_SINK_DEPTH = 32  # [V] entity rule 3
ENTITY_SINK_VY = 0.5  # [V] vy := +0.5
ENTITY_SINK_ABOVE = 0.25  # [V] vy > 0.25
DROWN_VY = 0.25  # [V] vy := +0.25 at breath 0
JUMP_OUT_VY = -4.0  # [V]
JUMP_OUT_HOLD = (
    0xB000  # [V] the hold counter of the water jump (a higher launch than 0x9800)
)
#: 0x59E764 := 10 in the original, read by the physics of the same tick; this engine's
#: ``jump_lockout`` is that value + 1 at tick start (state.py step_player's comment) [H].
JUMP_OUT_LOCKOUT = 11
BREATH_WARNINGS = (100, 60, 20)  # [V] sound 0x15
DROWN_SOUND_PERIOD = 64  # [V] sound 0x08 every 64th tick at breath 0
BUBBLE_PERIOD = 8  # [V] the hero's bubbles, every 8th tick while in the water
BUBBLE_RELEASE_DY = 6  # [V] released when y <= S + 6
BUBBLE_SPEED = 0.25  # [V] vx = +-0.25 by counter & 8
BUBBLE_VY_BASE = -0.375  # [V] vy = -0.375 - (r & 31) / 256
DROW_POSE_TICKS = 8  # [H] the DROW clip's pose step (the rate is not read)
WATER_SEED = 1  # [H] the stream of the bubbles (the original's seed is unknown, Q66)
DRAW_POSES = 12  # [V] p = (ticks >> 2) mod 12
POSE_SHIFT = 2
WAVE_BODY_DY = 6  # [V] WAV3 and BACK: y = S - sy + 6
BACK_PARALLAX = 75  # [V] BACK scrolls at sx * 75 / 100
COLUMN_PX = 64
BLEND_BYTE = 0x8A  # [V] +0xE8 = the vertex alpha of WAV3: out = (src*138 + dst*117) // 255
DEPTH_BEHIND = 134  # [V] WAV1, BACK: behind the playfield tiles (144)
DEPTH_FRONT = 158  # [V] WAV2, WAV3: in front of the hero (150)

RULES_LINE = (
    "water rules [V §2.41.d-h]: surface = placement y - 20 (flag 0x4000, none = 20000); "
    "flagged entities (coins, pot items and lids, freed lemmings, the S0-20 bubble) splash on crossing and sink at "
    "0.5 px/tick below S + 32; hero: splash blocks 1-3 (shared 30-tick cooldown, block 3 sets "
    "breath 0), terminal vy 3.0, capture at feet >= S + 32 with vy >= 0 (state 0x201, vx 0, "
    "stun timer negated), breath 120 counting down (landing resets it), held Jump bounces out "
    "once (vy -4.0, hold 0xB000, breath 0, lockout 10, sound 0x16), breath 0 = input locked "
    "for good and vy +0.25 until the pit rule; sounds 0x15 at 100/60/20, 0x08 every 64th tick "
    "at 0; bubbles every 8th tick; wave layers 6 columns of 64 px (view_w based), WAV1 + BACK "
    "behind the tiles, WAV2 + WAV3 in front of the hero; "
    "WAV3 is blended with alpha 138/255 over what is drawn (FL99 §2.47.a; 565 repack), "
    "crests over bodies (BACK then WAV1, WAV3 then WAV2); "
    "[H]: the wake (Water exists from the level build), "
    "WAV3/BACK use y = S - sy + 6 for every layer, the layers' dx is not applied to the waves, "
    "children update from the tick after their birth, one rand per bubble and its seed, no "
    "pool limit, the DROW pose step (8 ticks) and the fallback to the current pose without the "
    "clip, the entity pass runs after the coin / pot / lemming updates of the tick, the hero "
    "part is skipped in the exit run, the Finish rise and the entry freeze, the permanent lock "
    "0x59F174 does not make the hero hurt-immune, the hero's own jump in state 0x200 is not "
    "built (Water's branch covers it), the drowning death is the engine's pit rule "
    "(feet - view top > 300, §2.10.d), not the water branch at 270 (§2.41.f); "
    "not built: the +0x11C crest pair (Vissekop, SPL4 and BUB are engine.vissekop)"
)


@dataclass
class Splash:
    """The ``SPL2`` + ``SPLA`` pair of one splash (§2.41.h); ``age`` counts updates."""

    x: int
    y: int
    age: int = 0

    @property
    def pose(self) -> int:
        return min(self.age >> POSE_SHIFT, SPLASH_POSES - 1)


@dataclass
class Bubble:
    """One ``BUBL`` (§2.41.h): ``counter`` is ``+0x80`` (starts as the rand value)."""

    x: float
    y: float
    vy: float
    counter: int
    pose: int


@dataclass
class Water:
    """The ``Water`` entity: ``y`` = the surface ``S``, ``ticks`` = ``+0x84``,
    ``cooldown`` = ``+0xF8``, ``blend`` = ``+0xE8``."""

    x: int
    y: int
    ticks: int = 0
    cooldown: int = 0
    blend: int = BLEND_BYTE
    splashes: list[Splash] = field(default_factory=list)
    bubbles: list[Bubble] = field(default_factory=list)
    rng: MsvcRand = field(default_factory=lambda: MsvcRand(WATER_SEED))
    #: counters for the report only
    n_splashes: int = 0
    capture_tick: int = -1
    jump_out_tick: int = -1
    drown_tick: int = -1


def new_water(level: Level) -> Water | None:
    """The level's ``Water`` from its placement (flag ``0x4000``), else ``None`` (S = 20000)."""
    for entry in level.gnmy:
        if placement_role(entry.name) == "water" and entry.flags & SPAWN_AT_BUILD_FLAG:
            return Water(x=entry.x, y=entry.y + SURFACE_DY)
    return None


def surface(state: GameState) -> int:
    water = state.entities.water
    return water.y if water is not None else NO_WATER


# --- the entity loop (§2.41.e) ---------------------------------------------------------------


def entity_rule(surf: int, y16: int, vy16: int) -> tuple[bool, bool]:
    """``(splash, sink)`` for an entity flagged ``0x80000`` (16.16 ``y`` and ``vy``) [V, DIFFS 0]."""
    y = y16 >> 16
    nxt = (y16 + vy16) >> 16
    if surf < nxt and y <= surf:
        return True, False  # 1: falling in
    if nxt - BLOCK2_HEIGHT < surf and y - BLOCK2_HEIGHT >= surf:
        return True, False  # 2: rising out
    if vy16 > int(ENTITY_SINK_ABOVE * 65536) and surf + ENTITY_SINK_DEPTH < nxt:
        return False, True  # 3: the sink speed limit
    return False, False


def _flagged(state: GameState):
    """``(object, vx, y, vy, x attribute names)`` of every engine entity with 0x80000."""
    ents = state.entities
    # the weapon icon has no 0x80000 bit: the Water never splashes it (§2.44.c, Q94)
    pot_items = (i for i in ents.pot_items if i.kind != WEAPON)
    for obj in (*ents.coins, *pot_items, *state.freed, *getattr(state, "bubbles", ())):
        yield obj, "vx16", "y16", "vy16", "x16"
    for obj in ents.lids:
        yield obj, "vx", "y", "vy", "x"
    # FL108 (§2.50.b): the thief stores 0x90000 (0x4249F9).  A clinging one is the hero's
    # draw and is left out [H]; the weapon-2 bomb and the two unplaced handlers are not built.
    for thief in ents.thieves:
        if thief.spawned and not thief.clinging:
            yield thief, "vx16", "y16", "vy16", "x16"


def step_flagged(state: GameState, water: Water) -> None:
    for obj, vxa, ya, vya, xa in _flagged(state):
        splash, sink = entity_rule(water.y, getattr(obj, ya), getattr(obj, vya))
        if splash:
            add_splash(state, water, getattr(obj, xa) >> 16)
        elif sink:
            setattr(obj, vxa, 0)
            setattr(obj, vya, int(ENTITY_SINK_VY * 65536))


# --- the hero part (§2.41.f) -----------------------------------------------------------------


def add_splash(state: GameState, water: Water, x: int, own: bool = False) -> None:
    """``0x4320E0``: ``SPL2`` + ``SPLA`` at ``(x, S + 5)`` and the positional sound once."""
    water.splashes.append(Splash(x, water.y + SPLASH_DY))
    water.n_splashes += 1
    state.emit_sound(SND_SPLASH3, (x, water.y + SPLASH_DY), own=own)


def _input_locked(state: GameState) -> bool:
    """``0x52C52C`` before the water branch writes it (the stun is already negated)."""
    entry = state.entry
    return (
        state.player.water_lock
        or state.exit_run is not None
        or state.hurt_timer > 0
        or state.death_timer > 0
        or (
            entry is not None
            and (entry.holding or entry.frozen or entry.lock > 0 or entry.walk_in)
        )
    )


def _hero_skipped(state: GameState) -> bool:
    from .finish import finish_launched

    entry = state.entry
    return (
        state.forced_run
        or finish_launched(state)
        or (entry is not None and entry.frozen)
    )


def step_hero(state: GameState, water: Water, inp: Input) -> Input:
    """The hero part of the update, in the order of §2.41.f; returns the tick's input."""
    player = state.player
    surf = water.y
    feet = player.y + player.height
    y0 = math.floor(feet)  # 0x52C6CC / 0x59F240: the integer y
    pred = math.floor(feet + player.vy) + 1  # 0x59C710
    airborne = not player.on_ground

    def splash() -> None:
        add_splash(state, water, int(player.centre_x), own=True)
        water.cooldown = SPLASH_COOLDOWN

    cooled = water.cooldown == 0
    if airborne and pred > surf and y0 <= surf and cooled:  # block 1
        splash()
    cooled = water.cooldown == 0
    if (
        airborne
        and pred - BLOCK2_HEIGHT > surf
        and y0 - BLOCK2_HEIGHT <= surf
        and cooled
    ):  # block 2
        splash()
    if (
        airborne and pred - BLOCK3_HEIGHT <= surf and y0 - BLOCK2_HEIGHT >= surf
    ):  # block 3
        if water.cooldown == 0:
            splash()
        player.breath = 0  # whether or not it splashed
    if player.vy > TERMINAL_VY and surf + TERMINAL_DEPTH < pred:
        player.vy = TERMINAL_VY

    zero_input = False
    if player.vy >= 0 and y0 >= surf + CAPTURE_DEPTH and state.death_timer == 0:
        breath = player.breath  # as it was before this tick
        player.vx = 0.0
        player.jump_hold = JUMP_HOLD_RELEASED  # 0x59E94C := -1
        if state.hurt_timer > 0:
            state.hurt_timer = (
                -state.hurt_timer
            )  # the stun ends, the invulnerability stays
        player.on_pad = False
        player.in_water = True
        if water.capture_tick < 0:
            water.capture_tick = state.tick_count
        if breath == 0:  # drowning
            player.vy = DROWN_VY
            player.water_lock = True
            zero_input = True
            if water.drown_tick < 0:
                water.drown_tick = state.tick_count
        elif inp.jump and not _input_locked(state):  # the jump out
            player.vy = JUMP_OUT_VY
            player.jump_hold = JUMP_OUT_HOLD
            player.breath = 0
            player.in_water = False
            player.jump_straight = True
            player.on_ground = False
            player.spin_air = False
            player.spin_ground = 0
            player.jump_lockout = JUMP_OUT_LOCKOUT
            water.jump_out_tick = state.tick_count
            state.emit_sound(SND_HUP, None)  # 0x16, not positional
        else:
            player.breath = breath - 1
            player.vy = 0.0
            zero_input = True
            if math.floor(player.y + player.height) > surf + CAPTURE_DEPTH:
                player.y = surf + CAPTURE_DEPTH - player.height
    if player.in_water:
        player.water_age += 1
        _hero_effects(state, water)
    return Input() if (zero_input or player.water_lock) else inp


def _hero_effects(state: GameState, water: Water) -> None:
    """The hero's readers of state 0x200 (§2.41.f): bubbles and the breath sounds."""
    player = state.player
    tick = state.tick_count
    if tick % BUBBLE_PERIOD == 0:
        add_bubble(water, player.centre_x, player.y + player.height)
    if player.breath in BREATH_WARNINGS:
        state.emit_sound(SND_HELP2, 0)
    elif player.breath == 0 and tick % DROWN_SOUND_PERIOD == 0:
        state.emit_sound(SND_DROWN, 0)


def add_bubble(water: Water, px: float, py: float) -> None:
    """``0x428430`` (§2.41.h), one rand ``r`` for every field [H]."""
    r = water.rng()
    water.bubbles.append(
        Bubble(
            x=int(px) + (r & 31) - 16,
            y=int(py) + (r & 15) - 8,
            vy=BUBBLE_VY_BASE - (r & 31) / 256,
            counter=r,
            pose=1 if r & 4 else 0,
        )
    )


def _update_children(water: Water) -> None:
    for sp in water.splashes:
        sp.age += 1
    water.splashes = [sp for sp in water.splashes if sp.age < SPLASH_TICKS]
    for b in water.bubbles:
        b.counter += 1
        b.x += BUBBLE_SPEED if b.counter & 8 else -BUBBLE_SPEED
        b.y += b.vy
    water.bubbles = [b for b in water.bubbles if b.y > water.y + BUBBLE_RELEASE_DY]


def step_water(state: GameState, inp: Input) -> Input:
    """The ``Water`` entity's update (§2.41.e/f): after the other entities, before the hero."""
    water = state.entities.water
    if water is None:
        return inp
    _update_children(water)  # a child first updates on the tick after its birth [H]
    step_flagged(state, water)
    if water.cooldown > 0:
        water.cooldown -= 1
    water.ticks += 1
    if _hero_skipped(state):
        return inp
    return step_hero(state, water, inp)


# --- draw (§2.41.g) --------------------------------------------------------------------------


def columns(view_w: int) -> int:
    """``ceil(view_w / 64) + 1`` columns (6 at 320): never a fixed 320."""
    return -(-view_w // COLUMN_PX) + 1


def back_scroll(cam_x: int) -> int:
    """``sx * 75 / 100`` (C division, toward 0)."""
    n = cam_x * BACK_PARALLAX
    return n // 100 if n >= 0 else -((-n) // 100)


def pose_index(water: Water, clip: SpriteClip) -> int:
    return (water.ticks >> POSE_SHIFT) % DRAW_POSES % len(clip.poses)


def stipple(indices: tuple[int, ...], width: int) -> tuple[int, ...]:
    """The software blend of ``0x40A510``: kept iff the sprite-local ``(x + y)`` is odd.

    No longer the water's blend (FL100: the water is an alpha blend); ``parallax_fg``
    still uses it for its own layers [H].
    """
    return tuple(
        v if ((i % width) + (i // width)) & 1 else 0 for i, v in enumerate(indices)
    )


def _pal(palette, layer, clip):
    slot = layer.palette_slot if layer.palette_slot is not None else clip.palette_slot
    return palette(slot) if callable(palette) else palette


def _wave_row(fb, clip, pose, palette, x0, cols, y_for, *, alpha=None) -> None:
    """One wave clip across ``cols`` columns; ``alpha`` blends it over what is drawn."""
    for k in range(cols):
        for layer in clip.poses[pose]:
            args = (
                layer.indices,
                layer.width,
                layer.height,
                _pal(palette, layer, clip),
                x0 + COLUMN_PX * k,
                y_for(layer),
            )
            if alpha is None:
                fb.blit_sprite(*args)
            else:
                fb.blit_sprite_alpha(*args, alpha)


def draw_water_back(fb, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """``BACK`` then ``WAV1`` over it (depth 134, first-queued-in-front): behind the tiles."""
    water = state.entities.water
    art = state.level.water_art
    if water is None or not art:
        return
    cols = columns(state.view_w)
    wav1, back = art.get("WAV1"), art.get("BACK")
    if back is not None and back.poses:
        _wave_row(
            fb,
            back,
            0,
            palette,
            -(back_scroll(cam_x) & 63),
            cols,
            lambda lay: water.y - cam_y + WAVE_BODY_DY,
        )
    if wav1 is not None and wav1.poses:
        p = pose_index(water, wav1)
        _wave_row(
            fb,
            wav1,
            p,
            palette,
            -(cam_x & 63),
            cols,
            lambda lay: water.y - cam_y + lay.dy,
        )


def draw_water_front(fb, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """``WAV3`` (alpha 138/255 over what is drawn) then ``WAV2`` over it (depth 158)."""
    water = state.entities.water
    art = state.level.water_art
    if water is None or not art:
        return
    cols = columns(state.view_w)
    wav2, wav3 = art.get("WAV2"), art.get("WAV3")
    if wav3 is not None and wav3.poses:
        _wave_row(
            fb,
            wav3,
            0,
            palette,
            -(cam_x & 63),
            cols,
            lambda lay: water.y - cam_y + WAVE_BODY_DY,
            alpha=BLEND_BYTE,
        )
    if wav2 is not None and wav2.poses:
        p = pose_index(water, wav2)
        _wave_row(
            fb,
            wav2,
            p,
            palette,
            -(cam_x & 63),
            cols,
            lambda lay: water.y - cam_y + lay.dy,
        )


def _blit_clip_pose(fb, clip, pose, palette, x, y) -> None:
    for layer in clip.poses[pose % len(clip.poses)]:
        fb.blit_sprite(
            layer.indices,
            layer.width,
            layer.height,
            _pal(palette, layer, clip),
            x + layer.dx,
            y + layer.dy,
        )


def draw_water_children(
    fb, state: GameState, palette, cam_x: int, cam_y: int, *, front: bool
) -> None:
    """``SPLA`` (depth 147, behind the hero) or the bubbles (152) and ``SPL2`` (154)."""
    water = state.entities.water
    art = state.level.water_art
    if water is None or not art:
        return
    if not front:
        clip = art.get("SPLA")
        if clip is not None and clip.poses:
            for sp in water.splashes:
                _blit_clip_pose(fb, clip, sp.pose, palette, sp.x - cam_x, sp.y - cam_y)
        return
    clip = art.get("BUBL")
    if clip is not None and clip.poses:
        for b in water.bubbles:
            _blit_clip_pose(
                fb, clip, b.pose, palette, int(b.x) - cam_x, int(b.y) - cam_y
            )
    clip = art.get("SPL2")
    if clip is not None and clip.poses:
        for sp in water.splashes:
            _blit_clip_pose(fb, clip, sp.pose, palette, sp.x - cam_x, sp.y - cam_y)


# --- report and snapshot ---------------------------------------------------------------------


def water_report(state: GameState) -> str:
    """The ``water:`` block of the slice report; empty without a ``Water``."""
    water = state.entities.water
    if water is None:
        return ""

    def tick(v: int) -> str:
        return str(v) if v >= 0 else "never"

    head = (
        f"water: surface {water.y}, {water.n_splashes} splashes, captured tick "
        f"{tick(water.capture_tick)}, jumped out tick {tick(water.jump_out_tick)}, "
        f"drowning from tick {tick(water.drown_tick)}, breath {state.player.breath}"
    )
    return f"{head}\n  {RULES_LINE}"


def capture_water(state: GameState) -> dict:
    p = state.player
    data = {
        "breath": p.breath,
        "in_water": int(p.in_water),
        "lock": int(p.water_lock),
        "age": p.water_age,
    }
    water = state.entities.water
    if water is not None:
        data.update(
            ticks=water.ticks,
            cooldown=water.cooldown,
            rng=water.rng.state,
            splashes=[[s.x, s.y, s.age] for s in water.splashes],
            bubbles=[[b.x, b.y, b.vy, b.counter, b.pose] for b in water.bubbles],
            counts=[
                water.n_splashes,
                water.capture_tick,
                water.jump_out_tick,
                water.drown_tick,
            ],
        )
    return {"water": data}


def restore_water(state: GameState, snapshot: Snapshot) -> None:
    data = snapshot.water or {}
    p = state.player
    p.breath = data.get("breath", BREATH_MAX)
    p.in_water = bool(data.get("in_water", 0))
    p.water_lock = bool(data.get("lock", 0))
    p.water_age = data.get("age", 0)
    water = new_water(state.level)
    state.entities.water = water
    if water is None or "ticks" not in data:
        return
    water.ticks, water.cooldown = data["ticks"], data["cooldown"]
    water.rng.state = data["rng"]
    water.splashes = [Splash(*s) for s in data["splashes"]]
    water.bubbles = [Bubble(*b) for b in data["bubbles"]]
    water.n_splashes, water.capture_tick, water.jump_out_tick, water.drown_tick = data[
        "counts"
    ]


__all__ = [
    "Water",
    "capture_water",
    "draw_water_back",
    "draw_water_children",
    "draw_water_front",
    "entity_rule",
    "new_water",
    "restore_water",
    "step_water",
    "surface",
    "water_report",
]
