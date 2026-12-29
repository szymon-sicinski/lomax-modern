"""Engine-side world model: a ``.WLD`` loaded into a playable level.

This is the data-facing half of the engine core.  It reuses the byte-exact
``wld`` container and the ``art`` decode unchanged, and builds the grid the
simulation walks on.  It interprets nothing beyond what is measured (see
``docs/file-formats.md``); every uncertain field is carried verbatim and
flagged.

The one deliberate model here is :class:`CollisionModel`, which maps a raw
``MAP`` collision byte to its class (empty / one-way floor / conservative solid);
see the class docstring for what is [V] and what stays [H].
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path

from .. import anim_clip, art, wld
from ..anim_nmy import (
    AnimDecode,
    AnimPixels,
    GnmyEntry,
    anim_tag_name,
    decode_anim_pixels,
    decode_gnmy,
    decode_nmy,
    placement_role,
)
from ..renderer import cached_head_palette565
from .backdrop_geom import select_scroll_variants
from .entities import JUMPPAD_POSE_HEIGHTS, PadClip
from .hud import Hud, HudSprite, load_hud
from .quad import Quad, Texture
from .zoomcolors import zoom_colors_of

#: A ``MAP`` cell is a 16x16-pixel block (``docs/file-formats.md`` §2.4).
CELL_PX = 16

#: Collision byte returned for positions outside the map: solid, so the player
#: is bounded by the level edge.  A real in-map byte is always 0..255, so 0xFF
#: can never collide with a genuine value.
OUT_OF_BOUNDS_COLLISION = 0xFF

#: The ``NMY`` record name of the player character in ``MAIN.WLD``'s global
#: sprite bank (``Hero`` carries the 47 ``WALK``/``RUN``/``STA1``/... animations).
PLAYER_NMY_NAME = "Hero"

#: The animation tag (forward ASCII, see ``anim_nmy.anim_tag_name``) whose first
#: keyframe is the player's standing pose (``STA1`` = "stand").
PLAYER_STAND_ANIM = "STA1"

#: Row 31's idle fidget clip (§2.6.2 a/d): played once, at rate 68, when the idle
#: counter reaches the threshold and bit 0 of the random source is set [H].
PLAYER_IDLE_ANIM = "STA2"

#: The clip drawn for a grounded player with ``0 < |vx| <= 2.0``.  The original
#: selects ``WALK`` below the speed gate (``cmp |vx|, 0x20000`` / ``jg`` at VA
#: ``0x411F79``; ``docs/file-formats.md`` §2.6.2 a row 34), and 2.0 px/tick is this
#: engine's only ground speed, so this is the everyday moving clip.  Its per-step
#: layer is a whole character (10 poses; ``anim_clip.resolve_body_poses`` turns
#: it into renderable whole-body frames, ``docs/file-formats.md`` §2.6.1).
PLAYER_WALK_ANIM = "WALK"

#: The clip drawn only above 2.0 px/tick (§2.6.2 a row 35, the same ``jg``).  It
#: has 12 whole-body poses.  Nothing in the engine moves that fast yet, so it is
#: loaded into the table and counted but not drawn.
PLAYER_RUN_ANIM = "RUN"

#: The landing clip (§2.6.2 a row 26): **one pose**, drawn on the ground while
#: the landing counter ``0x59F1CC`` is non-zero — 10 ticks after a straight-jump
#: touchdown, cut to a single tick by a held left/right (``0x411D3E``).
PLAYER_LAND_ANIM = "LND1"

#: The straight kind's jump clip (row 14, state bit ``0x2`` set) and the moving
#: kind's (row 20, bit clear); the airborne player never draws a ground clip.
PLAYER_JUMP_ANIM = "JMP1"
PLAYER_JUMP_MOVING_ANIM = "JMP2"

#: The fast-fall clips (rows 18/21), on the same straight/moving split: selected
#: in the air at ``vy`` >= 2.5 px/tick, not a slow float.
PLAYER_FASTFALL_ANIM = "FLO1"
PLAYER_FASTFALL_MOVING_ANIM = "FLO2"

#: The duck clip (§2.6.2 a row 23): drawn on the ground with state bit ``0x4``,
#: one-shot, 6 poses, rate 65 [V].  The setter conditions are [H] — this engine
#: ducks while grounded and Down is held.
PLAYER_DUCK_ANIM = "DUCK"

#: The roll (§2.26.c, state 0x8: Down on a steep cell), the steep-slope run and the dizzy
#: stand after a roll.
PLAYER_TUMB_ANIM = "TUMB"
PLAYER_STEEP_RUN_ANIM = "RU45"
PLAYER_DIZZY_ANIM = "DIZZ"

#: The hurt clips (FL15, §2.13.g): ``OUCH`` when the helmet is lost (rate 34),
#: ``OHNO`` on death (rate 76), in 1/256 pose per tick.
PLAYER_HURT_ANIM = "OUCH"
PLAYER_DEATH_ANIM = "OHNO"

#: Selector row 6 (§2.41.f): the hero in the water state ``0x200``.
PLAYER_WATER_ANIM = "DROW"

#: The hero's spin attack clip (FL15b, §2.14.c): 8 poses, rate forced to 128.
PLAYER_SPIN_ANIM = "SPIN"

#: The helmet-throw clips (FL15c, §2.14.d): ``THR1`` standing/airborne, ``THR2``
#: ducking, ``THR3`` climbing (unreachable in L1).
PLAYER_THROW_ANIM = "THR1"
PLAYER_THROW_DUCK_ANIM = "THR2"
PLAYER_THROW_CLIMB_ANIM = "THR3"

#: The rope clips (FL17, §2.15.c, selector row 13): ``CLIM`` climbing (16 poses, played
#: forward going up, backward going down), ``CLI2`` the 13-tick start of a climb,
#: ``CLI3`` the hang loop, ``CLI4`` the 12-tick settle after a grab or a stop.
PLAYER_CLIMB_ANIM = "CLIM"
PLAYER_CLIMB_START_ANIM = "CLI2"
PLAYER_CLIMB_HANG_ANIM = "CLI3"
PLAYER_CLIMB_SETTLE_ANIM = "CLI4"

#: The weapon wheel's hero clip (S0-18, §2.43.b row 2 / §2.43.e): 30 poses of 2-3 layers.  Like
#: :data:`PLAYER_PUSH_ANIM` it is not in :data:`PLAYER_CLIP_TAGS`; :func:`load_level` loads it.
PLAYER_WHEEL_ANIM = "WAHL"

#: The hero's ``Bridge`` crossing clips (LV-13, §2.57.d, selector row 36); loaded beside the table.
PLAYER_DOOR_ANIMS = ("IN", "OUT")

#: Selection 4's hero clip (S0-20, §2.45.d, selector row 5): 6 poses of 2-4 layers, rate 64.
#: Per pose like ``WAHL`` (every layer through its own chunk's palette slot); loaded beside the
#: table by :func:`load_level`.
PLAYER_BUI1_ANIM = "BUI1"

#: Selection 0's nine ``HEL*`` clips of the ``Hero`` record (LV-21, §2.60.c/h): the hero's
#: ``HEL0``/``HEL1``/``HEL4``/``HEL5``/``HEL8`` and the hook's own ``HEL2``/``HEL3``/``HEL6``/
#: ``HEL7`` (link = pose 1, head = pose 0).  Per pose, every layer through its chunk's slot.
PLAYER_HOOK_ANIMS = (
    "HEL0", "HEL1", "HEL2", "HEL3", "HEL4", "HEL5", "HEL6", "HEL7", "HEL8",
)  # fmt: skip

#: Clips looked up **per pose** (one entry per ``0x80``-closed keyframe run, in play order,
#: FL94 §2.46.e) instead of one sprite per distinct ``step``: ``CLI3`` is 32 poses on 7 steps,
#: ``CLI4`` plays 3, 2, 1.  The other flattened clips (``STA1``, ``STA2``, ``THR1``-
#: ``THR3``, ``OHNO``) have no pose list in §2.46 and stay on the per-step table [H].  ``WAHL``
#: (S0-18, §2.43.e) is per pose too: 30 poses, body + helmet overlay (+ a type-49 layer).
RUN_POSE_CLIPS = (
    PLAYER_CLIMB_HANG_ANIM,
    PLAYER_CLIMB_SETTLE_ANIM,
    PLAYER_WHEEL_ANIM,
    PLAYER_BUI1_ANIM,
    *PLAYER_HOOK_ANIMS,
)

#: The hero's pad-rise clip (FL18, §2.15.g, selector row 15): 21 poses, rate 186.
PLAYER_PAD_RISE_ANIM = "JPAD"

#: The ledge teeter (FL56, §2.33, selector row 27).
PLAYER_EDGE_ANIM = "EDGE"

#: The tree-push clip (FL97, §2.46.d, selector row 25): 14 poses, rate 64.  Not in
#: :data:`PLAYER_CLIP_TAGS` (that tuple fixes the slice report's clip counts); it is
#: loaded beside the table by :func:`load_level`.
PLAYER_PUSH_ANIM = "PUSH"

#: The clip tags the player's table carries, in table order (the report prints
#: clips in this order): the ground clips (including ``DUCK``), the landing clip
#: and the four air clips (``docs/file-formats.md`` §2.6.2 a).  The table is
#: **keyed by tag** (see :func:`load_clip_table`), so a later slice adds a clip
#: by naming it here — ``STA2`` (AN6) needs no new loader.
PLAYER_CLIP_TAGS = (
    PLAYER_STAND_ANIM,
    PLAYER_IDLE_ANIM,
    PLAYER_WALK_ANIM,
    PLAYER_RUN_ANIM,
    PLAYER_DUCK_ANIM,
    PLAYER_LAND_ANIM,
    PLAYER_JUMP_ANIM,
    PLAYER_JUMP_MOVING_ANIM,
    PLAYER_FASTFALL_ANIM,
    PLAYER_FASTFALL_MOVING_ANIM,
    PLAYER_HURT_ANIM,
    PLAYER_DEATH_ANIM,
    PLAYER_SPIN_ANIM,
    PLAYER_THROW_ANIM,
    PLAYER_THROW_DUCK_ANIM,
    PLAYER_THROW_CLIMB_ANIM,
    PLAYER_CLIMB_ANIM,
    PLAYER_CLIMB_START_ANIM,
    PLAYER_CLIMB_HANG_ANIM,
    PLAYER_CLIMB_SETTLE_ANIM,
    PLAYER_PAD_RISE_ANIM,
    PLAYER_TUMB_ANIM,
    PLAYER_STEEP_RUN_ANIM,
    PLAYER_DIZZY_ANIM,
    PLAYER_EDGE_ANIM,
)


def load_clip_table(
    main_world_path: str | Path,
    *,
    clip_tags: Sequence[str] = PLAYER_CLIP_TAGS,
) -> dict[str, tuple[anim_clip.BodyPose, ...]]:
    """Resolve each requested clip tag to its whole-body poses, in play order.

    The result is the engine's **clip table** — ``{tag: (pose, ...)}`` — keyed by
    the animation tag as :func:`lomax_modern.anim_nmy.anim_tag_name` decodes it, so
    nothing here knows a clip by identity: ``Hero``'s ``STA1`` and ``RUN`` today,
    and any tag a caller names (or a later slice adds) without touching this
    function.  Each pose is the step's **whole-body** sprite decoded to palette
    indices (:func:`lomax_modern.anim_clip.resolve_body_poses`); the contact pose
    (sprite byte ``169``, in no ``.WLD`` bank) and step 0 are dropped, as there.

    Poses are ordered for playback: the pose named by the clip's **first keyframe**
    comes first (see :func:`_play_order`), so pose index 0 means "what the clip
    starts on" for every tag.  ``STA1``'s standing frame is exactly that pose, so
    :func:`load_player_sprite` and the table cannot disagree.

    A tag the file does not carry is *absent* from the table, and a file that is
    missing or does not parse yields ``{}`` — never an exception: the renderer
    falls back, so a synthetic world still renders.
    """
    source = Path(main_world_path)
    if not source.is_file():
        return {}
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return {}
    table: dict[str, tuple[anim_clip.BodyPose, ...]] = {}
    for tag in clip_tags:
        if tag in RUN_POSE_CLIPS:
            runs = anim_clip.resolve_run_poses(
                world, record_name=PLAYER_NMY_NAME, clip_tag=tag
            )
            if runs:
                table[tag] = tuple(run.body for run in runs)
                continue
        poses = anim_clip.resolve_body_poses(
            world, record_name=PLAYER_NMY_NAME, clip_tag=tag
        )
        if poses:
            table[tag] = _play_order(world, tag, poses)
    return table


def load_overlay_table(
    main_world_path: str | Path,
    clips: dict[str, tuple[anim_clip.BodyPose, ...]],
) -> dict[str, tuple[tuple[anim_clip.OverlayLayer, ...], ...]]:
    """The worn-helmet layers of ``clips``, pose for pose (§2.28.c).

    Entry ``i`` of a tag belongs to ``clips[tag][i]`` (the layers of that body
    pose's own keyframe run, :func:`lomax_modern.anim_clip.resolve_overlay_layers`),
    ``()`` if it has none; a tag with no overlay at all is absent.  A missing or
    unparsable file yields ``{}``, as :func:`load_clip_table` does.
    """
    source = Path(main_world_path)
    if not source.is_file():
        return {}
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return {}
    table: dict[str, tuple[tuple[anim_clip.OverlayLayer, ...], ...]] = {}
    for tag, poses in clips.items():
        runs = _run_poses(world, tag, poses)
        if runs:
            if any(run.helmet for run in runs):
                table[tag] = tuple(run.helmet for run in runs)
            continue
        layers = anim_clip.resolve_overlay_layers(
            world, record_name=PLAYER_NMY_NAME, clip_tag=tag
        )
        per_pose = tuple(layers.get(pose.step, ()) for pose in poses)
        if any(per_pose):
            table[tag] = per_pose
    return table


def _run_poses(
    world: wld.World, tag: str, poses: tuple[anim_clip.BodyPose, ...]
) -> tuple[anim_clip.RunPose, ...]:
    """The per-pose runs of a :data:`RUN_POSE_CLIPS` tag whose table is per-pose, else ``()``."""
    if tag not in RUN_POSE_CLIPS:
        return ()
    runs = anim_clip.resolve_run_poses(world, record_name=PLAYER_NMY_NAME, clip_tag=tag)
    return runs if len(runs) == len(poses) else ()


def load_extra_table(
    main_world_path: str | Path,
    clips: dict[str, tuple[anim_clip.BodyPose, ...]],
) -> dict[str, tuple[tuple[anim_clip.OverlayLayer, ...], ...]]:
    """The always-drawn extra (slot 0) layers of the per-pose clips, pose for pose.

    ``CLI3``'s blink (§2.46.e): entry ``i`` of a tag belongs to ``clips[tag][i]``; a tag with no
    extra layer at all is absent.  Missing or unparsable file -> ``{}``.
    """
    source = Path(main_world_path)
    if not source.is_file():
        return {}
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return {}
    table: dict[str, tuple[tuple[anim_clip.OverlayLayer, ...], ...]] = {}
    for tag, poses in clips.items():
        runs = _run_poses(world, tag, poses)
        if any(run.extras for run in runs):
            table[tag] = tuple(run.extras for run in runs)
    return table


def load_overlay_counts(main_world_path: str | Path) -> tuple[int, int, int]:
    """``(N, M, K)`` of the ``helmet overlay:`` line, over **every** ``Hero`` clip.

    N = clips with a worn-helmet layer on some body pose; M = body poses with 2+
    layers; K = the same count under the superseded by-step grouping.  A missing
    or unparsable file yields zeros.
    """
    source = Path(main_world_path)
    if not source.is_file():
        return (0, 0, 0)
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return (0, 0, 0)
    nmy = next((c for c in world.chunks if c.tag == "NMY"), None)
    decoded = decode_nmy(nmy.payload) if nmy is not None else None
    records = decoded[0] if decoded is not None else []
    hero = next((r for r in records if r.name == PLAYER_NMY_NAME), None)
    clips = doubled = was_doubled = 0
    for anim in hero.anims if hero is not None else ():
        tag = anim_tag_name(anim.tag).strip()
        names = {"record_name": PLAYER_NMY_NAME, "clip_tag": tag}
        poses = anim_clip.resolve_body_poses(world, **names)
        layers = anim_clip.resolve_overlay_layers(world, **names)
        by_step = anim_clip.resolve_overlay_layers_by_step(world, **names)
        clips += bool(layers)
        doubled += sum(len(layers.get(p.step, ())) > 1 for p in poses)
        was_doubled += sum(len(by_step.get(p.step, ())) > 1 for p in poses)
    return (clips, doubled, was_doubled)


def helmet_overlay_line(level) -> str:
    """``helmet overlay: clips N, poses with 2+ overlay layers: M (was K)``.

    Empty for a level with no overlays.
    """
    if not level.overlays:
        return ""
    clips, doubled, was_doubled = level.overlay_counts
    return (
        f"helmet overlay: clips {clips}, "
        f"poses with 2+ overlay layers: {doubled} (was {was_doubled})"
    )


def _play_order(
    world: wld.World, clip_tag: str, poses: tuple[anim_clip.BodyPose, ...]
) -> tuple[anim_clip.BodyPose, ...]:
    """Rotate a step-sorted pose tuple so the clip's first keyframe comes first.

    :func:`lomax_modern.anim_clip.resolve_body_poses` returns poses in ``step``
    order and drops ``step`` 0 (the resolver draws nothing there), which loses
    the position the clip starts at.  The pose the clip's **first keyframe** names
    is the one the engine draws for a still player (``STA1``'s standing frame), so
    it is rotated to index 0 and a pose index means the same thing for every tag.
    When the first keyframe's step has no resolvable pose (``RUN``'s step 0) the
    step order is left as it is.
    """
    anim = anim_clip.find_animation(
        world, record_name=PLAYER_NMY_NAME, clip_tag=clip_tag
    )
    if anim is None or not anim.frames:
        return poses
    first_step = anim.frames[0][1]
    start = next((i for i, pose in enumerate(poses) if pose.step == first_step), 0)
    if start == 0:
        return poses
    return poses[start:] + poses[:start]


def load_player_sprite(main_world_path: str | Path) -> AnimPixels | None:
    """Decode the player's standing frame from ``MAIN.WLD``'s global bank.

    The player is the ``NMY`` record named :data:`PLAYER_NMY_NAME`; its standing
    pose is the first pose of the :data:`PLAYER_STAND_ANIM` clip in the table
    :func:`load_clip_table` builds — the clip's first keyframe names that step, so
    the standing sprite is the clip's **whole-body layer** (``STA1``: sprite byte
    27 → ``type_index`` 26, 44×47–49).  The indexed layer is returned — the caller
    applies its own ``HEAD`` palette.

    Returns ``None`` when ``MAIN.WLD`` is absent or does not resolve; the
    renderer then falls back to the player marker, so a synthetic world without
    the global bank still renders.
    """
    poses = load_clip_table(main_world_path, clip_tags=(PLAYER_STAND_ANIM,)).get(
        PLAYER_STAND_ANIM, ()
    )
    return poses[0].pixels if poses else None


#: The eight collision values level 1's playfield uses (``docs/file-formats.md``
#: §2.9.a-d).
L1_COLLISION_VALUES = (0x00, 0xC0, 0xC8, 0xD0, 0xD8, 0xE0, 0xE8, 0xF0)

_SHAPE_NAMES = ("flat", "shallow lower half", "shallow upper half", "steep")


@dataclass(frozen=True)
class CollisionModel:
    """Decode a raw ``MAP`` collision byte (``docs/file-formats.md`` §2.9.a-d).

    Class = the top two bits.  ``0`` is passable.  ``0xC0`` (top bits ``11``) is a
    one-way FLOOR surface [V]: low 3 bits are the material (ignored), bits 4-5
    the shape, bit 3 the mirror.  Every other non-zero byte (wall/ceiling class
    ``0x80``-``0xBF``, or ``0x01``-``0x7F``) stays on the conservative rule
    "solid from all sides" [H].

    Residual [H]: the platform branch of the steep foot (``0x410F63``; the uphill refusal is
    ``state._refuse_steep_entry``, §2.46.c), ``0xC8``'s bit ``0x08``, the 8-16 px collision-vs-art offset (Q52) and the
    ground-follow tolerance choice.
    """

    def kind(self, byte: int) -> str:
        """``"empty"``, ``"floor"`` or ``"solid"`` (the conservative [H] kind)."""
        if byte == 0:
            return "empty"
        if (byte & 0xC0) == 0xC0:
            return "floor"
        return "solid"

    def is_solid(self, byte: int) -> bool:
        """Whether the byte blocks from every side: only the conservative kind."""
        return self.kind(byte) == "solid"

    def one_way(self, byte: int) -> bool:
        """Whether the byte is a one-way floor [V]."""
        return self.kind(byte) == "floor"

    def floor_shape(self, byte: int) -> int:
        return (byte & 0x30) >> 4

    def floor_mirror(self, byte: int) -> bool:
        """The mirror bit; shape 0 never reads it."""
        return self.floor_shape(byte) != 0 and bool(byte & 0x08)

    def floor_kind(self, byte: int) -> int:
        """Slope kind for the landing vy gate: flat 0, shallow 1, steep 2."""
        return (0, 1, 1, 2)[self.floor_shape(byte)]

    def floor_offset(self, byte: int, xi: int) -> int:
        """Surface y inside the cell (0 = top, 16 = bottom) at ``xi = feet_x & 15``."""
        shape = self.floor_shape(byte)
        if shape == 0:
            return CELL_PX
        mirror = self.floor_mirror(byte)
        if shape == 3:
            return 15 - xi if mirror else xi
        half = xi >> 1
        if shape == 1:
            return 8 + (7 - half if mirror else half)
        return 7 - half if mirror else half

    def describe(self, byte: int) -> str:
        """A one-line class + grade label for the byte."""
        kind = self.kind(byte)
        if kind == "empty":
            return f"{byte:#04x}: empty, passable [V]"
        if kind == "solid":
            return f"{byte:#04x}: solid from all sides, conservative [H]"
        shape = self.floor_shape(byte)
        parts = ["floor", _SHAPE_NAMES[shape]]
        if shape:
            parts.append("descends left" if self.floor_mirror(byte) else "descends right")
        parts.append("one-way")
        grade = "[V]"
        if shape == 3:
            grade = "[V] surface, grounded behaviour [H]"
        elif shape == 0 and byte & 0x08:
            grade = "[V] surface, bit 0x08 [H]"
        return f"{byte:#04x}: {', '.join(parts)} {grade}"

    def report(self, extra_values: Iterable[int] = ()) -> str:
        """The multi-line ``collision:`` block."""
        lines = [
            (
                "collision: FL2 classes [V] (top bits 11 = one-way floor, 10 = "
                "wall/ceiling not implemented -> conservative solid [H], other "
                "non-zero -> conservative solid [H])"
            )
        ]
        values = list(L1_COLLISION_VALUES)
        values += sorted(v for v in set(extra_values) if v not in values)
        lines += [f"  {self.describe(v)}" for v in values]
        lines.append(
            "  still [H]: steep (0xF0) grounded behaviour (0x410F63 untraced); "
            "0xC8's bit 0x08; 8-16 px collision-vs-art offset (Q52); "
            "ground-follow tolerance choice"
        )
        return "\n".join(lines)


#: ``GNMY`` placement names that drive a backdrop plane's motion.
BACKDROP_SCROLL_NAMES = ("ScrollMap", "Parallax")


@dataclass(frozen=True)
class ParallaxSprite:
    """A backdrop ``Parallax`` placement resolved to its sprite (§2.11.c).

    ``entry`` is the placement; ``pixels`` the first keyframe of its ``NMY``
    record's ``PARA`` clip (sprite byte 1-based, sub-frame ``step - 1``);
    ``dx``/``dy`` that keyframe's signed draw offsets; ``palette_slot`` the
    ``ANIM`` chunk's ``flags & 0x7FFF`` (``docs/file-formats.md`` §2.11.e).

    ``poses`` is the whole clip, each pose's layers back to front with their own
    slots, at the clip's ``rate``; ``y_offset`` is ``p7`` minus the lift,
    ``sway`` the rotation flag and ``alpha`` the blend byte (0 = opaque), §2.68.g.
    """

    entry: GnmyEntry
    pixels: AnimPixels
    dx: int
    dy: int
    palette_slot: int
    poses: tuple[tuple[HudSprite, ...], ...] = ()
    rate: int = 0
    y_offset: int = 0
    sway: bool = False
    alpha: int = 0


@dataclass(frozen=True)
class BackdropPlane:
    """A non-playfield plane the level table names; ``render_tiles`` draws it.

    ``gnmy`` is every placement of that plane; ``scroll`` the subset named
    ``ScrollMap`` or ``Parallax`` (case-sensitive, as decoded); ``parallax``
    the ``Parallax`` placements whose sprite resolved (the others are not
    drawn).
    """

    plane: int
    gnmy: tuple[GnmyEntry, ...] = ()
    scroll: tuple[GnmyEntry, ...] = ()
    parallax: tuple[ParallaxSprite, ...] = ()


#: Idle clip per ``NMY`` name prefix (first four bytes, like
#: :data:`lomax_modern.anim_nmy.PLACEMENT_ROLES`); ``docs/file-formats.md``
#: §2.12.b "Idle clip" column.  A tuple of several tags is chosen by placement
#: index parity (``Bees``: the original reads a random bit, ``0x4270B2`` -> [H]).
PLACEMENT_IDLE_CLIPS: dict[str, tuple[str, ...]] = {
    "Bees": ("EINS", "DREI"),
    "Henc": ("STAY",),
    "Rope": ("ROPE",),
    "Jump": ("PAD",),
    "Pole": ("POLE",),  # §2.59.b: scenery, a static draw (no entity, no collision)
    "Mone": ("HANG",),
    "Exit": ("EXIT",),
    "Revi": ("EINS",),
    "Loro": ("HAT",),  # the four STAR satellites are not drawn [H]
    "Thie": ("STAY",),
    "Mega": ("MAIN",),  # S0-05, §2.39.g: the static pose; the live platform replaces it
    "Loos": ("TREE",),  # S0-07, §2.40.d: the static pose; the live tree replaces it
    "Fall": ("TREE",),  # S0-07, §2.40.e: always TREE; the live tree replaces it
    "Sees": ("TREE",),  # S0-08, §2.40.f: the static pose; the live seesaw replaces it
    "Brid": ("EINS",),  # LV-13, §2.57.d: the post pair; the footbridge is drawn by zoomrender
    "Spik": ("OUCH",),  # LV-08, §2.56.c: a spike strip is its one static clip (never animated)
}

#: Names not drawn as a sprite at their placement, with the reason (§2.12.b).
PLACEMENT_HIDDEN: dict[str, str] = {
    "Gene": "invisible spawn trigger [V]",
    "Musi": "music cue [V]",
    "Ufos": "ambient spawner, its children are not placements [V]",
    "Star": "hero entry point; its Trapdoor record (MAIN) is drawn by the entry sequence "
    "(FL30, §2.20) from tick 136 [V]",
    "Fini": "the lift's open trapdoor is drawn by engine.finish (S0-10, §2.38.e) [V]",
    "Time": "the clock is drawn in screen space by engine.timer (BON-B3a, §2.67.d) [V]",
    "Flas": "the twinkle is drawn by engine.flash (BON-B3c, §2.68.b) [V]",
    "Geld": "inert placement (flag 0x2000), never made; the landing coins are "
    "engine.landingcoins (BON-B3c, §2.68.c) [V]",
    "Wate": "the water layers are drawn by engine.water (S0-10b, §2.41.g) [V]",
    "Viss": "the swimming platform is drawn by engine.vissekop (S0-11, §2.41.i) [V]",
    "Ball": "the spawner is invisible; its balloon, bomb and explosion are drawn by engine.ballon (S0-13, §2.42) [V]",
    "Para": "drawn by engine layer (S0-13, §2.42.g)",
    "Kipp": "the tilting rock is drawn by engine.kippfelsen (LV-04, §2.54.c) [V]",
    "Blow": "the hazard is drawn by engine.blowfish (LV-06, §2.55.e) [V]",
    "Boot": "the sinking platform is drawn by engine.boot (LV-06, §2.55.c) [V]",
    "Tonn": "the rolling barrel is drawn by engine.tonnetje (LV-06, §2.55.d) [V]",
    "Magi": "the cannon is drawn by engine.magicbox (LV-23, §2.61.b) [V]",
    "Bubb": "the spawner draws nothing; its bubbles are drawn by engine.risingbubble (LV-24, §2.61.e) [V]",
    "Swin": "the swinging log and its vines are drawn by engine.swing (LV-08, §2.56.d) [V]",
    "Flow": "the bending stalk and its head are drawn by engine.flower (LV-09, §2.56.e) [V]",
    "Barr": "the walking barrel is drawn by engine.barrel (LV-14a, §2.57.c) [V]",
    "Boul": "the warning sign and the rocks are drawn by engine.boulders (LV-14b, §2.57.e) [V]",
    "Airs": "the Airship is drawn by engine.airship (LV-31, §2.63) [V]",
    "Lock": "the vertical camera lock draws nothing; engine.finale (LV-30, §2.62.b) [V]",
    "Forc": "the autoscroll draws nothing; engine.finale (LV-30, §2.62.c) [V]",
    "Pinb": "inert placement (flag 0x2000); the swing is engine.finale.Swing, never made in 5.1 (LV-30, §2.62.d, §2.63.d) [V]",
    "EndS": "inert placement (flag 0x2000); the Airship makes the spikes by name (LV-30, §2.62.e) [V]",
    "Obst": "inert placement (flag 0x2000); the Airship makes the obstacle by name (LV-30, §2.62.e) [V]",
    "Turm": "the two 3-D towers and their walkway are drawn by engine.tower (§2.54.l) [V]",
    "Tumb": "the falling 3-D tower is drawn by engine.tower (§2.54.l) [V]",
    "Cloc": "the 3-D clock tower is drawn by engine.clock (§2.54.l, §2.58.f) [V]",
    "Zoom": "three words stored and never read: a census role, no effect (LV-16, §2.58.e) [V]",
    "Scro": "the backdrop scroll: nothing to build on a playfield plane, it follows the hero's plane elsewhere (LV-16, §2.58.a, d) [V]",
}

#: ``Foreground`` (§2.42.f): name prefix whose record's FIRST clip, pose 0, is drawn at the
#: placement (depth 147, no behaviour); a record without a clip draws nothing (hidden, flag 0x4).
FOREGROUND_PREFIX = "Fore"
FOREGROUND_NO_CLIP_REASON = "its record has no clip: nothing is drawn (§2.42.f) [V]"

#: Placement flag of an object spawned by a ``Generator`` (``Pots``' ``0x2000``
#: attaches ``ROCK``; the ``Henchlemming`` at (1018, 320) carries it) [M].
GENERATOR_SPAWNED_FLAG = 0x2000
GENERATOR_SPAWNED_REASON = "does not exist until its Generator fires [M]"
#: ``Henchlemming`` is mirrored when ``x & 0x10`` (``0x42DDA8``) [V].
MIRROR_X_BIT = 0x10
#: ``Rope`` stacks keyframe 0 ``p1`` times, ``y`` stepping by 32; the tip (keyframe 1)
#: is drawn after ``y -= 0x20`` (``0x42A280``) [V].
ROPE_STEP_PX = 32


@dataclass(frozen=True)
class PlacedSprite:
    """One placement layer resolved to pixels, ready to blit (load time).

    ``x``/``y`` is the layer's top-left in level pixels (``origin + (dx, dy)``,
    mirrored about the origin column when the placement is mirrored);
    ``indices`` are palette indices, already flipped, index 0 transparent.
    ``palette_slot`` is the layer's ``ANIM`` chunk ``flags & 0x7FFF`` (§2.11.e [V]);
    ``None`` = the sprite palette (slot 0).
    """

    entry: GnmyEntry
    x: int
    y: int
    width: int
    height: int
    indices: tuple[int, ...]
    palette_slot: int | None = None
    #: S0-07: the layer is turned by ``rot`` (1/1024 turn, positive = counter-clockwise on
    #: screen [H]) about ``pivot`` (level pixels); 0 = the plain blit.
    rot: int = 0
    pivot: tuple[int, int] = (0, 0)


@dataclass(frozen=True)
class PlacementSpriteReport:
    """How the playfield's placements split into drawn / hidden / missing."""

    total: int
    drawn: int
    #: ``(name, count, reason)`` per distinct hidden name, first-seen order.
    hidden: tuple[tuple[str, int, str], ...]
    #: Placements neither drawn nor hidden by design (drawn as markers).
    missing: tuple[GnmyEntry, ...]

    @property
    def hidden_count(self) -> int:
        return sum(count for _name, count, _reason in self.hidden)

    def format(self) -> str:
        lines = [
            (
                f"sprites: {self.drawn}/{self.total} drawn, "
                f"{self.hidden_count} hidden by design, {len(self.missing)} missing"
            )
        ]
        lines += [f"  hidden: {n} x{c} — {r}" for n, c, r in self.hidden]
        return "\n".join(lines)


