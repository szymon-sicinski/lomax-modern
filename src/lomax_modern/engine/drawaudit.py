"""Draw audit, gate G2 of ``docs/roadmap/62``: is every placement that should be seen, seen?

For each ``GNMY`` placement of every hero plane, one frame is rendered with the camera centred on
it and a second one with that placement taken out of the level, both from a fresh state after
the same :data:`AUDIT_TICKS` ticks, and the differing pixels are counted.  At least
:data:`MIN_DIFF_PIXELS` must differ, unless the placement's name is on an allow-list that says why
it draws nothing.  Sprites, engine-module objects and the 3-D quads are all covered by the same
difference.  The hero is not drawn (he would cover whatever stands at the start).

The same frames feed the **undrawn ledger**: every ``(record, clip)`` of the level's world none of
whose sprites reached a draw call.  The frames show the first few ticks, so a clip that only plays
later (a jump, a hit) is listed too: the ledger is an upper bound on undrawn art, not a defect
list.

Only names and integers leave this module; no frame is kept or written.  A difference proves that
*something* is drawn, not that it is the right picture.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace

from .. import anim_clip, renderer
from ..anim_nmy import GnmyEntry, anim_tag_name
from . import rotate, zoomplane
from .entities import Input
from .level import (
    FOREGROUND_NO_CLIP_REASON,
    GENERATOR_SPAWNED_FLAG,
    Level,
    PlacedSprite,
    _keyframe_layer,
    _records_for,
)
from .parallax_fg import _params_of
from .render import VIEWPORT_HEIGHT, VIEWPORT_WIDTH, render_tiles
from .state import GameState, new_game_state

#: The fewest pixels that must change for a placement to count as seen: the area of the smallest
#: thing the engine itself draws for an object, the 4 x 4 coin marker.  Both frames come from the
#: same deterministic code, so there is no noise to reject; the margin is against a few stray
#: pixels (one sparkle, a clipped corner) passing for an object a player would notice.
MIN_DIFF_PIXELS = 16

#: Ticks run with the camera on the placement before the frame.  Objects that only exist near the
#: camera are made by the entity pass in one of up to four tick phases; eight ticks see each twice.
AUDIT_TICKS = 8

#: Placement names (four-byte prefix, as everywhere in the engine) that may draw nothing in the
#: audit frame, each with the reason.  A name is only excused, never skipped: it is still measured.
ALLOW_HIDDEN: dict[str, str] = {
    "Star": "the hero's entry point; its trapdoor is drawn by the entry sequence from tick 136",
    "Musi": "a music cue has no picture",
    "Gene": "an invisible spawn trigger",
    "Pots": "a pot a Generator has yet to make does not exist",
    "Ufos": "an ambient spawner; its bugs are not placements",
    "Ball": "the balloon spawner is invisible; the balloon comes later",
    "Bubb": "the spawner draws nothing; its bubbles come later",
    "Lock": "the vertical camera lock draws nothing",
    "Forc": "the autoscroll draws nothing",
    "Zoom": "three words stored and never read",
    "Scro": "the backdrop scroll is not a picture",
    "Geld": "an inert placement that is never made",
    "Pinb": "an inert placement (flag 0x2000); its swing is never made",
    "EndS": "an inert placement; the Airship makes its spikes by name",
    "Obst": "an inert placement; the Airship makes its obstacle by name",
}

#: The one rule that is not a name alone: these placements, when they carry the generator flag
#: (``0x2000``), are made by a ``Generator`` and not by the level.
GENERATOR_MADE = ("Henc", "Mega", "Loos", "Barr", "Thie", "Swin", "Flow")
GENERATOR_REASON = "does not exist until its Generator fires"

_BLANK_NAME = "~audit"


@dataclass(frozen=True)
class PlacementAudit:
    plane: int
    index: int  # into that plane's ``Level.gnmy``
    name: str
    x: int
    y: int
    drawn: bool  # counted as drawn by the placement report
    pixels: int  # pixels that differ with and without the placement
    status: str  # "pass", "allowed", "fail" or "missing" (no handler: only the grey marker)
    reason: str = ""  # why an "allowed" placement may draw nothing


@dataclass(frozen=True)
class UndrawnClip:
    record: str
    tag: str
    sprites: int  # keyframes of the clip that resolve to pixels


@dataclass(frozen=True)
class DrawAudit:
    placements: tuple[PlacementAudit, ...]
    undrawn: tuple[UndrawnClip, ...]
    clips: int  # clips of the world that resolve to at least one sprite

    @property
    def failures(self) -> tuple[PlacementAudit, ...]:
        return tuple(p for p in self.placements if p.status in ("fail", "missing"))

    def format(self) -> str:
        seen, allowed = (
            sum(p.status == s for p in self.placements) for s in ("pass", "allowed")
        )
        head = f"draw audit: {len(self.placements)} placements, {seen} seen, {allowed} allowed"
        lines = [f"{head}, {len(self.failures)} failed"]
        lines += [
            f"  {p.status.upper()}: plane {p.plane} #{p.index} {p.name} at ({p.x}, {p.y}): "
            f"{p.pixels} pixels"
            for p in self.failures
        ]
        lines.append(f"undrawn ledger: {len(self.undrawn)} of {self.clips} clips")
        lines += [f"  {c.record} {c.tag}: {c.sprites} sprites" for c in self.undrawn]
        return "\n".join(lines)


def _key(indices, width: int, height: int) -> tuple[int, int, bytes]:
    return width, height, bytes(indices)


def _world_clips(level: Level) -> list[tuple[str, str, set, int]]:
    """``(record, tag, sprite keys, resolved keyframes)`` of every clip of the level's world.

    A clip's keys include the three mirrorings, so a draw facing left still counts."""
    from .. import wld

    if not level.path.is_file():
        return []
    world = wld.shared_file(level.path)
    sprites = anim_clip.sprite_map(world)
    out = []
    for record in _records_for(world):
        for anim in record.anims:
            keys: set = set()
            resolved = 0
            for kf in anim.frames:
                layer = _keyframe_layer(sprites, kf)
                if layer is None:
                    continue
                resolved += 1
                px = layer[2]
                w, h = px.width, px.height
                rows = [bytes(px.indices[y * w : (y + 1) * w]) for y in range(h)]
                for some in (rows, rows[::-1]):
                    keys.add((w, h, b"".join(some)))
                    keys.add((w, h, b"".join(r[::-1] for r in some)))
            if resolved:
                out.append((record.name, anim_tag_name(anim.tag).strip(), keys, resolved))
    return out


