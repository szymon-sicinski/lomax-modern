"""FL13: the in-game HUD (``docs/file-formats.md`` §2.12.d, plan 47 §2.2).

The HUD is a data-driven, ordered list of :class:`HudElement` s; each element
owns :class:`HudPart` s (one draw call of §2.12.d each).  Parts are drawn in
the original's call order (``HudPart.order``, 1..9), in **screen** coordinates
of the 320 x 240 view, after everything else.

Deliberate deviation: all ``digits`` parts are drawn in a second pass, after
every sprite part (each pass in ``order``), so counter digits sit on top of
their icons and the frame.  The per-part ``order`` values still record the
original's call order [V]; the digit pass is maintainer direction from the
2026-11-30 playtest, not original behaviour.

Sprites are decoded at runtime from the user's own ``MAIN.WLD`` (``Display`` and
``Icons`` ``NMY`` records, through the ``ANIM`` bank, the same keyframe-layer
path as placements).  Nothing here embeds game bytes.

Grades: draw order, origins and clip choices are **[V]** (FL4, the code); the
*meaning* names (face, box, "greyed" weapon icon, digit -> pose mapping) are
**[H]**.  Where the code does not say, the choice is labelled **[H]**.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .. import anim_clip, wld
from ..anim_nmy import anim_tag_name, decode_nmy
from ..renderer import Framebuffer, Palette565, mix565

if TYPE_CHECKING:  # pragma: no cover
    from .state import GameState

#: ``NMY`` record names of the two HUD sprite sources [V].
DISPLAY_RECORD = "Display"
ICONS_RECORD = "Icons"
#: The ``0xA0`` blend byte of the faded weapon icons (§2.43, §2.44.h) as a real alpha:
#: ``out = (src*160 + dst*95) // 255`` over the drawn frame (FL105; fitted on the retail
#: screenshot, 160 vs 138: mean error 9.07 vs 12.96).  Rounding is the shared truncating
#: ``blend_rgb8`` [H].
FADE_ALPHA = 0xA0



@dataclass(frozen=True)
class HudSprite:
    """One keyframe layer: palette indices drawn at ``origin + (dx, dy)``."""

    dx: int
    dy: int
    width: int
    height: int
    indices: tuple[int, ...]
    #: own ``HEAD`` slot when it differs from the clip's (CLA6: umbrella 8, body 7); else None.
    palette_slot: int | None = None
    #: keyframe flag ``0x08``: pre-mirrored layer, XOR-ed with the actor's mirror bit (§2.6.2).
    flip: bool = False
    #: keyframe flag word, kept only where a layer is conditional (``BALL``, §2.52.b); else 0.
    flags: int = 0


Pose = tuple[HudSprite, ...]


@dataclass(frozen=True)
class HudClip:
    """A clip's poses; each pose is the layer(s) drawn together."""

    record: str
    tag: str
    poses: tuple[Pose, ...]

    @property
    def key(self) -> str:
        return f"{self.record}.{self.tag}"


