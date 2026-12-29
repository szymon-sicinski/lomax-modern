"""Backdrop ``Parallax`` poses, layers, depth order, lift, ``p7``, sway and blend (BON-O7b,
``docs/file-formats.md`` §2.68.g rows 2-7).  Synthetic worlds only.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, parallax_bg
from lomax_modern.engine.render import COLOUR_SKY, backdrop_cache, prepare_scaled_art
from lomax_modern.engine.rotate import rotated_indices
from lomax_modern.renderer import mix565, new_framebuffer, rgb15_to_rgb565
from tests.fixtures.synth import anim_payload, backdrop_palettes, backdrop_world

SLOT = 4
#: ``W_A``: K placement params in the high nibble, 2 = the sway and lift flags work.
K7, K8 = 7 << 4, 8 << 4
FLAGS_WORK = 2
END = 0x80  # keyframe flag: last layer of its pose
MIRROR = 0x08
SPOT = (40, 40)


def colour(index: int) -> int:
    return rgb15_to_rgb565(backdrop_palettes()[SLOT][index])


def dot(index: int, *, width: int = 1, height: int = 1, pixels: bytes | None = None) -> bytes:
    """``ANIM`` sprite ``index`` (1-based): one pixel (or ``pixels``) of palette index ``index``."""
    return anim_payload(
        1, width=width, height=height, type_index=index - 1, flags=SLOT,
        pixels=pixels or bytes([index]) * (width * height),
    )  # fmt: skip


SPRITES = [dot(i) for i in range(1, 7)]


def record(keyframes, *, wa: int = K7, rate: int = 64):
    """A ``Parallax`` record; ``keyframes`` are ``(sprite, dx, dy, flags)``."""
    frames = [(sprite, 1, dx, dy, flags) for sprite, dx, dy, flags in keyframes]
    return ("Parallax", wa, [("PARA", frames, (0, 0, 0, 0), rate)])


def place(
    index: int = 0, *, at=SPOT, flags: int = 0, depth: int = 0, blend: int = 0, p7=None, period=0
):
    params = (period, 0, 0, 0, 0, 0, blend) + (() if p7 is None else (p7 & 0xFFFF,))
    return (index, *at, flags | depth << 10, params, None)


def make_level(tmp_path: Path, records, placements, sprites=SPRITES):
    path = tmp_path / "W.WLD"
    size = sum(10 + 2 * len(p[4]) for p in placements) + 2
    sky = {"w": 4, "h": 4, "gnmy": list(placements), "gnmy_trailer": -size % 4}
    planes = [{"w": 40, "h": 20}, sky]
    path.write_bytes(backdrop_world(planes, records=records, sprites=sprites))
    return load_level(path, playfield=0, backdrop_planes=(1,))


def frame(level, ticks: int = 0, *, scale: int = 1):
    fb = new_framebuffer(96, 64, COLOUR_SKY, scale)
    backdrop_cache(level).draw(fb, 0, 0, ticks)
    return fb


def painted(fb) -> dict[tuple[int, int], int]:
    return {
        (i % fb.width, i // fb.width): word for i, word in enumerate(fb.pixels) if word != COLOUR_SKY
    }


SIX_POSES = record([(i, 0, 0, END) for i in range(1, 7)])


def test_six_poses_at_rate_64_change_every_4_ticks_and_repeat_after_24(tmp_path: Path) -> None:
    level = make_level(tmp_path, [SIX_POSES], [place(at=(8, 8)), place(at=(20, 8))])
    seen = [painted(frame(level, t)) for t in range(48)]
    want = [colour(1 + t // 4 % 6) for t in range(48)]
    assert seen == [{(8, 8): c, (20, 8): c} for c in want]  # both placements in step


def test_five_layers_of_one_pose_are_drawn_earlier_keyframes_on_top(tmp_path: Path) -> None:
    keyframes = [(1, 0, 0, 0), (2, 3, 0, 0), (3, 6, -2, 0), (4, 0, 5, 0), (5, 0, 0, END)]
    level = make_level(tmp_path, [record(keyframes)], [place()])
    x, y = SPOT
    assert painted(frame(level)) == {
        (x, y): colour(1),  # over layer 5
        (x + 3, y): colour(2),
        (x + 6, y - 2): colour(3),
        (x, y + 5): colour(4),
    }


def test_a_mirrored_keyframe_mirrors_its_pixels(tmp_path: Path) -> None:
    pair = dot(1, width=2, pixels=bytes([1, 2]))
    level = make_level(tmp_path, [record([(1, 0, 0, END | MIRROR)])], [place()], [pair])
    x, y = SPOT
    assert painted(frame(level)) == {(x, y): colour(2), (x + 1, y): colour(1)}


def test_depth_indices_are_drawn_7_then_0_1_2_whatever_the_placement_order(tmp_path: Path) -> None:
    records = [record([(i, 0, 0, END)]) for i in range(1, 5)]
    by_index = {7: 0, 0: 1, 1: 2, 2: 3}  # depth index -> record
    placements = [place(by_index[d], depth=d) for d in (2, 1, 0, 7)]
    level = make_level(tmp_path, records, placements)
    order = parallax_bg.in_depth_order(level.backdrops[0].parallax)
    assert [(s.entry.flags >> 10) & 7 for s in order] == [7, 0, 1, 2]
    assert painted(frame(level)) == {SPOT: colour(4)}  # index 2 is in front
    for back, front in ((7, 0), (0, 1), (1, 2)):
        two = [place(by_index[front], depth=front), place(by_index[back], depth=back)]
        level = make_level(tmp_path, records, two)
        assert painted(frame(level)) == {SPOT: colour(by_index[front] + 1)}


@pytest.mark.parametrize(
    ("wa", "flags", "p7", "dy"),
    [
        pytest.param(K8 | FLAGS_WORK, 2, 0, -16, id="lift"),
        pytest.param(K8 | FLAGS_WORK, 0, 10, 10, id="p7-alone"),
        pytest.param(K8 | FLAGS_WORK, 2, 10, -6, id="lift-and-p7"),
        pytest.param(K8 | 1, 2, 10, 10, id="record-without-the-lift"),
        pytest.param(K8, 2, -5, -5, id="negative-p7"),
    ],
)
def test_lift_is_16_up_and_p7_adds_to_y(tmp_path: Path, wa, flags, p7, dy) -> None:
    level = make_level(tmp_path, [record([(1, 0, 0, END)], wa=wa)], [place(flags=flags, p7=p7)])
    assert painted(frame(level)) == {(SPOT[0], SPOT[1] + dy): colour(1)}


def test_blend_byte_goes_through_the_translucent_path(tmp_path: Path) -> None:
    level = make_level(tmp_path, [record([(1, 0, 0, END)])], [place(blend=150)])
    assert painted(frame(level)) == {SPOT: mix565(colour(1), COLOUR_SKY, 150)}


def test_sway_sequence_turns_past_640_and_stays_bounded() -> None:
    sway = parallax_bg.Sway(-160, 40)
    assert [sway.angle(t) for t in range(5)] == [-160, -120, -80, -40, 0]
    # at 640 the target flips; from then the speed falls by 1 a tick
    assert [sway.angle(t) for t in (20, 21, 22, 23)] == [640, 679, 717, 754]
    swing = [sway.angle(t) for t in range(3000)]
    assert (min(swing), max(swing)) == (-1420, 1420)  # the original's step, emulated
    assert (min(map(sway.rotation, range(3000))), sway.rotation(0)) == (-142, -16)
    # a far tick read first gives the same value as walking there
    assert parallax_bg.Sway(-160, 40).angle(2999) == swing[2999]


def test_sway_cycle_is_reused_not_recomputed() -> None:
    far = 10**9
    sway = parallax_bg.Sway(0, 45)
    value = sway.angle(far)
    start, period = sway._cycle
    assert len(sway._angles) < 100_000
    assert value == sway.angle(start + (far - start) % period)


def test_sway_init_draws_the_angle_then_the_target() -> None:
    draws = iter((31, 7))
    sway = parallax_bg.new_sway(lambda: next(draws))
    assert sway.angle(0) == 150
    assert sway._state == (150, 40, 47)


BAR = dot(1, width=1, height=8)


def bar_level(tmp_path: Path, *, wa=K8 | FLAGS_WORK, flags=1, blend=0):
    records = [record([(1, 0, -8, END)], wa=wa)]
    return make_level(tmp_path, records, [place(flags=flags, blend=blend)], [BAR])


@pytest.mark.parametrize("blend", [0, 150])
def test_sway_turns_the_sprite_about_the_placement_point(tmp_path: Path, monkeypatch, blend) -> None:
    monkeypatch.setattr(parallax_bg, "new_sway", lambda rand: parallax_bg.Sway(2560, 40, speed=0))
    fb = frame(bar_level(tmp_path, blend=blend))
    x, y = SPOT
    word = mix565(colour(1), COLOUR_SKY, blend) if blend else colour(1)
    # a quarter turn counter-clockwise: the bar above the point now lies to its left
    assert painted(fb) == {(x - 8 + i, y - 1): word for i in range(8)}


@pytest.mark.parametrize(("wa", "flags"), [(K8, 1), (K8 | FLAGS_WORK, 0)])
def test_no_sway_without_the_record_bit_and_the_flag(tmp_path: Path, wa, flags) -> None:
    x, y = SPOT
    upright = {(x, y - 8 + i): colour(1) for i in range(8)}
    level = bar_level(tmp_path, wa=wa, flags=flags)
    assert [painted(frame(level, t)) for t in (0, 30, 90)] == [upright] * 3


def test_a_swaying_placement_moves_with_the_tick(tmp_path: Path) -> None:
    level = bar_level(tmp_path)
    assert painted(frame(level, 0)) != painted(frame(level, 30))


def test_rotated_indices_keep_the_art_at_no_turn() -> None:
    art = bytes([0, 1, 2, 3, 4, 0])
    assert rotated_indices(art, 3, 2, -1, -2, 0) == (art, 3, 2, -1, -2)


def test_the_stamp_path_draws_what_the_bitmap_path_draws(tmp_path: Path, monkeypatch) -> None:
    """A still placement drawn each frame gives the pre-rendered bitmap's pixels."""
    block = dot(1, width=5, height=3, pixels=bytes(range(1, 16)))
    records = [record([(1, -2, -1, END)])]
    placements = [place(period=7, at=(3, 9))]
    want = [frame(make_level(tmp_path, records, placements, [block]), t).pixels for t in (0, 9)]
    monkeypatch.setattr(parallax_bg, "is_still", lambda sprite: False)
    level = make_level(tmp_path, records, placements, [block])
    assert [layer[0] for layer in backdrop_cache(level).layers] == ["moving"]
    assert [frame(level, t).pixels for t in (0, 9)] == want


