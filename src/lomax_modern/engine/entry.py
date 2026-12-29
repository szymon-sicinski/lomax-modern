"""FL30: how the hero enters a level (``docs/file-formats.md`` §2.20, builder list §2.20.g).

A fresh level start freezes the hero invisibly inside the ``Start``'s ``Trapdoor`` for 240
ticks, then drops him out of it (vy +4.0) and, on landing, raises the ``LET'S GO!`` banner and
gives control.  A respawn does not replay the drop: the hero stands on the floor under the open
trapdoor with 60 locked ticks.  ``GameState.entry`` is ``None`` for the legacy behaviour (no
entry), which every pre-FL30 test relies on.

Verified [V] rules are the writes of §2.20.b/c/d/e; where the spec itself says [H] the choice is
commented ``[H]``.  The engine has no audio: the sounds go to ``GameState.sounds`` as events.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .entities import Input, Player
from .sound import SND_LETSGO, SND_TDOREXPL, SND_TDOROPEN

if TYPE_CHECKING:
    from ..renderer import Framebuffer, Palette565
    from .state import GameState, Snapshot

ENTRY_HOLD_TICKS = 240  # [V] 0x42AC6A: entry timer start
PUFF_AT = 120  # [V] timer value at which the puff spawns (0x42B2D0)
BOX_VISIBLE_AT = 104  # [V] timer value from which the trapdoor is drawn
LOCK_TICKS = 60  # [V] 0x42ACC8: lock window
RELEASE_VY = 4.0  # [V] 0x42B196: 0x40000 in 16.16
BANNER_TICKS = 120  # [V] 0x427A3B
PHASE_PERIOD = (
    12  # lcm of the tick_count % 3 / % 4 / % 12 schedules (enemies, bags, solver key)
)
FADE_TICKS = 64  # [V] counter 0x52C5F4; the look is [H] (uniform here)
PHASE_FALL = -100  # [V] timer after the release, until the landing
PHASE_DONE = -200  # [V] timer after the landing / on a respawn
HERO_FLOOR_PROBE_ROWS = 100  # [V] 0x42ABC1: cell rows (emulated: the floor up to 13 rows down)
CLIP_TOP_OFFSET = 8  # [V] hero top clip = Start y - 8 (box y - 8 while the hold lasts)
EINS_FALLBACK_POSES, EINS_FALLBACK_RATE = 8, 64  # [M] 32 ticks
ZWEI_FALLBACK_POSES, ZWEI_FALLBACK_RATE = 28, 72  # [M]
POSE_UNIT = 256
BANNER_X, BANNER_Y = 160, 80  # [V] screen anchor in the 320 x 240 view
BANNER_PULSE_PERIOD = 31  # [V] c cycles 0..30
BANNER_WOBBLE_LIMIT = 100  # [V] velocity flips at +-100 (0x427C92-0x427CF4)
BANNER_WOBBLE_SPEED = 10  # [V] velocity target +-10
PUFF_FALLBACK_TICKS = 24  # [H] as FL28
SOUND_PUFF, SOUND_RELEASE, SOUND_LAND = SND_TDOREXPL, SND_TDOROPEN, SND_LETSGO

RULES_LINE = (
    "entry: hero frozen in the Start trapdoor 240 ticks (hidden by the top clip), puff at 120, "
    "trapdoor from 104, release vy +4.0, landing -> banner 120 ticks, input ignored until the "
    "tick after the landing [H]; respawn = standing under the open trapdoor, 60 locked ticks; "
    "uniform 64-tick fade, unscaled banner, puff only (no star bursts), sounds logged as events [H]"
)


@dataclass
class EntryState:
    """§2.20.g.1; every field is a plain int/bool/tuple so it pickles and snapshots."""

    timer: int = ENTRY_HOLD_TICKS  # 240 -> 0 -> -100 -> -200
    lock: int = LOCK_TICKS  # 60 -> 0 -> -1
    bob: int = 0
    base_y: int = 0  # [V] +0x84: the Start's y
    box_x: int = 0
    box_y: int = 0
    box_visible: bool = False
    box_clip: str = "EINS"
    box_pos: int = 0  # 8.8 pose position
    hero_clip_top: int | None = None  # world y line; rows above it are not drawn
    respawn_point: tuple[int, int] | None = None
    banner_ttl: int = 0  # 0 = no banner
    banner_c: int = 0  # pulse counter 0..30
    banner_a8: int = 0  # wobble position (+0xA8); rotation = a8 / 10 [H]
    banner_ac: int = 0  # wobble velocity
    banner_b0: int = BANNER_WOBBLE_SPEED  # wobble velocity target
    puff_age: int = -1
    puff_x: int = 0
    puff_y: int = 0
    fade: int = FADE_TICKS  # ticks of fade left
    control_tick: int = -1  # first tick whose input counts after the entry drop
    respawn_control_tick: int = -1  # same, after the latest respawn
    skipped_ticks: int = (
        0  # set by fast_forward_entry (control tick rounded up to PHASE_PERIOD)
    )
    real_control_tick: int = -1  # the unrounded control tick seen by fast_forward_entry
    #: S0-02 (§2.38.c): the walk-in into 0.1 / 0.2 after an ``Exit``: the lock flag and the forced
    #: Right branch (``0x59F174``/``0x49C4B0``) until the hero reaches the ``Start``'s x.
    walk_in: bool = False
    #: S0-02: the ``Start``'s trapdoor stays hidden for this level (node bit 0, §2.38.c).
    box_hidden: bool = False

    @property
    def frozen(self) -> bool:
        """The hero is held inside the trapdoor (state bit 0x10)."""
        return self.timer > 0

    @property
    def holding(self) -> bool:
        """Contact immunity and hold (step 4): until the landing."""
        return self.timer > PHASE_DONE

    @property
    def banner_scale_permille(self) -> int:
        """[H] the pulse as a scale in 1/1000 (not applied when drawing)."""
        return 2 * (5 * abs(self.banner_c - 15) + 500)

    @property
    def banner_rotation(self) -> int:
        return self.banner_a8 // 10


# --- init -----------------------------------------------------------------------------------


def _start_entry(state: GameState) -> EntryState | None:
    """The §2.20.b fresh-entry writes; the hero is already at (sx, sy - 40)."""
    spawn = state.level.spawn
    if spawn is None:
        return None
    sx, sy = spawn
    found = state.level.floor_at(sx, sy, HERO_FLOOR_PROBE_ROWS)
    floor = found[0] if found is not None else sy - 40  # [H] no floor within 100 px
    entry = EntryState(
        base_y=sy,
        box_x=sx,
        box_y=sy - 4,
        hero_clip_top=sy - CLIP_TOP_OFFSET,
        respawn_point=(sx, floor),
    )
    return entry


def init_entry(state: GameState) -> None:
    """Make the fresh state an entry state (``new_game_state(entry=True)``)."""
    from .state import CameraRig, apply_lock

    entry = _start_entry(state)
    state.entry = entry
    if entry is None:
        return
    state.player.on_ground = False
    state.player.vx = state.player.vy = 0.0
    # §2.20.b: camera top = respawn y - 160 (x by the usual rule); the per-tick code then
    # runs on the frozen hero.
    ry = entry.respawn_point[1]
    cam = CameraRig.snap(state.level, state.player, state.view_w)
    cam.cam_y_fp = (ry - 160) << 16
    cam._clamp_y(state.level, 240)
    state.camera = cam
    apply_lock(state)  # a Lock's y is the first frame's too (§2.62.b)


# --- per tick -------------------------------------------------------------------------------


def _feet_x(state: GameState) -> int:
    """The hero's integer feet x, floored (the original's ``0x59F23C``)."""
    return math.floor(state.player.x + state.player.width / 2)


def _clip_info(state: GameState, tag: str):
    clip = state.level.entry_clips.get(tag) if state.level.entry_clips else None
    if clip is not None and clip.poses:
        return len(clip.poses), clip.rate if clip.rate > 0 else None
    return None, None


def _advance_box(state: GameState, entry: EntryState) -> None:
    n, rate = _clip_info(state, entry.box_clip)
    if entry.box_clip == "EINS":
        n = n or EINS_FALLBACK_POSES
        rate = rate or EINS_FALLBACK_RATE
    else:
        n = n or ZWEI_FALLBACK_POSES
        rate = rate or ZWEI_FALLBACK_RATE
    entry.box_pos += rate
    if entry.box_pos >= n * POSE_UNIT:
        if (
            entry.box_clip == "EINS"
        ):  # [V] EINS ends -> ZWEI, the hero's top clip is off
            entry.box_clip = "ZWEI"
            entry.hero_clip_top = None
        entry.box_pos %= n * POSE_UNIT
        if entry.box_clip == "ZWEI":
            nz, _ = _clip_info(state, "ZWEI")
            entry.box_pos %= (nz or ZWEI_FALLBACK_POSES) * POSE_UNIT


def _advance_puff(state: GameState, entry: EntryState) -> None:
    clip = state.level.puff_clip
    if clip is not None:
        rate = clip.rate if clip.rate > 0 else EINS_FALLBACK_RATE
        done = (entry.puff_age + 1) * rate >= len(clip.poses) * POSE_UNIT
    else:
        done = entry.puff_age + 1 >= PUFF_FALLBACK_TICKS
    entry.puff_age = -1 if done else entry.puff_age + 1


def _step_banner(entry: EntryState) -> None:
    """Lifetime, pulse counter and wobble (§2.20.d)."""
    entry.banner_ttl -= 1
    entry.banner_c = (entry.banner_c + 1) % BANNER_PULSE_PERIOD
    # [H] reading of 0x427C92-0x427CF4: velocity steps +-1 toward the target, the target flips
    # at +-100 of the integrated position.
    if entry.banner_ac < entry.banner_b0:
        entry.banner_ac += 1
    elif entry.banner_ac > entry.banner_b0:
        entry.banner_ac -= 1
    entry.banner_a8 += entry.banner_ac
    if entry.banner_a8 >= BANNER_WOBBLE_LIMIT:
        entry.banner_b0 = -BANNER_WOBBLE_SPEED
    elif entry.banner_a8 <= -BANNER_WOBBLE_LIMIT:
        entry.banner_b0 = BANNER_WOBBLE_SPEED


def _start_banner(
    state: GameState, entry: EntryState, *, respawn: bool = False
) -> None:
    entry.banner_ttl = BANNER_TICKS
    entry.banner_c = entry.banner_a8 = entry.banner_ac = 0
    entry.banner_b0 = BANNER_WOBBLE_SPEED
    # 0x42B238 (landing, self) / 0x42B120 (respawn lock end, E = 0, the hero)
    state.emit_sound(SOUND_LAND, 0 if respawn else (entry.box_x, entry.box_y))


def step_entry(state: GameState, inp: Input) -> Input:
    """§2.20.c steps 1-5 (plus the banner and fade), before the hero update.

    Returns the input the rest of the tick sees: an empty :class:`Input` while locked
    (input is ignored, never buffered).
    """
    entry = state.entry
    if entry is None:
        return inp
    tick = state.tick_count
    locked = entry.holding  # step 4: the hold, until the landing tick (inclusive [H])
    banner_was_alive = entry.banner_ttl > 0
    puff_now = False
    if entry.fade > 0:
        entry.fade -= 1
    if entry.walk_in:
        # §2.38.c, 0x42ADC3: the entity phase clears the flags once the hero's integer x has
        # reached the Start's x; the input is locked for this tick still (derived at its start).
        locked = True
        if entry.respawn_point is not None and _feet_x(state) >= entry.respawn_point[0]:
            entry.walk_in = False
    # 1. lock window
    if entry.lock > 0:
        entry.lock -= 1
        locked = True
        if entry.lock == 0:
            entry.lock = -1
            if entry.timer == PHASE_DONE:  # a respawn: sound 0x1A and the banner
                _start_banner(state, entry, respawn=True)
                if not entry.walk_in:  # the walk-in has its own control tick (§2.38.c)
                    entry.respawn_control_tick = tick + 1
    # 2. entry timer
    if entry.timer > 0:
        entry.timer -= 1
        if entry.timer == PUFF_AT:
            entry.puff_age, entry.puff_x, entry.puff_y = (
                0,
                entry.box_x,
                entry.base_y,
            )  # [H] pos
            state.emit_sound(SOUND_PUFF, (entry.box_x, entry.base_y))  # 0x42B31C
            puff_now = True
        if entry.timer == BOX_VISIBLE_AT:
            entry.box_visible = True
        if entry.timer == 0:
            entry.timer = PHASE_FALL
            state.player.vy = RELEASE_VY
            state.player.on_ground = False
            state.emit_sound(SOUND_RELEASE, (entry.box_x, entry.box_y))  # 0x42B1AF
    if entry.timer < 0:
        _advance_box(state, entry)
    # 3. landing
    if entry.timer == PHASE_FALL and state.player.on_ground:
        entry.timer = PHASE_DONE
        _start_banner(state, entry)
        # [H] the order of the hero and entity updates inside a tick was not traced
        # (§2.20.c "Input lock"): control begins on the tick after the landing tick.
        entry.control_tick = tick + 1
    # 4. hold: the hero's top clip follows the trapdoor
    if entry.timer > PHASE_DONE and entry.hero_clip_top is not None:
        entry.hero_clip_top = entry.box_y - CLIP_TOP_OFFSET
    # 5. bob (every tick): c = bob + 1, t = c & 63 folded, y = base + t // 8 - 4
    entry.bob += 1
    t = entry.bob & 63
    if t >= 32:
        t = 63 - t
    entry.box_y = entry.base_y + t // 8 - 4
    if entry.timer > PHASE_DONE and entry.hero_clip_top is not None:
        entry.hero_clip_top = entry.box_y - CLIP_TOP_OFFSET
    if entry.puff_age >= 0 and not puff_now:
        _advance_puff(state, entry)
    if banner_was_alive:
        _step_banner(entry)
    return Input() if locked else inp


# --- respawn --------------------------------------------------------------------------------


def respawn_standing(state: GameState, player: Player) -> None:
    """§2.20.e: the rebuilt hero stands on the floor, box ZWEI visible, 60 locked ticks."""
    entry = state.entry
    assert entry is not None
    player.jump_straight = False
    player.on_ground = True
    entry.timer = PHASE_DONE
    entry.lock = LOCK_TICKS
    entry.box_visible = not entry.box_hidden  # S0-02: hidden for good after a walk-in
    entry.walk_in = False
    entry.box_clip, entry.box_pos = "ZWEI", 0
    entry.hero_clip_top = None
    entry.banner_ttl = 0
    entry.puff_age = -1
    entry.fade = FADE_TICKS
    entry.respawn_control_tick = -1


# --- skip mode ------------------------------------------------------------------------------


def fast_forward_entry(state: GameState) -> int:
    """Tick idle until control starts, then renumber so control is tick 0; returns the count."""
    entry = state.entry
    if entry is None:
        return 0
    idle = Input()
    guard = 0
    # The enemy/bag spawn schedules read tick_count % 3, % 4 and % 12; renumbering to 0 on a
    # tick that is not a multiple of 12 would shift them and a skip-entry replay would no
    # longer equal an idle-prefixed one.  So the skip rounds the control tick up to 12.
    while (
        entry.control_tick < 0
        or state.tick_count < entry.control_tick
        or state.tick_count % PHASE_PERIOD
    ):
        state.tick(idle)
        guard += 1
        if guard > 4 * ENTRY_HOLD_TICKS:
            raise RuntimeError("entry did not reach control")
    skipped = state.tick_count
    entry.real_control_tick = entry.control_tick
    state.tick_count = 0
    state.sounds.clear()  # the skipped ticks' requests are not replayed on the new numbering
    entry.skipped_ticks = skipped
    entry.control_tick = 0
    return skipped


# --- report ---------------------------------------------------------------------------------


def entry_report(state: GameState) -> str:
    entry = state.entry
    if entry is None:
        return ""
    if entry.skipped_ticks:
        lines = [
            (
                "entry: skipped (control at tick 0; the real entry gives control at tick "
                f"{entry.real_control_tick}, the skip runs {entry.skipped_ticks} to keep the "
                "12-tick schedule phase)"
            )
        ]
    elif entry.control_tick >= 0:
        lines = [f"entry: control at tick {entry.control_tick}"]
    else:
        lines = [f"entry: control not reached in {state.tick_count} ticks"]
    if entry.respawn_control_tick >= 0:
        lines.append(f"respawn: control at tick {entry.respawn_control_tick}")
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


# --- snapshot -------------------------------------------------------------------------------

_SCALARS = (
    "timer", "lock", "bob", "base_y", "box_x", "box_y", "box_visible", "box_clip", "box_pos",
    "hero_clip_top", "banner_ttl", "banner_c", "banner_a8", "banner_ac", "banner_b0",
    "puff_age", "puff_x", "puff_y", "fade", "control_tick", "respawn_control_tick",
    "skipped_ticks", "real_control_tick", "walk_in", "box_hidden",
)  # fmt: skip


def capture_entry(state: GameState) -> dict:
    entry = state.entry
    if entry is None:
        return {"entry": None}
    data = {name: getattr(entry, name) for name in _SCALARS}
    data["respawn_point"] = list(entry.respawn_point) if entry.respawn_point else None
    return {"entry": data}


def restore_entry(state: GameState, snapshot: Snapshot) -> None:
    data = snapshot.entry
    if not data:
        state.entry = None
        return
    entry = EntryState()
    for name in _SCALARS:
        if name in data:
            setattr(entry, name, data[name])
    rp = data.get("respawn_point")
    entry.respawn_point = (int(rp[0]), int(rp[1])) if rp else None
    state.entry = entry


def entry_key(state: GameState) -> tuple:
    """The solver's dedupe key part: the entry only matters while it still runs."""
    entry = state.entry
    if entry is None or (entry.timer <= PHASE_DONE and entry.lock <= 0):
        return ()
    return (entry.timer, entry.lock)


