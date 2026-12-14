"""Lorock (FL28): the wizard's hat, the wizard and the text box.

Implements ``docs/file-formats.md`` §2.18 (b-f, h).  Tags: [V] verified in the exe, [M]
measured, [H] hypothesis, [derived] computed.  Each ``[H]`` is named in :data:`RULES_LINE`,
which the slice report prints.

Order of a tick (``GameState.tick``): the Lorocks update right after the bags, before the hero
(§2.13.f), so the touch test sees last tick's hero.  The hero is never written.

The text comes from the user's own ``GAME.TXT`` at run time; no game text, glyph or hash is
stored or printed here (the report prints counts and sizes only).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from ..renderer import TRANSPARENT_INDEX, cached_head_palette565
from .contact import boxes_overlap, hero_box
from .entities import (
    HENCH_DESPAWN_MARGIN,
    HENCH_DESPAWN_PERIOD,
    HENCH_DESPAWN_PHASE_TICK,
    HENCH_SPAWN_MARGIN,
    HENCH_SPAWN_PERIOD,
    HENCH_SPAWN_PHASE_TICK,
    PROBE_ROWS,
    VIEW_H,
    VIEW_W as DESIGN_W,
)
from .entry import clip_palette
from .sound import SND_LOROKZIP, SND_TDOREXPL

if TYPE_CHECKING:
    from ..renderer import Framebuffer, Palette565
    from .level import Level
    from .state import GameState, Snapshot

# --- states and clips --------------------------------------------------------------------
HAT, HOP, TALK, DISA = range(4)
STATE_NAMES = ("HAT", "HOP", "TALK", "DISA")

# --- §2.18.b numbers ------------------------------------------------------------------------
HAT_BOX = (-20, -20, 20, 10)  # [M] clip HAT box
PARTICLES = 4  # [V]
PARTICLE_LIFE = 24  # [V] 4 * K, K = 6 STAR keyframes
PARTICLE_START_AGES = (-1, -7, -13, -19)  # [V]
BOB_STEP16 = 0x4000  # [V] 0.25 px/tick
BOB_BIT = 32  # [V] bit 5 of the counter picks the sign
POSE_RATE = 64  # [M] 1/4 pose per tick: HAT 6 poses/24 ticks, LAND 3/12, DISA 15/60
POSE_UNIT = 256  # 8.8 pose position
#: Pose counts when the clip does not resolve ([M] from the user's data; STAY/BLAH/TALK/EXHA
#: counts are not recorded in §2.18, so 6 poses is a placeholder [H]).
FALLBACK_POSES = {
    "HAT": 6,
    "STAR": 6,
    "APPE": 12,
    "LAND": 3,
    "DISA": 15,
    "EXHA": 6,
    "TALK": 6,
    "STAY": 6,
    "BLAH": 6,
}

# --- §2.18.c ------------------------------------------------------------------------------
HOP_DROP_PX = 30  # [V] y += 30 on the touch tick
HOP_VY16 = -0x38000  # [V] -3.5
HOP_GRAVITY16 = 0x2000  # [V] 0.125
LAND_BAND_PX = 8  # [V] 0 <= y - floor < 8

# --- §2.18.d ------------------------------------------------------------------------------
FIRST_TIMER = 120
LEAVE_DX, LEAVE_DY_BIAS, LEAVE_DY = 100, 20, 80  # [V]

# --- §2.18.e/f: the box -------------------------------------------------------------------
BOX_X, BOX_Y = 64, 60  # [V]
BOX_COLS = 12  # [V] interior 16 px per column
BOX_DELAY = 5  # [V] draws before the text shows
LINE_PITCH = 8
GLYPH_ADVANCE = 8
GLYPH_DY = -4
ENTRIES_PER_LANGUAGE = 90  # [V]
#: The language block shown.  ``GAME.TXT`` has 5; which is which is not established [H].
LANGUAGE = 0
GRID_PAD = 8  # [M] grey fill extends 8 px beyond the interior on every side
FRAME_PX = 4  # [M] the dark frame is 3-4 px beyond the grey
COLOUR_FILL = 0x7BEF  # [H] grey, mixed 50/50 with what is behind
COLOUR_FRAME = 0x2104  # [H] dark frame
PUFF_FALLBACK_TICKS = 24  # [H] how long PUFF shows when it has no clip data

# --- FL58: the readable box -----------------------------------------------------------------
# In this block [M] means "maintainer-requested deviation from the original", not "measured".
#: FL85: four more looks, see :mod:`.lorock_text`; ``original`` and ``readable`` come first.
TEXT_BOX_STYLES = ("original", "readable", "shadow", "spaced", "plain", "large")
READABLE_PANEL_COLOUR = 0x10A4  # [M] dark navy, about RGB (16, 20, 36)
#: [M] percent of the panel colour over the background: a white background keeps only 10 %
#: of itself, and the worst-case text contrast stays above 7:1 (:func:`readable_contrast`).
READABLE_PANEL_ALPHA = 90
READABLE_PAD = 3  # [M] px the panel grows beyond the original grey rect, on every side
READABLE_EXTRA_LEAD = 2  # [M] px added to LINE_PITCH
READABLE_EXTRA_TRACKING = 0  # [M] px added to GLYPH_ADVANCE; 1 only if it measurably helps
READABLE_TEXT_COLOUR = 0xFFBA  # [M] warm off-white, about RGB (255, 244, 214)
READABLE_OUTLINE_COLOUR = 0x0841  # [M] near black, about RGB (8, 8, 12)
OUTLINE_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # [M]
_TEXT_CACHE_MAX = 8
#: (font id, lines, style, fb width, fb height) -> (font, ((dx, dy, colour), ...))
_TEXT_CACHE: dict = {}

_GLYPH_PUNCT = ".,!?+-'()/"  # k = 36 + index  [V 0x41F154]

LOROCK_RNG_SEED = 0x10C0  # [H]
_LCG_A, _LCG_C, _LCG_MASK = 1103515245, 12345, 0x7FFFFFFF

RULES_LINE = (
    "lorock rules [V §2.18]: HAT bobs +-0.25 px/tick (bit 5 of the counter, 64-tick period) with "
    "4 STAR particles (life 24, ages -1/-7/-13/-19); touch = hero box vs HAT box (-20,-20,20,10), "
    "puff, y += 30, vy -3.5, APPE hop with gravity 0.125, landing probe 0x413B90 (0 <= y - floor "
    "< 8), LAND 12 ticks, then talk timer 120, EXHA, text box created; TALK idle chatter with "
    "timers 120/60 + (r & 63); leave when |x - hx| > 100 or |y - hy - 20| > 80 (not during the "
    "hop), DISA 60 ticks, box killed at once, re-armed at the release; text box at (64, 60) "
    "(+ (view width - 320) / 2), 5th draw, no typewriter, GAME.TXT entry p1 + 90 * language, "
    "8 px CSET glyphs, line i at y 60 + 8i (+4 when n is even); "
    "[H]: the random source (own LCG), the language (0), spawn/despawn reuse the Henchlemming "
    "window (spawn every 4th tick within 80 px of the view, hat despawn beyond 160 x 110; the "
    "wizard is never despawned; a released one re-appears only outside [cam x-40, cam x+360] x "
    "[cam y-30, cam y+270]), the PUFF effect only (no star burst), the leave test and "
    "the idle chatter are skipped while DISA plays, a STAY pick keeps the clip but sets the "
    "timer during BLAH, draws counted per tick, pose counts of EXHA/TALK/STAY/BLAH when their "
    "clips do not resolve, box geometry per Q65: grey translucent fill [X-8, X+200) x "
    "[Y-8, Y+16*floor(n/2)+8) and a 4 px dark frame outside it as plain rectangles "
    "(WIN1/WIN2 pieces not placed), window drawn before the text"
)


def _next_rng(rng: int) -> int:
    return (rng * _LCG_A + _LCG_C) & _LCG_MASK


@dataclass
class Lorock:
    """One ``Lorock`` placement and its live state (§2.18.h)."""

    index: int
    gnmy_index: int
    px: int
    py: int
    message: int = 0  # p1
    spawned: bool = False
    released: bool = False  # set by a release; gates the inner-box re-spawn rule
    state: int = HAT
    clip: str = "HAT"
    pos: int = 0  # pose position, 8.8
    x16: int = 0
    y16: int = 0
    vy16: int = 0
    bob: int = 0
    timer: int = 0
    rng: int = 0
    #: four particles ``[x16, y16, age]`` and their fixed ``(vx16, vy16)``.
    parts: list = field(default_factory=list)
    pvel: list = field(default_factory=list)
    box_alive: bool = False
    box_delay: int = 0
    box_visible: bool = False
    touch_tick: int = -1
    box_tick: int = -1
    left_tick: int = -1
    puff_age: int = -1
    puff_x: int = 0
    puff_y: int = 0
    #: run-time only (not in snapshots): the box's lines and a note when there is no box.
    lines: tuple = ()
    note: str = ""

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


def new_lorocks(level: Level) -> list[Lorock]:
    """One unspawned :class:`Lorock` per ``Lorock`` placement (role ``npc``)."""
    out: list[Lorock] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) == "npc":
            p1 = entry.params[0] if entry.params else 0
            out.append(
                Lorock(
                    len(out),
                    gnmy_index,
                    entry.x,
                    entry.y,
                    message=p1,
                    rng=LOROCK_RNG_SEED + len(out),
                )
            )
    return out


def _bits(lor: Lorock) -> int:
    lor.rng = _next_rng(lor.rng)
    return lor.rng >> 16


# --- GAME.TXT -----------------------------------------------------------------------------


def parse_game_text(data: bytes) -> dict[int, tuple[bytes, ...]]:
    """The ``0x416BA0`` grammar (§2.18.f): entry index -> its lines.

    Capture starts on; ``&`` ends; ``@`` starts the next language block (base += 90, index 0,
    capture off); ``#`` ends a message (capture off); CR while capturing ends a line; LF turns
    capture on; any other byte is stored while capturing.
    """
    entries: dict[int, tuple[bytes, ...]] = {}
    base = index = 0
    capture = True
    lines: list[bytes] = []
    cur = bytearray()
    for b in data:
        if b == 0x26:  # &
            break
        if b == 0x40:  # @
            base += ENTRIES_PER_LANGUAGE
            index = 0
            lines, cur, capture = [], bytearray(), False
        elif b == 0x23:  # #
            entries[base + index] = tuple(lines)
            index += 1
            lines, cur, capture = [], bytearray(), False
        elif b == 0x0D and capture:
            lines.append(bytes(cur))
            cur = bytearray()
        elif b == 0x0A:
            capture = True
        elif capture:
            cur.append(b)
    return entries


def find_game_text(level: Level) -> Path | None:
    """``GAME.TXT`` (any case) beside the world's folder or in its parent, else ``None``."""
    base = Path(level.path).parent
    for folder in (base.parent, base):
        try:
            for child in folder.iterdir():
                if child.name.lower() == "game.txt" and child.is_file():
                    return child
        except OSError:
            continue
    return None


