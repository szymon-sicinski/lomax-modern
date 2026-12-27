"""The k x render path (UPS-1 step B; UPS-2 EPX art), synthetic fixtures only.

Every expectation is built by a plain-Python replication (``replicate``), never by the code
under test.
"""

from __future__ import annotations

import sys
import time
from array import array
from functools import partial

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.cli import main
from lomax_modern.end_dialog import draw_end_dialog
from lomax_modern.engine.run import run_slice
from lomax_modern.pacing import TICK_SECONDS, FramePacer
from lomax_modern.renderer import Framebuffer, ScaledFramebuffer, new_framebuffer
from tests.fixtures.install import build_install
from tests.unit import scale_scenes
from tests.unit.scale_scenes import SCENES
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_sequence import _world


def replicate(pixels, width: int, height: int, k: int = 2) -> list[int]:
    """``pixels`` (width x height, row-major) with every pixel repeated k x k."""
    out: list[int] = []
    for y in range(height):
        row = [pixels[y * width + x] for x in range(width) for _ in range(k)]
        for _ in range(k):
            out.extend(row)
    return out


def assert_edges_only(one, two, width: int, height: int) -> None:
    """The UPS-2 contract for a 2x frame against its 1x frame (art is EPX'd, the rest nearest).

    Shape is 2x; every word is one the 1x frame already has; and a pixel that
    differs from the replicated 1x pixel takes the colour of a 4-neighbour of its source
    pixel, i.e. EPX only moves colour across an edge.
    """
    assert len(two) == 4 * width * height
    assert set(two) <= set(one)
    rep = replicate(one, width, height)
    pw = 2 * width
    for at, (got, want) in enumerate(zip(two, rep, strict=True)):
        if got == want:
            continue
        x, y = (at % pw) // 2, (at // pw) // 2
        near = {
            one[ny * width + nx]
            for nx, ny in ((x, y - 1), (x + 1, y), (x - 1, y), (x, y + 1))
            if 0 <= nx < width and 0 <= ny < height
        }
        assert got in near, f"pixel {at}: {got} is not from a neighbour of ({x}, {y})"


# --- 1/2: known answer over every scene, and that the comparison can fail ---------------------


@pytest.mark.parametrize("name", sorted(SCENES))
def test_scene_at_2x_changes_art_only_at_edges(name: str) -> None:
    one, two = SCENES[name](1), SCENES[name](2)
    assert (two.width, two.height) == (one.width, one.height)
    assert_edges_only(one.pixels, two.pixels, one.width, one.height)


def test_the_scenes_include_widescreen_426() -> None:
    assert SCENES["full_level_426"](1).width == 426
    assert SCENES["pose_layers_own_palette"](1).width == 426


