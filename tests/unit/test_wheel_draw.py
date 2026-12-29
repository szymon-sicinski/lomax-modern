"""S0-18: drawing the wheel and the per-pose ``WAHL`` hero clip (§2.43.e).  Synthetic art only."""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state, select_clip
from lomax_modern.engine.hud import Hud, HudClip, HudSprite
from lomax_modern.engine.render import camera, pose_origin, render_tiles
from lomax_modern.engine.wheel import ICON_CLIPS, Wheel
from lomax_modern.engine.wheel_draw import draw_wheel
from lomax_modern.renderer import Framebuffer, head_palette565, mix565
from tests.fixtures.synth import (
    anim_frames_payload,
    backdrop_world,
    main_world_with_clips,
)

SINE = tuple(round(16384 * math.sin(2 * math.pi * i / 1024)) for i in range(1024))
ZWEI_SLOT = 3  # one icon's layer sits on its own palette slot


def _icons() -> dict[str, HudClip]:
    """Six 3x3 icons at (-1, -1), every pixel non-zero; palette index = clip number + 1."""
    clips = {}
    for i, tag in enumerate(ICON_CLIPS):
        slot = ZWEI_SLOT if tag == "ZWEI" else None
        poses = tuple(
            (HudSprite(-1, -1, 3, 3, (i + 1 + 10 * pose,) * 9, slot),)
            for pose in range(2)
        )
        clips[f"Icons.{tag}"] = HudClip("Icons", tag, poses)
    return clips


def _scene(tmp_path: Path, view_w: int, *, radius_ticks: int = 30):
    path = tmp_path / "D.WLD"
    path.write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    level = dataclasses.replace(load_level(path), hud=Hud(_icons()), sine_table=SINE)
    state = new_game_state(level, spawn_x=300.0, spawn_y=200.0, view_w=view_w)
    closed = render_tiles(level, state)
    state.wheel = Wheel.create(
        int(state.player.centre_x), int(state.player.y + state.player.height), 1, SINE
    )
    for _ in range(radius_ticks):
        state.wheel.update(False, False, False, False, False, 1)
    return level, state, closed, render_tiles(level, state)