# --- drawing --------------------------------------------------------------------------------


def _blit_layers(fb, layers, palette, x: int, y: int) -> None:
    for layer in layers:
        fb.blit_sprite(
            layer.indices,
            layer.width,
            layer.height,
            palette,
            x + layer.dx,
            y + layer.dy,
        )


def clip_palette(palette, clip):
    """``palette`` itself, or - when it is a :func:`render.slot_palettes` map - the clip's slot."""
    return palette(clip.palette_slot) if callable(palette) else palette


def draw_trapdoor(
    fb: Framebuffer, state: GameState, palette: Palette565, cam_x: int, cam_y: int
) -> None:
    """The trapdoor at (sx, bob y), behind the hero (depth 148 < 150)."""
    entry = state.entry
    clips = state.level.entry_clips
    if entry is None or not entry.box_visible or not clips:
        return
    clip = clips.get(entry.box_clip)
    if clip is None or not clip.poses:
        return
    pose = (entry.box_pos // POSE_UNIT) % len(clip.poses)
    _blit_layers(
        fb, clip.poses[pose], palette, entry.box_x - cam_x, entry.box_y - cam_y
    )


def draw_puff(
    fb: Framebuffer, state: GameState, palette: Palette565, cam_x: int, cam_y: int
) -> None:
    """The puff, in front of the hero (depth 154)."""
    entry = state.entry
    clip = state.level.puff_clip
    if entry is None or entry.puff_age < 0 or clip is None:
        return
    rate = clip.rate if clip.rate > 0 else EINS_FALLBACK_RATE
    pose = min(entry.puff_age * rate // POSE_UNIT, len(clip.poses) - 1)
    _blit_layers(
        fb, clip.poses[pose], clip_palette(palette, clip), entry.puff_x - cam_x, entry.puff_y - cam_y
    )


def draw_banner(fb: Framebuffer, state: GameState, palette: Palette565) -> None:
    """``LET'S GO!`` in screen space, centred at (160, 80) of the 320 wide view.

    [H] drawn unscaled and unrotated: the scale pulse and the wobble are counted
    (``banner_c`` / ``banner_a8``) but not applied.
    """
    entry = state.entry
    clip = state.level.entry_clips.get("BANNER") if state.level.entry_clips else None
    if entry is None or entry.banner_ttl <= 0 or clip is None or not clip.poses:
        return
    if entry.walk_in:  # 0x427DE4: no draw while the lock flag 0x59F174 is set (§2.38.c)
        return
    shift = (fb.width - 320) // 2
    rate = clip.rate if clip.rate > 0 else EINS_FALLBACK_RATE
    pose = ((BANNER_TICKS - entry.banner_ttl) * rate // POSE_UNIT) % len(clip.poses)
    _blit_layers(fb, clip.poses[pose], clip_palette(palette, clip), BANNER_X + shift, BANNER_Y)


@functools.lru_cache(maxsize=None)
def _fade_tables(k: int) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    """The faded, already shifted value of every red, green and blue level at step ``k``."""
    return (
        tuple((r * k // FADE_TICKS) << 11 for r in range(32)),
        tuple((g * k // FADE_TICKS) << 5 for g in range(64)),
        tuple(b * k // FADE_TICKS for b in range(32)),
    )


def apply_fade(fb: Framebuffer, state: GameState) -> None:
    """[H] a uniform fade from black: brightness (64 - t) / 64 on the finished frame."""
    entry = state.entry
    if entry is None or entry.fade <= 0:
        return
    red, green, blue = _fade_tables(FADE_TICKS - entry.fade)
    fade_rgb = getattr(fb, "fade_rgb", None)
    if fade_rgb is not None:  # the k x buffer: byte-plane fade, same words (UPS-3)
        fade_rgb(red, green, blue)
        return
    # A frame holds few distinct words, so fade each once and map the pixels.
    faded = {
        w: red[(w >> 11) & 31] | green[(w >> 5) & 63] | blue[w & 31] for w in set(fb.pixels)
    }
    fb.remap(faded)


def apply_exit_fade(fb: Framebuffer, state: GameState) -> None:
    """[H] §2.38.b: the dissolve out of an ``Exit`` as the same uniform fade, kept share ``-c/64``.

    ``c`` is the counter evaluated this tick (``state.fade_eval``, -64 ... -1); 0 = no fade.
    """
    if getattr(state, "section_end", False):  # S0-10 [H]: the dissolve's end fill, held until the run is closed
        fb.fill_all(0)
        return
    c = state.fade_eval
    if c >= 0:
        return
    red, green, blue = _fade_tables(-c)
    fade_rgb = getattr(fb, "fade_rgb", None)
    if fade_rgb is not None:
        fade_rgb(red, green, blue)
        return
    faded = {
        w: red[(w >> 11) & 31] | green[(w >> 5) & 63] | blue[w & 31] for w in set(fb.pixels)
    }
    fb.remap(faded)