def _keyframe_layer(sprites, kf):
    """``(dx, dy, pixels)`` of one keyframe, or ``None`` if it does not resolve."""
    sprite, step, w2, w3, _flags = kf
    chunk = anim_clip.sprite_for(sprites, sprite)
    sub = anim_clip.frame_for_step(step, chunk.frame_count) if chunk else None
    if chunk is None or sub is None:
        return None
    pixels = decode_anim_pixels(chunk, sub)
    if pixels is None:
        return None
    return _signed16(w2), _signed16(w3), pixels


def _flagged_layer(layer, kf):
    """``layer`` with its pixels mirrored in place by the keyframe's ``0x08``/``0x10`` flags
    (dx/dy/size unchanged); an unflagged layer is returned as is."""
    if not kf[4] & 0x18:
        return layer
    dx, dy, px = layer
    return dx, dy, AnimPixels(px.width, px.height, _mirror_in_place(px, kf[4]))


def _keyframe_slot(sprites, kf) -> int:
    """The palette slot a keyframe's sprite is drawn through: its ``ANIM`` chunk's
    ``flags & 0x7FFF`` (§2.11.e [V]); out of range or unresolved -> the sprite slot."""
    chunk = anim_clip.sprite_for(sprites, kf[0])
    slot = chunk.flags & 0x7FFF if chunk is not None else art.SPRITE_PALETTE_SLOT
    return slot if slot < art.PALETTE_SLOT_COUNT else art.SPRITE_PALETTE_SLOT


def _pose_groups(frames) -> list[list]:
    """Keyframes split into poses (:func:`lomax_modern.anim_clip.pose_runs`)."""
    return anim_clip.pose_runs(frames)


def _records_for(world: wld.World) -> list:
    """The ``NMY`` record list, in file order (``GnmyEntry.type_index`` indexes it)."""
    nmy = next((c for c in world.chunks if c.tag == "NMY"), None)
    decoded = world.once("nmy", lambda: decode_nmy(nmy.payload)) if nmy is not None else None
    return list(decoded[0]) if decoded else []