@contextmanager
def _recording(used: set) -> Iterator[None]:
    """Collect the key of every sprite handed to a draw primitive while the block runs."""
    seen: dict[int, object] = {}  # id -> the indices, held so that an id is never reused

    def note(indices, width: int, height: int) -> None:
        if id(indices) not in seen:
            seen[id(indices)] = indices
            used.add(_key(indices, width, height))

    saved: list[tuple[object, str, Callable]] = []

    def wrap(owner, name: str, at: int) -> None:
        """``at``: the position of ``indices`` among the arguments (width, height follow it)."""
        real = getattr(owner, name)

        def spy(*args, **kwargs):
            note(*args[at : at + 3])
            return real(*args, **kwargs)

        saved.append((owner, name, real))
        setattr(owner, name, spy)

    wrap(renderer.Framebuffer, "blit_sprite", 1)
    wrap(renderer.Framebuffer, "blit_sprite_alpha", 1)
    wrap(renderer.Framebuffer, "alpha_runs", 1)
    wrap(zoomplane.ZoomFramebuffer, "blit_sprite_alpha", 1)
    wrap(rotate, "turned", 1)  # every turned sprite
    try:
        yield
    finally:
        for owner, name, real in saved:
            setattr(owner, name, real)


@contextmanager
def _without(level: Level, index: int) -> Iterator[None]:
    """``level`` with placement ``index`` taken out, in place and restored afterwards.

    The entry is renamed rather than removed, so that the art tables keyed by placement index
    stay right.  In place, because the renderer's picture caches are keyed by the level object:
    a copy would rebuild every backdrop for every placement."""
    entry = level.gnmy[index]
    names = ("gnmy", "placed_sprites", "parallax_layers", "placement_report")
    saved = tuple(getattr(level, n) for n in names)
    gnmy = (*level.gnmy[:index], replace(entry, name=_BLANK_NAME), *level.gnmy[index + 1 :])
    report = level.placement_report
    if report is not None:
        report = replace(report, missing=tuple(e for e in report.missing if e is not entry))
    taken = (
        gnmy,
        tuple(s for s in level.placed_sprites if s.entry is not entry),
        tuple(lay for lay in level.parallax_layers if lay.entry is not entry),
        report,
    )
    try:
        for name, value in zip(names, taken, strict=True):
            object.__setattr__(level, name, value)
        yield
    finally:
        for name, value in zip(names, saved, strict=True):
            object.__setattr__(level, name, value)


