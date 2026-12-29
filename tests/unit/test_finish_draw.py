"""S0-10: the pose-layer rule for the Finish lift's two draws (docs/file-formats.md §2.38.e).

Synthetic fixtures only.  The clip has a pose of three asymmetric layers (distinct sizes, offsets
and palette slots, the run closed by flag 0x80 in the real clip) and a second pose that must not
be drawn.  Every layer must land at its own offset and go through its own slot: the lift's open
trapdoor (``ZWEI``, pose 0 [H]) and banner kind 4 (``FUNF``, anchored at view_w // 2, 120).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.finish import (
    BANNER_TICKS,
    bob_y,
    draw_finish_banner,
    draw_finish_lifts,
)
from lomax_modern.engine.render import Framebuffer
from tests.fixtures.finish import (
    LIFT_X,
    LIFT_Y,
    OTHER_POSE_LAYERS,
    POSE_LAYERS,
    asym_clip,
    finish_state,
    with_clips,
)


class _Pal:
    """One word per (slot, index): identifies the palette a pixel went through."""

    def __init__(self, slot):
        self.slot = slot

    def word(self, i):
        return (self.slot or 0) * 1000 + i


def _palettes(slot):
    return _Pal(slot)


def _expected(ox: int, oy: int, layers=POSE_LAYERS) -> dict[tuple[int, int], int]:
    """Opaque pixels of the layers at origin ``(ox, oy)``; later layers paint over earlier."""
    out: dict[tuple[int, int], int] = {}
    for dx, dy, w, h, slot, px in layers:
        for row in range(h):
            for col in range(w):
                idx = px[row * w + col]
                if idx:
                    out[(ox + dx + col, oy + dy + row)] = slot * 1000 + idx
    return out


def _painted(fb: Framebuffer) -> dict[tuple[int, int], int]:
    return {
        (x, y): fb.pixel(x, y)
        for y in range(fb.height)
        for x in range(fb.width)
        if fb.pixel(x, y) != 0
    }


@pytest.fixture
def state(tmp_path: Path):
    return with_clips(
        finish_state(tmp_path), ZWEI=asym_clip(), FUNF=asym_clip(), BANNER=asym_clip()
    )


def test_the_lift_draws_every_layer_of_pose_0_through_its_own_slot(state) -> None:
    cam_x, cam_y = LIFT_X - 60, LIFT_Y - 50
    fb = Framebuffer(120, 100)
    draw_finish_lifts(fb, state, _palettes, cam_x, cam_y)
    lift = state.entities.finishes[0]
    want = _expected(LIFT_X - cam_x, bob_y(lift) - cam_y)
    assert _painted(fb) == want
    assert {v // 1000 for v in want.values()} == {
        3,
        5,
        7,
    }  # three slots, pose 1's 9 absent
    assert OTHER_POSE_LAYERS[0][4] == 9


def test_the_lift_without_its_clip_is_not_drawn(tmp_path: Path) -> None:
    state = with_clips(finish_state(tmp_path))
    fb = Framebuffer(120, 100)
    draw_finish_lifts(fb, state, _palettes, LIFT_X - 60, LIFT_Y - 50)
    assert _painted(fb) == {}


def test_the_lift_bobs_between_y_minus_4_and_y_minus_1(state) -> None:
    lift = state.entities.finishes[0]
    ys = set()
    for bob in range(64):
        lift.bob = bob
        ys.add(bob_y(lift))
    assert ys == set(
        range(LIFT_Y - 4, LIFT_Y)
    )  # §2.20.c 5: +0x40 = lift y - 4 ... lift y - 1


def _raise_banner(state) -> None:
    state.tick(Input(up=True))
    for _ in range(60):
        state.tick(Input())
    assert state.entities.finishes[0].banner_ttl > 0


@pytest.mark.parametrize("view_w", [320, 480])
def test_banner_kind_4_draws_every_layer_through_its_own_slot_at_view_w_half(
    state, view_w: int
) -> None:
    state.view_w = view_w
    _raise_banner(state)
    state.entities.finishes[0].banner_ttl = BANNER_TICKS  # elapsed 0: pose 0
    fb = Framebuffer(view_w, 240)
    draw_finish_banner(fb, state, _palettes)
    assert _painted(fb) == _expected(view_w // 2, 120)


def test_banner_pose_follows_the_elapsed_lifetime_like_kind_1(state) -> None:
    """Rate 0 falls back to 64 (/256 per tick): pose = elapsed * 64 // 256 mod 2 poses."""
    _raise_banner(state)
    lift = state.entities.finishes[0]
    for elapsed, layers in ((3, POSE_LAYERS), (4, OTHER_POSE_LAYERS), (8, POSE_LAYERS)):
        lift.banner_ttl = BANNER_TICKS - elapsed
        fb = Framebuffer(320, 240)
        draw_finish_banner(fb, state, _palettes)
        assert _painted(fb) == _expected(160, 120, layers)
    lift.banner_ttl = 0  # ended: not drawn
    fb = Framebuffer(320, 240)
    draw_finish_banner(fb, state, _palettes)
    assert _painted(fb) == {}


def test_the_banner_is_drawn_while_the_hero_is_locked(state) -> None:
    _raise_banner(state)
    assert state.hurt_immune  # the lift's lock is on
    fb = Framebuffer(320, 240)
    draw_finish_banner(fb, state, _palettes)
    assert _painted(fb)


def test_a_missing_funf_clip_hides_the_banner_but_the_logic_runs(
    tmp_path: Path,
) -> None:
    state = with_clips(finish_state(tmp_path), ZWEI=asym_clip())
    _raise_banner(state)
    fb = Framebuffer(320, 240)
    draw_finish_banner(fb, state, _palettes)
    assert _painted(fb) == {}
    for _ in range(200):
        state.tick(Input())
    assert state.section_end


def test_a_full_render_with_the_clips_does_not_crash_and_cuts_the_hero(state) -> None:
    """``render_tiles`` calls both draws and the hero clip: a launched hero above the lift line
    leaves no marker pixels above it (the synthetic world has no hero sprite: marker box)."""
    from lomax_modern.engine.render import COLOUR_PLAYER, render_tiles

    state.tick(Input(up=True))
    for _ in range(40):
        state.tick(Input())
    assert state.player.y + state.player.height < LIFT_Y - 50
    frame = render_tiles(state.level, state)
    assert frame.width == state.view_w
    assert COLOUR_PLAYER not in frame.pixels  # entirely above the lift line: swallowed