def _record_of(records: Sequence, entry: GnmyEntry):
    """The ``NMY`` record a placement points at: ``records[entry.type_index]`` when in
    range and named like the entry, else the first record of that name, else ``None``.
    Several records share a name (``Parallax`` x8, ``Ufos`` x2), so the name alone is
    ambiguous."""
    if 0 <= entry.type_index < len(records) and records[entry.type_index].name == entry.name:
        return records[entry.type_index]
    return next((r for r in records if r.name == entry.name), None)


def _placement_layers(entry: GnmyEntry, anim, sprites):
    """The ``(dx, dy, pixels, y_offset, slot)`` layers one placement draws, or ``None``.
    Non-rope pose-0 layers honour the keyframe mirror flags in place."""
    frames = anim.frames
    if not frames:
        return None
    if entry.name[:4] == "Rope":
        # [V] One layer per keyframe drawn (kf 0 repeated p1 times, then kf 1),
        # not a whole pose each; kf 1 is drawn after ``y -= 0x20``, so it sits at
        # +32 * (p1 - 1) (``0x42A280``).
        p1 = entry.params[0] if entry.params else 0
        first = _keyframe_layer(sprites, frames[0])
        if first is None:
            return None
        slot = _keyframe_slot(sprites, frames[0])
        out = [(*first, ROPE_STEP_PX * i, slot) for i in range(p1)]
        if len(frames) > 1:
            last = _keyframe_layer(sprites, frames[1])
            if last is None:
                return None
            tip_slot = _keyframe_slot(sprites, frames[1])
            out.append((*last, ROPE_STEP_PX * (p1 - 1), tip_slot))
        return out
    # Pose 0 is the first run of keyframes closed by a ``0x80`` flag (``anim_clip.pose_runs``);
    # step numbers repeat across poses, so "same step as the first keyframe" is not a pose.
    pose0 = _pose_groups(frames)[0]
    layers = []
    for kf in pose0:
        layer = _keyframe_layer(sprites, kf)
        if layer is None:
            return None
        layers.append((*_flagged_layer(layer, kf), 0, _keyframe_slot(sprites, kf)))
    return anim_clip.paint_order(layers)


def resolve_placed_sprites(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> tuple[tuple[PlacedSprite, ...], PlacementSpriteReport]:
    """Resolve every placement to its idle-clip sprite layers, once, at load.

    Idle clips, hidden-by-design names and the Generator-spawned rule come from
    :data:`PLACEMENT_IDLE_CLIPS` / :data:`PLACEMENT_HIDDEN`; a name in neither,
    or one whose record, clip or sprite does not resolve, is *missing* (never
    invented).  Sprites come from the world's own ``ANIM`` bank.
    """
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)

    placed: list[PlacedSprite] = []
    hidden: dict[str, list] = {}
    missing: list[GnmyEntry] = []
    drawn = 0
    for index, entry in enumerate(entries):
        prefix = (entry.name or "")[:4]
        spawned = prefix == "Pots" or (
            prefix in ("Henc", "Mega", "Loos") and entry.flags & GENERATOR_SPAWNED_FLAG
        )
        reason = GENERATOR_SPAWNED_REASON if spawned else PLACEMENT_HIDDEN.get(prefix)
        if reason is not None:
            hidden.setdefault(entry.name, [0, reason])[0] += 1
            continue
        tags = PLACEMENT_IDLE_CLIPS.get(prefix)
        if prefix == FOREGROUND_PREFIX:
            record = _record_of(records, entry)
            if record is not None and not record.anims:
                hidden.setdefault(entry.name, [0, FOREGROUND_NO_CLIP_REASON])[0] += 1
                continue
            tags = (anim_tag_name(record.anims[0].tag).strip(),) if record else None
        else:
            record = _record_of(records, entry) if tags else None
        if record is None:
            missing.append(entry)
            continue
        tag = tags[index % len(tags)]
        anim = next((a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None)
        layers = _placement_layers(entry, anim, sprites) if anim else None
        if not layers:
            missing.append(entry)
            continue
        mirrored = prefix == "Henc" and bool(entry.x & MIRROR_X_BIT)
        for dx, dy, pixels, y_off, slot in layers:
            if mirrored:
                dx = 1 - pixels.width - dx
                pixels = anim_clip.mirrored(pixels)
            placed.append(
                PlacedSprite(
                    entry,
                    entry.x + dx,
                    entry.y + dy + y_off,
                    pixels.width,
                    pixels.height,
                    tuple(pixels.indices),
                    slot,
                )
            )
        drawn += 1
    report = PlacementSpriteReport(
        total=len(entries),
        drawn=drawn,
        hidden=tuple((n, c, r) for n, (c, r) in hidden.items()),
        missing=tuple(missing),
    )
    return tuple(placed), report


@dataclass(frozen=True)
class MegaLayer:
    """One layer of a ``Mega`` pose: top-left offset from the entity origin (0, 0), the
    pixels (palette indices, 0 transparent) and **its own chunk's** palette slot."""

    dx: int
    dy: int
    width: int
    height: int
    indices: tuple[int, ...]
    palette_slot: int


@dataclass(frozen=True)
class MegaArt:
    """What a ``Mega`` placement draws and claims with (§2.39.g, resolved at load).

    ``box`` is ``MAIN``'s clip box (left, top, right, bottom); ``main`` / ``part`` are all
    layers of pose 0 of ``MAIN`` / ``PART`` (base layer first); ``part`` is ``()`` when the
    record has no ``PART`` clip.  ``w_a`` is the record's ``W_A`` word (wobble/flag rules).
    """

    box: tuple[int, int, int, int]
    main: tuple[MegaLayer, ...]
    part: tuple[MegaLayer, ...]
    w_a: int


@dataclass(frozen=True)
class TreeArt:
    """What a ``Loose`` / ``Falling`` tree placement claims and draws with (§2.40.b).

    ``boxes`` maps a clip tag (``TREE``; also ``LINK`` / ``RECH`` for the Falling tree) to its
    clip box (left, top, right, bottom); ``layers`` is every layer of pose 0 of ``TREE``
    (base layer first).  Resolved at load by the real-data resolver (S0-07 Part B).
    """

    boxes: dict[str, tuple[int, int, int, int]]
    layers: tuple[MegaLayer, ...]


def _mega_layers(anim, sprites) -> tuple[MegaLayer, ...] | None:
    """All layers of pose 0 of ``anim``, each with its own slot; ``None`` if one is missing.
    Keyframe mirror flags ``0x08``/``0x10`` are honoured in place."""
    if anim is None or not anim.frames:
        return None
    kfs = _pose_groups(anim.frames)[0]
    layers = []
    for kf in kfs:
        layer = _keyframe_layer(sprites, kf)
        if layer is None:
            return None
        layers.append((*_flagged_layer(layer, kf), _keyframe_slot(sprites, kf)))
    return tuple(
        MegaLayer(dx, dy, px.width, px.height, tuple(px.indices), slot)
        for dx, dy, px, slot in anim_clip.paint_order(layers)
    )


def resolve_mega_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, MegaArt]:
    """Per ``Mega`` placement index: the :class:`MegaArt` (S0-05).

    A placement whose record, ``MAIN`` clip, ``MAIN`` box or ``MAIN`` pixels do not resolve
    is left out (the platform is not created, nothing is invented); a missing or unresolved
    ``PART`` only means no column.
    """
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, MegaArt] = {}
    for index, entry in enumerate(entries):
        if (entry.name or "")[:4] != "Mega":
            continue
        record = _record_of(records, entry)
        if record is None:
            continue

        def clip(tag: str, record=record):
            return next(
                (a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None
            )

        main_anim = clip("MAIN")
        main = _mega_layers(main_anim, sprites)
        if main is None or main_anim is None:
            continue
        part = _mega_layers(clip("PART"), sprites) or ()
        out[index] = MegaArt(main_anim.box, main, part, record.flags)  # flags = W_A
    return out


#: Clip tags a tree placement claims with (§2.40.b); the Loose tree has only ``TREE``.
TREE_CLIPS = {
    "loose_tree": ("TREE",),
    "falling_tree": ("TREE", "LINK", "RECH"),
    "seesaw_tree": ("TREE",),  # S0-08, §2.40.b
}


def resolve_tree_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, TreeArt]:
    """Per ``Loose tree`` / ``Falling tree`` placement index: the :class:`TreeArt` (S0-07).

    The boxes of the record's clips (``TREE``; the Falling tree also ``LINK`` and ``RECH``)
    and every layer of pose 0 of ``TREE``, each through its own palette slot.  A placement
    whose record, a needed clip, or the ``TREE`` pixels do not resolve is left out (nothing
    is invented; its static sprite stays and the family does not create it).
    """
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, TreeArt] = {}
    for index, entry in enumerate(entries):
        tags = TREE_CLIPS.get(placement_role(entry.name))
        if tags is None:
            continue
        record = _record_of(records, entry)
        if record is None:
            continue
        anims = {
            tag: next(
                (a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None
            )
            for tag in tags
        }
        if any(a is None for a in anims.values()):
            continue
        layers = _mega_layers(anims["TREE"], sprites)
        if not layers:
            continue
        out[index] = TreeArt({tag: a.box for tag, a in anims.items()}, layers)
    return out


#: The ``Water`` record's clips (§2.41.b) the engine draws.
WATER_CLIPS = ("WAV1", "WAV2", "WAV3", "BACK", "SPL2", "SPLA", "BUBL", "SPL3", "SPL4")


@dataclass(frozen=True)
class KippArt:
    """What a ``Kippfelsen`` placement claims and draws with (§2.54.b, LV-04).

    ``boxes`` / ``layers`` are keyed by the clip tags ``ROT1`` and ``ROT2`` (read from the
    placement's own record at load); ``layers`` is every layer of the clip's single pose, each
    through its own palette slot and mirror flag.
    """

    boxes: dict[str, tuple[int, int, int, int]]
    layers: dict[str, tuple[MegaLayer, ...]]


KIPP_CLIPS = ("ROT1", "ROT2")


def resolve_kippfelsen_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, KippArt]:
    """Per ``Kippfelsen`` placement index: the :class:`KippArt` (LV-04).

    A placement whose record, either clip or either clip's pixels do not resolve is left out
    (nothing is invented; the family does not create it).
    """
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, KippArt] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "kippfelsen":
            continue
        record = _record_of(records, entry)
        if record is None:
            continue
        anims = {
            tag: next(
                (a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None
            )
            for tag in KIPP_CLIPS
        }
        if any(a is None for a in anims.values()):
            continue
        layers = {tag: _mega_layers(a, sprites) for tag, a in anims.items()}
        if not all(layers.values()):
            continue
        out[index] = KippArt({tag: a.box for tag, a in anims.items()}, layers)
    return out


@dataclass(frozen=True)
class BootArt:
    """What a ``Boot`` placement claims and draws with (§2.55.b, LV-06): the ``BOOT`` clip's box
    and the layers of its pose that resolve (a keyframe with no layer is skipped, nothing is
    invented), and the ``KURK`` cork's box and layers (empty = the cork is not drawn)."""

    box: tuple[int, int, int, int]
    layers: tuple[MegaLayer, ...]
    kurk_box: tuple[int, int, int, int] = (-4, -6, 4, 2)
    kurk_layers: tuple[MegaLayer, ...] = ()


def _resolved_layers(anim, sprites) -> tuple[MegaLayer, ...]:
    """:func:`_mega_layers` over the keyframes whose sprite resolves (the others are dropped)."""
    if anim is None:
        return ()
    frames = tuple(kf for kf in anim.frames if _keyframe_layer(sprites, kf) is not None)
    return _mega_layers(replace(anim, frames=frames), sprites) or ()


def resolve_boot_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, BootArt]:
    """Per ``Boot`` placement index: the :class:`BootArt` (LV-06); a placement whose record, clip
    ``BOOT`` or all of its layers do not resolve is left out."""
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, BootArt] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "boot":
            continue
        record = _record_of(records, entry)
        if record is None:
            continue

        def clip(tag: str, record=record):
            return next(
                (a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None
            )

        boot, kurk = clip("BOOT"), clip("KURK")
        layers = _resolved_layers(boot, sprites)
        if boot is None or not layers:
            continue
        out[index] = BootArt(
            boot.box,
            layers,
            kurk.box if kurk is not None else (-4, -6, 4, 2),
            _resolved_layers(kurk, sprites),
        )
    return out


@dataclass(frozen=True)
class TonnArt:
    """What a ``Tonnetje`` placement claims and draws with (§2.55.b, LV-06): the ``TON `` clip's
    box and its one layer (own palette slot, the keyframe's mirror bit baked in)."""

    box: tuple[int, int, int, int]
    layers: tuple[MegaLayer, ...]


def resolve_tonn_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, TonnArt]:
    """Per ``Tonnetje`` placement index: the :class:`TonnArt` (LV-06); a placement whose record,
    clip ``TON `` or layer does not resolve is left out."""
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, TonnArt] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "tonnetje":
            continue
        record = _record_of(records, entry)
        if record is None:
            continue
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == "TON"), None
        )
        layers = _mega_layers(anim, sprites)
        if anim is None or not layers:
            continue
        out[index] = TonnArt(anim.box, layers)
    return out


def resolve_magic_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, TonnArt]:
    """Per ``Magic box`` placement index: the ``BOX `` clip's box and layers (LV-23, §2.61.b); the
    :class:`TonnArt` shape (one clip, each layer through its own slot).  A placement whose
    record, clip or layers do not resolve is left out (the box still works, nothing is drawn)."""
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, TonnArt] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "magicbox":
            continue
        record = _record_of(records, entry)
        if record is None:
            continue
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == "BOX"), None
        )
        layers = _mega_layers(anim, sprites)
        if anim is None or not layers:
            continue
        out[index] = TonnArt(anim.box, layers)
    return out


@dataclass(frozen=True)
class SwingArt:
    """What a ``Swing`` placement claims and draws with (§2.56.b, LV-08), all read from the
    placement's own record at load: the ``TREE`` clip's box and layers (the head), the ``RING``
    keyframe 0 and the ``BLAD`` keyframes 0 and 1 (empty / ``None`` when one does not resolve:
    the vines are then not drawn, the platform still works), and the record's ``K``
    (placement parameter count, ``(W_A >> 4) & 0xF``)."""

    box: tuple[int, int, int, int]
    head: tuple[MegaLayer, ...]
    ring: MegaLayer | None
    leaves: tuple[MegaLayer, ...]
    k: int


def _frame_megalayer(sprites, kf) -> MegaLayer | None:
    """One keyframe as a :class:`MegaLayer` (own slot, mirror bits honoured), or ``None``."""
    layer = _keyframe_layer(sprites, kf)
    if layer is None:
        return None
    dx, dy, px = _flagged_layer(layer, kf)
    return MegaLayer(dx, dy, px.width, px.height, tuple(px.indices), _keyframe_slot(sprites, kf))


def resolve_swing_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, SwingArt]:
    """Per ``Swing`` placement index: the :class:`SwingArt` (LV-08); a placement whose record,
    ``TREE`` clip or head layers do not resolve is left out (nothing is invented)."""
    return _resolve_vine_art(world, entries, "swing", "TREE")


def resolve_flower_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, SwingArt]:
    """Per ``Flower`` placement index: the :class:`SwingArt` of its ``STAY`` clip (LV-09, §2.56.b);
    the ``RING`` and ``BLAD`` clips are the ``Swing``'s."""
    return _resolve_vine_art(world, entries, "flower", "STAY")


def _resolve_vine_art(
    world: wld.World, entries: Sequence[GnmyEntry], role: str, head_tag: str
) -> dict[int, SwingArt]:
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, SwingArt] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != role:
            continue
        record = _record_of(records, entry)
        if record is None:
            continue

        def clip(tag: str, record=record):
            return next(
                (a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None
            )

        tree = clip(head_tag)
        head = _mega_layers(tree, sprites)
        if tree is None or not head:
            continue
        ring_anim, blad_anim = clip("RING"), clip("BLAD")
        ring = (
            _frame_megalayer(sprites, ring_anim.frames[0])
            if ring_anim is not None and ring_anim.frames
            else None
        )
        leaves = tuple(
            _frame_megalayer(sprites, kf)
            for kf in (blad_anim.frames[:2] if blad_anim is not None else ())
        )
        if len(leaves) != 2 or any(lay is None for lay in leaves):
            leaves = ()
        out[index] = SwingArt(tree.box, head, ring, leaves, (record.flags >> 4) & 0xF)  # type: ignore[arg-type]
    return out


def resolve_spikes_boxes(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, tuple[int, int, int, int]]:
    """Per ``Spikes`` placement index: the first clip's (``OUCH``) box, the hurt box (§2.56.c);
    a placement whose record or clip does not resolve has no hurt box."""
    records = _records_for(world)
    out: dict[int, tuple[int, int, int, int]] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "spikes":
            continue
        record = _record_of(records, entry)
        if record is None or not record.anims:
            continue
        out[index] = tuple(record.anims[0].box)  # type: ignore[assignment]
    return out


def resolve_bubble_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, FishArt]:
    """Per ``Bubble`` placement index: its ``EINS`` clip (the rising bubble's art, LV-24,
    §2.61.e) in the :class:`FishArt` shape; unresolved = the bubbles still work, nothing drawn."""
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, FishArt] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "risingbubble":
            continue
        record = _record_of(records, entry)
        if record is None:
            continue
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == "EINS"), None
        )
        clip = _sprite_clip(
            anim, sprites, per_keyframe=False, slot=True, bake_mirror=True
        )
        if anim is None or clip is None or not clip.poses:
            continue
        out[index] = FishArt(anim.box, clip)
    return out


@dataclass(frozen=True)
class FishArt:
    """What the ``Blowfish`` draws and hurts with (§2.55.b, LV-06): the ``FISH`` clip's box and
    its one pose (each layer through its own palette slot, the keyframe's mirror bit baked in)."""

    box: tuple[int, int, int, int]
    fish: SpriteClip


