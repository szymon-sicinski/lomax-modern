"""MAP-06 / MAP-07: the data and the drawing of the level map screen (no input, no loop).

``docs/roadmap/57-map-and-autosave-milestone.md`` (D8, D9, Appendix A) and
``docs/file-formats.md`` §2.66.  Read from the user's ``MAP.WLD`` at run time:
the picture plane, the 21 journey nodes and the crate's height.  The other
screen positions are not in the world file; each constant below says where it
comes from.  The crate that opens and the full-size hero who drops out of it
(§2.66.d) use ``MAIN.WLD``'s ``Trapdoor`` and ``Hero`` clips.

Two coordinate systems:

* **plane** (world) pixels, independent of the view: :attr:`MapData.nodes`;
* **screen** pixels for the view width asked for: the crate, the panel and the
  arrows.  Draw them without subtracting the camera.

Drawing: :func:`draw_map` paints one frame of a :class:`MapView` into a
``view_w`` x 240 framebuffer (any sprite scale).  Every pixel of art comes from
the user's ``MAP.WLD`` and ``MAIN.WLD`` at run time.  Scaling to the window
(``--scale``, ``--widescreen``, ``--authentic``) is the presenter's, as in a level.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path

from .. import anim_clip, art, wld
from ..anim_nmy import GnmyEntry, anim_tag_name, decode_nmy
from ..install import _child
from ..renderer import (
    Framebuffer,
    Palette565,
    head_palette565,
    rgb565_to_rgb8,
)
from .confetti import MsvcRand
from .entry import FADE_TICKS, _fade_tables
from .hud import Hud, HudClip, HudElement, HudPart, HudSprite, anchor_offset, load_hud
from .level import (
    CELL_PX,
    SpriteClip,
    _flagged_layer,
    _keyframe_layer,
    _pose_groups,
    _records_by_name,
    _sprite_clip,
    _star_clip,
    load_level,
)
from .lorock import GLYPH_ADVANCE, glyph_index

MAP_WORLD_NAME = "MAP.WLD"
NODE_RECORD = "Little Hero"
CRATE_RECORD = "MapTrapdoor"

#: ``MapTrapdoor`` overwrites its x with camera target + 50 every tick, so the
#: crate rests at this screen x whatever the placement says (§2.66.d) [V, M].
CRATE_SCREEN_X = 50

#: The password panel's window at 320 px, ``(x, y, width, height)``: the whole
#: frame and the grey inside it (§2.66.g, roadmap 57 A.5) [V, M].
PANEL_FRAME_320 = (177, 39, 134, 38)
PANEL_INNER_320 = (180, 42, 128, 32)

#: The arrows are new design: the original has none.  Port layout [H]: they end
#: a strip 120 px wide, centred, at y 8 ... 30 (the free sky of roadmap 57 A.3);
#: 13 x 9 is the size of the original ``STAR`` triangle (A.2) [M].
LABEL_STRIP_W = 120
ARROW_W, ARROW_H = 13, 9
ARROW_Y = 15


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True)
class MapData:
    """What the map screen is drawn from.  Game pixels stay in memory only."""

    picture: art.PlaneSection
    cells: tuple[art.Cell, ...]
    palette: art.Palette
    view_w: int
    #: Declared size of the plane.
    plane_w: int
    plane_h: int
    #: Width up to the rightmost opaque pixel; the rest of the plane is empty
    #: (A.6).  This is the ``picture_w`` to give :func:`camera_x`.
    picture_w: int
    #: ``nodes[k]`` is section ``k``'s node, plane pixels (``p1`` = ``k + 1``,
    #: §2.66.a).  It is the placement point, which is the bottom centre of the
    #: miniature, not the middle of its sprite (A.4).
    nodes: tuple[tuple[int, int], ...]
    #: The crate's anchor, screen pixels, left-aligned in a wider view.
    crate: tuple[int, int]
    #: The panel, screen pixels, right-aligned in a wider view like the HUD.
    panel: Rect
    panel_inner: Rect
    left_arrow: Rect
    right_arrow: Rect
    #: D9: the frame is a window call of its own, so it can be drawn without the
    #: password caption and pad symbols; none of it is in the picture (A.5) [V, M].
    panel_frame_separable: bool = True


def camera_x(focus_x: int, view_w: int, picture_w: int) -> int:
    """The view's left edge: ``focus_x`` centred, clamped to the picture (D8, Q11).

    A view at least as wide as the picture stays at 0.
    """
    return max(0, min(focus_x - view_w // 2, picture_w - view_w))


def painted_width(section: art.PlaneSection, cells: Sequence[art.Cell]) -> int:
    """One past the rightmost opaque pixel column of the plane; 0 when all is empty."""
    edges: dict[int, int] = {}

    def tile_edge(word: int) -> int:
        edge = 0
        for slot, ref in enumerate(section.tiles[word].slots):
            if ref.index >= len(cells):
                continue
            left = slot // 2 * art.CELL_PIXELS  # column-major 2x2
            for row in art.flipped_rows(cells[ref.index], ref.flip):
                for x, value in enumerate(row):
                    if value != art.TRANSPARENT_INDEX:
                        edge = max(edge, left + x + 1)
        return edge

    plane = section.plane
    width = 0
    for y in range(plane.height_cells):
        for x in range(plane.width_cells):
            word = plane.at(x, y).tile_word
            if word >= len(section.tiles):
                continue
            if word not in edges:
                edges[word] = tile_edge(word)
            if edges[word]:
                width = max(width, x * CELL_PX + edges[word])
    return width


def node_positions(placements: Iterable[GnmyEntry]) -> tuple[tuple[int, int], ...]:
    """The ``Little Hero`` positions in section order (``p1`` 1, 2, ...), not file or x order."""
    heroes = [e for e in placements if e.name == NODE_RECORD]
    if not heroes:
        raise ValueError(f"no {NODE_RECORD!r} placement: is this the map world?")
    if any(not e.params for e in heroes):
        raise ValueError(f"a {NODE_RECORD!r} placement has no p1")
    heroes.sort(key=lambda e: e.params[0])
    numbers = [e.params[0] for e in heroes]
    if numbers != list(range(1, len(heroes) + 1)):
        raise ValueError(f"{NODE_RECORD!r} p1 values are not 1..{len(heroes)}: {numbers}")
    return tuple((e.x, e.y) for e in heroes)


def map_data(
    picture: art.PlaneSection,
    cells: tuple[art.Cell, ...],
    palette: art.Palette,
    placements: Sequence[GnmyEntry],
    view_w: int,
) -> MapData:
    """:class:`MapData` from an already decoded plane and its placements."""
    crate = next((e for e in placements if e.name == CRATE_RECORD), None)
    if crate is None:
        raise ValueError(f"no {CRATE_RECORD!r} placement: is this the map world?")
    right = anchor_offset("right", view_w)
    px, py, pw, ph = PANEL_FRAME_320
    ix, iy, iw, ih = PANEL_INNER_320
    strip_left = view_w // 2 - LABEL_STRIP_W // 2
    return MapData(
        picture=picture,
        cells=cells,
        palette=palette,
        view_w=view_w,
        plane_w=picture.plane.width_cells * CELL_PX,
        plane_h=picture.plane.height_cells * CELL_PX,
        picture_w=painted_width(picture, cells),
        nodes=node_positions(placements),
        crate=(CRATE_SCREEN_X, crate.y),
        panel=Rect(px + right, py, pw, ph),
        panel_inner=Rect(ix + right, iy, iw, ih),
        left_arrow=Rect(strip_left, ARROW_Y, ARROW_W, ARROW_H),
        right_arrow=Rect(strip_left + LABEL_STRIP_W - ARROW_W, ARROW_Y, ARROW_W, ARROW_H),
    )


def load_map_data(game_dir: str | Path, view_w: int) -> MapData:
    """Read ``WORLDS/MAP.WLD`` under ``game_dir`` (read-only)."""
    root = Path(game_dir)
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    level = load_level(_child(worlds, MAP_WORLD_NAME) or worlds / MAP_WORLD_NAME)
    return map_data(
        level.sections[level.playfield], level.cells, level.palette, level.gnmy, view_w
    )


# -- MAP-07: what moves --------------------------------------------------------

#: The miniature's glide, plane pixels per tick (D5, Q9): a port choice [H].
GLIDE_SPEED = 2
#: The hop of §2.66.b: ticks standing, then gravity 1/16 from vy = -1.
HOP_REST, HOP_CYCLE = 30, 60


def fade_level(tick: int, *, fade_out: bool = False) -> int:
    """Kept brightness 0 ... 64 after ``tick`` ticks of the 64-tick fade (Q10)."""
    done = max(0, min(tick, FADE_TICKS))
    return FADE_TICKS - done if fade_out else done


def glide_ticks(from_node: tuple[int, int], to_node: tuple[int, int]) -> int:
    """How long the glide between two nodes takes."""
    return math.ceil(math.dist(from_node, to_node) / GLIDE_SPEED)


def glide_position(
    from_node: tuple[int, int], to_node: tuple[int, int], t: int
) -> tuple[int, int]:
    """Where the miniature is ``t`` ticks into the straight glide (D5); ends are exact."""
    if t <= 0:
        return from_node
    if t >= glide_ticks(from_node, to_node):
        return to_node
    share = t * GLIDE_SPEED / math.dist(from_node, to_node)
    (x0, y0), (x1, y1) = from_node, to_node
    return round(x0 + (x1 - x0) * share), round(y0 + (y1 - y0) * share)


def hop(tick: int) -> tuple[int, int]:
    """``(pose, y offset)`` of the miniature's hop at ``tick`` (§2.66.b); 0 = standing."""
    t = (tick - 1) % HOP_CYCLE + 1 if tick > 0 else 0
    if t < HOP_REST:
        return 0, 0
    n = t - HOP_REST + 1  # ticks in the air; y moves by sum(-1 + i/16)
    return int(t < HOP_CYCLE), (n * (n + 1) // 2 - 16 * n) // 16


#: [H] The original's ``rand()`` (``0x43AAD0``) seed at this point is not known.
WIZARD_SEED = 0x2E91


class WizardTimeline:
    """The wizard's ``(clip, pose)`` by tick (§2.66.c, ``0x423F30``) [V].

    ``clips`` is ``(ATEM, RAUG)``.  Each tick adds the clip's 8.8 rate to the pose
    position.  When ``ATEM`` wraps he changes to ``RAUG`` with chance 1/4; when
    ``RAUG`` wraps he goes back.  A change of clip starts at position 0.

    The state of the last tick asked for is kept: the next one costs one step.
    """

    def __init__(self, clips: tuple[SpriteClip, SpriteClip]) -> None:
        self.clips = clips
        self._restart()

    def _restart(self) -> None:
        self._tick = self._clip = self._pos = 0
        self._rand = MsvcRand(WIZARD_SEED)

    def at(self, tick: int) -> tuple[int, int]:
        if tick < self._tick:
            self._restart()
        while self._tick < tick:
            self._tick += 1
            clip = self.clips[self._clip]
            self._pos += clip.rate
            length = len(clip.poses) << 8
            if self._pos < length:
                continue
            self._pos -= length
            if self._clip:
                self._clip = self._pos = 0
            elif not self._rand() & 3:
                self._clip, self._pos = 1, 0
        return self._clip, self._pos >> 8


# -- the hero out of the crate (§2.66.d) -----------------------------------------

#: Ticks after the map opens at which the crate opens.  The original counts them from
#: the tick its zoom reaches 1:1; the port has no zoom, so from the opening [V, M].
DROP_TICK = 181
#: The floor of the whole map plane in world 6: the crown of the flowered tree [V, M].
HERO_FLOOR_Y = 122
#: He is held this far above the crate, out of sight [M].
HERO_ABOVE_CRATE = 40
#: ``vy`` at the release, its gain per tick and its limit, 16.16 [M].
FALL_VY, FALL_GRAVITY, FALL_VY_MAX = 4 << 16, 0x6000, 6 << 16
#: Ticks the landing pose ``LND1`` shows before he stands [M].
LAND_TICKS = 10
#: While ``EINS`` plays, his rows above the crate's y minus this are not drawn [V].
CRATE_CLIP_TOP = 8
#: The level's own idle rule (§2.6.2 a, rows 30-31): ``STA1`` frozen for 30 + (rand & 63)
#: ticks, then ``STA1`` or ``STA2`` once (bit 0 = ``STA2`` is [H]).
IDLE_MIN, IDLE_MASK = 30, 63
#: [H] As :data:`WIZARD_SEED`: the original's ``rand()`` state here is not known.
HERO_SEED = 0x1A2B


@dataclass(frozen=True)
class HeroClips:
    """The clips of the full-size hero, one pose per keyframe run."""

    fall: SpriteClip  # FLO1
    land: SpriteClip  # LND1
    stand: SpriteClip  # STA1; pose 0 is how he waits
    fidget: SpriteClip  # STA2


def fall_path(start_y: int) -> tuple[int, ...]:
    """The hero's y for each tick in the air from the release; the next tick he has landed."""
    y, vy, out = start_y << 16, FALL_VY, []
    while True:
        vy = min(vy + FALL_GRAVITY, FALL_VY_MAX)
        y += vy
        if y >> 16 >= HERO_FLOOR_Y:
            return tuple(out)
        out.append(y >> 16)


def _idle_runs(clips: HeroClips) -> Iterator[tuple[SpriteClip | None, int]]:
    """The idle cycle for ever: ``(None, ticks frozen)``, ``(clip played once, ticks)``."""
    rand = MsvcRand(HERO_SEED)
    while True:
        yield None, IDLE_MIN + (rand() & IDLE_MASK)
        clip = clips.fidget if rand() & 1 else clips.stand
        yield clip, -(-(len(clip.poses) << 8) // clip.rate)


def idle_pose(clips: HeroClips, t: int) -> Layers:
    """The waiting hero ``t`` ticks after the landing pose ended.  The cost grows with
    ``t``; :func:`idle_poses` is for a caller that shows every tick."""
    for clip, length in _idle_runs(clips):
        if t < length:
            return clips.stand.poses[0] if clip is None else clip.poses[t * clip.rate >> 8]
        t -= length
    raise AssertionError("the idle cycle does not end")


def idle_poses(clips: HeroClips) -> Iterator[Layers]:
    """:func:`idle_pose` of ``t`` = 0, 1, 2 ... at a fixed cost per tick."""
    for clip, length in _idle_runs(clips):
        for t in range(length):
            yield clips.stand.poses[0] if clip is None else clip.poses[t * clip.rate >> 8]


def hero_frame(clips: HeroClips, tick: int, crate_y: int) -> tuple[Layers, int] | None:
    """``(layers, y)`` of the hero at ``tick``; ``None`` while the crate still holds him."""
    t = tick - DROP_TICK
    if t < 0:
        return None
    path = fall_path(crate_y - HERO_ABOVE_CRATE)
    if t < len(path):
        return clips.fall.poses[min(t * clips.fall.rate >> 8, len(clips.fall.poses) - 1)], path[t]
    t -= len(path)
    if t < LAND_TICKS:
        return clips.land.poses[0], HERO_FLOOR_Y
    return idle_pose(clips, t - LAND_TICKS), HERO_FLOOR_Y


def _crate_opening_ticks(opening: SpriteClip) -> int:
    return -(-(len(opening.poses) << 8) // opening.rate)


def crate_frame(crate: tuple[SpriteClip, SpriteClip], tick: int) -> Layers:
    """The crate at ``tick``: closed, then ``EINS`` once, then ``ZWEI`` round and round."""
    opening, opened = crate
    t = tick - DROP_TICK
    if t < 0:
        return opening.poses[0]
    since = t + 1 - _crate_opening_ticks(opening)  # the release tick already advances it
    if since < 0:
        return opening.poses[(t + 1) * opening.rate >> 8]
    return opened.poses[(since * opened.rate >> 8) % len(opened.poses)]


def crate_holds_hero(opening: SpriteClip, tick: int) -> bool:
    """Whether ``EINS`` has not ended, so the crate still hides the hero's upper rows."""
    return tick - DROP_TICK + 1 < _crate_opening_ticks(opening)


def label_text(section: int) -> str:
    """Q2: players count from 1."""
    return f"LEVEL {section + 1}"


@dataclass(frozen=True)
class MapView:
    """What changes on the map screen from frame to frame."""

    section: int
    #: The miniature's node or glide position, plane pixels (bottom centre).
    miniature: tuple[int, int]
    left_active: bool
    right_active: bool
    lives: int
    lemmings: int
    coins: int
    #: Kept brightness, 0 (black) ... 64 (:func:`fade_level`).
    fade: int = FADE_TICKS
    #: Drives the hop, the wizard, the coin's spin and the hero's drop from the crate.
    tick: int = 0

    @property
    def tick_count(self) -> int:  # what Hud.draw reads
        return self.tick


# -- MAP-07: the art -------------------------------------------------------------

Layers = tuple[HudSprite, ...]

#: §2.66.c: where the flowered tree, the horned stump and the wizard always end,
#: screen pixels of the 320 view [V, M].  In a wider view the stump and the wizard
#: keep their distance from the right edge, like the panel [H].
TREE_XY, STUMP_XY, WIZARD_XY = (50, 186), (280, 186), (280, 136)
#: §2.66.d: the hero's screen x is the crate's own (both target + 50) [V, M].
HERO_X = CRATE_SCREEN_X
#: §2.28.c: the stump's one near horn is the layer with ``flags & 7`` = 2; it is
#: drawn after the wizard (roadmap 57 A.6).
HORN_LAYER = 2
#: §2.11.a: the depth field of a node placement that puts it before the island strip.
FRONT_DEPTH = 1
#: The window call ``0x41EC10(188, 50, 7, 1)`` relative to :data:`PANEL_FRAME_320` (§2.18.e).
WINDOW_DX, WINDOW_DY, WINDOW_COLS, WINDOW_ROWS = 11, 11, 7, 1
#: The window fill's blend byte ``0x82`` as alpha (A.5).
FILL_ALPHA = 130
#: Maintainer, 2026-12-24 (Q120 k): the active arrow is the original twice as bright.
ARROW_GAIN = 2
#: Text top of the label: 8 px glyphs level with the arrows [H].
LABEL_Y = 19

#: The panel's counts (Q15) with the HUD's own icons and small digits.  Origins
#: are a port layout [H], authored for 320 and right-anchored like the panel.
#: An icon's origin is the top centre of its opaque box (:func:`levelled`).
ICON_TOP = 48
#: The three icons are resampled to the opaque height of this one (the maintainer,
#: 2026-12-27: all the same size).  It is the middle of the three.
ICON_REFERENCE = "Display.DREI"
ICON_CLIPS = ("Display.ZWEI", "Display.DREI", "Display.VIER")
PANEL_ELEMENTS: tuple[HudElement, ...] = tuple(
    HudElement(
        name,
        True,
        (
            HudPart(1, icon, "sprite", (icon_x, ICON_TOP), pose=pose, anchor="right"),
            HudPart(
                2,
                "Display.KLEI",
                "digits",
                (digit_x + 6, 62),
                (digit_x, 62),
                value,
                anchor="right",
            ),
        ),
        value,
    )
    for name, icon, icon_x, pose, digit_x, value in (
        ("lives", "Display.ZWEI", 196, lambda _t: 0, 213, lambda v: max(0, v.lives)),
        ("lemmings", "Display.DREI", 240, lambda _t: 0, 256, lambda v: max(0, v.lemmings)),
        ("coins", "Display.VIER", 281, lambda t: (t >> 2) & 7, 297, lambda v: max(0, v.coins)),
    )
)


def _opaque_box(layer: HudSprite) -> tuple[int, int, int, int] | None:
    """``(x0, y0, x1, y1)`` of ``layer``'s opaque pixels, sprite coordinates."""
    w = layer.width
    opaque = [i for i, v in enumerate(layer.indices) if v]
    if not opaque:
        return None
    columns = [i % w for i in opaque]
    return min(columns), opaque[0] // w, max(columns) + 1, opaque[-1] // w + 1


def levelled(clip: HudClip, height: int) -> HudClip:
    """``clip`` resampled (nearest pixel, aspect kept) so pose 0 is ``height`` tall.

    Offsets become relative to the top centre of pose 0's opaque box; the other
    poses keep their place around it (the coin turns about its middle).
    """
    boxes = [(layer, _opaque_box(layer)) for layer in clip.poses[0]]
    first = [
        (s.dx + b[0], s.dy + b[1], s.dx + b[2], s.dy + b[3]) for s, b in boxes if b
    ]
    if not first:
        raise ValueError(f"clip {clip.key} has an empty first pose")
    left, top, right = (f(b[i] for b in first) for f, i in ((min, 0), (min, 1), (max, 2)))
    factor = height / (max(b[3] for b in first) - top)
    middle = (left + right) / 2

    def resample(layer: HudSprite) -> HudSprite:
        box = _opaque_box(layer)
        if box is None:
            return layer
        x0, y0, x1, y1 = box
        w, h = max(1, round((x1 - x0) * factor)), max(1, round((y1 - y0) * factor))
        columns = [x0 + (2 * i + 1) * (x1 - x0) // (2 * w) for i in range(w)]
        rows = [y0 + (2 * j + 1) * (y1 - y0) // (2 * h) for j in range(h)]
        source, line = layer.indices, layer.width
        out = [source[y * line + x] for y in rows for x in columns]
        # A one-pixel tip (the hair of the lives icon) can fall between the
        # samples: put an edge line that came out empty back, or the icon is short.
        for y, at in ((y0, 0), (y1 - 1, h - 1)):
            if not any(out[at * w : (at + 1) * w]):
                for x in range(x0, x1):
                    if source[y * line + x]:
                        out[at * w + (x - x0) * w // (x1 - x0)] = source[y * line + x]
        for x, at in ((x0, 0), (x1 - 1, w - 1)):
            if not any(out[at::w]):
                for y in range(y0, y1):
                    if source[y * line + x]:
                        out[(y - y0) * h // (y1 - y0) * w + at] = source[y * line + x]
        return replace(
            layer,
            dx=round((layer.dx + x0 - middle) * factor),
            dy=round((layer.dy + y0 - top) * factor),
            width=w,
            height=h,
            indices=tuple(out),
        )

    return replace(clip, poses=tuple(tuple(resample(s) for s in pose) for pose in clip.poses))


def panel_clips(clips: dict[str, HudClip]) -> dict[str, HudClip]:
    """The HUD's clips with the three panel icons at one height."""
    reference = [(s, _opaque_box(s)) for s in clips[ICON_REFERENCE].poses[0]]
    height = max(s.dy + b[3] for s, b in reference if b) - min(
        s.dy + b[1] for s, b in reference if b
    )
    return {**clips, **{key: levelled(clips[key], height) for key in ICON_CLIPS}}


@dataclass(frozen=True)
class MapArt:
    """The sprites and palettes of the map screen.  Game pixels stay in memory only."""

    #: One per ``HEAD`` slot; the picture's tiles use slot 1.
    palettes: tuple[Palette565, ...]
    #: ``HERO``: standing, in the air.
    miniature: tuple[Layers, Layers]
    #: Per node: in front of the island strip.
    front: tuple[bool, ...]
    #: The island strip: ``(x at camera 0, y, scroll per cent, layers)``.
    strip: tuple[tuple[int, int, int, Layers], ...]
    tree: Layers
    stump: Layers
    #: ``(ATEM, RAUG)``: breathing, and the other thing he does now and then.
    wizard: tuple[SpriteClip, SpriteClip]
    #: ``MAIN`` ``Trapdoor``: ``(EINS, ZWEI)``, closed and opening, then open.
    crate: tuple[SpriteClip, SpriteClip]
    hero: HeroClips
    #: The right-pointing triangle, trimmed to its opaque pixels.
    arrow: HudSprite
    #: ``CSET``: one single-layer pose per glyph, offsets from the ``ANIM`` frame.
    font: tuple[Layers, ...]
    #: The window's nine fill and eight frame pieces in ``0x41EC10`` index order.
    window_fill: tuple[Layers, ...]
    window_frame: tuple[Layers, ...]
    hud_clips: dict[str, HudClip]

    @cached_property
    def panel_clips(self) -> dict[str, HudClip]:
        return panel_clips(self.hud_clips)

    @cached_property
    def wizard_timeline(self) -> WizardTimeline:
        return WizardTimeline(self.wizard)


def trimmed(sprite: HudSprite) -> HudSprite:
    """``sprite`` cut to its opaque box, offsets dropped."""
    w = sprite.width
    opaque = [i for i, v in enumerate(sprite.indices) if v]
    if not opaque:
        raise ValueError("an empty sprite cannot be trimmed")
    x0, x1 = min(i % w for i in opaque), max(i % w for i in opaque) + 1
    y0, y1 = opaque[0] // w, opaque[-1] // w + 1
    indices = tuple(v for y in range(y0, y1) for v in sprite.indices[y * w + x0 : y * w + x1])
    return HudSprite(0, 0, x1 - x0, y1 - y0, indices, sprite.palette_slot)


#: In :class:`HeroClips` order.
HERO_TAGS = ("FLO1", "LND1", "STA1", "STA2")


def _required(value, what: str):
    if value is None:
        raise ValueError(f"the map screen needs {what}; is this a Lomax installation?")
    return value


def _hero_clip(main_world: wld.World, sprites, tag: str) -> SpriteClip:
    """``Hero.tag`` bare-headed: every layer of a keyframe run in file order but the
    helmet's (slot 1, §2.28.c), keyframe mirror flags honoured.

    [H] Whether the original's map hero wears a carried helmet was not read.
    """
    anim = _required(
        anim_clip.find_animation(main_world, record_name="Hero", clip_tag=tag),
        f"clip Hero.{tag}",
    )
    poses = []
    for run in _pose_groups(anim.frames):
        layers = []
        for kf in run:
            # The contact pose (sprite 169) is in no bank and draws nothing.
            layer = None if kf[4] & 7 == 1 else _keyframe_layer(sprites, kf)
            if layer is not None:
                dx, dy, px = _flagged_layer(layer, kf)
                layers.append(HudSprite(dx, dy, px.width, px.height, tuple(px.indices)))
        layers = _required(layers or None, f"the art of clip Hero.{tag}")
        poses.append(tuple(anim_clip.paint_order(layers)))
    return SpriteClip(anim.rate, tuple(poses))


def load_map_art(game_dir: str | Path) -> MapArt:
    """Read the map's sprites from ``WORLDS/MAP.WLD`` and ``MAIN.WLD`` (read-only)."""
    root = Path(game_dir)
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    map_path = _child(worlds, MAP_WORLD_NAME) or worlds / MAP_WORLD_NAME
    main_path = _child(worlds, "MAIN.WLD") or worlds / "MAIN.WLD"
    level = load_level(map_path)
    map_world, main_world = wld.parse_file(map_path), wld.parse_file(main_path)
    head = level.sections[level.playfield].head
    hud = _required(load_hud(main_path), "the HUD clips of MAIN.WLD")

    def whole_clip(world_sprites, record, tag: str, **kwargs) -> SpriteClip:
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None
        )
        made = _sprite_clip(anim, world_sprites, slot=True, **kwargs)
        return _required(made, f"clip {record.name}.{tag}")

    def clip(world_sprites, record, tag: str, **kwargs):
        return whole_clip(world_sprites, record, tag, **kwargs).poses

    map_sprites = anim_clip.sprite_map(map_world)
    main_sprites = anim_clip.sprite_map(main_world)
    nmy = _required(
        next((c for c in map_world.chunks if c.tag == "NMY"), None), "MAP.WLD's records"
    )
    records = _required(decode_nmy(nmy.payload), "MAP.WLD's records")[0]
    main_records = _records_by_name(main_world)

    def main_frames(tag: str) -> tuple[Layers, ...]:
        record = _required(main_records.get("Cset"), "record Cset")
        anim = next((a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None)
        made = _required(_star_clip(anim, main_sprites), f"clip Cset.{tag}")
        # _star_clip keeps the slot on the clip; the window's two banks differ.
        return tuple(
            tuple(replace(layer, palette_slot=made.palette_slot) for layer in pose)
            for pose in made.poses
        )

    strip, scenery = [], {}
    for entry in level.gnmy:
        if entry.name != "Mapforeground":
            continue
        record = records[entry.type_index]
        tag = anim_tag_name(record.anims[0].tag).strip()
        layers = clip(map_sprites, record, tag, per_keyframe=False, keep_flags=True)[0]
        depth = entry.flags >> 10 & 7
        if tag == "ZOOM":
            strip.append((entry.x, entry.y, entry.params[0], layers))
        elif tag == "ATEM":
            scenery["wizard"] = tuple(
                whole_clip(map_sprites, record, t, per_keyframe=False)
                for t in ("ATEM", "RAUG")
            )
        else:
            scenery[{1: "tree", 2: "stump"}.get(depth)] = layers

    heroes = sorted(
        (e for e in level.gnmy if e.name == NODE_RECORD), key=lambda e: e.params[0]
    )
    hero = records[_required(heroes[0] if heroes else None, "the miniature").type_index]
    crate = _required(main_records.get("Trapdoor"), "record Trapdoor")
    return MapArt(
        palettes=tuple(head_palette565(head, slot) for slot in range(art.PALETTE_SLOT_COUNT)),
        miniature=clip(map_sprites, hero, "HERO", per_keyframe=True)[:2],
        front=tuple(e.flags >> 10 & 7 == FRONT_DEPTH for e in heroes),
        strip=tuple(strip),
        tree=_required(scenery.get("tree"), "the flowered tree"),
        stump=_required(scenery.get("stump"), "the tree stump"),
        wizard=_required(scenery.get("wizard"), "the wizard"),
        crate=tuple(
            whole_clip(main_sprites, crate, t, per_keyframe=False) for t in ("EINS", "ZWEI")
        ),
        hero=HeroClips(*(_hero_clip(main_world, main_sprites, t) for t in HERO_TAGS)),
        arrow=trimmed(main_frames("STAR")[0][0]),
        font=main_frames("CSET"),
        window_fill=main_frames("WIN1"),
        window_frame=main_frames("WIN2"),
        hud_clips=hud.clips,
    )


# -- MAP-07: drawing -----------------------------------------------------------


def _blit(
    fb: Framebuffer, map_art: MapArt, layers: Layers, x: int, y: int, alpha: int = 255
) -> None:
    for layer in layers:
        palette = map_art.palettes[layer.palette_slot or art.SPRITE_PALETTE_SLOT]
        args = (layer.indices, layer.width, layer.height, palette, x + layer.dx, y + layer.dy)
        if alpha < 255:
            fb.blit_sprite_alpha(*args, alpha)
        else:
            fb.blit_sprite(*args)


#: Brightened palettes by ``id`` of the source; the entry keeps the source alive,
#: and one object per source keeps the stamp cache working.
_BRIGHT: dict[int, tuple[Palette565, Palette565]] = {}


def brightened(palette: Palette565) -> Palette565:
    """``palette`` with every channel times :data:`ARROW_GAIN`, clipped."""
    hit = _BRIGHT.get(id(palette))
    if hit is None or hit[0] is not palette:
        words = []
        for word in palette.words:
            r, g, b = (min(255, c * ARROW_GAIN) for c in rgb565_to_rgb8(word))
            words.append((r >> 3) << 11 | (g >> 2) << 5 | b >> 3)
        hit = _BRIGHT[id(palette)] = (palette, Palette565(palette.slot, tuple(words)))
    return hit[1]


def _draw_picture(fb: Framebuffer, data: MapData, map_art: MapArt, cam: int) -> None:
    plane, tiles = data.picture.plane, data.picture.tiles
    palette = map_art.palettes[art.DEFAULT_PALETTE_SLOT]
    last = min(plane.width_cells - 1, (cam + fb.width - 1) // CELL_PX)
    for cy in range(min(plane.height_cells, -(-fb.height // CELL_PX))):
        for cx in range(cam // CELL_PX, last + 1):
            word = plane.at(cx, cy).tile_word
            if word < len(tiles):
                fb.blit_tile(
                    tiles[word], data.cells, palette,
                    cx * CELL_PX - cam, cy * CELL_PX, layout="2x2",
                )  # fmt: skip


def _draw_scenery(
    fb: Framebuffer, data: MapData, map_art: MapArt, view: MapView, cam: int
) -> None:
    """The island strip, the two trees, the wizard and the miniature, back to front.

    §2.66.c's depths above the plane: a back node +2, the strip +3, the tree and a
    front node +4, the stump +8, the wizard +10, the stump's near horn +12.
    """
    right = anchor_offset("right", data.view_w)
    pose, lift = hop(view.tick)
    x, y = view.miniature

    def miniature() -> None:
        _blit(fb, map_art, map_art.miniature[pose], x - cam, y + lift)

    front = map_art.front[view.section]
    horn = tuple(s for s in map_art.stump if s.flags & 7 == HORN_LAYER)
    if not front:
        miniature()
    for base_x, base_y, ratio, layers in map_art.strip:
        _blit(fb, map_art, layers, base_x - cam * ratio // 100, base_y)
    _blit(fb, map_art, map_art.tree, *TREE_XY)
    if front:
        miniature()
    stump = tuple(s for s in map_art.stump if s not in horn)
    _blit(fb, map_art, stump, STUMP_XY[0] + right, STUMP_XY[1])
    which, frame = map_art.wizard_timeline.at(view.tick)
    wizard = map_art.wizard[which].poses[frame]
    _blit(fb, map_art, wizard, WIZARD_XY[0] + right, WIZARD_XY[1])
    _blit(fb, map_art, horn, STUMP_XY[0] + right, STUMP_XY[1])


def _below(sprite: HudSprite, cut: int) -> HudSprite | None:
    """``sprite`` without its top ``cut`` rows; ``None`` if nothing is left."""
    if cut <= 0:
        return sprite
    if cut >= sprite.height:
        return None
    return replace(
        sprite,
        dy=sprite.dy + cut,
        height=sprite.height - cut,
        indices=sprite.indices[cut * sprite.width :],
    )


def _draw_hero(fb: Framebuffer, data: MapData, map_art: MapArt, tick: int) -> None:
    """The full-size hero on the flowered tree, or on his way down to it (§2.66.d)."""
    frame = hero_frame(map_art.hero, tick, data.crate[1])
    if frame is None:
        return
    layers, y = frame
    if crate_holds_hero(map_art.crate[0], tick):
        line = data.crate[1] - CRATE_CLIP_TOP
        layers = tuple(cut for s in layers if (cut := _below(s, line - y - s.dy)) is not None)
    _blit(fb, map_art, layers, HERO_X, y)


def _draw_header(fb: Framebuffer, data: MapData, map_art: MapArt, view: MapView) -> None:
    """The arrows and the label."""
    arrow = map_art.arrow
    base = map_art.palettes[arrow.palette_slot or art.SPRITE_PALETTE_SLOT]
    w = arrow.width
    mirrored = tuple(
        v for y in range(arrow.height) for v in arrow.indices[y * w : (y + 1) * w][::-1]
    )
    for rect, indices, active in (
        (data.left_arrow, mirrored, view.left_active),
        (data.right_arrow, arrow.indices, view.right_active),
    ):
        fb.blit_sprite(
            indices, arrow.width, arrow.height,
            brightened(base) if active else base, rect.x, rect.y,
        )  # fmt: skip
    text = label_text(view.section)
    left = data.view_w // 2 - len(text) * GLYPH_ADVANCE // 2
    for j, ch in enumerate(text):
        k = glyph_index(ord(ch))
        if k is not None:  # a space only advances
            _blit(fb, map_art, map_art.font[k], left + j * GLYPH_ADVANCE, LABEL_Y - 4)


def window_pieces(x: int, y: int, cols: int, rows: int) -> list[tuple[int, int, int]]:
    """``(piece index, x, y)`` call positions of ``0x41EC10`` (§2.18.e), fill (8) first."""
    w, h = 16 * cols, 16 * rows
    out = [(8, x + 16 * i, y + 16 * j) for j in range(rows) for i in range(cols)]
    out += [(0, x - 16, y - 16), (1, x + w, y - 16), (2, x + w, y + h), (3, x - 16, y + h)]
    for i in range(cols):
        out += [(4, x + 16 * i, y - 16), (6, x + 16 * i, y + h)]
    for j in range(rows):
        out += [(5, x + w, y + 16 * j), (7, x - 16, y + 16 * j)]
    return out


def _draw_panel(fb: Framebuffer, data: MapData, map_art: MapArt, view: MapView) -> None:
    """D9 (a): the original window without caption and symbols, then the three counts."""
    pieces = window_pieces(
        data.panel.x + WINDOW_DX, data.panel.y + WINDOW_DY, WINDOW_COLS, WINDOW_ROWS
    )
    for bank, alpha in ((map_art.window_fill, FILL_ALPHA), (map_art.window_frame, 255)):
        for index, x, y in pieces:
            if index < len(bank):  # the frame has no fill piece
                _blit(fb, map_art, bank[index], x, y, alpha)
    Hud(map_art.panel_clips, PANEL_ELEMENTS).draw(
        fb, view, map_art.palettes[art.SPRITE_PALETTE_SLOT]
    )


def _apply_fade(fb: Framebuffer, level: int) -> None:
    if level >= FADE_TICKS:
        return
    red, green, blue = _fade_tables(max(0, level))
    fade_rgb = getattr(fb, "fade_rgb", None)
    if fade_rgb is not None:
        fade_rgb(red, green, blue)
        return
    fb.remap(
        {w: red[w >> 11 & 31] | green[w >> 5 & 63] | blue[w & 31] for w in set(fb.pixels)}
    )


def draw_map(fb: Framebuffer, data: MapData, map_art: MapArt, view: MapView) -> None:
    """Paint one frame of the map into ``fb``, which is ``data.view_w`` wide.

    The camera follows the miniature and is clamped to the painted picture (D8).
    Finished sections carry no mark (Q16).
    """
    if fb.width != data.view_w:
        raise ValueError(f"framebuffer is {fb.width} wide, map data is for {data.view_w}")
    cam = camera_x(view.miniature[0], data.view_w, data.picture_w)
    fb.fill_all(0)
    _draw_picture(fb, data, map_art, cam)
    _draw_scenery(fb, data, map_art, view, cam)
    # The crate is behind the hero (depth 148 < 150).
    _blit(fb, map_art, crate_frame(map_art.crate, view.tick), *data.crate)
    _draw_hero(fb, data, map_art, view.tick)
    _draw_header(fb, data, map_art, view)
    _draw_panel(fb, data, map_art, view)
    _apply_fade(fb, view.fade)