@dataclass(frozen=True)
class HudPart:
    """One draw call of §2.12.d.

    ``kind`` is ``"digits"`` (``source`` gives the count; units at ``origin``,
    tens at ``tens_origin`` only when non-zero) or ``"sprite"`` (``pose`` gives
    the pose index from the tick).  ``stacked`` draws every keyframe of the clip
    as layers of one pose (the box, three layers [V by hud_boxes]).

    Stacked parts take per-layer rules, keyed by the layer's pose index in the
    clip: ``vflip_layers`` are mirrored vertically in place (row order
    reversed, dx/dy and column order unchanged; bit 0x10 = vertical [V], the
    in-place direction [H]) and
    ``bonus_layers`` are drawn only while a bonus is waiting (§2.67.h), or when
    :attr:`Hud.bonus_level` forces them on.
    """

    order: int
    clip: str  # "Display.KLEI"
    kind: str
    origin: tuple[int, int]
    tens_origin: tuple[int, int] | None = None
    source: Callable[[GameState], int] | None = None
    pose: Callable[[int], int] = lambda _tick: 0
    #: Pose from the state instead of the tick (the thumbs-up follows the flash timer).
    pose_of: Callable[[GameState], int] | None = None
    dim: bool = False
    stacked: bool = False
    vflip_layers: frozenset[int] = frozenset()
    bonus_layers: frozenset[int] = frozenset()
    #: Per-state overrides: the clip key / dim flag chosen from the state (the
    #: weapon icon follows the selection).  ``clip`` / ``dim`` are the defaults.
    clip_of: Callable[[GameState], str] | None = None
    dim_of: Callable[[GameState], bool] | None = None
    #: Drawn only when this returns true (spare helmet flag).
    when: Callable[[GameState], bool] | None = None
    #: ``optional`` = ``clip`` may be missing from the world (part skipped at
    #: draw); ``optional_clips`` = further clips ``clip_of`` may choose, same rule.
    optional: bool = False
    optional_clips: tuple[str, ...] = ()
    #: Screen anchor [M, widescreen]: ``"left"`` (offset 0), ``"centre"``
    #: (``(W - 320) // 2``) or ``"right"`` (``W - 320``).  At 320 every offset is 0.
    anchor: str = "left"


@dataclass(frozen=True)
class HudElement:
    """A named HUD element: parts + a value for the report (and live flag)."""

    name: str
    live: bool
    parts: tuple[HudPart, ...]
    value: Callable[[GameState], int]
    #: Grade of the meaning, always ``[H]`` here: positions are [V], names [H].
    grade: str = "[H]"
    note: str = ""


#: The layout width the origins below are authored for.
DESIGN_W = 320


def anchor_offset(anchor: str, view_w: int) -> int:
    """x shift of a part anchored ``left`` / ``centre`` / ``right`` in a ``view_w`` view."""
    extra = max(0, view_w - DESIGN_W)
    if anchor == "centre":
        return extra // 2
    if anchor == "right":
        return extra
    return 0


# Pose = run of keyframes closed by a 0x80-flagged one (§2.6.2 d); every other
# HUD clip stays one keyframe per pose.
RUN_POSE_CLIPS = frozenset({"Display.HELM"})


def _spin(tick: int) -> int:
    return (tick >> 2) & 7  # [V] 0x42A601: (+0x80 >> 2) & 7


def _weapon_pose(tick: int) -> int:
    return tick >> 2  # [V] 0x42A6F7: (+0x80 >> 2) mod the clip's poses


#: ``Icons`` clip per weapon selection 0..5 [V, 0x466818: VIER FUNF SECH EINS ZWEI DREI].
WEAPON_CLIPS = ("VIER", "FUNF", "SECH", "EINS", "ZWEI", "DREI")


def _weapon_selected(state: GameState) -> int | None:
    sel = state.weapon_select
    return sel if 0 <= sel < len(WEAPON_CLIPS) else None


def _weapon_clip(state: GameState) -> str:
    sel = _weapon_selected(state)
    return f"{ICONS_RECORD}.{WEAPON_CLIPS[1 if sel is None else sel]}"


def _weapon_dim(state: GameState) -> bool:
    return _weapon(state) == 0


def _weapon_pose_of(state: GameState) -> int:
    """§2.44.h: pose 0 (not animated) at count 0, else ``(tick >> 2) mod poses``."""
    return 0 if _weapon(state) == 0 else _weapon_pose(state.tick_count)


def _spare_helmet(state: GameState) -> bool:
    return bool(state.spare_helmet)


def _helmet_pose(tick: int) -> int:
    # §2.12.d draw 5: the original's keyframe ((tick >> 2) & 7) * 2 is the
    # first keyframe of run (tick >> 2) & 7, so the pose index is the run index.
    return _spin(tick)


def _lives(state: GameState) -> int:
    return max(0, state.lives)