def resolve_fish_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, FishArt]:
    """Per ``Blowfish`` placement index: the :class:`FishArt`; unresolved = no fish (LV-06)."""
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, FishArt] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "blowfish":
            continue
        record = _record_of(records, entry)
        if record is None:
            continue
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == "FISH"), None
        )
        clip = _sprite_clip(
            anim, sprites, per_keyframe=False, slot=True, bake_mirror=True
        )
        if anim is None or clip is None or not clip.poses:
            continue
        out[index] = FishArt(anim.box, clip)
    return out


def resolve_water_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[str, SpriteClip]:
    """The ``Water`` record's clips by tag (S0-10b); a clip that does not resolve is left out
    (nothing is invented), and a level without a ``Water`` placement has none."""
    entry = next((e for e in entries if placement_role(e.name) == "water"), None)
    if entry is None:
        return {}
    record = _record_of(_records_for(world), entry)
    if record is None:
        return {}
    sprites = anim_clip.sprite_map(world)
    out: dict[str, SpriteClip] = {}
    for tag in WATER_CLIPS:
        anim = next((a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None)
        clip = _sprite_clip(anim, sprites, per_keyframe=False, slot=True)
        if clip is not None:
            out[tag] = clip
    return out


@dataclass(frozen=True)
class VissekopArt:
    """What the ``Vissekop`` draws and claims with (§2.41.i, resolved at load): the ``VIS``
    clip's box, its poses (every layer through its own chunk's slot) and the two children's
    clips (``BUB`` of the fish's own record, ``SPL4`` of the ``Water`` record); a child clip
    that does not resolve is ``None`` (nothing is invented, the child is simply not drawn)."""

    box: tuple[int, int, int, int]
    vis: SpriteClip
    bub: SpriteClip | None = None
    spl4: SpriteClip | None = None


def resolve_vissekop_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> VissekopArt | None:
    """The :class:`VissekopArt` of the level (S0-11), or ``None`` without a ``Vissekop``
    placement or when its ``VIS`` clip, box or pixels do not resolve (no fish is made)."""
    entry = next((e for e in entries if placement_role(e.name) == "vissekop"), None)
    if entry is None:
        return None
    records = _records_for(world)
    record = _record_of(records, entry)
    if record is None:
        return None
    sprites = anim_clip.sprite_map(world)

    def clip(rec, tag: str):
        anim = next((a for a in rec.anims if anim_tag_name(a.tag).strip() == tag), None)
        if anim is not None:  # a step-0 keyframe is an attachment point, not drawn (§2.6.2 d)
            anim = replace(anim, frames=tuple(kf for kf in anim.frames if kf[1] != 0))
        return anim, _sprite_clip(anim, sprites, per_keyframe=False, slot=True)

    vis_anim, vis = clip(record, "VIS")
    if vis is None or vis_anim is None:
        return None
    water = next((e for e in entries if placement_role(e.name) == "water"), None)
    water_record = _record_of(records, water) if water is not None else None
    return VissekopArt(
        vis_anim.box,
        vis,
        clip(record, "BUB")[1],
        clip(water_record, "SPL4")[1] if water_record is not None else None,
    )


@dataclass(frozen=True)
class BallonArt:
    """What the ``Ballon`` draws (§2.42.b, resolved at load): ``ball`` = clip ``BALL`` (its first
    pose has three layers, each through its own chunk's slot), ``bomb`` = ``BOMB``, ``zwei`` =
    ``MAIN`` ``Explosions`` ``ZWEI`` with its box, and the debris clips (``DEB1``/``DEB2``
    alternating, ``TAI1``/``TAI2`` their trails; one pose per art keyframe).  A clip that does
    not resolve is ``None`` (nothing is invented)."""

    ball: SpriteClip
    bomb: SpriteClip
    zwei: SpriteClip | None = None
    zwei_box: tuple[int, int, int, int] = (-31, -44, 30, 2)
    deb: tuple[SpriteClip | None, SpriteClip | None] = (None, None)
    tai: tuple[SpriteClip | None, SpriteClip | None] = (None, None)


def _explosion_clips(main_world_path: str | Path, tag: str) -> tuple:
    """``(clip, box, (DEB1, DEB2), (TAI1, TAI2))`` of ``MAIN``'s ``Explosions`` record, read from
    the user's ``MAIN.WLD`` at run time; ``None`` for whatever does not resolve."""
    nothing = (None, None, (None, None), (None, None))
    source = Path(main_world_path)
    if not source.is_file():
        return nothing
    try:
        main = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return nothing
    record = _records_by_name(main).get("Explosions")
    if record is None:
        return nothing
    sprites = anim_clip.sprite_map(main)

    def clip(name: str):
        anim = _clip_of(record, name)
        if anim is None:
            return None, None
        # a step-0 keyframe is an event / attachment point, not a layer (§2.6.2 d)
        art = replace(anim, frames=tuple(kf for kf in anim.frames if kf[1] != 0))
        return _sprite_clip(art, sprites, per_keyframe=True, slot=True), anim.box

    explosion, box = clip(tag)
    return (
        explosion,
        box,
        (clip("DEB1")[0], clip("DEB2")[0]),
        (clip("TAI1")[0], clip("TAI2")[0]),
    )


@dataclass(frozen=True)
class BarrelArt:
    """What a ``Barrel`` draws and hurts with (§2.57.b, LV-14a).  ``walk`` / ``wait`` hold every
    layer of a pose in paint order, each through its own chunk's slot with its mirror bits
    baked in; pose i of ``boom`` is piece i.  ``eins`` and ``deb`` are ``MAIN``'s ``Explosions``."""

    walk: SpriteClip
    wait: SpriteClip
    boom: SpriteClip
    walk_box: tuple[int, int, int, int]
    wait_box: tuple[int, int, int, int]
    eins: SpriteClip | None = None
    eins_box: tuple[int, int, int, int] = (-38, -41, 39, 34)
    deb: tuple[SpriteClip | None, SpriteClip | None] = (None, None)


def resolve_barrel_art(
    world: wld.World,
    entries: Sequence[GnmyEntry],
    main_world_path: str | Path,
    shared: dict | None = None,
) -> BarrelArt | None:
    """The :class:`BarrelArt` of the plane, or ``None`` without a ``Barrel`` placement or when one
    of its own three clips does not resolve.  ``shared`` keeps ``MAIN``'s part between planes."""
    entry = next((e for e in entries if placement_role(e.name) == "barrel"), None)
    record = _record_of(_records_for(world), entry) if entry is not None else None
    if record is None:
        return None
    sprites = anim_clip.sprite_map(world)
    walk, wait, boom = (_clip_of(record, tag) for tag in ("WALK", "WAIT", "BOOM"))
    if walk is None or wait is None or boom is None:
        return None
    clips = [
        _sprite_clip(
            anim, sprites, per_keyframe=pieces, slot=True, bake_mirror=True
        )
        for anim, pieces in ((walk, False), (wait, False), (boom, True))
    ]
    if any(clip is None or not clip.poses for clip in clips):
        return None
    shared = {} if shared is None else shared
    if "eins" not in shared:
        shared["eins"] = _explosion_clips(main_world_path, "EINS")
    eins, eins_box, deb, _tai = shared["eins"]
    return BarrelArt(
        *clips, walk.box, wait.box, eins, eins_box or BarrelArt.eins_box, deb
    )


@dataclass(frozen=True)
class ModelArt:
    """A 3-D object (§2.65): its clip's poses as textures and its model lists, both read from the
    user's install at load."""

    textures: tuple[Texture, ...]
    lists: tuple[tuple[Quad, ...], ...]


#: ``role -> (clip, addresses of the model lists)`` of the objects drawn in 3-D [V].
MODELS: dict[str, tuple[str, tuple[int, ...]]] = {
    # 0x4331AB, 0x4331D0, 0x4331EB: the near, middle and far third of the footbridge
    "bridge": ("SURF", (0x4655C8, 0x465710, 0x465858)),
    # §2.54.f: one storey, the battlements, the ledge under them, the walkway between the towers
    "turm": ("SURF", (0x4650A8, 0x465138, 0x4651C8, 0x465258)),
    # §2.54.f: the four blocks, bottom to top
    "tumble": ("SURF", (0x4652E8, 0x465390, 0x465438, 0x4654E0)),
    # 0x43390B-0x43398B: in the order of the draw (the first one sets the bucket)
    "clock": (
        "SURF",
        (0x465960, 0x465A08, 0x465AF0, 0x465BF8, 0x465CA0, 0x465D48, 0x465DF0),
    ),
}


def resolve_model_art(
    role: str, world: wld.World, entries: Sequence[GnmyEntry], head, world_path: Path
) -> ModelArt | None:
    """The :class:`ModelArt` of the plane; ``None`` without such an object, its clip or the lists."""
    from ..exe_tables import ExeLayoutError, read_quad_list

    entry = next((e for e in entries if placement_role(e.name) == role), None)
    record = _record_of(_records_for(world), entry) if entry is not None else None
    exe = _sibling_exe(world_path) if record is not None else None
    if record is None or exe is None:
        return None
    tag, addresses = MODELS[role]
    clip = _sprite_clip(
        _clip_of(record, tag), anim_clip.sprite_map(world), per_keyframe=True, slot=True
    )
    if clip is None:
        return None
    try:
        lists = tuple(read_quad_list(exe, va) for va in addresses)
    except (ExeLayoutError, OSError):
        return None
    textures = []
    for (layer, *_rest) in clip.poses:
        slot = art.SPRITE_PALETTE_SLOT if layer.palette_slot is None else layer.palette_slot
        palette = cached_head_palette565(head, slot)
        table = [-1, *(palette.word(i) for i in range(1, 256))]
        textures.append(
            Texture(layer.width, layer.height, tuple(table[i] for i in layer.indices))
        )
    if any(pose >= len(textures) for quads in lists for pose, _verts in quads):
        return None
    return ModelArt(tuple(textures), lists)


@dataclass(frozen=True)
class BouldersArt:
    """What a ``Boulders`` object draws (§2.57.b, LV-14b): the sign and the three rocks, one layer
    each.  A rock is a point to the game (no box is read); ``rocks`` is ``EINS``, ``ZWEI``, ``DREI``."""

    warn: SpriteClip
    rocks: tuple[SpriteClip, SpriteClip, SpriteClip]


def resolve_boulders_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> BouldersArt | None:
    """The :class:`BouldersArt` of the plane, or ``None`` without a ``Boulders`` placement or when
    one of its four clips does not resolve."""
    entry = next((e for e in entries if placement_role(e.name) == "boulders"), None)
    record = _record_of(_records_for(world), entry) if entry is not None else None
    if record is None:
        return None
    sprites = anim_clip.sprite_map(world)
    clips = []
    for tag in ("WARN", "EINS", "ZWEI", "DREI"):
        anim = _clip_of(record, tag)
        clip = _sprite_clip(anim, sprites, per_keyframe=False, slot=True)
        if clip is None or not clip.poses or not clip.poses[0]:
            return None
        clips.append(clip)
    return BouldersArt(clips[0], (clips[1], clips[2], clips[3]))


def resolve_ballon_art(
    world: wld.World, entries: Sequence[GnmyEntry], main_world_path: str | Path
) -> BallonArt | None:
    """The :class:`BallonArt` of the level (S0-13), or ``None`` without a ``Ballon`` placement
    or when ``BALL``/``BOMB`` do not resolve.  The ``Explosions`` record is read from the user's
    ``MAIN.WLD`` at run time."""
    entry = next((e for e in entries if placement_role(e.name) == "ballon"), None)
    if entry is None:
        return None
    record = _record_of(_records_for(world), entry)
    if record is None:
        return None

    sprites = anim_clip.sprite_map(world)

    def clip(tag: str, *, keep_flags: bool = False):
        anim = _clip_of(record, tag)
        if anim is None:
            return None
        # a step-0 keyframe is an event / attachment point, not a layer (§2.6.2 d)
        anim = replace(anim, frames=tuple(kf for kf in anim.frames if kf[1] != 0))
        return _sprite_clip(
            anim, sprites, per_keyframe=False, slot=True, keep_flags=keep_flags
        )

    ball = clip("BALL", keep_flags=True)
    bomb = clip("BOMB")
    if ball is None or bomb is None:
        return None
    zwei, zwei_box, deb, tai = _explosion_clips(main_world_path, "ZWEI")
    return BallonArt(ball, bomb, zwei, zwei_box or BallonArt.zwei_box, deb, tai)


@dataclass(frozen=True)
class AirshipArt:
    """What the ``Airship`` draws and hurts with (§2.63.b, LV-31).  ``boss`` / ``big`` / ``bomb`` /
    ``tail`` are the Airship record's clips (a step-0 keyframe is an event point, not a layer).
    Every pose's layers are in paint order, back first: the reverse of the stored keyframes, which the
    original prepends to its draw list (§2.6.2 d).  ``boss`` keeps the keyframe flags (``& 7`` = the
    damage layer) and ``vents`` its events ``(slot, dx, dy)``; ``bomb`` pose 0 faces the player, pose 1
    away (a bomb that struck a rock).
    ``obstacle`` / ``spikes`` the by-name records' ``BOOM`` / ``OUCH``; ``eins`` and ``deb`` are
    ``MAIN``'s ``Explosions`` (an ``Obstacle`` that is hit explodes).  A part that does not resolve
    is ``None`` (nothing is invented); ``boss``, ``big``, ``bomb`` and ``tail`` are required."""

    boss: SpriteClip
    big: SpriteClip
    bomb: SpriteClip
    tail: SpriteClip
    bomb_box: tuple[int, int, int, int] = (-10, -23, 10, 5)
    obstacle: SpriteClip | None = None
    obstacle_box: tuple[int, int, int, int] = (-15, -57, 15, 0)
    spikes: SpriteClip | None = None
    spikes_box: tuple[int, int, int, int] = (-19, -19, 17, -1)
    eins: SpriteClip | None = None
    eins_box: tuple[int, int, int, int] = (-38, -41, 39, 34)
    deb: tuple[SpriteClip | None, SpriteClip | None] = (None, None)
    vents: tuple[tuple[int, int, int], ...] = ()


def _split_events(frames: Sequence[tuple]) -> tuple[tuple[tuple, ...], tuple[tuple[int, int, int], ...]]:
    """``(art keyframes, events)`` of a clip: a step-0 keyframe is an event / attachment point, not a
    layer (§2.6.2 d).  An event can carry the ``0x80`` that ends its pose (the ``Airship``'s ``BOMB``),
    so the flag moves to the pose's last art keyframe: dropping it would merge two poses.  ``events``
    are ``(callback slot, dx, dy)``."""
    art: list[tuple] = []
    events: list[tuple[int, int, int]] = []
    for pose in _pose_groups(frames):
        kept = [kf for kf in pose if kf[1] != 0]
        events += [(kf[4] & 7, _signed16(kf[2]), _signed16(kf[3])) for kf in pose if kf[1] == 0]
        if kept:
            kept[-1] = (*kept[-1][:4], kept[-1][4] | 0x80)
            art += kept
    return tuple(art), tuple(events)


def resolve_airship_art(
    world: wld.World,
    entries: Sequence[GnmyEntry],
    main_world_path: str | Path,
    shared: dict | None = None,
) -> AirshipArt | None:
    """The :class:`AirshipArt` of the plane, or ``None`` without an ``Airship`` placement or when
    one of its four clips does not resolve.  ``Obstacle`` / ``EndSpikes`` are records of the same
    world (their placements are inert); ``MAIN``'s part is shared between planes via ``shared``."""
    entry = next((e for e in entries if placement_role(e.name) == "airship"), None)
    record = _record_of(_records_for(world), entry) if entry is not None else None
    if record is None:
        return None
    sprites = anim_clip.sprite_map(world)

    def clip(rec, tag: str | None):
        if rec is None:
            return None, None
        anim = _clip_of(rec, tag) if tag is not None else next(iter(rec.anims), None)
        if anim is None:
            return None, None
        frames, _events = _split_events(anim.frames)
        out = _sprite_clip(
            replace(anim, frames=frames), sprites, per_keyframe=False, slot=True,
            bake_mirror=True, keep_flags=True,
        )  # fmt: skip
        return out, anim.box

    boss, _ = clip(record, "BOSS")
    big, _ = clip(record, "BIG")
    bomb, bomb_box = clip(record, "BOMB")
    tail, _ = clip(record, "TAIL")
    if any(c is None or not c.poses for c in (boss, big, bomb, tail)):
        return None
    by_name = _records_by_name(world)
    obstacle, obstacle_box = clip(by_name.get("Obstacle"), "BOOM")
    spikes, spikes_box = clip(by_name.get("EndSpikes"), None)
    shared = {} if shared is None else shared
    if "eins" not in shared:
        shared["eins"] = _explosion_clips(main_world_path, "EINS")
    eins, eins_box, deb, _tai = shared["eins"]
    return AirshipArt(
        boss,
        big,
        bomb,
        tail,
        bomb_box or AirshipArt.bomb_box,
        obstacle,
        obstacle_box or AirshipArt.obstacle_box,
        spikes,
        spikes_box or AirshipArt.spikes_box,
        eins,
        eins_box or AirshipArt.eins_box,
        deb,
        _split_events(_clip_of(record, "BOSS").frames)[1],
    )


@dataclass(frozen=True)
class ParallaxLayer:
    """A playfield-plane ``Parallax`` placement resolved for drawing (S0-13, §2.42.g).

    ``pose`` is the first pose of the record's ``PARA`` clip (every layer, each with its own
    chunk's palette slot); ``box`` its union ``(left, top, right, bottom)``.
    """

    entry: GnmyEntry
    pose: tuple[HudSprite, ...]
    box: tuple[int, int, int, int]


def resolve_parallax_layers(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> tuple[ParallaxLayer, ...]:
    """The playfield's ``Parallax`` placements, each resolved **by record index**
    (:func:`_record_of`; the eight ``Parallax`` records share one name).  A placement whose
    ``PARA`` clip or pixels do not resolve is left out (never invented)."""
    from .parallax_fg import pose_box

    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: list[ParallaxLayer] = []
    for entry in entries:
        if placement_role(entry.name) != "parallax":
            continue
        record = _record_of(records, entry)
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == "PARA"), None
        ) if record else None
        clip = _sprite_clip(anim, sprites, per_keyframe=False, slot=True)
        if clip is None or not clip.poses or not clip.poses[0]:
            continue
        out.append(ParallaxLayer(entry, clip.poses[0], pose_box(clip.poses[0])))
    return tuple(out)