def _changed(level, state, closed, opened):
    """The pixels the wheel changed, as {(x - hero x, y - hero y): word}."""
    cam_x, cam_y = camera(level, state.player, state.view_w, 240, state.camera)
    ox, oy = pose_origin(state.player)
    hx, hy = ox - cam_x, oy - cam_y
    assert closed.width == opened.width
    out = {}
    for i, (a, b) in enumerate(zip(closed.pixels, opened.pixels)):
        if a != b:
            out[(i % closed.width - hx, i // closed.width - hy)] = b
    return out


def test_ring_at_rest_draws_front_opaque_and_the_rest_blended(tmp_path: Path) -> None:
    level, state, closed, opened = _scene(tmp_path, 320)
    head = level.sections[level.playfield].head
    changed = _changed(level, state, closed, opened)

    # one opaque 3x3 icon (the front FUNF) + five alpha-160 icons covering all 9 pixels (FL105)
    assert len(changed) == 9 + 5 * 9
    funf = head_palette565(head, 0).word(5)
    assert sum(1 for w in changed.values() if w == funf) == 9
    ox, oy = pose_origin(state.player)
    cam_x, cam_y = camera(level, state.player, state.view_w, 240, state.camera)
    palette = head_palette565(head, 0)
    expected = {}
    for icon in state.wheel.ring_positions():
        for ly in range(3):
            for lx in range(3):
                x, y = icon.x - 1 + lx, icon.y - 1 + ly  # ring point + the layer's own (-1, -1)
                word = palette.word(icon.index + 1) if icon.index != 1 else None
                if icon.index == 1:  # ZWEI sits on its own palette slot
                    word = head_palette565(head, ZWEI_SLOT).word(2)
                under = closed.pixels[(y - cam_y) * closed.width + (x - cam_x)]
                expected[(x - ox, y - oy)] = (
                    word if icon.front else mix565(word, under, 160)
                )
    assert changed == expected


def test_the_front_icon_is_drawn_at_its_animated_pose(tmp_path: Path) -> None:
    level, state, closed, opened = _scene(
        tmp_path, 320, radius_ticks=33
    )  # T+33: pose 1
    head = level.sections[level.playfield].head
    funf_pose1 = head_palette565(head, 0).word(5 + 10)

    changed = _changed(level, state, closed, opened)

    assert sum(1 for w in changed.values() if w == funf_pose1) == 9
    assert state.wheel.front_pose() == 1


def test_a_layer_uses_its_own_palette_slot(tmp_path: Path) -> None:
    level, state, closed, opened = _scene(tmp_path, 320)
    head = level.sections[level.playfield].head
    zwei = head_palette565(head, ZWEI_SLOT).word(2)  # ZWEI = clip 1: index 2

    changed = _changed(level, state, closed, opened)

    assert zwei != head_palette565(head, 0).word(2)
    cam_x, cam_y = camera(level, state.player, state.view_w, 240, state.camera)
    zwei_icon = state.wheel.ring_positions()[1]  # faded: its own slot, blended over the backdrop
    under = closed.pixels[(zwei_icon.y - 1 - cam_y) * closed.width + zwei_icon.x - 1 - cam_x]
    ox, oy = pose_origin(state.player)
    assert changed[(zwei_icon.x - 1 - ox, zwei_icon.y - 1 - oy)] == mix565(zwei, under, 160)
    assert mix565(zwei, under, 160) != mix565(head_palette565(head, 0).word(2), under, 160)


def test_while_opening_all_six_are_blended(tmp_path: Path) -> None:
    _level, state, closed, opened = _scene(tmp_path, 320, radius_ticks=25)

    assert state.wheel.radius == 50
    assert len(_changed(_level, state, closed, opened)) == 6 * 9


def test_320_and_426_differ_only_by_the_window(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    narrow = _changed(*_scene(tmp_path / "a", 320))
    wide = _changed(*_scene(tmp_path / "b", 426))

    assert narrow and narrow == wide  # same offsets from the hero, same words


def test_a_closed_wheel_draws_nothing(tmp_path: Path) -> None:
    level, state, closed, _opened = _scene(tmp_path, 320)
    state.wheel = None

    assert render_tiles(level, state).pixels == closed.pixels


# --- WAHL: every layer of every pose ----------------------------------------------------------

BODY0, BODY1, BODY2 = 4, 5, 7  # three different body palette slots (pose 0, 1, 2)
HELMET_SLOT, EXTRA_SLOT = 6, 2


def _wahl() -> tuple:
    body = lambda s, at: (s, 1, *at, 0x80)
    helmet = lambda s, at: (s, 1, *at, 0x01)
    extra = lambda s, at: (s, 1, *at, 0x00)
    return (
        # pose 0: one layer
        body(1, (-3, -4)),
        # pose 1: helmet overlay, then the body (two layers)
        helmet(4, (-1, -5)),
        body(2, (-3, -4)),
        # pose 2: type-49-like extra, helmet, body (three layers; the body, last, is painted
        # first, so the extra is on top where they overlap)
        extra(5, (1, -5)),
        helmet(4, (-1, -5)),
        body(3, (-3, -4)),
    )


def _sprites() -> tuple[bytes, ...]:
    return (
        # 6x4 asymmetric bodies: index = 20 + column + 6 * row (pose 0), +40 / +60 for the others
        anim_frames_payload(
            0,
            (bytes(20 + c + 6 * r for r in range(4) for c in range(6)),),
            width=6,
            height=4,
            flags=BODY0,
        ),
        anim_frames_payload(
            1,
            (bytes(40 + c + 6 * r for r in range(4) for c in range(6)),),
            width=6,
            height=4,
            flags=BODY1,
        ),
        anim_frames_payload(
            2,
            (bytes(60 + c + 6 * r for r in range(4) for c in range(6)),),
            width=6,
            height=4,
            flags=BODY2,
        ),
        anim_frames_payload(
            3, (bytes([90, 91, 92, 93, 94, 95]),), width=3, height=2, flags=HELMET_SLOT
        ),
        anim_frames_payload(
            4, (bytes([100, 101, 102, 103]),), width=2, height=2, flags=EXTRA_SLOT
        ),
    )


def _wahl_scene(tmp_path: Path, pose: int, *, helmet: bool):
    (tmp_path / "MAIN.WLD").write_bytes(
        main_world_with_clips((("WAHL", _wahl()),), _sprites())
    )
    path = tmp_path / "D.WLD"
    path.write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    level = load_level(path)
    state = new_game_state(level, spawn_x=64.0, spawn_y=64.0)
    state.helmet = helmet
    state.player.wheel_shown, state.player.wheel_phase = True, pose << 8
    assert select_clip(state.player) == ("WAHL", pose)
    return level, state


def _layer_pixels(level, state, frame, layers):
    """Paint ``layers`` ``(dx, dy, w, indices, slot)`` over a dict, in order; 0 is transparent."""
    head = level.sections[level.playfield].head
    cam_x, cam_y = camera(level, state.player, 320, 240, state.camera)
    ox, oy = pose_origin(state.player)
    expected = {}
    for dx, dy, width, indices, slot in layers:
        palette = head_palette565(head, slot)
        for k, index in enumerate(indices):
            if index:
                x, y = ox + dx + k % width - cam_x, oy + dy + k // width - cam_y
                expected[(x, y)] = palette.word(index)
    return {pos: word for pos, word in expected.items()}, frame.width


def test_wahl_is_a_per_pose_table_of_poses_with_one_to_three_layers(
    tmp_path: Path,
) -> None:
    level, _ = _wahl_scene(tmp_path, 0, helmet=True)

    assert len(level.clips["WAHL"]) == 3  # one pose per 0x80-closed run, not per step
    assert [len(level.clip_extras("WAHL", i)) for i in range(3)] == [0, 0, 1]
    assert [len(level.clip_overlay("WAHL", i)) for i in range(3)] == [0, 1, 1]
    assert [level.clip_pose("WAHL", i).palette_slot for i in range(3)] == [
        BODY0,
        BODY1,
        BODY2,
    ]
    assert level.clip_extras("WAHL", 2)[0].palette_slot == EXTRA_SLOT
    assert level.clip_overlay("WAHL", 1)[0].palette_slot == HELMET_SLOT


def _expected(level, state, pose: int, *, helmet: bool):
    body = level.clip_pose("WAHL", pose)
    layers = [
        (body.dx, body.dy, body.pixels.width, body.pixels.indices, body.palette_slot)
    ]
    if helmet:
        layers += [
            (o.dx, o.dy, o.pixels.width, o.pixels.indices, o.palette_slot)
            for o in level.clip_overlay("WAHL", pose)
        ]
    layers += [
        (o.dx, o.dy, o.pixels.width, o.pixels.indices, o.palette_slot)
        for o in level.clip_extras("WAHL", pose)
    ]
    return layers


def test_every_layer_of_every_pose_is_drawn_through_its_own_slot(
    tmp_path: Path,
) -> None:
    for pose in range(3):
        sub = tmp_path / f"p{pose}"
        sub.mkdir()
        level, state = _wahl_scene(sub, pose, helmet=True)
        frame = render_tiles(level, state)

        painted, width = _layer_pixels(
            level, state, frame, _expected(level, state, pose, helmet=True)
        )

        assert painted
        for (x, y), word in painted.items():
            assert frame.pixels[y * width + x] == word, (pose, x, y)


def test_the_body_is_painted_first_and_the_earliest_keyframe_on_top(tmp_path: Path) -> None:
    level, state = _wahl_scene(tmp_path, 2, helmet=True)
    frame = render_tiles(level, state)
    head = level.sections[level.playfield].head
    body = level.clip_pose("WAHL", 2)
    extra = level.clip_extras("WAHL", 2)[0]
    cam_x, cam_y = camera(level, state.player, 320, 240, state.camera)
    ox, oy = pose_origin(state.player)

    # keyframes: extra (1, -5) 2x2, helmet (-1, -5) 3x2, body (-3, -4) 6x4
    px = lambda x, y: frame.pixels[(oy + y - cam_y) * frame.width + ox + x - cam_x]
    word = lambda slot, index: head_palette565(head, slot).word(index)
    body_at = lambda x, y: body.pixels.indices[(y - body.dy) * 6 + (x - body.dx)]
    assert px(2, -5) == word(EXTRA_SLOT, extra.pixels.indices[1])  # only the extra covers it
    assert px(1, -5) == word(EXTRA_SLOT, extra.pixels.indices[0])  # extra over helmet
    assert px(0, -4) == word(HELMET_SLOT, 94)  # helmet over body
    assert px(2, -4) == word(EXTRA_SLOT, extra.pixels.indices[3])  # extra over body
    assert px(-2, -4) == word(BODY2, body_at(-2, -4))  # only the body covers it


def test_the_helmet_overlay_is_hidden_without_a_helmet(tmp_path: Path) -> None:
    level, state = _wahl_scene(tmp_path, 1, helmet=False)

    bare = render_tiles(dataclasses.replace(level, overlays={}), state)
    frame = render_tiles(level, state)

    assert frame.pixels == bare.pixels  # no helmet worn: the type-48 layer is not drawn
    state.helmet = True
    assert render_tiles(level, state).pixels != bare.pixels
    assert [p.step for p in level.clips["WAHL"]] == [1, 1, 1]


def test_wahl_mirrors_with_facing(tmp_path: Path) -> None:
    level, state = _wahl_scene(tmp_path, 0, helmet=False)
    right = render_tiles(level, state)
    state.player.facing = -1

    assert render_tiles(level, state).pixels != right.pixels


@pytest.mark.parametrize("view_w", [320, 426])
def test_faded_icons_blend_over_an_asymmetric_backdrop_no_checker(tmp_path: Path, view_w: int) -> None:
    """FL105: out = (src*160 + dst*95) // 255 per pixel; the backdrop shows through everywhere."""
    level, state, _closed, _opened = _scene(tmp_path, view_w)
    head = level.sections[level.playfield].head
    palette = head_palette565(head, 0)
    fb = Framebuffer(view_w, 240, fill=0)
    for i in range(view_w * 240):
        fb.pixels[i] = (i * 2654435761 >> 7) & 0xFFFF  # every pixel its own word
    before = list(fb.pixels)
    cam_x, cam_y = camera(level, state.player, state.view_w, 240, state.camera)
    draw_wheel(fb, level, state, lambda slot: head_palette565(head, slot), palette, cam_x, cam_y)

    for icon in state.wheel.ring_positions():
        slot = ZWEI_SLOT if icon.index == 1 else 0
        src = head_palette565(head, slot).word(icon.index + 1)
        for ly in range(3):
            for lx in range(3):
                at = (icon.y - 1 + ly - cam_y) * view_w + icon.x - 1 + lx - cam_x
                want = src if icon.front else mix565(src, before[at], 160)
                assert fb.pixels[at] == want, (icon.index, lx, ly)
    # an odd and an even sprite-local pixel are both blended: no checker holes
    faded = next(i for i in state.wheel.ring_positions() if not i.front)
    holes = [
        fb.pixels[(faded.y - 1 + ly - cam_y) * view_w + faded.x - 1 + lx - cam_x]
        == before[(faded.y - 1 + ly - cam_y) * view_w + faded.x - 1 + lx - cam_x]
        for ly in range(3)
        for lx in range(3)
    ]
    assert not any(holes)