def _coins(state: GameState) -> int:
    return max(0, state.coins)


def _freed(state: GameState) -> int:
    return state.freed_lemmings  # FL36: live, shown mod 100 (§2.23.f)


def _thumbs_up(state: GameState) -> int:
    """``Display`` ``DREI`` keyframe 1 (the thumbs-up) while the flash timer runs (§2.23.f)."""
    return 1 if state.flash_timer > 0 else 0


def _weapon(state: GameState) -> int:
    sel = _weapon_selected(state)
    return max(0, state.weapon_counts[sel]) if sel is not None else 0


#: The ordered element list.  Append an element (with its own ``HudPart.order``
#: values) to add a fifth; nothing else hard-codes the count.
HUD_ELEMENTS: tuple[HudElement, ...] = (
    HudElement(
        "weapon",
        True,
        (
            HudPart(9, "Display.KLEI", "digits", (35, 41), (30, 41), _weapon),
            HudPart(
                9,
                "Icons.FUNF",
                "sprite",
                (27, 30),
                pose=_weapon_pose,
                pose_of=_weapon_pose_of,
                clip_of=_weapon_clip,
                dim_of=_weapon_dim,
                optional_clips=tuple(
                    f"{ICONS_RECORD}.{c}" for c in WEAPON_CLIPS if c != "FUNF"
                ),
            ),
        ),
        _weapon,
        note="icon Icons clip by weapon_select; at count 0 pose 0 and the 0xA0 blend "
        "(alpha 160 over the frame, FL105), else animated and opaque (§2.44.h) + weapon_counts[select] "
        "mod 100; a helmet throw changes no count",
    ),
    HudElement(
        "lemmings",
        True,
        (
            HudPart(1, "Display.KLEI", "digits", (138, 41), (133, 41), _freed, anchor="centre"),
            HudPart(
                4,
                "Display.EINS",
                "sprite",
                (160, 51),
                stacked=True,
                vflip_layers=frozenset({1}),
                bonus_layers=frozenset({0}),
                anchor="centre",
            ),
            HudPart(
                5,
                "Display.HELM",
                "sprite",
                (160, 51),
                pose=_helmet_pose,
                when=_spare_helmet,
                optional=True,
                anchor="centre",
            ),
            HudPart(
                6,
                "Display.DREI",
                "sprite",
                (130, 51),
                pose_of=_thumbs_up,
                anchor="centre",
            ),
        ),
        _freed,
        note="figure Display.DREI pose 0 (pose 1, the thumbs-up, while the flash timer runs) + freed count + box Display.EINS "
        "(frame bottom half flipped vertically in place [H], "
        "BONUS text while a bonus waits [V]); "
        "spare helmet Display.HELM (draw 5) drawn when spare_helmet is set",
    ),
    HudElement(
        "coins",
        True,
        (
            HudPart(
                2, "Display.KLEI", "digits", (184, 41), (179, 41), _coins, anchor="centre"
            ),
            HudPart(7, "Display.VIER", "sprite", (190, 51), pose=_spin, anchor="centre"),
        ),
        _coins,
        note="spinning coin Display.VIER + count (mod 100)",
    ),
    HudElement(
        "lives",
        True,
        (
            HudPart(
                3, "Display.GROS", "digits", (285, 43), (278, 43), _lives, anchor="right"
            ),
            HudPart(8, "Display.ZWEI", "sprite", (295, 51), anchor="right"),
        ),
        _lives,
        note="face Display.ZWEI (meaning [H]) + life count (mod 100)",
    ),
)


def required_clips(elements: Sequence[HudElement] = HUD_ELEMENTS) -> tuple[str, ...]:
    """Distinct clip keys the element list needs, first-use order."""
    seen: dict[str, None] = {}
    for el in elements:
        for part in el.parts:
            if not part.optional:
                seen.setdefault(part.clip, None)
    return tuple(seen)