def resolve_flash_art(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, SpriteClip]:
    """Per ``Flash`` placement index: the ``STAR`` clip of **its** record (two share the name)."""
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, SpriteClip] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "flash":
            continue
        anim = _clip_of(_record_of(records, entry), "STAR")
        clip = _sprite_clip(anim, sprites, per_keyframe=False, slot=True)
        if clip is not None and clip.poses and clip.rate > 0:
            out[index] = clip
    return out


def resolve_landing_coin_art(world: wld.World) -> dict[str, SpriteClip]:
    """``Geld``'s ``EINS`` / ``ZWEI`` (§2.68.c); the record needs no placement to be read."""
    record = next((r for r in _records_for(world) if placement_role(r.name) == "geld"), None)
    sprites = anim_clip.sprite_map(world)
    out: dict[str, SpriteClip] = {}
    for tag in ("EINS", "ZWEI"):
        clip = _sprite_clip(_clip_of(record, tag), sprites, per_keyframe=False, slot=True)
        if clip is not None and clip.poses:
            out[tag] = clip
    return out


#: ``PAD`` has nine poses in ``MEDIEVAL`` and ``VILLAGE`` (FL18, §2.15.f, [M]).
PAD_POSE_COUNT = PadClip().poses


def resolve_pad_clips(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, PadClip]:
    """Per ``Jumppad`` placement index: its ``PAD`` clip's pose count, rate and box top.

    A placement whose clip has no rate, no box above the origin, or a pose count the surface
    table cannot serve is left out: the pad then keeps the ``MEDIEVAL`` numbers.
    """
    records = _records_for(world)
    out: dict[int, PadClip] = {}
    for index, entry in enumerate(entries):
        if placement_role(entry.name) != "jumppad":
            continue
        record = _record_of(records, entry)
        anim = _pad_anim(record)
        if anim is None or not anim.frames:
            continue
        clip = PadClip(len(_pose_groups(anim.frames)), anim.rate, anim.box[1])
        if 2 <= clip.poses <= len(JUMPPAD_POSE_HEIGHTS) and clip.rate > 0 and clip.box_top < 0:
            out[index] = clip
    return out