def _scrolled(origin: int, middle: int, view: int, ratio: int) -> int:
    """The camera target on one axis of a layer drawn at ``origin - camera * ratio %`` (and every
    period from there).  An unscrolled axis keeps the plain position."""
    if ratio <= 0:
        return origin + middle
    return (origin + middle - view // 2) * 100 // ratio + view // 2


def _centre(level: Level, entry: GnmyEntry) -> tuple[int, int]:
    """The camera's target: the middle of the placement's sprites, or its own position when it has
    none.  A ``Parallax`` layer scrolls faster or slower than the plane, so its target is the
    camera position that puts the layer mid-screen."""
    for lay in level.parallax_layers:
        if lay.entry is entry:
            left, top, right, bottom = lay.box
            params = _params_of(entry.params)  # p3 / p5: x / y scroll ratio in percent
            return (
                _scrolled(entry.x, (left + right) // 2, VIEWPORT_WIDTH, params[3]),
                _scrolled(entry.y, (top + bottom) // 2, VIEWPORT_HEIGHT, params[5]),
            )
    own = [s for s in level.placed_sprites if s.entry is entry]
    if not own:
        return entry.x, entry.y
    x0, x1 = min(s.x for s in own), max(s.x + s.width for s in own)
    y0, y1 = min(s.y for s in own), max(s.y + s.height for s in own)
    return (x0 + x1) // 2, (y0 + y1) // 2


def _frame(level: Level, plane: int, centre: tuple[int, int]) -> list[int]:
    state: GameState = new_game_state(level.home)
    state.enter_plane(plane)

    def aim() -> None:
        state.camera.cam_x = centre[0] - VIEWPORT_WIDTH // 2
        state.camera.cam_y_fp = (centre[1] - VIEWPORT_HEIGHT // 2) << 16
        state.shake_y = 0
        state.player.hidden = True

    for _ in range(AUDIT_TICKS):
        aim()
        state.tick(Input())
    aim()
    return render_tiles(level.home.on_plane(plane), state).pixels


def _excuse(entry: GnmyEntry, level: Level, allow: Mapping[str, str]) -> str:
    """The reason ``entry`` may draw nothing, or ``""``."""
    prefix = (entry.name or "")[:4]
    if prefix in allow:
        return allow[prefix]
    if prefix in GENERATOR_MADE and entry.flags & GENERATOR_SPAWNED_FLAG:
        return GENERATOR_REASON
    report = level.placement_report
    if report is not None:
        for name, _count, reason in report.hidden:
            if name == entry.name and reason == FOREGROUND_NO_CLIP_REASON:
                return reason
    return ""


def audit_level(
    level: Level,
    *,
    allow: Mapping[str, str] = ALLOW_HIDDEN,
    min_pixels: int = MIN_DIFF_PIXELS,
) -> DrawAudit:
    """Audit every placement of every hero plane of ``level``.

    Raises :class:`ValueError` for an allow-list entry without a reason.  ``level`` is changed
    while the audit runs and restored before it returns, so it must not be shared with a thread."""
    unexplained = sorted(n for n, r in allow.items() if not isinstance(r, str) or not r.strip())
    if unexplained:
        raise ValueError(f"allow-list entries without a reason: {', '.join(unexplained)}")

    clips = _world_clips(level)
    used: set = set()
    for plane in level.backdrops:  # the still ones are painted into cached sky bitmaps
        for sprite in plane.parallax:
            for pose in sprite.poses:
                used.update(_key(p.indices, p.width, p.height) for p in pose)

    # A level with no sprites draws every placement as a marker; an off-screen sprite in both
    # frames keeps that rule from switching on when the only real sprite is taken out.
    views = [level.home.on_plane(p) for p in level.hero_planes]
    originals = [v.placed_sprites for v in views]
    results: list[PlacementAudit] = []
    try:
        for view in views:
            if view.placed_sprites:
                far = PlacedSprite(GnmyEntry(0, 0, 0, 0, 0, (), None), -(10**6), -(10**6), 1, 1, (0,))
                object.__setattr__(view, "placed_sprites", (*view.placed_sprites, far))
        with _recording(used):
            for view in views:
                results += _audit_plane(view, allow, min_pixels)
    finally:
        for view, sprites in zip(views, originals, strict=True):
            object.__setattr__(view, "placed_sprites", sprites)
    undrawn = tuple(UndrawnClip(r, t, n) for r, t, keys, n in clips if not keys & used)
    return DrawAudit(tuple(results), undrawn, len(clips))


def _audit_plane(
    view: Level, allow: Mapping[str, str], min_pixels: int
) -> list[PlacementAudit]:
    plane = view.playfield
    report = view.placement_report
    missing = {id(e) for e in report.missing} if report is not None else set()
    drawn = {id(s.entry) for s in view.placed_sprites}
    out = []
    for index, entry in enumerate(view.gnmy):
        reason, pixels = "", 0
        if id(entry) in missing:
            status = "missing"
        else:
            centre = _centre(view, entry)
            present = _frame(view, plane, centre)
            with _without(view, index):
                absent = _frame(view, plane, centre)
            pixels = sum(a != b for a, b in zip(present, absent, strict=True))
            if pixels >= min_pixels:
                status = "pass"
            else:
                reason = _excuse(entry, view, allow)
                status = "allowed" if reason else "fail"
        name, was_drawn = entry.name or "", id(entry) in drawn
        out.append(
            PlacementAudit(plane, index, name, entry.x, entry.y, was_drawn, pixels, status, reason)
        )
    return out