def optional_clips(elements: Sequence[HudElement] = HUD_ELEMENTS) -> tuple[str, ...]:
    """Clip keys that may be absent from a world (their parts are skipped)."""
    seen: dict[str, None] = {}
    for el in elements:
        for part in el.parts:
            if part.optional:
                seen.setdefault(part.clip, None)
            for key in part.optional_clips:
                seen.setdefault(key, None)
    return tuple(seen)


def digits(value: int) -> tuple[int | None, int]:
    """``(tens, units)`` of ``value`` mod 100; tens is ``None`` when zero."""
    value = abs(value) % 100
    tens = value // 10
    return (tens or None), value % 10


@dataclass(frozen=True)
class _Span:
    """An opaque horizontal run, offsets relative to the part origin."""

    rel_y: int
    rel_x: int
    words: tuple[int, ...]
    #: Draw as ``mix565(word, drawn, FADE_ALPHA)`` over what is already in the frame (FL105).
    blend: bool = False


class Hud:
    """Resolved HUD sprites plus the lazily compiled, palette-bound spans."""

    def __init__(
        self,
        clips: dict[str, HudClip],
        elements: tuple[HudElement, ...] = HUD_ELEMENTS,
        bonus_level: bool = False,
    ) -> None:
        self.clips = clips
        #: Forces the box's BONUS text layer on.  Normally it follows the waiting
        #: bonus flag of the state, outside a bonus level (§2.67.h [V; M]).
        self.bonus_level = bonus_level
        self.elements = elements
        # Sprite parts in the original's draw order, then every counter's digits
        # (each group stable within equal order): digits draw on top of icons and
        # frame [maintainer direction, playtest 2026-11-30; not [V] original].
        self.parts = tuple(
            sorted(
                (p for el in elements for p in el.parts),
                key=lambda p: (p.kind == "digits", p.order),
            )
        )
        self._spans: dict[tuple, tuple[_Span, ...]] = {}
        self._palette: Palette565 | None = None
        #: k = 2 stamp path: per-key ``(indices, w, h, dx, dy)`` layers.
        self._layers: dict[tuple, tuple[tuple, ...]] = {}
        #: ``id(layer)`` -> ``(layer, rows-reversed indices)``; built once so stamps stay cached.
        self._mirrored: dict[int, tuple[HudSprite, tuple[int, ...]]] = {}

    # -- rendering ---------------------------------------------------------

    def _compile(
        self,
        clip: HudClip,
        pose_index: int,
        dim: bool,
        stacked: bool,
        flip: frozenset[int] = frozenset(),
        bonus: frozenset[int] = frozenset(),
        show_bonus: bool = False,
    ):
        palette = self._palette
        assert palette is not None
        key = (clip.key, pose_index, dim, stacked, flip, bonus, show_bonus)
        hit = self._spans.get(key)
        if hit is not None:
            return hit
        layers: list[tuple[HudSprite, bool]]
        if stacked:
            layers = [
                (layer, i in flip)
                for i, pose in enumerate(clip.poses)
                if show_bonus or i not in bonus
                for layer in pose
            ]
        else:
            layers = [
                (layer, False) for layer in clip.poses[pose_index % len(clip.poses)]
            ]
        spans: list[_Span] = []
        for layer, mirrored in layers:
            w = layer.width
            dx = layer.dx
            h = layer.height
            for row in range(h):
                line = layer.indices[row * w : (row + 1) * w]
                y_rel = layer.dy + (h - 1 - row if mirrored else row)
                x = 0
                while x < w:
                    if not line[x]:
                        x += 1
                        continue
                    start = x
                    while x < w and line[x]:
                        x += 1
                    words = tuple(palette.word(i) for i in line[start:x])
                    # dim: the 0xA0 blend byte is a real alpha over the frame (FL105)
                    spans.append(_Span(y_rel, dx + start, words, dim))
        out = tuple(spans)
        self._spans[key] = out
        return out

    def _compile_layers(self, clip, pose_index, stacked, flip, bonus, show_bonus):
        """The layers :meth:`_compile` selects, as ``(indices, w, h, dx, dy)`` (mirrored rows)."""
        key = (clip.key, pose_index, stacked, flip, bonus, show_bonus)
        hit = self._layers.get(key)
        if hit is not None:
            return hit
        if stacked:
            chosen = [
                (layer, i in flip)
                for i, pose in enumerate(clip.poses)
                if show_bonus or i not in bonus
                for layer in pose
            ]
        else:
            chosen = [
                (layer, False) for layer in clip.poses[pose_index % len(clip.poses)]
            ]
        out = []
        for layer, mirrored in chosen:
            w, h = layer.width, layer.height
            indices = layer.indices
            if mirrored:
                cached = self._mirrored.get(id(layer))
                if cached is None:
                    rows = [indices[r * w : (r + 1) * w] for r in range(h)]
                    flipped = tuple(i for row in reversed(rows) for i in row)
                    cached = self._mirrored[id(layer)] = (layer, flipped)
                indices = cached[1]
            out.append((indices, w, h, layer.dx, layer.dy))
        result = tuple(out)
        self._layers[key] = result
        return result

    def draw(self, fb: Framebuffer, state: GameState, palette: Palette565) -> None:
        """Blit every part, last, in screen coordinates (camera-independent)."""
        if palette is not self._palette:
            self._palette = palette
            self._spans.clear()
            self._layers.clear()
        vw = fb.width
        tick = state.tick_count
        waiting = getattr(state, "bonus_flag", False) and not getattr(state, "in_bonus", False)
        show_bonus = self.bonus_level or waiting
        for part in self.parts:
            if part.when is not None and not part.when(state):
                continue
            key = part.clip_of(state) if part.clip_of is not None else part.clip
            clip = self.clips.get(key)
            if clip is None:
                continue
            off = anchor_offset(part.anchor, vw)
            origin = (part.origin[0] + off, part.origin[1])
            if part.kind == "digits":
                assert part.source is not None
                tens, units = digits(part.source(state))
                if tens is not None and part.tens_origin is not None:
                    tens_origin = (part.tens_origin[0] + off, part.tens_origin[1])
                    self._blit(fb, clip, tens, tens_origin, False, False)
                self._blit(fb, clip, units, origin, False, False)
            else:
                self._blit(
                    fb,
                    clip,
                    part.pose_of(state) if part.pose_of is not None else part.pose(tick),
                    origin,
                    part.dim_of(state) if part.dim_of is not None else part.dim,
                    part.stacked,
                    part.vflip_layers,
                    part.bonus_layers,
                    show_bonus,
                )

    def _blit(
        self,
        fb,
        clip,
        pose_index,
        origin,
        dim,
        stacked,
        flip=frozenset(),
        bonus=frozenset(),
        show_bonus=False,
    ) -> None:
        ox, oy = origin
        if getattr(fb, "scale", 1) in (2, 4):  # EPX'd art: each layer as a stamp (UPS-2)
            palette = self._palette
            assert palette is not None
            for indices, w, h, dx, dy in self._compile_layers(
                clip, pose_index, stacked, flip, bonus, show_bonus
            ):
                if dim:
                    fb.blit_sprite_alpha(
                        indices, w, h, palette, ox + dx, oy + dy, FADE_ALPHA
                    )
                else:
                    fb.blit_sprite(indices, w, h, palette, ox + dx, oy + dy)
            return
        vw, vh = fb.width, fb.height
        for span in self._compile(
            clip, pose_index, dim, stacked, flip, bonus, show_bonus
        ):
            y = oy + span.rel_y
            if not 0 <= y < vh:
                continue
            x = ox + span.rel_x
            words = span.words
            if x < 0:
                words = words[-x:]
                x = 0
            if x + len(words) > vw:
                words = words[: vw - x]
            if words:
                if span.blend:
                    under = fb.row_words(y, x, len(words))
                    fb.write_row(y, x, [mix565(w, u, FADE_ALPHA) for w, u in zip(words, under)])
                else:
                    fb.write_row(y, x, words)

    # -- reporting ---------------------------------------------------------

    def report(self, state: GameState) -> str:
        """The ``hud:`` block of the slice report."""
        live = sum(1 for el in self.elements if el.live)
        lines = [f"hud: {len(self.elements)} elements, {live} live"]
        for el in self.elements:
            xs = sorted({p.origin for p in el.parts})
            clips = ", ".join(sorted({p.clip for p in el.parts}))
            lines.append(
                f"  {el.name}: at {', '.join(f'({x}, {y})' for x, y in xs)}, "
                f"value {el.value(state) % 100}, clips {clips}, "
                f"positions [V] meaning {el.grade}, "
                f"{'live' if el.live else 'initial'}; {el.note}"
            )
        sel = _weapon_selected(state)
        lines.append(
            f"hud: weapon {_weapon_clip(state).split('.')[1]}, count {_weapon(state)}"
            f"{'' if sel is not None else ' (selection out of range)'}"
        )
        lines.append(f"hud: spare helmet {int(_spare_helmet(state))}")
        lines.append(
            "  digit -> pose mapping (pose = digit) [H]; face/box/greying meanings [H]; "
            "50 Hz mode not modelled"
        )
        return "\n".join(lines)