def _pad_anim(record):
    """The ``PAD`` clip of a ``Jumppad`` record, or ``None``."""
    if record is None:
        return None
    tag = PLACEMENT_IDLE_CLIPS["Jump"][0]
    return next((a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None)


def resolve_pad_poses(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, tuple[tuple[PlacedSprite, ...], ...]]:
    """Per ``Jumppad`` placement index: the layers of each of the ``PAD`` clip's poses.

    A pose is a run of keyframes closed by a ``0x80``-flagged one (:func:`_pose_groups`;
    ``PAD``: 19 keyframes -> 9 poses [M]), as :func:`_placement_layers` takes pose 0.
    A placement is included only when all
    its clip's poses (:func:`resolve_pad_clips`, else :data:`PAD_POSE_COUNT`) resolve
    completely; otherwise it is left out and the static
    pose-0 sprite stays (never invented pixels).
    """
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    clips = resolve_pad_clips(world, entries)
    out: dict[int, tuple[tuple[PlacedSprite, ...], ...]] = {}
    for index, entry in enumerate(entries):
        if (entry.name or "")[:4] != "Jump":
            continue
        anim = _pad_anim(_record_of(records, entry))
        if anim is None or not anim.frames:
            continue
        groups = _pose_groups(anim.frames)
        if len(groups) != clips.get(index, PadClip()).poses:
            continue
        poses = []
        for kfs in groups:
            layers = [_keyframe_layer(sprites, kf) for kf in kfs]
            if any(layer is None for layer in layers):
                break
            layers = [(*lay, _keyframe_slot(sprites, kf)) for lay, kf in zip(layers, kfs)]
            layers = anim_clip.paint_order(layers)
            poses.append(
                tuple(
                    PlacedSprite(
                        entry,
                        entry.x + dx,
                        entry.y + dy,
                        pixels.width,
                        pixels.height,
                        tuple(pixels.indices),
                        slot,
                    )
                    for dx, dy, pixels, slot in layers
                )
            )
        else:
            out[index] = tuple(poses)
    return out


def resolve_revive_poses(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, dict[str, tuple[PlacedSprite, ...]]]:
    """Per ``Revive`` ordinal: every layer of pose run 0 of its ``EINS`` and ``ZWEI`` clips.

    Each layer uses its own keyframe's palette slot.  A placement is included only when
    both clips resolve completely; otherwise the static sprite stays (nothing invented).
    """
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, dict[str, tuple[PlacedSprite, ...]]] = {}
    ordinal = -1
    for entry in entries:
        if placement_role(entry.name) != "revive":
            continue
        ordinal += 1
        record = _record_of(records, entry)
        if record is None:
            continue
        clips: dict[str, tuple[PlacedSprite, ...]] = {}
        for tag in ("EINS", "ZWEI"):
            anim = next((a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None)
            if anim is None or not anim.frames:
                break
            kfs = _pose_groups(anim.frames)[0]
            layers = [_keyframe_layer(sprites, kf) for kf in kfs]
            if any(layer is None for layer in layers):
                break
            layers = [(*lay, _keyframe_slot(sprites, kf)) for lay, kf in zip(layers, kfs)]
            layers = anim_clip.paint_order(layers)
            clips[tag] = tuple(
                PlacedSprite(
                    entry,
                    entry.x + dx,
                    entry.y + dy,
                    pixels.width,
                    pixels.height,
                    tuple(pixels.indices),
                    slot,
                )
                for dx, dy, pixels, slot in layers
            )
        else:
            out[ordinal] = clips
    return out


def drawn_clips_line(level) -> str:
    """``drawn clips: moneybag fall …, coin …, pad poses N/9`` (names and counts only).

    Empty for a level with no ``Moneybag``/``Jumppad`` placement and no clip (synthetic).
    """

    def state(clip) -> str:
        return "resolved" if clip is not None and clip.poses else "MISSING"

    pads = [
        (len(level.pad_poses.get(i, ())), level.pad_clips.get(i, PadClip()).poses)
        for i, e in enumerate(level.gnmy)
        if (e.name or "")[:4] == "Jump"
    ]
    bags = any(placement_role(e.name) == "moneybag" for e in level.gnmy)
    if not (pads or bags or level.moneybag_clip or level.coin_clip):
        return ""
    got, want = min(pads, default=(0, PAD_POSE_COUNT))
    return (
        f"drawn clips: moneybag fall {state(level.moneybag_clip)}, "
        f"coin {state(level.coin_clip)}, pad poses {got}/{want}"
    )


@dataclass(frozen=True)
class SpriteClip:
    """A resolved clip for a screen/placement object: its 8.8 ``rate`` and its poses.

    Each pose is the tuple of :class:`~lomax_modern.engine.hud.HudSprite` layers drawn
    together at ``origin + (dx, dy)`` (FL28, ``Lorock``, §2.18).
    """

    rate: int
    poses: tuple[tuple[HudSprite, ...], ...]
    #: ``HEAD`` palette slot the clip is drawn through; ``None`` = the global sprite palette.
    palette_slot: int | None = None


def _mirror_in_place(px, flags: int) -> tuple[int, ...]:
    """``px.indices`` with columns reversed for flag ``0x08`` and rows for ``0x10``."""
    rows = [px.indices[i : i + px.width] for i in range(0, len(px.indices), px.width)]
    if flags & 0x08:
        rows = [tuple(reversed(r)) for r in rows]
    if flags & 0x10:
        rows.reverse()
    return tuple(v for r in rows for v in r)


def _sprite_clip(
    anim,
    sprites,
    *,
    per_keyframe: bool,
    slot: bool = False,
    layer_flip: bool = False,
    bake_mirror: bool = False,
    keep_flags: bool = False,
) -> SpriteClip | None:
    """One clip: a pose per keyframe, or per run ending at a ``0x80``-flagged keyframe.

    The pose count of a clip is its number of keyframes flagged ``0x80``; unflagged
    keyframes are extra layers of the pose closed by the next flagged one (trailing
    unflagged ones form a final group).  A pose's layers are stored in paint order
    (:func:`anim_clip.paint_order`).  With ``slot``
    the clip records its first keyframe's palette slot (§2.11.e [V]).  With ``layer_flip``
    each layer records its keyframe's horizontal mirror flag ``0x08`` (§2.6.2 [V]).  With
    ``bake_mirror`` a keyframe's ``0x08``/``0x10`` flags are applied to its pixels in place
    (columns / rows reversed, ``dx``/``dy`` unchanged): the ``PLOP`` star is two layers of one
    half-star sprite whose first layer is flagged ``0x18`` (FIX-Q, §2.23.e).
    """
    if anim is None or not anim.frames:
        return None
    if per_keyframe:
        groups = [[kf] for kf in anim.frames]
    else:
        groups = _pose_groups(anim.frames)
    poses = []
    for kfs in groups:
        layers = [_keyframe_layer(sprites, kf) for kf in kfs]
        if any(layer is None for layer in layers):
            return None
        slots = [_keyframe_slot(sprites, kf) if slot else None for kf in kfs]
        # Flag 0x10 (vertical mirror) is on no ``Thief`` keyframe: not implemented.
        flips = [layer_flip and bool(kf[4] & 0x08) for kf in kfs]
        baked = [bake_mirror and kf[4] & 0x18 for kf in kfs]
        kflags = [kf[4] if keep_flags else 0 for kf in kfs]
        paired = anim_clip.paint_order(list(zip(layers, slots, flips, baked, kflags)))
        poses.append(
            tuple(
                HudSprite(
                    dx, dy, px.width, px.height, _mirror_in_place(px, b), s, f, fl
                )
                for (dx, dy, px), s, f, b, fl in paired
            )
        )
    palette_slot = _keyframe_slot(sprites, anim.frames[0]) if slot else None
    return SpriteClip(anim.rate, tuple(poses), palette_slot)


def _star_clip(anim, sprites) -> SpriteClip | None:
    """The ``Lorock`` ``STAR`` clip: one single-layer pose per keyframe.

    [V] ``0x42BAD0`` draws each particle at ``particle + (frame d, frame e)`` (the
    ``ANIM`` frame words, not the keyframe ``dx``/``dy``); [V] §2.11.e the palette
    slot is the ``ANIM`` chunk's ``flags & 0x7FFF``.
    """
    if anim is None or not anim.frames:
        return None
    poses = []
    slot = None
    for kf in anim.frames:
        chunk = anim_clip.sprite_for(sprites, kf[0])
        sub = anim_clip.frame_for_step(kf[1], chunk.frame_count) if chunk else None
        pixels = decode_anim_pixels(chunk, sub) if sub is not None else None
        if pixels is None:
            return None
        frame = chunk.frames[sub]
        poses.append(
            (
                HudSprite(
                    _signed16(frame.field_d),
                    _signed16(frame.field_e),
                    pixels.width,
                    pixels.height,
                    tuple(pixels.indices),
                ),
            )
        )
        if slot is None:
            slot = chunk.flags & 0x7FFF
            if slot >= art.PALETTE_SLOT_COUNT:
                slot = art.SPRITE_PALETTE_SLOT
    return SpriteClip(anim.rate, tuple(poses), slot)


def _records_by_name(world: wld.World) -> dict:
    nmy = next((c for c in world.chunks if c.tag == "NMY"), None)
    decoded = decode_nmy(nmy.payload) if nmy is not None else None
    out: dict = {}
    for record in decoded[0] if decoded else ():
        out.setdefault(record.name, record)
    return out


def _clip_of(record, tag: str):
    if record is None:
        return None
    return next((a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None)


#: ``Lorock`` clips drawn by FL28 (§2.18); ``STAR`` is one pose per keyframe.
LOROCK_CLIP_TAGS = ("HAT", "STAR", "APPE", "LAND", "EXHA", "TALK", "STAY", "BLAH", "DISA")


def resolve_lorock_clips(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[int, dict[str, SpriteClip]]:
    """Per ``Lorock`` placement index: the clips of its ``NMY`` record that resolve.

    Absent clips are left out (the renderer skips them silently, never invents pixels).
    """
    records = _records_by_name(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[int, dict[str, SpriteClip]] = {}
    for index, entry in enumerate(entries):
        if (entry.name or "")[:4] != "Loro":
            continue
        record = records.get(entry.name)
        clips: dict[str, SpriteClip] = {}
        for tag in LOROCK_CLIP_TAGS:
            anim = _clip_of(record, tag)
            clip = (
                _star_clip(anim, sprites)
                if tag == "STAR"
                else _sprite_clip(anim, sprites, per_keyframe=False)
            )
            if clip is not None:
                clips[tag] = clip
        if clips:
            out[index] = clips
    return out


def load_text_box_clips(
    main_world_path: str | Path,
) -> tuple[SpriteClip | None, SpriteClip | None]:
    """``(Cset.CSET font, Trapdoor.PUFF)`` from ``MAIN.WLD``; ``None`` where absent."""
    source = Path(main_world_path)
    if not source.is_file():
        return None, None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None, None
    records = _records_by_name(world)
    sprites = anim_clip.sprite_map(world)
    font = _sprite_clip(
        _clip_of(records.get("Cset"), "CSET"), sprites, per_keyframe=True, slot=True
    )  # slot 6 [M] §2.24.c
    puff = _sprite_clip(
        _clip_of(records.get("Trapdoor"), "PUFF"), sprites, per_keyframe=False, slot=True
    )  # slot 7 [M] §2.24.c
    return font, puff


def load_entry_clips(main_world_path: str | Path) -> dict[str, SpriteClip]:
    """``Trapdoor`` ``EINS``/``ZWEI``, ``Inserts`` ``ZWEI`` (key ``BANNER``, the ``LET'S GO!``
    banner) and the other ``Inserts`` clips, the ``ZAHL`` digits among them, from ``MAIN.WLD``
    (§2.20); ``Bonus`` ``TRAP`` is the Finish lift's bonus look (§2.67.h); a missing file or clip
    is simply absent."""
    source = Path(main_world_path)
    if not source.is_file():
        return {}
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return {}
    records = _records_by_name(world)
    sprites = anim_clip.sprite_map(world)
    wanted = (
        ("EINS", "Trapdoor", "EINS"),
        ("ZWEI", "Trapdoor", "ZWEI"),
        ("BANNER", "Inserts", "ZWEI"),
        ("ZAHL", "Inserts", "ZAHL"),  # BON-B3a: the Timer's digits (§2.67.d)
        ("FUNF", "Inserts", "FUNF"),  # S0-10: banner kind 4 (§2.38.e)
        ("VIER", "Inserts", "VIER"),  # BON-B4: banner kind 3, TIME OUT (§2.67.c)
        ("SECH", "Inserts", "SECH"),  # LV-32: banner kind 6, the Airship's defeat (§2.64.d)
        ("TRAP", "Bonus", "TRAP"),  # BON-B5b: the lift while a bonus waits; slot 0 [M]
        *((tag, "Trapdoor", tag) for tag in ("STE1", "STE2", "STE3", "STE4")),  # FL108
    )
    out: dict[str, SpriteClip] = {}
    for key, record, tag in wanted:
        clip = _sprite_clip(
            _clip_of(records.get(record), tag),
            sprites,
            per_keyframe=False,
            slot=key in ("BANNER", "FUNF", "VIER", "SECH", "ZAHL") or key.startswith("STE"),  # slot 6 [M] §2.24.c; the trapdoor stays slot 0
        )
        if clip is not None:
            out[key] = clip
    return out


def _art_frames(anim, sprites):
    """``anim`` without the keyframes that do not resolve to art (contact/box keyframes)."""
    if anim is None:
        return None
    kept = tuple(kf for kf in anim.frames if _keyframe_layer(sprites, kf) is not None)
    return replace(anim, frames=kept)


def load_pot_clip(main_world_path: str | Path) -> SpriteClip | None:
    """``Krug`` ``CLAY`` (the helmet/coin pot, §2.12.b ``Pots``, §2.14.h) or ``None``.

    The non-art contact keyframe (sprite 169, step 0) is dropped, so pose 0 is the
    first art keyframe (step 3, 36x28), the rest pose.
    """
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    sprites = anim_clip.sprite_map(world)
    anim = _art_frames(_clip_of(_records_by_name(world).get("Krug"), "CLAY"), sprites)
    return _sprite_clip(anim, sprites, per_keyframe=False, slot=True)


def load_lid_clip(main_world_path: str | Path) -> SpriteClip | None:
    """``Krug`` ``LID`` (the flying pot lid, §2.24.b; 16 single-keyframe poses, slot 6) or ``None``."""
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    sprites = anim_clip.sprite_map(world)
    anim = _clip_of(_records_by_name(world).get("Krug"), "LID")
    return _sprite_clip(anim, sprites, per_keyframe=True, slot=True)


def _load_krug_item_clip(
    main_world_path: str | Path, record: str, tag: str, *, per_keyframe: bool = True
) -> SpriteClip | None:
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    sprites = anim_clip.sprite_map(world)
    anim = _clip_of(_records_by_name(world).get(record), tag)
    return _sprite_clip(anim, sprites, per_keyframe=per_keyframe, slot=True)


def _load_hero_clip(
    main_world_path: str | Path, tag: str, *, per_keyframe: bool = False
) -> SpriteClip | None:
    """A ``Hero`` clip per pose (one pose per ``0x80``-closed run), every layer with its own
    chunk's palette slot (S0-20, §2.45.i); ``per_keyframe``: pose i = keyframe i (the debris)."""
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    sprites = anim_clip.sprite_map(world)
    anim = _clip_of(_records_by_name(world).get(PLAYER_NMY_NAME), tag)
    return _sprite_clip(anim, sprites, per_keyframe=per_keyframe, slot=True)


def load_rock_clip(main_world_path: str | Path) -> SpriteClip | None:
    """``Krug`` ``ROCK`` (the 4 chunk sprites of the pot's burst, §2.25.e) or ``None``."""
    return _load_krug_item_clip(main_world_path, "Krug", "ROCK")


def load_boom_clip(main_world_path: str | Path) -> SpriteClip | None:
    """``Krug`` ``BOOM`` (the 7 pieces of a shattered pot, §2.29; pose i = piece i) or ``None``."""
    return _load_krug_item_clip(main_world_path, "Krug", "BOOM")


def load_pot_item_clip(main_world_path: str | Path, tag: str) -> SpriteClip | None:
    """``Items`` ``HELM`` / ``UP`` (the flying pot contents, §2.25.c).

    ``HELM`` is one pose per keyframe (15 keyframes, each flagged ``0x80``); ``UP`` is 4 poses
    of 2 layers (tail piece + bubble), a pose being a run closed by ``0x80`` (§2.52.c, FL112).
    """
    return _load_krug_item_clip(main_world_path, "Items", tag, per_keyframe=tag != "UP")


def load_coin_clip(main_world_path: str | Path) -> SpriteClip | None:
    """``Items`` ``COIN`` from ``MAIN.WLD`` (§2.16.e; 8 keyframes, slot 0 [M]) or ``None``."""
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    sprites = anim_clip.sprite_map(world)
    anim = _clip_of(_records_by_name(world).get("Items"), "COIN")
    return _sprite_clip(anim, sprites, per_keyframe=False, slot=True)


def load_tail_clip(main_world_path: str | Path) -> SpriteClip | None:
    """``Items`` ``TAIL`` from ``MAIN.WLD`` (the coin's sparkles, §2.32), built like ``STAR``."""
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    sprites = anim_clip.sprite_map(world)
    return _star_clip(_clip_of(_records_by_name(world).get("Items"), "TAIL"), sprites)


def _mirror_layer(sprite: HudSprite, *, horizontal: bool, vertical: bool) -> HudSprite:
    """``sprite`` with its pixels mirrored; dx, dy, size and slot are kept, ``flip`` stays False."""
    w, h = sprite.width, sprite.height
    rows = [sprite.indices[r * w : (r + 1) * w] for r in range(h)]
    if horizontal:
        rows = [row[::-1] for row in rows]
    if vertical:
        rows.reverse()
    indices = tuple(i for row in rows for i in row)
    return replace(sprite, indices=indices)


def load_star_item_clip(main_world_path: str | Path) -> SpriteClip | None:
    """``Items`` ``STAR`` from ``MAIN.WLD`` (the dropped spare helmet's ring).

    Measured on the real file: 16 keyframes = 4 poses of 4 layers, the same 28x25
    sprite per pose at ``(0,-2) 0x910``, ``(-27,-2) 0x918``, ``(-27,-24) 0x908`` and
    ``(0,-24) 0x980`` -- the upper-right quadrant (``0x80`` closes the pose) mirrored.
    Flag ``0x08`` = horizontal mirror; [H] ``0x10`` = vertical mirror (inferred from the
    geometry, the draw ``0x42E7E0`` is not read).  ``dx``/``dy`` already place the
    mirrored layer.
    """
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return None
    sprites = anim_clip.sprite_map(world)
    anim = _clip_of(_records_by_name(world).get("Items"), "STAR")
    if anim is None or not anim.frames:
        return None
    poses = []
    for kfs in _pose_groups(anim.frames):
        layers = []
        for kf in kfs:
            layer = _keyframe_layer(sprites, kf)
            if layer is None:
                return None
            dx, dy, px = layer
            sprite = HudSprite(dx, dy, px.width, px.height, tuple(px.indices))
            layers.append(
                _mirror_layer(
                    sprite, horizontal=bool(kf[4] & 0x08), vertical=bool(kf[4] & 0x10)
                )
            )
        poses.append(tuple(anim_clip.paint_order(layers)))
    return SpriteClip(anim.rate, tuple(poses), _keyframe_slot(sprites, anim.frames[0]))


#: ``(record, tag)`` of the clips FL36 draws (§2.23.d/e); the dict key is ``record.tag``.
LEMMING_CLIPS = (
    *(("Classic", f"CLA{n}") for n in range(1, 7)),
    *(("Lemming", tag) for tag in ("PLOP", "EINS", "ZWEI", "DREI")),
)


def load_lemming_clips(main_world_path: str | Path) -> dict[str, SpriteClip]:
    """The freed lemming, its corpse and the sparkles' clips from ``MAIN.WLD`` (§2.23);
    each in its own palette slot; a missing file or clip is simply absent."""
    source = Path(main_world_path)
    if not source.is_file():
        return {}
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return {}
    records = _records_by_name(world)
    sprites = anim_clip.sprite_map(world)
    out: dict[str, SpriteClip] = {}
    for record, tag in LEMMING_CLIPS:
        clip = _sprite_clip(
            _clip_of(records.get(record), tag),
            sprites,
            per_keyframe=False,
            slot=True,
            bake_mirror=True,
        )
        if clip is not None:
            out[f"{record}.{tag}"] = clip
    return out


def resolve_moneybag_clip(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> SpriteClip | None:
    """The ``JUMP`` clip (the fallen bag, §2.14.h) of the first ``Moneybag`` placement's
    ``NMY`` record, from the level's own ``ANIM`` bank; ``None`` when it does not resolve."""
    entry = next((e for e in entries if placement_role(e.name) == "moneybag"), None)
    if entry is None:
        return None
    anim = _clip_of(_records_by_name(world).get(entry.name), "JUMP")
    return _sprite_clip(anim, anim_clip.sprite_map(world), per_keyframe=False, slot=True)


def _anim_slot(anim, sprites) -> int | None:
    """The ``HEAD`` slot of the clip's first art keyframe (``ANIM`` ``flags & 0x7FFF``, §2.11.e)."""
    for kf in anim.frames:
        chunk = anim_clip.sprite_for(sprites, kf[0])
        if chunk is not None:
            slot = chunk.flags & 0x7FFF
            return slot if slot < art.PALETTE_SLOT_COUNT else art.SPRITE_PALETTE_SLOT
    return None


def load_burst_clips(main_world_path: str | Path) -> dict[str, SpriteClip]:
    """FL35 (§2.22.c): ``Hero`` ``PLOP`` and ``Confetti`` ``CON1``-``CON8`` from ``MAIN.WLD``.

    Keyed by tag; each clip carries its palette slot.  A missing file or clip is simply
    absent (the burst then draws nothing for it).  Read from the user's copy at run time.
    """
    source = Path(main_world_path)
    if not source.is_file():
        return {}
    try:
        world = wld.shared_file(source)
    except (OSError, wld.WLDError):
        return {}
    records = _records_by_name(world)
    sprites = anim_clip.sprite_map(world)
    wanted = [("Hero", "PLOP")] + [("Confetti", f"CON{n}") for n in range(1, 9)]
    out: dict[str, SpriteClip] = {}
    for record, tag in wanted:
        anim = _art_frames(_clip_of(records.get(record), tag), sprites)
        clip = _sprite_clip(anim, sprites, per_keyframe=False, bake_mirror=True)
        if clip is not None and clip.poses:
            out[tag] = replace(clip, palette_slot=_anim_slot(anim, sprites))
    return out


@dataclass(frozen=True)
class EnemyClip:
    """One Henchlemming clip, resolved once at load (§2.13.b).

    ``rate`` is the clip's 8.8 pose rate read from the data (STAY 40 [M]);
    ``poses`` are whole-body poses in step order, facing +x as stored;
    ``mirrored`` are the same poses' pixels flipped for facing left.
    """

    rate: int
    poses: tuple[anim_clip.BodyPose, ...]
    mirrored: tuple[AnimPixels, ...]
    #: FL95: the body layer's own ``ANIM`` chunk palette slot, and per pose the other slot-0
    #: layers with theirs (a pose's layers are each drawn through their own slot, §2.11.e).
    palette_slot: int = art.SPRITE_PALETTE_SLOT
    extras: tuple[tuple[anim_clip.OverlayLayer, ...], ...] = ()


#: The helmet projectile's record in ``MAIN.WLD`` and its outbound clip (§2.14.e).
HELMET_NMY_NAME = "Helmet"
HELMET_CLIP_TAG = "EINS"
#: FL95: the clips the projectile can be in (§2.46.b): plain, bounced, fire.
HELMET_CLIP_TAGS = ("EINS", "ZWEI", "DREI")


def load_helmet_clip(
    main_world_path: str | Path, tag: str = HELMET_CLIP_TAG
) -> EnemyClip | None:
    """``Helmet`` clip ``tag`` from ``MAIN.WLD`` (poses + mirrored pixels), or ``None``.

    ``EINS`` keeps the per-step whole-body lookup it always had; ``ZWEI``/``DREI`` (FL95) are
    looked up per pose with every other slot-0 layer kept (retail has one layer per pose, but
    each layer is drawn through its own chunk's palette slot either way).
    """
    source = Path(main_world_path)
    if not source.is_file():
        return None
    try:
        world = wld.shared_file(source)
        runs = anim_clip.resolve_run_poses(
            world, record_name=HELMET_NMY_NAME, clip_tag=tag
        )
        if tag == HELMET_CLIP_TAG or not runs:
            poses = anim_clip.resolve_body_poses(
                world, record_name=HELMET_NMY_NAME, clip_tag=tag
            )
            runs = ()
        else:
            poses = tuple(run.body for run in runs)
        sprites = anim_clip.sprite_map(world)
    except (OSError, wld.WLDError):
        return None
    if not poses:
        return None
    return EnemyClip(
        128,
        poses,
        tuple(anim_clip.mirrored(p.pixels) for p in poses),
        _keyframe_slot(sprites, (poses[0].sprite_index,)),
        tuple(run.extras for run in runs),
    )


#: The Henchlemming clips loaded for rendering (§2.13.b).
ENEMY_CLIP_TAGS = ("STAY", "JUMP")


def disc_track(cue: int) -> int:
    """The disc track (1-based) of a music cue: ``p1 + 1`` (§2.34.b [V])."""
    return cue + 1


@dataclass(frozen=True)
class MusicCue:
    """A level's ``Music`` placement (§2.34.b): ``p1`` (signed) and its flags."""

    p1: int
    flags: int

    @property
    def fade_on_exit(self) -> bool:
        return bool(self.flags & 0x0001)

    @property
    def spawned(self) -> bool:
        """``False`` for ``0x2000``: the build pass never spawns it (``TITLE``)."""
        return not self.flags & 0x2000

    @property
    def requested(self) -> int | None:
        """The cue the level build requests, or ``None`` (whatever plays goes on)."""
        return self.p1 if self.spawned and self.p1 > 0 else None


def music_cue_of(gnmy: Sequence[GnmyEntry]) -> MusicCue | None:
    for entry in gnmy:
        if (entry.name or "").startswith("Musi") and entry.params:
            return MusicCue(_signed16(entry.params[0]), entry.flags)
    return None


def plane_music_cues(path: str | Path) -> tuple[MusicCue | None, ...]:
    """The ``Music`` placement of every plane of a ``.WLD``, in plane order."""
    world = wld.shared_file(Path(path))
    return tuple(music_cue_of(gnmy) for gnmy in _decode_gnmy_per_plane(world))


@dataclass(frozen=True)
class Level:
    """One world file loaded for play.

    ``playfield`` selects which of the world's planes is the walkable grid.
    The plane → level mapping lives in the executable's section table (Q3),
    which only the CLI reads (``exe_tables``); this module takes plane numbers
    from its caller, so the default is the first plane.
    """

    name: str
    path: Path
    sections: tuple[art.PlaneSection, ...]
    cells: tuple[art.Cell, ...]
    palette: art.Palette
    playfield: int
    collision: CollisionModel
    #: The playfield plane's ``GNMY`` placements, decoded from the ``GNMY``
    #: chunk that follows that plane's ``MAP``.  Each entry carries its pixel
    #: position, ``type_index`` and the resolved ``NMY`` record ``name`` (Q32
    #: **[V]**: ``Start`` = spawn, ``Exit`` = level exit, ``Moneybag`` =
    #: collectable; every other name is unmapped).
    gnmy: tuple[GnmyEntry, ...] = ()
    #: The player's standing frame as palette indices, decoded from the global
    #: ``MAIN.WLD`` sprite bank (see :func:`load_player_sprite`).  ``None``
    #: when the bank is absent (synthetic worlds); the renderer then falls back
    #: to the player marker.
    player_sprite: AnimPixels | None = None
    #: The player's clip table: animation tag -> its whole-body poses in play
    #: order (see :func:`load_clip_table`).  Query it through
    #: :meth:`clip_pose`; :func:`lomax_modern.engine.state.select_clip` names the
    #: ``(tag, pose index)`` pair, so the render path holds no sprite id.  Empty
    #: when ``MAIN.WLD`` is absent or the clips do not resolve; the renderer then
    #: falls back to the standing sprite, and to the marker without that.
    clips: dict[str, tuple[anim_clip.BodyPose, ...]] = field(default_factory=dict)
    #: The worn-helmet layers parallel to ``clips`` (:func:`load_overlay_table`);
    #: drawn over the body only while ``GameState.helmet``.
    overlays: dict[str, tuple[tuple[anim_clip.OverlayLayer, ...], ...]] = field(
        default_factory=dict
    )
    #: FL94: the always-drawn extra layers (``CLI3``'s blink) parallel to ``clips``
    #: (:func:`load_extra_table`), each through its own chunk's palette slot.
    extras: dict[str, tuple[tuple[anim_clip.OverlayLayer, ...], ...]] = field(
        default_factory=dict
    )
    #: ``(clips, doubled poses, doubled by step)`` for :func:`helmet_overlay_line`.
    overlay_counts: tuple[int, int, int] = (0, 0, 0)
    #: Backdrop planes requested from :func:`load_level`, decoded only.
    backdrops: tuple[BackdropPlane, ...] = ()
    #: The ``ScrollMap`` variant key ``load_level`` was given (``None`` = none).
    variant_key: int | None = None
    #: Playfield placements resolved to idle-clip sprite layers
    #: (:func:`resolve_placed_sprites`); empty for a level built without a world.
    placed_sprites: tuple[PlacedSprite, ...] = ()
    #: The drawn / hidden / missing split; ``None`` when not resolved.
    placement_report: PlacementSpriteReport | None = None
    #: FL18: ``Jumppad`` placement index -> per-pose layers of ``PAD`` (empty when unresolved).
    pad_poses: dict[int, tuple[tuple[PlacedSprite, ...], ...]] = field(default_factory=dict)
    #: BON-B3c: ``Flash`` placement index -> ``STAR``; the ``Geld`` record's clips by tag.
    flash_art: dict[int, SpriteClip] = field(default_factory=dict)
    landing_coin_art: dict[str, SpriteClip] = field(default_factory=dict)
    #: ``Jumppad`` placement index -> its ``PAD`` clip's numbers (empty: the ``MEDIEVAL`` ones).
    pad_clips: dict[int, PadClip] = field(default_factory=dict)
    #: S0-05: ``Mega`` placement index -> :class:`MegaArt` (empty when none resolves).
    mega_art: dict[int, MegaArt] = field(default_factory=dict)
    #: S0-07: ``Loose tree`` / ``Falling tree`` placement index -> :class:`TreeArt` (empty when
    #: none resolves).
    tree_art: dict[int, TreeArt] = field(default_factory=dict)
    #: LV-04: ``Kippfelsen`` placement index -> :class:`KippArt` (empty when none resolves).
    kipp_art: dict[int, KippArt] = field(default_factory=dict)
    #: LV-06: ``Boot`` / ``Blowfish`` placement index -> :class:`BootArt` / :class:`FishArt`.
    boot_art: dict[int, BootArt] = field(default_factory=dict)
    fish_art: dict[int, FishArt] = field(default_factory=dict)
    #: LV-06: ``Tonnetje`` placement index -> :class:`TonnArt`.
    tonn_art: dict[int, TonnArt] = field(default_factory=dict)
    #: LV-23: ``Magic box`` placement index -> its ``BOX `` layers (:class:`TonnArt` shape).
    magic_art: dict[int, TonnArt] = field(default_factory=dict)
    #: LV-24: ``Bubble`` placement index -> its ``EINS`` clip (the rising bubble's art).
    bubble_art: dict[int, FishArt] = field(default_factory=dict)
    #: LV-08: ``Swing`` placement index -> :class:`SwingArt`; ``Spikes`` placement index -> the
    #: ``OUCH`` clip box (the hurt box, read from the world's record, §2.56.b).
    swing_art: dict[int, SwingArt] = field(default_factory=dict)
    spikes_box: dict[int, tuple[int, int, int, int]] = field(default_factory=dict)
    #: LV-09: ``Flower`` placement index -> :class:`SwingArt` (the head is the ``STAY`` clip).
    flower_art: dict[int, SwingArt] = field(default_factory=dict)
    #: S0-10b: the ``Water`` record's clips by tag (``WAV1``, ``WAV2``, ``WAV3``, ``BACK``,
    #: ``SPL2``, ``SPLA``, ``BUBL``), each pose layer with its own chunk's palette slot;
    #: empty when the level has no ``Water`` placement or the record does not resolve.
    water_art: dict[str, SpriteClip] = field(default_factory=dict)
    #: S0-11: the ``Vissekop`` clips and box (§2.41.i); ``None`` = no fish.
    vissekop_art: VissekopArt | None = None
    #: LV-14a: the ``Barrel`` clips and boxes (§2.57.b); ``None`` = no barrel.
    barrel_art: BarrelArt | None = None
    #: LV-14b: the ``Boulders`` sign and rocks (§2.57.b); ``None`` = no boulders.
    boulders_art: BouldersArt | None = None
    #: The ``Bridge``'s 3-D footbridge; ``None`` = none, or no ``LOMAX.EXE`` beside the world.
    bridge_art: ModelArt | None = None
    turm_art: ModelArt | None = None
    tumble_art: ModelArt | None = None
    clock_art: ModelArt | None = None
    #: S0-13: the ``Ballon`` clips, the ``Explosions`` art and box (§2.42.b); ``None`` = no balloon.
    ballon_art: BallonArt | None = None
    #: LV-31: the ``Airship``'s clips and the clips of what it makes (§2.63.b); ``None`` = none.
    airship_art: AirshipArt | None = None
    #: S0-13: the playfield's ``Parallax`` placements (§2.42.g), drawn in front of the hero.
    parallax_layers: tuple[ParallaxLayer, ...] = ()
    #: LV-30 (§2.62.c): hero state ``0x20000000``, set by a running ``ForceScrolling``: the floor
    #: and wall probes wrap x modulo the plane width.  A one-element holder (the level is frozen);
    #: written only by :func:`engine.finale.step_finale`, never part of a comparison.
    x_wrap: list[bool] = field(default_factory=lambda: [False], compare=False, repr=False)
    #: S0-05: the path table of ``LOMAX.EXE`` (§2.39.h), read at load; ``None`` for a world
    #: without a sibling ``LOMAX.EXE``.  Never written or cached.
    sine_table: tuple[int, ...] | None = None
    #: S0-18: the same table for the weapon wheel, read in every level (``sine_table`` stays
    #: ``None`` unless the level has a Mega platform).  ``sine_table`` is the fallback.
    wheel_sine: tuple[int, ...] | None = None
    #: FL81: per ``Revive`` ordinal (file order), ``{"EINS": layers, "ZWEI": layers}``.
    revive_poses: dict[int, dict[str, tuple[PlacedSprite, ...]]] = field(default_factory=dict)
    #: The HUD sprites decoded from ``MAIN.WLD`` (:mod:`lomax_modern.engine.hud`);
    #: ``None`` when ``Display``/``Icons`` do not resolve (nothing is drawn).
    hud: Hud | None = None
    #: ``STAY``/``JUMP`` clips of the playfield's ``Henc*`` record (§2.13.b);
    #: empty when the record or its clips do not resolve.
    enemy_clips: dict[str, EnemyClip] = field(default_factory=dict)
    #: FL50: the ``Thief`` clips by tag (:func:`resolve_thief_clips`).
    thief_clips: dict[str, SpriteClip] = field(default_factory=dict)
    #: ``Helmet`` ``EINS`` from ``MAIN.WLD`` (FL15c); ``None`` when it does not resolve.
    helmet_clip: EnemyClip | None = None
    #: FL95: the ``ZWEI`` / ``DREI`` clips by tag (``helmet_clip`` is ``EINS``).
    helmet_clips: dict[str, EnemyClip] = field(default_factory=dict)
    #: FL29: record name (``Birds``/``Ufos``/``Beestjes``) -> clip tag -> :class:`CritterClip`,
    #: clips in the record's file order; empty when nothing resolves (synthetic worlds).
    critter_clips: dict[str, dict[str, CritterClip]] = field(default_factory=dict)
    #: FL28 (§2.18): per ``Lorock`` placement index, its resolved clips; the 8 px ``Cset``
    #: font (``CSET``, one pose per glyph) and the ``Trapdoor`` ``PUFF`` from ``MAIN.WLD``.
    lorock_clips: dict[int, dict[str, SpriteClip]] = field(default_factory=dict)
    cset_font: SpriteClip | None = None
    puff_clip: SpriteClip | None = None
    #: FL30 (§2.20): ``EINS``/``ZWEI`` (``Trapdoor``) and ``BANNER`` (``Inserts`` ``ZWEI``) from
    #: ``MAIN.WLD``; empty when absent.  Loaded at run time from the user's copy only.
    entry_clips: dict[str, SpriteClip] = field(default_factory=dict)
    #: ``Krug`` ``CLAY`` from ``MAIN.WLD`` (§2.14.h): a closed ``Pots`` hops through its poses (FL38), an opened one is pose 0.
    pot_clip: SpriteClip | None = None
    #: FL38: ``Krug`` ``LID``, the flying lid (§2.24.b), 16 poses, slot 6.
    lid_clip: SpriteClip | None = None
    #: FL40 (§2.25.e/c): ``Krug`` ``ROCK`` (the burst's chunks) and ``Items`` ``HELM`` / ``UP``.
    rock_clip: SpriteClip | None = None
    boom_clip: SpriteClip | None = None
    #: S0-20 (§2.45.i): ``Hero`` ``BUI2`` (the bubble) and ``Hero`` ``BOOM`` (its pop's debris).
    bubble_clip: SpriteClip | None = None
    bubble_boom_clip: SpriteClip | None = None
    helm_item_clip: SpriteClip | None = None
    up_item_clip: SpriteClip | None = None
    #: FL35 (§2.22.c): ``PLOP`` (``Hero``) and ``CON1``-``CON8`` (``Confetti``) by tag; empty
    #: when absent.  Loaded at run time from the user's copy only.
    burst_clips: dict[str, SpriteClip] = field(default_factory=dict)
    #: FL19: the fallen bag's ``JUMP`` clip (level world) and ``Items`` ``COIN`` (``MAIN.WLD``);
    #: ``None`` when they do not resolve (the bag/coin is then drawn as a marker).
    moneybag_clip: SpriteClip | None = None
    coin_clip: SpriteClip | None = None
    #: FL55 (§2.32): ``Items`` ``TAIL``; ``None`` = no trail is drawn.
    tail_clip: SpriteClip | None = None
    star_item_clip: SpriteClip | None = None
    #: FL36 (§2.23.d/e): ``Classic.CLA1..CLA6`` and ``Lemming.PLOP/EINS/ZWEI/DREI`` from
    #: ``MAIN.WLD``; empty when absent (nothing is drawn then).
    lemming_clips: dict[str, SpriteClip] = field(default_factory=dict)
    #: This plane's own ``ScrollMap`` / ``Parallax`` placements after the keyed-variant rule.
    scroll: tuple[GnmyEntry, ...] = ()
    #: The plane the level was loaded for (the hero's start plane) when it has several hero
    #: planes; ``None`` for a one-plane level.
    home_plane: int | None = field(default=None, compare=False)
    #: Every hero plane's view, the same dict object in each view; empty for one plane.
    planes: dict[int, Level] = field(default_factory=dict, repr=False, compare=False)

    @property
    def zoom_colors(self) -> tuple[int, int, int] | None:
        """The ``Zoom Colors`` words of this plane (§2.58.e): stored, read by nothing."""
        return zoom_colors_of(self.gnmy)

    @property
    def hero_planes(self) -> tuple[int, ...]:
        """The planes the hero can be in, ascending."""
        return tuple(sorted(self.planes)) if self.planes else (self.playfield,)

    @property
    def home(self) -> Level:
        """The view of the plane the level was loaded for."""
        return self.planes[self.home_plane] if self.home_plane is not None else self

    @property
    def palette_head(self) -> wld.Chunk:
        """The ``HEAD`` whose ten palettes colour everything drawn, whichever plane the hero is in.

        [V] §2.11.e: the original keeps one palette set per level, filled by the ``HEAD`` of the
        section's palette plane.  [M] In every sub-level that is the plane the level is loaded for.
        The other planes' HEADs cannot stand in: seven of 2.1's have no sky palette.
        """
        plane = self.playfield if self.home_plane is None else self.home_plane
        return self.sections[plane].head

    @property
    def active_planes(self) -> tuple[int, ...]:
        """Hero planes plus every backdrop plane of the home view, ascending."""
        return tuple(sorted({*self.hero_planes, *(b.plane for b in self.home.backdrops)}))

    @cached_property
    def zoom_planes(self) -> tuple[int, ...]:
        """The planes shown at a distance (:mod:`zoomplane`), nearest first; empty without zoom.

        [V] ``0x414E9C``-``0x414ED6``: in a section whose byte ``+0x0B`` is set, every active plane
        but the last.  [M] Among the levels 0.0-5.1 those are the sections with a ``Bridge``
        (2.0, 2.1, 4.0), so "several hero planes" stands for the byte.
        """
        planes = self.active_planes[:-1]
        return planes if len(self.planes) > 1 and set(self.planes) <= set(planes) else ()

    @cached_property
    def camera_max_y(self) -> int:
        """The camera's lowest y: the plane's own, or one value for a zoom section.

        [V] ``0x40ECD7``-``0x40ECE9``: the smallest of the zoom planes' without the farthest one
        (the counter ``ecx``): 4.0's 416 px scenery plane does not hold its 2928 px towers.
        """
        heights = [self.sections[p].plane.height_cells * CELL_PX for p in self.zoom_planes[:-1]]
        return min(heights or [self.height_px]) - 240

    def on_plane(self, plane: int) -> Level:
        """The view whose playfield is hero plane ``plane``."""
        if plane == self.playfield:
            return self
        if plane in self.planes:
            return self.planes[plane]
        raise ValueError(f"plane {plane} is not a hero plane (hero planes: {self.hero_planes})")

    def census(self) -> dict[int, PlacementSpriteReport | None]:
        """The placement report of every hero plane."""
        return {p: self.on_plane(p).placement_report for p in self.hero_planes}

    def marker_entries(self) -> tuple[GnmyEntry, ...]:
        """Placements still drawn as grey markers (all of them if unresolved)."""
        if not self.placed_sprites or self.placement_report is None:
            return self.gnmy
        return self.placement_report.missing

    def clip_pose(self, tag: str, pose_index: int) -> anim_clip.BodyPose | None:
        """The pose ``pose_index`` of the clip ``tag``, cycling over its poses.

        ``None`` when the table carries no such clip (or the clip resolved to no
        pose), which is the renderer's cue to fall back rather than to invent
        art.  The index is reduced modulo the clip's length, so a caller such as
        :func:`lomax_modern.engine.state.select_clip` may return the raw
        animation frame counter.
        """
        poses = self.clips.get(tag, ())
        if not poses:
            return None
        return poses[pose_index % len(poses)]

    def clip_overlay(
        self, tag: str, pose_index: int
    ) -> tuple[anim_clip.OverlayLayer, ...]:
        """The overlay layers of :meth:`clip_pose`'s pose; ``()`` if none."""
        poses = self.overlays.get(tag, ())
        if not poses:
            return ()
        return poses[pose_index % len(poses)]

    def clip_extras(
        self, tag: str, pose_index: int
    ) -> tuple[anim_clip.OverlayLayer, ...]:
        """The extra slot-0 layers (the blink) of :meth:`clip_pose`'s pose; ``()`` if none."""
        poses = self.extras.get(tag, ())
        if not poses:
            return ()
        return poses[pose_index % len(poses)]

    @property
    def music_cue(self) -> MusicCue | None:
        """The home plane's ``Music`` placement (never drawn; music ignores the plane)."""
        return music_cue_of(self.home.gnmy)

    @property
    def plane(self) -> art.MapPlane:
        return self.sections[self.playfield].plane

    @property
    def width_px(self) -> int:
        return self.plane.width_cells * CELL_PX

    @property
    def height_px(self) -> int:
        return self.plane.height_cells * CELL_PX

    def collision_at(self, cell_x: int, cell_y: int) -> int:
        """The raw collision byte at a cell, or a solid sentinel off-map.

        While ``x_wrap`` is set (hero state ``0x20000000`` of a ``ForceScrolling``, §2.62.c) the
        cell column wraps modulo the plane width instead."""
        if self.x_wrap[0]:
            cell_x %= self.plane.width_cells
        if not (0 <= cell_x < self.plane.width_cells and 0 <= cell_y < self.plane.height_cells):
            return OUT_OF_BOUNDS_COLLISION
        return self.plane.at(cell_x, cell_y).collision

    def solid_at(self, cell_x: int, cell_y: int) -> bool:
        """Conservative-solid cell; off-map is solid (the byte 0xFF is a floor now).

        In the ``BONUS`` world the columns below the plane's bottom are open (§2.68.e/j O5): two
        ``Magic box`` rest lines of 21.3 lie there and the original has nothing to hit.  The
        story levels keep the solid rule.
        """
        if self.x_wrap[0]:
            cell_x %= self.plane.width_cells
        if not (0 <= cell_x < self.plane.width_cells and 0 <= cell_y < self.plane.height_cells):
            below = cell_y >= self.plane.height_cells and 0 <= cell_x < self.plane.width_cells
            return not (below and self.name.upper() == "BONUS")
        return self.collision.is_solid(self.collision_at(cell_x, cell_y))

    def floor_probe(
        self, feet_x: int, feet_y: int, rows: int = 4
    ) -> tuple[int, int, bool] | None:
        """Floor probe (original ``0x413B90``): ``(surface_y, kind, rising_right)``.

        Column ``feet_x >> 4``; scans down at most ``rows`` rows from
        ``max(0, (feet_y - 16) // 16)``; the first floor-class cell wins.
        ``rising_right`` stands for the original's slope flag ``0x52C5A4``: it is
        the cell's mirror bit (surface rises toward +x), shape 0 never [H].
        """
        if self.x_wrap[0]:
            feet_x %= self.width_px  # §2.9.a: the probe wraps under hero state 0x20000000
        if feet_y < CELL_PX or not (0 <= feet_x < self.width_px):
            return None
        cell_x = feet_x >> 4
        first = max(0, (feet_y - CELL_PX) // CELL_PX)
        for row in range(first, min(first + rows, self.plane.height_cells)):
            byte = self.collision_at(cell_x, row)
            if self.collision.one_way(byte):
                offset = self.collision.floor_offset(byte, feet_x & 15)
                return (
                    row * CELL_PX + offset,
                    self.collision.floor_kind(byte),
                    self.collision.floor_mirror(byte),
                )
        return None

    def floor_material(self, feet_x: int, feet_y: int) -> int | None:
        """The low 3 bits of the cell :meth:`floor_probe` finds; ``None`` = no floor."""
        if self.floor_probe(feet_x, feet_y) is None:
            return None
        if self.x_wrap[0]:
            feet_x %= self.width_px
        row = max(0, (feet_y - CELL_PX) // CELL_PX)
        while not self.collision.one_way(self.collision_at(feet_x >> 4, row)):
            row += 1
        return self.collision_at(feet_x >> 4, row) & 7

    def floor_at(self, feet_x: int, feet_y: int, rows: int = 4) -> tuple[int, int] | None:
        """Floor probe (original ``0x413B90``): ``(surface_y, kind)`` or ``None``."""
        found = self.floor_probe(feet_x, feet_y, rows)
        return None if found is None else found[:2]

    def solid_px(self, px_x: int, px_y: int) -> bool:
        return self.solid_at(px_x // CELL_PX, px_y // CELL_PX)

    def passable(self, cell_x: int, cell_y: int) -> bool:
        return not self.solid_at(cell_x, cell_y)

    @property
    def spawn(self) -> tuple[int, int] | None:
        """Pixel ``(x, y)`` of the playfield's ``Start`` placement (Q32 **[V]**).

        ``None`` when the plane carries no ``Start`` placement (or its ``NMY``
        table is missing), in which case a caller falls back to the first
        passable cell.  A level has at most one spawn; if several ``Start``
        placements exist the first in file order wins.
        """
        for entry in self.gnmy:
            if placement_role(entry.name) == "start":
                return entry.x, entry.y
        return None

    @property
    def collectables(self) -> tuple[tuple[int, int], ...]:
        """Pixel ``(x, y)`` of every ``Moneybag`` placement, in file order."""
        return tuple(
            (entry.x, entry.y)
            for entry in self.gnmy
            if placement_role(entry.name) == "moneybag"
        )

    @property
    def exits(self) -> tuple[tuple[int, int], ...]:
        """Pixel ``(x, y)`` of every ``Exit`` placement, in file order."""
        return tuple(
            (entry.x, entry.y)
            for entry in self.gnmy
            if placement_role(entry.name) == "exit"
        )

    @property
    def revives(self) -> tuple[tuple[int, int], ...]:
        """Pixel ``(x, y)`` of every ``Revive`` placement, in file order."""
        return tuple(
            (entry.x, entry.y)
            for entry in self.gnmy
            if placement_role(entry.name) == "revive"
        )


#: Records whose clips the ambient critters draw (§2.19).
CRITTER_RECORDS = ("Birds", "Ufos", "Beestjes")


@dataclass(frozen=True)
class CritterClip:
    """One ambient-critter clip resolved at load (§2.19): rate, poses and the ``ANIM`` palette slot.

    ``palette_slot`` is the sprite chunk's ``flags & 0x7FFF`` (§2.11.e; 7 birds, 8 bugs [M]).
    """

    rate: int
    poses: tuple[anim_clip.BodyPose, ...]
    mirrored: tuple[AnimPixels, ...]
    palette_slot: int


def resolve_critter_clips(world: wld.World) -> dict[str, dict[str, CritterClip]]:
    """Every resolvable clip of the :data:`CRITTER_RECORDS`, in file order, per record."""
    nmy = next((c for c in world.chunks if c.tag == "NMY"), None)
    decoded = decode_nmy(nmy.payload) if nmy is not None else None
    if not decoded:
        return {}
    sprites = anim_clip.sprite_map(world)
    out: dict[str, dict[str, CritterClip]] = {}
    for record in decoded[0]:
        if record.name not in CRITTER_RECORDS or record.name in out:
            continue
        clips: dict[str, CritterClip] = {}
        for anim in record.anims:
            tag = anim_tag_name(anim.tag).strip()
            poses = anim_clip.resolve_body_poses(world, record_name=record.name, clip_tag=tag)
            if not poses or not anim.frames:
                continue
            chunk = anim_clip.sprite_for(sprites, anim.frames[0][0])
            slot = chunk.flags & 0x7FFF if chunk else art.SPRITE_PALETTE_SLOT
            if slot >= art.PALETTE_SLOT_COUNT:
                slot = art.SPRITE_PALETTE_SLOT
            clips[tag] = CritterClip(
                anim.rate, poses, tuple(anim_clip.mirrored(p.pixels) for p in poses), slot
            )
        out[record.name] = clips
    return out


def resolve_thief_clips(world: wld.World) -> dict[str, SpriteClip]:
    """The resolvable ``STAY``/``WALK``/``JUMP``/``GRAB`` clips of ``Thief`` (§2.30.a)."""
    nmy = next((c for c in world.chunks if c.tag == "NMY"), None)
    decoded = decode_nmy(nmy.payload) if nmy is not None else None
    records = decoded[0] if decoded else ()
    record = next((r for r in records if r.name == "Thief"), None)
    if record is None:
        return {}
    sprites = anim_clip.sprite_map(world)
    out: dict[str, SpriteClip] = {}
    for anim in record.anims:
        tag = anim_tag_name(anim.tag).strip()
        if tag in ("STAY", "WALK", "JUMP", "GRAB"):
            clip = _sprite_clip(
                anim, sprites, per_keyframe=False, slot=True, layer_flip=True
            )
            if clip is not None:
                out[tag] = clip
    return out


def resolve_enemy_clips(
    world: wld.World, entries: Sequence[GnmyEntry]
) -> dict[str, EnemyClip]:
    """``STAY``/``JUMP`` of the first ``Henc*`` placement's record, or ``{}``.

    Poses come from :func:`anim_clip.resolve_body_poses`; the rate from the
    record's ``NmyAnim.rate``.  Both clips must resolve or nothing is returned.
    """
    name = next((e.name for e in entries if (e.name or "")[:4] == "Henc"), None)
    nmy = next((c for c in world.chunks if c.tag == "NMY"), None)
    decoded = decode_nmy(nmy.payload) if nmy is not None else None
    record = None
    if decoded and name:
        record = next((r for r in decoded[0] if r.name == name), None)
    if record is None:
        return {}
    clips: dict[str, EnemyClip] = {}
    for tag in ENEMY_CLIP_TAGS:
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == tag), None
        )
        poses = anim_clip.resolve_body_poses(world, record_name=name, clip_tag=tag)
        if anim is None or not poses:
            return {}
        clips[tag] = EnemyClip(
            anim.rate, poses, tuple(anim_clip.mirrored(p.pixels) for p in poses)
        )
    return clips


def _decode_gnmy_per_plane(world: wld.World) -> tuple[tuple[GnmyEntry, ...], ...]:
    """Decode each plane's ``GNMY`` placements, one tuple per plane, in order.

    A ``GNMY`` chunk belongs to the plane whose ``HEAD`` precedes it (retail
    order ``HEAD, TTAB, MAP, GNMY`` repeats once per plane).  The entry layout
    is recovered and graded ``[V]`` in ``docs/file-formats.md`` §2.5, and each
    entry's ``name`` is resolved from the world's ``NMY`` table (Q32 **[V]**:
    ``Start`` = spawn, ``Exit`` = level exit, ``Moneybag`` = collectable; the
    remaining names are unmapped, so no other meaning is attached).

    A missing ``NMY``/``GNMY`` (or one that does not parse under the recovered
    framing) yields an empty tuple for that plane rather than raising: markers
    are a diagnostic overlay, never a parse gate.
    """
    nmy_chunk = next((c for c in world.chunks if c.tag == "NMY"), None)
    k_of: dict[int, int] = {}
    names: tuple[str, ...] = ()
    if nmy_chunk is not None:
        result = decode_nmy(nmy_chunk.payload)
        if result is not None:
            records, _ = result
            k_of = {i: (record.flags >> 4) & 0xF for i, record in enumerate(records)}
            names = tuple(record.name for record in records)

    per_plane: list[list[GnmyEntry]] = []
    plane_index = -1
    in_plane = False
    for chunk in world.chunks:
        if chunk.tag == "HEAD":
            plane_index += 1
            in_plane = True
            per_plane.append([])
        elif chunk.tag == "GNMY" and in_plane:
            decoded = decode_gnmy(chunk.payload, k_of)
            if decoded is not None:
                per_plane[plane_index].extend(
                    replace(entry, name=names[entry.type_index])
                    if entry.type_index < len(names)
                    else entry
                    for entry in decoded[0]
                )
    return tuple(tuple(entries) for entries in per_plane)


def _signed16(word: int) -> int:
    """A little-endian ``u16`` read back as signed."""
    return word - 0x10000 if word & 0x8000 else word


def _resolve_parallax(
    world: wld.World,
    entries: Iterable[GnmyEntry],
    sprites: dict[int, AnimDecode],
) -> tuple[ParallaxSprite, ...]:
    """Resolve each ``Parallax`` placement's ``PARA`` clip, every pose and layer.

    The record is the one the placement names **by index** (:func:`_record_of`,
    §2.68.g): several records share the name ``Parallax``.  A placement whose
    record, clip, sprite byte or step does not resolve is left out.
    A record with 8 params (``W_A >> 4 & 0xF``) gives the placement a ``p7``;
    ``W_A & 0xF`` of 1 / 2 enables the sway / lift flags (``0x42D4A3``-``0x42D5E9`` [V]).
    """
    from .parallax_bg import LIFT_PX

    records = _records_for(world)
    out: list[ParallaxSprite] = []
    for entry in entries:
        if entry.name != "Parallax":
            continue
        record = _record_of(records, entry)
        anim = next(
            (a for a in record.anims if anim_tag_name(a.tag).strip() == "PARA"), None
        ) if record else None
        clip = _sprite_clip(
            anim, sprites, per_keyframe=False, slot=True, bake_mirror=True
        )
        if clip is None or not clip.poses:
            continue
        first = clip.poses[0][-1]  # the first keyframe: paint order
        bits = record.flags & 0xF
        p = [_signed16(v) for v in entry.params] + [0] * 8
        lift = LIFT_PX if bits >= 2 and entry.flags & 2 else 0
        out.append(
            ParallaxSprite(
                entry,
                AnimPixels(first.width, first.height, first.indices),
                first.dx,
                first.dy,
                first.palette_slot,
                clip.poses,
                clip.rate,
                p[7] - lift,  # 0 unless the record has 8 params (``0x42D4A6``)
                bool(bits >= 1 and entry.flags & 1),
                p[6] if 0 < p[6] < 255 else 0,
            )
        )
    return tuple(out)


def _sibling_exe(world_path: Path) -> Path | None:
    """``<world path>.parent.parent / LOMAX.EXE``, or ``None``."""
    from ..install import _child

    exe = _child(world_path.parent.parent, "LOMAX.EXE")
    return exe if exe is not None and exe.is_file() else None


def _load_sine_table(world_path: Path) -> tuple[int, ...] | None:
    """The path table from the sibling ``LOMAX.EXE``, or ``None``."""
    from ..exe_tables import ExeLayoutError, read_sine_table

    exe = _sibling_exe(world_path)
    if exe is None:
        return None
    try:
        return read_sine_table(exe)
    except (ExeLayoutError, OSError):
        return None


def bridge_planes(
    gnmy_planes: Sequence[Sequence[GnmyEntry]], playfield: int, active: Iterable[int]
) -> tuple[int, ...]:
    """The hero planes: the playfield, then P + 1 while plane P has a ``Brid*`` placement.

    A plane joins only when it is in ``active``; the chain stops at the first plane that
    has no ``Bridge`` or whose successor is not active.
    """
    active_set = set(active)
    out = [playfield]
    plane = playfield
    while (
        plane < len(gnmy_planes)
        and any((e.name or "").startswith("Brid") for e in gnmy_planes[plane])
        and plane + 1 in active_set
    ):
        plane += 1
        out.append(plane)
    return tuple(out)


def _plane_fields(
    source: Path,
    world: wld.World,
    sections: tuple[art.PlaneSection, ...],
    gnmy_planes: tuple[tuple[GnmyEntry, ...], ...],
    plane: int,
    variant_key: int | None,
    shared: dict,
    palette_head: wld.Chunk,
) -> dict:
    """The :class:`Level` keyword arguments that depend on which plane is the playfield.

    ``palette_head`` is :attr:`Level.palette_head`, the same for every plane."""
    gnmy = gnmy_planes[plane] if plane < len(gnmy_planes) else ()
    main = source.parent / "MAIN.WLD"
    placed, placement_report = resolve_placed_sprites(world, gnmy)
    mega_art = resolve_mega_art(world, gnmy)
    water_art = resolve_water_art(world, gnmy)
    # One decode of the global bank feeds both the clip table and the standing
    # sprite, which is the table's ``STA1`` pose: they cannot disagree.
    wet = bool(water_art)
    if wet not in shared["clips"]:
        clips = shared["base_clips"]
        if wet:  # S0-10b: row 6's ``DROW``, loaded only for a level with water [H: pose step]
            clips = {**clips, **load_clip_table(main, clip_tags=(PLAYER_WATER_ANIM,))}
        shared["clips"][wet] = (
            clips,
            load_overlay_table(main, clips),
            load_extra_table(main, clips),
        )
    clips, overlays, extras = shared["clips"][wet]
    stand_poses = clips.get(PLAYER_STAND_ANIM, ())
    scroll_names = (e for e in gnmy if e.name in BACKDROP_SCROLL_NAMES)
    return dict(  # noqa: C408
        playfield=plane,
        palette=art.head_palette(palette_head, art.DEFAULT_PALETTE_SLOT),
        gnmy=gnmy,
        scroll=select_scroll_variants(scroll_names, variant_key),
        player_sprite=stand_poses[0].pixels if stand_poses else None,
        clips=clips,
        overlays=overlays,
        extras=extras,
        placed_sprites=placed,
        placement_report=placement_report,
        pad_poses=resolve_pad_poses(world, gnmy),
        pad_clips=resolve_pad_clips(world, gnmy),
        flash_art=resolve_flash_art(world, gnmy),
        landing_coin_art=resolve_landing_coin_art(world),
        mega_art=mega_art,
        tree_art=resolve_tree_art(world, gnmy),
        kipp_art=resolve_kippfelsen_art(world, gnmy),
        boot_art=resolve_boot_art(world, gnmy),
        fish_art=resolve_fish_art(world, gnmy),
        tonn_art=resolve_tonn_art(world, gnmy),
        magic_art=resolve_magic_art(world, gnmy),
        bubble_art=resolve_bubble_art(world, gnmy),
        swing_art=resolve_swing_art(world, gnmy),
        flower_art=resolve_flower_art(world, gnmy),
        spikes_box=resolve_spikes_boxes(world, gnmy),
        water_art=water_art,
        vissekop_art=resolve_vissekop_art(world, gnmy),
        barrel_art=resolve_barrel_art(world, gnmy, main, shared),
        boulders_art=resolve_boulders_art(world, gnmy),
        **{
            f"{role}_art": resolve_model_art(role, world, gnmy, palette_head, source)
            for role in MODELS
        },
        ballon_art=resolve_ballon_art(world, gnmy, main),
        airship_art=resolve_airship_art(world, gnmy, main, shared),
        parallax_layers=resolve_parallax_layers(world, gnmy),
        sine_table=shared["sine"] if mega_art else None,
        revive_poses=resolve_revive_poses(world, gnmy),
        enemy_clips=resolve_enemy_clips(world, gnmy),
        lorock_clips=resolve_lorock_clips(world, gnmy),
        moneybag_clip=resolve_moneybag_clip(world, gnmy),
    )


def load_level(
    path: str | Path,
    *,
    playfield: int = 0,
    backdrop_planes: Sequence[int] = (),
    collision: CollisionModel | None = None,
    variant_key: int | None = None,
    hero_planes: Sequence[int] | None = None,
) -> Level:
    """Load a ``.WLD`` into a :class:`Level`.

    ``variant_key`` (``backdrop_geom.variant_key(section, sublevel)``) selects the keyed
    ``ScrollMap`` variant of each backdrop plane (§2.11.b); ``None`` keeps the default.

    Decodes the ``CELL`` bank and the ``HEAD`` palette (default slot 1, the
    ``[H]`` choice documented in ``art``) so the level carries the art needed
    to render, alongside the collision grid the simulation walks on.  It also
    decodes the playfield plane's ``GNMY`` placements into ``Level.gnmy``,
    resolving each entry's ``NMY`` record name (Q32 **[V]**: ``Start`` = spawn,
    ``Exit`` = level exit, ``Moneybag`` = collectable; every other name is
    unmapped).

    ``hero_planes`` names the planes the hero can be in besides the playfield (each must be
    the playfield or in ``backdrop_planes``); ``None`` applies :func:`bridge_planes`.  With
    more than one, ``Level.planes`` holds one view per plane, each equal to what
    ``load_level(playfield=<that plane>)`` returns but for the colours, which stay those of
    ``playfield`` (:attr:`Level.palette_head`).
    """
    source = Path(path)
    world = wld.shared_file(source)
    sections = art.planes(world)
    if not sections:
        raise art.ArtError(f"{source.name} has no planes (HEAD/TTAB/MAP)")

    cell_chunk = next((c for c in world.chunks if c.tag == "CELL"), None)
    cells = art.decode_cells(cell_chunk) if cell_chunk is not None else ()

    if not 0 <= playfield < len(sections):
        raise art.ArtError(
            f"playfield plane {playfield} is out of range for {len(sections)} planes"
        )

    gnmy_planes = _decode_gnmy_per_plane(world)

    backdrops: list[BackdropPlane] = []
    sprites = anim_clip.sprite_map(world) if backdrop_planes else {}
    for plane in backdrop_planes:
        if not 0 <= plane < len(sections):
            raise art.ArtError(
                f"backdrop plane {plane} is out of range for {len(sections)} planes"
            )
        entries = gnmy_planes[plane] if plane < len(gnmy_planes) else ()
        backdrops.append(
            BackdropPlane(
                plane=plane,
                gnmy=entries,
                scroll=select_scroll_variants(
                    (e for e in entries if e.name in BACKDROP_SCROLL_NAMES), variant_key
                ),
                parallax=_resolve_parallax(world, entries, sprites),
            )
        )

    if hero_planes is None:
        heroes = bridge_planes(gnmy_planes, playfield, backdrop_planes)
    else:
        for plane in hero_planes:
            if plane != playfield and plane not in backdrop_planes:
                raise art.ArtError(
                    f"hero plane {plane} is neither the playfield nor a backdrop plane"
                )
        heroes = tuple(sorted({playfield, *hero_planes}))

    main = source.parent / "MAIN.WLD"
    base_clips = load_clip_table(main)
    base_clips = {
        **base_clips,
        **load_clip_table(
            main,
            clip_tags=(
                PLAYER_PUSH_ANIM,
                PLAYER_WHEEL_ANIM,
                PLAYER_BUI1_ANIM,
                *PLAYER_DOOR_ANIMS,
                *PLAYER_HOOK_ANIMS,
            ),
        ),
    }
    shared = {"base_clips": base_clips, "clips": {}, "sine": _load_sine_table(source)}
    cset_font, puff_clip = load_text_box_clips(main)
    common = dict(  # noqa: C408
        name=source.stem,
        path=source,
        sections=sections,
        cells=cells,
        collision=collision or CollisionModel(),
        overlay_counts=load_overlay_counts(main),
        variant_key=variant_key,
        wheel_sine=shared["sine"],  # S0-18: the wheel needs it in every level
        hud=load_hud(main),
        thief_clips=resolve_thief_clips(world),
        helmet_clip=load_helmet_clip(main),
        helmet_clips={
            tag: clip
            for tag in HELMET_CLIP_TAGS[1:]
            if (clip := load_helmet_clip(main, tag)) is not None
        },
        critter_clips=resolve_critter_clips(world),
        cset_font=cset_font,
        puff_clip=puff_clip,
        entry_clips=load_entry_clips(main),
        pot_clip=load_pot_clip(main),
        lid_clip=load_lid_clip(main),
        rock_clip=load_rock_clip(main),
        boom_clip=load_boom_clip(main),
        bubble_clip=_load_hero_clip(main, "BUI2"),
        bubble_boom_clip=_load_hero_clip(main, "BOOM", per_keyframe=True),
        helm_item_clip=load_pot_item_clip(main, "HELM"),
        up_item_clip=load_pot_item_clip(main, "UP"),
        burst_clips=load_burst_clips(main),
        coin_clip=load_coin_clip(main),
        tail_clip=load_tail_clip(main),
        star_item_clip=load_star_item_clip(main),
        lemming_clips=load_lemming_clips(main),
    )
    multi = len(heroes) > 1
    views: dict[int, Level] = {}
    for plane in heroes:
        fields = _plane_fields(
            source, world, sections, gnmy_planes, plane, variant_key, shared,
            sections[playfield].head,
        )  # fmt: skip
        views[plane] = Level(
            **common,
            **fields,
            backdrops=tuple(backdrops)
            if plane == playfield
            else tuple(b for b in backdrops if b.plane > plane),
            home_plane=playfield if multi else None,
            planes=views if multi else {},
        )
    return views[playfield]