def test_comparison_is_sensitive_to_one_corrupt_word() -> None:
    one, two = SCENES["tiles"](1), SCENES["tiles"](2)
    expected = replicate(one.pixels, one.width, one.height)
    bad = list(two.pixels)
    bad[len(bad) // 2] ^= 1
    assert bad != expected
    # replicating only horizontally (no row copy) is a different, shorter image
    flat = [
        w
        for y in range(one.height)
        for x in range(one.width)
        for w in (one.pixels[y * one.width + x],) * 2
    ]
    assert flat != expected


def test_layered_pose_fixture_is_asymmetric(monkeypatch) -> None:
    """Swapping the body's and the helmet's palette slots must change the 1x picture."""
    base = SCENES["pose_layers_own_palette"](1)

    def swapped_sprites():
        def frame(ti, px, w, h, slot):
            return scale_scenes.anim_frames_payload(
                ti, (bytes(px),), width=w, height=h, flags=slot
            )

        return (
            frame(0, scale_scenes._BODY, 7, 9, 6),
            frame(1, scale_scenes._HELMET, 5, 3, 0),
            frame(2, scale_scenes._EXTRA_A, 3, 5, 3),
            frame(3, scale_scenes._EXTRA_B, 2, 6, 8),
        )

    monkeypatch.setattr(scale_scenes, "_hero_sprites", swapped_sprites)
    swapped = SCENES["pose_layers_own_palette"](1)
    assert list(swapped.pixels) != list(base.pixels)


# --- 3: ScaledFramebuffer directly -----------------------------------------------------------


def test_factory_and_scale_attribute() -> None:
    assert Framebuffer.scale == 1
    assert type(new_framebuffer(4, 3)) is Framebuffer
    fb = new_framebuffer(4, 3, 7, 2)
    assert isinstance(fb, ScaledFramebuffer) and fb.scale == 2
    assert (fb.width, fb.height) == (4, 3)
    assert isinstance(fb.pixels, array) and len(fb.pixels) == 8 * 6
    assert new_framebuffer(4, 3, 0, 4).scale == 4
    for bad in (0, 3, -1):
        with pytest.raises(ValueError):
            new_framebuffer(4, 3, 0, bad)


def _phys(fb: ScaledFramebuffer, x: int, y: int) -> int:
    return fb.pixels[y * fb.width * 2 + x]


@pytest.mark.parametrize(
    "origin", [(-3, 1), (6, 1), (1, -3), (1, 5), (-9, -9), (20, 20), (-2, -2), (4, 3)]
)
def test_stamp_clipping_matches_1x(origin) -> None:
    sprite = tuple((i % 5) for i in range(5 * 4))  # 0 is transparent
    pal = scale_scenes.pal(2)
    one, two = Framebuffer(8, 6, 9), new_framebuffer(8, 6, 9, 2)
    one.blit_sprite(sprite, 5, 4, pal, *origin)
    two.blit_sprite(sprite, 5, 4, pal, *origin)
    assert list(two.pixels) == replicate(one.pixels, 8, 6)


def test_set_pixel_fill_rect_clip() -> None:
    one, two = Framebuffer(8, 6, 1), new_framebuffer(8, 6, 1, 2)
    for fb in (one, two):
        fb.set(-1, 0, 5)
        fb.set(8, 0, 5)
        fb.set(0, 6, 5)
        fb.set(3, 2, 77)
        fb.fill_rect(-2, -2, 5, 4, 33)
        fb.fill_rect(6, 4, 9, 9, 44)
    assert list(two.pixels) == replicate(one.pixels, 8, 6)
    assert two.pixel(3, 2) == one.pixel(3, 2)


def test_row_words_write_row_round_trip() -> None:
    fb = new_framebuffer(8, 3, 0, 2)
    fb.write_row(1, 2, [10, 20, 30])
    assert list(fb.row_words(1, 2, 3)) == [10, 20, 30]
    assert list(fb.row_words(1, 0, 8)) == [0, 0, 10, 20, 30, 0, 0, 0]
    # all k x k blocks written, and nothing else
    assert list(fb.pixels[32 + 4 : 32 + 10]) == [10, 10, 20, 20, 30, 30]
    assert list(fb.pixels[48 + 4 : 48 + 10]) == [10, 10, 20, 20, 30, 30]
    assert sum(1 for w in fb.pixels if w) == 12
    fb.write_row(0, 0, [])  # empty is a no-op
    one = Framebuffer(8, 3)
    one.write_row(1, 2, [10, 20, 30])
    assert list(one.row_words(1, 2, 3)) == [10, 20, 30]


def test_remap_and_fill_all() -> None:
    fb = new_framebuffer(3, 2, 0, 2)
    fb.set(1, 1, 5)
    fb.remap({0: 100, 5: 500})
    assert isinstance(fb.pixels, array)
    assert fb.pixel(1, 1) == 500 and fb.pixel(0, 0) == 100
    fb.fill_all(7)
    assert set(fb.pixels) == {7} and len(fb.pixels) == 6 * 4


def test_to_bytes_is_little_endian_physical() -> None:
    fb = new_framebuffer(2, 1, 0, 2)
    fb.set(0, 0, 0x1234)
    data = fb.to_bytes()
    assert len(data) == 4 * 2 * 2
    assert data[:4] == bytes([0x34, 0x12, 0x34, 0x12])
    assert sys.byteorder in ("little", "big")  # the layout is LE on both


def test_to_image_is_physical() -> None:
    fb = new_framebuffer(3, 2, 1, 2)
    image = fb.to_image()
    assert (image.width, image.height) == (6, 4)
    assert len(fb.to_rgba()) == 6 * 4 * 4


def test_scaled_stamp_is_cached_per_stamp() -> None:
    fb = new_framebuffer(8, 8, 0, 2)
    sprite = (1, 2, 0, 3)
    pal = scale_scenes.pal(1)
    fb.blit_sprite(sprite, 2, 2, pal, 0, 0)
    from lomax_modern.renderer import STAMPS

    builds = STAMPS.builds
    fb.blit_sprite(sprite, 2, 2, pal, 4, 4)
    assert STAMPS.builds == builds  # the scaled copy was reused


# --- 4: the CLI ------------------------------------------------------------------------------


def source_size_of(args):
    return args[0]


def _play(tmp_path, monkeypatch, *extra, capsys=None, frame_ticks: float = 0.0):
    """``play --seconds 2`` with the pacer on a fake clock, so the draw count is exact.

    Only presenting and sleeping move that clock: a present costs ``frame_ticks`` ticks.
    At ``--sprite-scale`` 2/4 a late frame is followed by ticks that are not drawn (UPS-6b).
    """
    now = [0.0]

    def sleep(seconds: float) -> None:
        now[0] += seconds

    fake_pacer = partial(FramePacer, clock=lambda: now[0], sleep=sleep)
    monkeypatch.setattr(cli, "FramePacer", fake_pacer)
    root = build_install(tmp_path / "game")
    created: list = []

    class RecordingWindow(_FakeWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.kwargs = kwargs
            self.opened_source = source_size_of(args)
            created.append(self)

        def present(self, frame):
            super().present(frame)
            now[0] += frame_ticks * TICK_SECONDS

        def set_source_size(
            self, size
        ):  # a level narrower than the view re-sizes the window
            self.source_size = size

    monkeypatch.setattr(cli, "Window", RecordingWindow)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    code = main(["play", str(root), "--seconds", "2", *extra])
    return code, created


def test_play_at_2x_opens_a_double_size_source(tmp_path, monkeypatch, capsys) -> None:
    code, created = _play(tmp_path, monkeypatch, "--sprite-scale", "2")
    assert code == 0
    win = created[-1]
    assert win.source_size == (640, 480)
    assert len(win.presented) == 120
    assert {(f.width, f.height) for f in win.presented} == {(640, 480)}
    assert all(f.scale == 2 for f in win.presented)
    out = capsys.readouterr().out
    assert out.count("sprite scale: 2 (EPX)") == 1
    assert "source 640x480" in out


def test_play_hud_camera_uses_logical_size_at_2x(tmp_path, monkeypatch) -> None:
    calls: list[tuple[int, int]] = []
    real_camera = cli.camera

    def spy(level, player, width, height, *rest):
        calls.append((width, height))
        return real_camera(level, player, width, height, *rest)

    monkeypatch.setattr(cli, "camera", spy)
    # 0 would divide by zero on the first frame (now == last_hud); 1e-9 prints every later frame
    monkeypatch.setattr(cli, "_WINDOW_HUD_INTERVAL", 1e-9)
    code, created = _play(tmp_path, monkeypatch, "--sprite-scale", "2")
    assert code == 0
    assert created[-1].presented[-1].width == 640  # frames are physical
    assert calls
    assert set(calls) == {(320, 240)}


def test_play_at_2x_widescreen(tmp_path, monkeypatch) -> None:
    code, created = _play(
        tmp_path, monkeypatch, "--sprite-scale", "2", "--widescreen", "16:9"
    )
    assert code == 0
    win = created[-1]
    assert win.opened_source == (852, 480)
    # the synthetic level may be narrower than the view: frames are then k x its (logical) width
    assert all(
        f.scale == 2 and f.height == 480 and f.width % 2 == 0 for f in win.presented
    )
    assert win.source_size == (win.presented[-1].width, 480)


def test_play_default_is_unchanged(tmp_path, monkeypatch, capsys) -> None:
    code, created = _play(tmp_path, monkeypatch)
    assert code == 0
    assert created[-1].source_size == (320, 240)
    assert {(f.width, f.height) for f in created[-1].presented} == {(320, 240)}
    assert "sprite scale" not in capsys.readouterr().out


def test_sprite_scale_4_is_accepted(tmp_path, monkeypatch, capsys) -> None:
    code, created = _play(tmp_path, monkeypatch, "--sprite-scale", "4")
    assert code == 0 and created
    assert "sprite scale: 4 (EPX)" in capsys.readouterr().out


def test_authentic_refuses_sprite_scale_2_but_not_none(
    tmp_path, monkeypatch, capsys
) -> None:
    code, created = _play(tmp_path, monkeypatch, "--authentic", "--sprite-scale", "2")
    assert code == 2 and not created
    assert (
        "error: --authentic cannot be combined with --sprite-scale"
        in capsys.readouterr().err
    )
    code, created = _play(
        tmp_path, monkeypatch, "--authentic", "--sprite-scale", "none"
    )
    assert code == 0 and created[-1].source_size == (320, 240)


@pytest.mark.parametrize(("frame_ticks", "draws"), [(0.0, 120), (2.5, 49)])
def test_perf_runs_at_2x(tmp_path, monkeypatch, capsys, frame_ticks, draws) -> None:
    code, created = _play(
        tmp_path, monkeypatch, "--sprite-scale", "2", "--perf", frame_ticks=frame_ticks
    )
    assert code == 0 and len(created[-1].presented) == draws
    assert "; 120 ticks;" in capsys.readouterr().out  # late frames drop draws, never ticks


def test_open_size_follows_the_double_source(tmp_path, monkeypatch) -> None:
    code, created = _play(tmp_path, monkeypatch, "--sprite-scale", "2", "--scale", "2")
    assert code == 0 and created[-1].surface_size == (1280, 960)
    code, created = _play(
        tmp_path, monkeypatch, "--sprite-scale", "2", "--scale", "fit"
    )
    assert code == 0
    w, h = created[-1].surface_size
    assert w % 640 == 0 and h % 480 == 0 and w // 640 == h // 480 >= 1


def test_scanlines_follow_the_existing_window_rule(tmp_path, monkeypatch) -> None:
    # the CLI forwards the flag; whether it is drawn is sdl_window's rule on source/rect size
    code, created = _play(
        tmp_path, monkeypatch, "--sprite-scale", "2", "--scanlines", "--scale", "3"
    )
    assert code == 0
    win = created[-1]
    assert win.kwargs["scanlines"] is True
    assert (
        sdl_window.scanline_refusal(win.source_size, win.surface_size) is None
    )  # 1920x1440 = 3x
    code, created = _play(
        tmp_path, monkeypatch, "--sprite-scale", "2", "--scanlines", "--scale", "2"
    )
    assert code == 0
    win = created[-1]
    assert (
        sdl_window.scanline_refusal(win.source_size, win.surface_size) is not None
    )  # 2x < 3x


# --- 5: the real loop (HUD, fades, ...) -------------------------------------------------------


def test_play_frames_at_2x_follow_the_1x_frames(tmp_path, monkeypatch) -> None:
    _, one = _play(tmp_path / "a", monkeypatch)
    _, two = _play(tmp_path / "b", monkeypatch, "--sprite-scale", "2")
    f1, f2 = one[-1].presented, two[-1].presented
    assert len(f1) == len(f2) == 120
    for a, b in zip(f1, f2, strict=True):
        assert_edges_only(a.pixels, b.pixels, a.width, a.height)


# --- 6: run_slice and the end dialog ----------------------------------------------------------


def test_run_slice_at_2x_final_frame(tmp_path) -> None:
    path = _world(tmp_path, "A.WLD", 98)
    _, one = run_slice(tmp_path, world_path=path, max_ticks=6, entry=False)
    _, two = run_slice(
        tmp_path, world_path=path, max_ticks=6, entry=False, sprite_scale=2
    )
    assert (two.width, two.height, two.scale) == (one.width * 2, one.height * 2, 2)
    assert one.scale == 1 and isinstance(one.pixels, list)
    assert_edges_only(one.pixels, two.pixels, one.width, one.height)
    assert len(two.to_bytes()) == len(one.to_bytes()) * 4


def test_end_dialog_does_not_crash_on_a_2x_frame(tmp_path) -> None:
    path = _world(tmp_path, "A.WLD", 98)
    _, frame = run_slice(
        tmp_path, world_path=path, max_ticks=3, entry=False, sprite_scale=2
    )
    out = draw_end_dialog(frame)
    assert (out.width, out.height) == (frame.width, frame.height)
    assert len(out.pixels) == frame.width * frame.height


# --- UPS-2: the art really is smoothed, and the load-time line ---------------------------------


def test_two_colour_staircase_is_smoothed_inside_an_unchanged_silhouette() -> None:
    w = h = 8
    # a two-colour staircase; the right column and the bottom row are transparent
    idx = tuple(
        0 if x == w - 1 or y == h - 1 else (1 if x >= y else 2)
        for y in range(h)
        for x in range(w)
    )
    pal = scale_scenes.pal(0)
    one, two = Framebuffer(w, h, 9), new_framebuffer(w, h, 9, 2)
    one.blit_sprite(idx, w, h, pal, 0, 0)
    two.blit_sprite(idx, w, h, pal, 0, 0)
    assert list(two.pixels) != replicate(one.pixels, w, h)  # not plain replication
    assert_edges_only(one.pixels, two.pixels, w, h)
    opaque = lambda fb: sum(1 for v in fb.pixels if v != 9)
    assert opaque(two) == 4 * opaque(one)  # the silhouette is the replicated mask


def test_load_time_line_only_at_2x(tmp_path, capsys) -> None:
    path = _world(tmp_path, "A.WLD", 98)
    run_slice(tmp_path, world_path=path, max_ticks=1, entry=False)
    assert "sprite scale" not in capsys.readouterr().err
    run_slice(tmp_path, world_path=path, max_ticks=1, entry=False, sprite_scale=2)
    err = capsys.readouterr().err
    assert "sprite scale 2: preparing art" in err and "done in" in err