NOT_DRAWN_NO_RECORDS = "hud: not drawn (no Display/Icons record)"


def hud_report(hud: Hud | None, state: GameState) -> str:
    """Report text for a level's HUD (resolved or not)."""
    if hud is None:
        return NOT_DRAWN_NO_RECORDS
    return hud.report(state)


def _resolve_clip(records, sprites, key: str, keyframe_layer) -> HudClip | None:
    record_name, tag = key.split(".")
    record = next((r for r in records if r.name == record_name), None)
    anim = (
        next((a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None)
        if record is not None
        else None
    )
    if anim is None or not anim.frames:
        return None
    groups = (
        anim_clip.pose_runs(anim.frames)
        if key in RUN_POSE_CLIPS
        else [[kf] for kf in anim.frames]  # one pose per keyframe [H]
    )
    poses: list[tuple[HudSprite, ...]] = []
    for group in groups:
        layers: list[HudSprite] = []
        for kf in group:
            layer = keyframe_layer(sprites, kf)
            if layer is None:
                return None
            dx, dy, pixels = layer
            layers.append(
                HudSprite(dx, dy, pixels.width, pixels.height, tuple(pixels.indices))
            )
        poses.append(tuple(anim_clip.paint_order(layers)))
    return HudClip(record_name, tag, tuple(poses))


def hud_from_world(
    world: wld.World, elements: tuple[HudElement, ...] = HUD_ELEMENTS
) -> Hud | None:
    """Resolve every clip the elements need from a world's ``NMY``/``ANIM``."""
    from .level import _keyframe_layer

    nmy = next((c for c in world.chunks if c.tag == "NMY"), None)
    decoded = decode_nmy(nmy.payload) if nmy is not None else None
    if decoded is None:
        return None
    records = decoded[0]
    sprites = anim_clip.sprite_map(world)
    clips: dict[str, HudClip] = {}
    for key in required_clips(elements):
        clip = _resolve_clip(records, sprites, key, _keyframe_layer)
        if clip is None:
            return None
        clips[key] = clip
    for key in optional_clips(elements):
        clip = _resolve_clip(records, sprites, key, _keyframe_layer)
        if clip is not None:
            clips[key] = clip
    return Hud(clips, elements)


def load_hud(main_world_path: str | Path) -> Hud | None:
    """The HUD from ``MAIN.WLD``, or ``None`` if the file/records are absent."""
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    return hud_from_world(world)