def test_only_still_placements_are_pre_rendered(tmp_path: Path) -> None:
    records = [record([(1, 0, 0, END)]), SIX_POSES]
    level = make_level(tmp_path, records, [place(0), place(1), place(0, blend=150)])
    assert [layer[0] for layer in backdrop_cache(level).layers] == ["sky", "moving", "moving"]


def test_scaled_art_of_moving_placements_is_built_up_front(tmp_path: Path, capsys) -> None:
    render_mod = importlib.import_module("lomax_modern.engine.render")
    level = make_level(tmp_path, [SIX_POSES], [place(), place(blend=150, at=(60, 40))])
    prepare_scaled_art(level, 4)
    assert "preparing art" in capsys.readouterr().err
    warmed = render_mod.backdrop_cache(level).layers
    assert [layer[0] for layer in warmed] == ["moving", "moving"]
    fb = frame(level, 5, scale=4)
    x, y = SPOT
    assert fb.pixels[(y * 4) * fb.pw + x * 4] == colour(2)
    assert fb.pixels[(y * 4) * fb.pw + 60 * 4] == mix565(colour(2), COLOUR_SKY, 150)


@pytest.mark.parametrize("blend", [0, 150])
def test_a_turned_sprite_is_blocks_of_its_pixels_at_scale_4(tmp_path, monkeypatch, blend) -> None:
    monkeypatch.setattr(parallax_bg, "new_sway", lambda rand: parallax_bg.Sway(2560, 40, speed=0))
    level = bar_level(tmp_path, blend=blend)
    small, big = frame(level), frame(level, scale=4)
    assert painted(small)
    assert list(big.pixels) == [
        small.pixels[(y // 4) * small.width + x // 4] for y in range(big.ph) for x in range(big.pw)
    ]


def test_a_smaller_earlier_keyframe_stays_on_top_of_a_bigger_later_one(tmp_path: Path) -> None:
    sprites = [dot(1), dot(2, width=3, height=3)]
    level = make_level(tmp_path, [record([(1, 1, 1, 0), (2, 0, 0, END)])], [place()], sprites)
    x, y = SPOT
    assert painted(frame(level))[(x + 1, y + 1)] == colour(1)


def test_prepared_art_is_not_built_again_while_drawing(tmp_path, monkeypatch) -> None:
    renderer = importlib.import_module("lomax_modern.renderer")
    level = make_level(tmp_path, [SIX_POSES], [place(), place(blend=150, at=(60, 40))])
    prepare_scaled_art(level, 4)

    def build(*args, **kwargs):
        raise AssertionError("a stamp was built during play")

    for name in ("_sprite_stamp", "_scale_stamp", "epx_flat"):
        monkeypatch.setattr(renderer, name, build)
    for ticks in range(0, 24, 4):  # every pose
        frame(level, ticks, scale=4)