def lookup_lines(
    level: Level, message: int, language: int = LANGUAGE
) -> tuple[bytes, ...] | None:
    """The lines of ``message`` in ``language`` from the user's ``GAME.TXT``, or ``None``."""
    path = find_game_text(level)
    if path is None:
        return None
    try:
        entries = parse_game_text(path.read_bytes())
    except OSError:
        return None
    lines = entries.get(message + ENTRIES_PER_LANGUAGE * language)
    return lines if lines else None


def glyph_index(ch: int) -> int | None:
    """The ``CSET`` keyframe of a byte (§2.18.e); ``None`` draws nothing (but advances 8)."""
    if 0x41 <= ch <= 0x5A:
        return ch - 0x41
    if 0x30 <= ch <= 0x39:
        return 26 + ch - 0x30
    c = chr(ch)
    if c in _GLYPH_PUNCT:
        return 36 + _GLYPH_PUNCT.index(c)
    return None


def box_layout(n: int) -> tuple[tuple[int, int], tuple[int, ...]]:
    """``((interior w, interior h), glyph row y before keyframe offsets)`` for ``n`` lines."""
    shift = 4 if n % 2 == 0 else 0
    rows = tuple(BOX_Y + shift + LINE_PITCH * i + GLYPH_DY for i in range(n))
    return (16 * BOX_COLS, 16 * (n // 2)), rows


def resolve_text_box_style(modern: bool | None, explicit: str | None) -> str:
    """``--textbox`` wins; else ``original`` for ``--authentic``, ``readable`` otherwise."""
    if explicit is not None:
        return explicit
    return "original" if modern is False else "readable"


def readable_layout(n: int) -> tuple[tuple[int, int, int, int], tuple[int, ...]]:
    """``(panel (x0, y0, x1, y1), glyph rows)`` of the readable box [M], unshifted, unclamped.

    The panel is the original grey rect, taller by the extra leading between the ``n`` lines,
    then grown by ``READABLE_PAD``.  The first row is where the original puts it.
    """
    (w, h), rows = box_layout(n)
    lead = READABLE_EXTRA_LEAD * max(n - 1, 0)
    grow = GRID_PAD + READABLE_PAD
    panel = (BOX_X - grow, BOX_Y - grow, BOX_X + w + grow, BOX_Y + h + lead + grow)
    return panel, tuple(y + READABLE_EXTRA_LEAD * i for i, y in enumerate(rows))


def _clamp_shift(lo: int, hi: int, size: int) -> int:
    """The shift bringing ``[lo, hi)`` inside ``[0, size)``; the low edge wins if too big."""
    return max(min(0, size - hi), -lo)


def readable_frame_rect(n: int, width: int, height: int) -> tuple[int, int, int, int]:
    """The outer rect (panel + dark frame) on a ``width`` x ``height`` framebuffer."""
    (x0, y0, x1, y1), _rows = readable_layout(n)
    shift = (width - DESIGN_W) // 2
    x0, x1 = x0 + shift - FRAME_PX, x1 + shift + FRAME_PX
    y0, y1 = y0 - FRAME_PX, y1 + FRAME_PX
    dx, dy = _clamp_shift(x0, x1, width), _clamp_shift(y0, y1, height)
    return x0 + dx, y0 + dy, x1 + dx, y1 + dy


def blend_rgb565(under: int, over: int, alpha: int) -> int:
    """``over`` at ``alpha`` percent on ``under``, rounded per RGB565 channel."""
    out = 0
    for shift, mask in ((11, 31), (5, 63), (0, 31)):
        a, b = (over >> shift) & mask, (under >> shift) & mask
        out |= (a * alpha + b * (100 - alpha) + 50) // 100 << shift
    return out


def _luminance(word: int) -> float:
    """WCAG relative luminance of an RGB565 word."""
    r, g, b = word >> 11, (word >> 5) & 63, word & 31
    total = 0.0
    for value, weight in (
        (r << 3 | r >> 2, 0.2126),
        (g << 2 | g >> 4, 0.7152),
        (b << 3 | b >> 2, 0.0722),
    ):
        c = value / 255
        total += weight * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return total


def text_contrast_ratio(a_rgb565: int, b_rgb565: int) -> float:
    """WCAG contrast ratio (1.0 .. 21.0) of two RGB565 colours."""
    lo, hi = sorted((_luminance(a_rgb565), _luminance(b_rgb565)))
    return (hi + 0.05) / (lo + 0.05)


def readable_contrast() -> float:
    """Text against the panel over a white background, the worst case."""
    panel = blend_rgb565(0xFFFF, READABLE_PANEL_COLOUR, READABLE_PANEL_ALPHA)
    return text_contrast_ratio(READABLE_TEXT_COLOUR, panel)


# --- pose helpers --------------------------------------------------------------------------


def _clip(level: Level, lor: Lorock, tag: str):
    return level.lorock_clips.get(lor.gnmy_index, {}).get(tag)


def _pose_count(level: Level, lor: Lorock, tag: str) -> int:
    clip = _clip(level, lor, tag)
    return len(clip.poses) if clip is not None else FALLBACK_POSES[tag]


def _set_clip(lor: Lorock, tag: str) -> None:
    lor.clip = tag
    lor.pos = 0


def _advance(level: Level, lor: Lorock) -> bool:
    """Advance the pose by the clip rate; ``True`` when it wrapped."""
    clip = _clip(level, lor, lor.clip)
    rate = clip.rate if clip is not None and clip.rate > 0 else POSE_RATE
    total = _pose_count(level, lor, lor.clip) * POSE_UNIT
    lor.pos += rate
    if lor.pos >= total:
        lor.pos %= total
        return True
    return False


# --- spawn / despawn [H] ------------------------------------------------------------------


def _init_hat(lor: Lorock) -> None:
    """``0x4339B0``: hat at the placement, fresh particles with fixed velocities."""
    lor.spawned = True
    lor.state = HAT
    lor.clip = "HAT"
    lor.pos = 0
    lor.x16, lor.y16, lor.vy16 = lor.px << 16, lor.py << 16, 0
    lor.bob = 0
    lor.timer = 0
    lor.pvel = []
    lor.parts = []
    for age in PARTICLE_START_AGES:
        vx = (_bits(lor) & 31) * 1024 - 15360
        vy = (_bits(lor) & 15) * 4096 + 0x18000
        lor.pvel.append((vx, vy))
        lor.parts.append([0, 0, age])
    lor.box_alive = lor.box_visible = False
    lor.box_delay = 0
    lor.puff_age = -1


def _in_window(state: GameState, x: int, y: int, margin: tuple[int, int]) -> bool:
    cx, cy = state.camera.cam_x, state.camera.cam_y
    mx, my = margin
    return cx - mx <= x <= cx + state.view_w + mx and cy - my <= y <= cy + VIEW_H + my


def _inner_box(state: GameState, x: int, y: int) -> bool:
    cx, cy = state.camera.cam_x, state.camera.cam_y
    return cx - 40 <= x <= cx + state.view_w + 40 and cy - 30 <= y <= cy + 270


def _window(state: GameState, lor: Lorock) -> None:
    tick = state.tick_count
    if not lor.spawned:
        if tick % HENCH_SPAWN_PERIOD != HENCH_SPAWN_PHASE_TICK:
            return
        if not _in_window(state, lor.px, lor.py, HENCH_SPAWN_MARGIN):
            return
        if lor.released and _inner_box(state, lor.px, lor.py):
            return  # §2.18.d.5: a released one waits until its spot has left the inner box
        _init_hat(lor)
    elif (
        lor.state == HAT
        and tick % HENCH_DESPAWN_PERIOD == HENCH_DESPAWN_PHASE_TICK
        and not _in_window(state, lor.x, lor.y, HENCH_DESPAWN_MARGIN)
    ):
        lor.spawned = False
        lor.released = True


def _release(lor: Lorock) -> None:
    """``0x412B80``: the placement is re-armed (spawned bit cleared)."""
    lor.spawned = False
    lor.released = True
    lor.box_alive = lor.box_visible = False


# --- the three states ----------------------------------------------------------------------


def _touching(state: GameState, lor: Lorock) -> bool:
    from .state import _feet, select_clip

    if state.death_timer != 0 or state.game_over:
        return False
    player = state.player
    box = hero_box(select_clip(player)[0], player.facing)
    return boxes_overlap(box, _feet(player), HAT_BOX, (lor.x, lor.y))


def _step_hat(state: GameState, lor: Lorock) -> None:
    level = state.level
    _advance(level, lor)
    hx, hy = lor.x, lor.y
    for part, (vx, vy) in zip(lor.parts, lor.pvel):
        part[2] += 1
        if part[2] == 0 or part[2] >= PARTICLE_LIFE:
            part[0] = (hx + (_bits(lor) & 3) - 9) << 16
            part[1] = (hy + (_bits(lor) & 3) - 11) << 16
            part[2] = 0
        part[0] += vx
        part[1] += vy
    if _touching(state, lor):
        lor.puff_age, lor.puff_x, lor.puff_y = 0, hx, hy
        # the puff 0x42B2D0, called at 0x433AB4
        state.emit_sound(SND_TDOREXPL, (hx, hy))
        lor.y16 += HOP_DROP_PX << 16
        lor.vy16 = HOP_VY16
        lor.state = HOP
        _set_clip(lor, "APPE")
        lor.parts = []
        lor.touch_tick = state.tick_count
        lor.box_tick = lor.left_tick = -1
        return
    lor.bob += 1
    lor.y16 += -BOB_STEP16 if lor.bob & BOB_BIT else BOB_STEP16


def _create_box(state: GameState, lor: Lorock) -> None:
    lines = lookup_lines(state.level, lor.message)
    if lines is None:
        lor.note = "no text box: GAME.TXT or its entry is missing"
        return
    if state.level.cset_font is None:
        lor.note = "no text box: the Cset CSET font did not resolve"
        return
    lor.note = ""
    lor.lines = lines
    lor.box_alive = True
    lor.box_delay = BOX_DELAY
    lor.box_visible = False


def _step_hop(state: GameState, lor: Lorock) -> None:
    level = state.level
    wrapped = _advance(level, lor)
    if lor.clip == "LAND":
        if wrapped:  # 0x433B60: talk state, EXHA, timer 120, the text box
            lor.state = TALK
            _set_clip(lor, "EXHA")
            lor.timer = FIRST_TIMER
            _create_box(state, lor)
        return
    lor.vy16 += HOP_GRAVITY16
    lor.y16 += lor.vy16
    if lor.vy16 >= 0:
        found = level.floor_at(lor.x, lor.y, PROBE_ROWS)
        if found is not None and 0 <= lor.y - found[0] < LAND_BAND_PX:
            lor.y16 = found[0] << 16
            lor.vy16 = 0
            _set_clip(lor, "LAND")


def _leaves(state: GameState, lor: Lorock) -> bool:
    from .state import _feet

    hx, hy = _feet(state.player)
    return abs(lor.x - hx) > LEAVE_DX or abs(lor.y - hy - LEAVE_DY_BIAS) > LEAVE_DY


def _step_talk(state: GameState, lor: Lorock) -> None:
    level = state.level
    wrapped = _advance(level, lor)
    if lor.clip == "DISA":
        if wrapped:
            _release(lor)
        return
    if wrapped and lor.clip == "STAY":
        _set_clip(lor, "BLAH")
    if lor.timer > 0:
        lor.timer -= 1
        if lor.timer == 0:
            choice = _bits(lor) & 3
            extra = _bits(lor) & 63
            if choice == 0:
                _set_clip(lor, "TALK")
                lor.timer = 120 + extra
            elif choice == 1:
                _set_clip(lor, "EXHA")
                lor.timer = 60 + extra
            else:
                if lor.clip != "BLAH":
                    _set_clip(lor, "STAY")
                lor.timer = 120 + extra
    if _leaves(state, lor):
        _set_clip(lor, "DISA")
        lor.state = DISA
        lor.box_alive = lor.box_visible = False
        lor.left_tick = state.tick_count
        state.emit_sound(SND_LOROKZIP, (lor.x, lor.y))  # 0x433D77


def _draw_phase(state: GameState, lor: Lorock) -> None:
    """The box's draw pass: the 5-draw delay, counted per tick [H]."""
    if lor.puff_age >= 0 and lor.touch_tick != state.tick_count:
        clip = state.level.puff_clip
        if clip is not None:
            rate = clip.rate if clip.rate > 0 else POSE_RATE
            done = (lor.puff_age + 1) * rate >= len(clip.poses) * POSE_UNIT
        else:
            done = lor.puff_age + 1 >= PUFF_FALLBACK_TICKS
        lor.puff_age = -1 if done else lor.puff_age + 1
    if not lor.box_alive:
        return
    if lor.box_delay > 0:
        lor.box_delay -= 1
    if lor.box_delay == 0 and not lor.box_visible:
        lor.box_visible = True
        lor.box_tick = state.tick_count


def step_lorocks(state: GameState) -> None:
    """Window, then each Lorock's update, before the hero."""
    ents = state.entities
    if state.game_over or not ents.lorocks or state.camera is None:
        return
    for lor in ents.lorocks:
        _window(state, lor)
        if not lor.spawned:
            continue
        if lor.state == HAT:
            _step_hat(state, lor)
        elif lor.state == HOP:
            _step_hop(state, lor)
        else:
            _step_talk(state, lor)
        _draw_phase(state, lor)


# --- report --------------------------------------------------------------------------------


def lorocks_report(state: GameState, text_box: str = "original") -> str:
    """The ``lorock:`` block of the slice report (counts and sizes only)."""
    lorocks = state.entities.lorocks
    if not lorocks:
        return ""

    def tick(v: int) -> str:
        return str(v) if v >= 0 else "-"

    out: list[str] = []
    for lor in lorocks:
        label = "lorock" if lor.index == 0 else f"lorock {lor.index}"
        out.append(
            f"{label}: touched at tick {tick(lor.touch_tick)}, "
            f"box at tick {tick(lor.box_tick)}, left at tick {tick(lor.left_tick)}"
        )
        lines = lookup_lines(state.level, lor.message)
        if lines is None:
            detail = "lines -, interior -"
        else:
            (w, h), _rows = box_layout(len(lines))
            detail = f"lines {len(lines)}, interior {w}x{h}"
        out.append(
            f"  {detail}, language {LANGUAGE} [H], box offsets [H] (Q65: measured geometry "
            "used, WIN1/WIN2 pieces not placed)"
        )
        if lor.note:
            out.append(f"  note: {lor.note}")
    if text_box == "readable":
        out.append(
            f"lorock: box readable, panel alpha {READABLE_PANEL_ALPHA}, "
            f"text contrast {readable_contrast():.1f}:1"
        )
    elif text_box != "original":
        from . import lorock_text

        contrast = lorock_text.variant_contrast(text_box)
        out.append(f"lorock: box {text_box}, text contrast {contrast:.1f}:1")
    else:
        out.append("lorock: box original (authentic look)")
    out.append(f"  {RULES_LINE}")
    return "\n".join(out)


# --- snapshot ------------------------------------------------------------------------------


def _freeze(value):
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return value


def capture_lorocks(state: GameState) -> dict:
    """The FL28 fields of a :class:`Snapshot` (incl. particles, rng, timers, box state)."""
    return {
        "lorocks": tuple(
            (
                int(lor.spawned),
                int(lor.released),
                lor.state,
                lor.clip,
                lor.pos,
                lor.x16,
                lor.y16,
                lor.vy16,
                lor.bob,
                lor.timer,
                lor.rng,
                int(lor.box_alive),
                lor.box_delay,
                int(lor.box_visible),
                lor.touch_tick,
                lor.box_tick,
                lor.left_tick,
                lor.puff_age,
                lor.puff_x,
                lor.puff_y,
                tuple(tuple(p) for p in lor.parts),
                tuple(lor.pvel),
            )
            for lor in state.entities.lorocks
        )
    }


def restore_lorocks(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild from the level, then apply the snapshot's fields (the text is re-read)."""
    ents = state.entities
    ents.lorocks = new_lorocks(state.level)
    if len(snapshot.lorocks) != len(ents.lorocks):
        return
    for lor, data in zip(ents.lorocks, snapshot.lorocks):
        (
            spawned,
            released,
            lor.state,
            lor.clip,
            lor.pos,
            lor.x16,
            lor.y16,
            lor.vy16,
            lor.bob,
            lor.timer,
            lor.rng,
            box_alive,
            lor.box_delay,
            box_visible,
            lor.touch_tick,
            lor.box_tick,
            lor.left_tick,
            lor.puff_age,
            lor.puff_x,
            lor.puff_y,
            parts,
            pvel,
        ) = _freeze(data)
        lor.spawned, lor.released = bool(spawned), bool(released)
        lor.box_alive, lor.box_visible = bool(box_alive), bool(box_visible)
        lor.parts = [list(p) for p in parts]
        lor.pvel = [tuple(v) for v in pvel]
        if lor.box_alive:
            lor.lines = lookup_lines(state.level, lor.message) or ()
            if not lor.lines:
                lor.box_alive = lor.box_visible = False


# --- drawing -------------------------------------------------------------------------------


def lorock_draw_sprites(level: Level, state: GameState, sprites):
    """The static placed sprites without the Lorock placements whose clips we draw."""
    own = {
        id(level.gnmy[lor.gnmy_index])
        for lor in state.entities.lorocks
        if "HAT" in level.lorock_clips.get(lor.gnmy_index, {})
    }
    if not own:
        return sprites
    return [sp for sp in sprites if id(sp.entry) not in own]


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


def draw_particles(fb, clip, palette, parts, cam_x: int, cam_y: int) -> None:
    """``0x42BAD0``: world-fixed ``[x16, y16, age]`` particles, frame ``age >> 2``."""
    for px, py, age in parts:
        if age >= 0:
            frame = min(age >> 2, len(clip.poses) - 1)
            _blit_layers(
                fb, clip.poses[frame], palette, (px >> 16) - cam_x, (py >> 16) - cam_y
            )


def draw_lorocks(
    fb: Framebuffer,
    level: Level,
    state: GameState,
    palette: Palette565,
    cam_x: int,
    cam_y: int,
) -> None:
    """The hat/wizard clip pose, the STAR particles and the puff, in world space."""
    slot_palettes: dict[int, Palette565] = {}
    for lor in state.entities.lorocks:
        clips = level.lorock_clips.get(lor.gnmy_index, {})
        if lor.puff_age >= 0 and level.puff_clip is not None:
            clip = level.puff_clip
            rate = clip.rate if clip.rate > 0 else POSE_RATE
            pose = min(lor.puff_age * rate // POSE_UNIT, len(clip.poses) - 1)
            _blit_layers(
                fb, clip.poses[pose], palette, lor.puff_x - cam_x, lor.puff_y - cam_y
            )
        if not lor.spawned:
            continue
        clip = clips.get(lor.clip)
        if clip is not None:
            pose = (lor.pos // POSE_UNIT) % len(clip.poses)
            _blit_layers(fb, clip.poses[pose], palette, lor.x - cam_x, lor.y - cam_y)
        star = clips.get("STAR")
        if lor.state == HAT and star is not None:
            star_pal = palette
            if star.palette_slot is not None:
                star_pal = slot_palettes.get(star.palette_slot)
                if star_pal is None:
                    star_pal = slot_palettes[star.palette_slot] = cached_head_palette565(
                        level.sections[level.playfield].head, star.palette_slot
                    )
            draw_particles(fb, star, star_pal, lor.parts, cam_x, cam_y)


def _mix(px: int, grey: int) -> int:
    return ((px & 0xF7DE) >> 1) + ((grey & 0xF7DE) >> 1)


class _BlendLUT(dict):
    """Background word -> panel blend, filled on first use."""

    def __init__(self, colour: int, alpha: int) -> None:
        super().__init__()
        self.colour, self.alpha = colour, alpha

    def __missing__(self, under: int) -> int:
        out = self[under] = blend_rgb565(under, self.colour, self.alpha)
        return out


@lru_cache(maxsize=4)
def _panel_lut(colour: int, alpha: int) -> _BlendLUT:
    return _BlendLUT(colour, alpha)


def _readable_text_pixels(font, lines: tuple) -> tuple:
    """``(dx, dy, colour)`` of outlines and glyphs, relative to the box origin."""
    _panel, rows = readable_layout(len(lines))
    text: set[tuple[int, int]] = set()
    for line, gy in zip(lines, rows):
        for j, ch in enumerate(line):
            k = glyph_index(ch)
            if k is None or k >= len(font.poses):
                continue
            gx = (GLYPH_ADVANCE + READABLE_EXTRA_TRACKING) * j
            for layer in font.poses[k]:
                for i, index in enumerate(layer.indices[: layer.width * layer.height]):
                    if index != TRANSPARENT_INDEX:
                        y, x = divmod(i, layer.width)
                        text.add((gx + layer.dx + x, gy - BOX_Y + layer.dy + y))
    # every outline of the box first, then every text pixel over them
    out = {
        (x + ox, y + oy): READABLE_OUTLINE_COLOUR
        for x, y in text
        for ox, oy in OUTLINE_OFFSETS
    }
    out.update(dict.fromkeys(text, READABLE_TEXT_COLOUR))
    return tuple((x, y, colour) for (x, y), colour in out.items())


def _paint_panel(fb: Framebuffer, rect: tuple, colour: int, alpha: int) -> None:
    """The dark frame ``FRAME_PX`` wide and, inside it, ``colour`` at ``alpha`` percent."""
    fx0, fy0, fx1, fy1 = rect
    width, height = fb.width, fb.height
    lut = _panel_lut(colour, alpha)
    pixels = fb.pixels
    left, right = max(fx0, 0), min(fx1, width)
    inner_left = max(fx0 + FRAME_PX, 0)
    inner_right = min(fx1 - FRAME_PX, width)
    for y in range(max(fy0, 0), min(fy1, height)):
        row = y * width
        if not fy0 + FRAME_PX <= y < fy1 - FRAME_PX:
            pixels[row + left : row + right] = [COLOUR_FRAME] * (right - left)
            continue
        if alpha >= 100:
            middle = [colour] * (inner_right - inner_left)
        else:
            middle = [lut[p] for p in pixels[row + inner_left : row + inner_right]]
        pixels[row + left : row + right] = (
            [COLOUR_FRAME] * (inner_left - left)
            + middle
            + [COLOUR_FRAME] * (right - inner_right)
        )


def _draw_readable_box(fb: Framebuffer, font, lines: tuple) -> None:
    width, height = fb.width, fb.height
    key = (id(font), lines, "readable", width, height)
    cached = _TEXT_CACHE.get(key)
    if cached is None or cached[0] is not font:
        if len(_TEXT_CACHE) >= _TEXT_CACHE_MAX:
            del _TEXT_CACHE[next(iter(_TEXT_CACHE))]
        cached = _TEXT_CACHE[key] = (font, _readable_text_pixels(font, lines))
    fx0, fy0, fx1, fy1 = readable_frame_rect(len(lines), width, height)
    _paint_panel(fb, (fx0, fy0, fx1, fy1), READABLE_PANEL_COLOUR, READABLE_PANEL_ALPHA)
    pixels = fb.pixels
    # the box origin moves with the panel when clamped
    ox = fx0 + FRAME_PX + GRID_PAD + READABLE_PAD
    oy = fy0 + FRAME_PX + GRID_PAD + READABLE_PAD
    for dx, dy, colour in cached[1]:
        x, y = ox + dx, oy + dy
        if 0 <= x < width and 0 <= y < height:
            pixels[y * width + x] = colour


def draw_text_boxes(
    fb: Framebuffer,
    level: Level,
    state: GameState,
    palette: Palette565,
    *,
    style: str = "original",
) -> None:
    """Every visible text box, last, in screen space (before the HUD).

    ``style`` is one of :data:`TEXT_BOX_STYLES`; ``readable`` does not use ``palette`` [M].
    """
    if style not in TEXT_BOX_STYLES:
        raise ValueError(f"unknown text box style: {style!r}")
    font = level.cset_font
    if font is None:
        return
    palette = clip_palette(palette, font)
    shift = (fb.width - DESIGN_W) // 2
    for lor in state.entities.lorocks:
        if not (lor.spawned and lor.box_alive and lor.box_visible and lor.lines):
            continue
        if style == "readable":
            _draw_readable_box(fb, font, tuple(lor.lines))
            continue
        if style != "original":  # FL85 looks
            from . import lorock_text

            lorock_text.draw_box(fb, font, tuple(lor.lines), palette, style)
            continue
        n = len(lor.lines)
        (w, h), rows = box_layout(n)
        x0, y0 = BOX_X + shift, BOX_Y
        gx0, gy0, gx1, gy1 = (
            x0 - GRID_PAD,
            y0 - GRID_PAD,
            x0 + w + GRID_PAD,
            y0 + h + GRID_PAD,
        )
        fx0, fy0 = gx0 - FRAME_PX, gy0 - FRAME_PX
        fx1, fy1 = gx1 + FRAME_PX, gy1 + FRAME_PX
        for y in range(max(fy0, 0), min(fy1, fb.height)):
            for x in range(max(fx0, 0), min(fx1, fb.width)):
                inside = gx0 <= x < gx1 and gy0 <= y < gy1
                fb.pixels[y * fb.width + x] = (
                    _mix(fb.pixels[y * fb.width + x], COLOUR_FILL)
                    if inside
                    else COLOUR_FRAME
                )
        for line, gy in zip(lor.lines, rows):
            for j, ch in enumerate(line):
                k = glyph_index(ch)
                if k is not None and k < len(font.poses):
                    _blit_layers(fb, font.poses[k], palette, x0 + GLYPH_ADVANCE * j, gy)
