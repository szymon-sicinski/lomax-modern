"""S0-10b: the draw of ``Water`` (docs/file-formats.md §2.41.g).  Synthetic art only."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.level import PLACEMENT_HIDDEN
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.water import (
    add_splash,
    back_scroll,
    columns,
    draw_water_back,
    draw_water_children,
    draw_water_front,
)
from tests.fixtures.water import SURFACE as S
from tests.fixtures.water import (
    RecordingFB,
    slot_palette,
    water_art,
    water_state,
    with_art,
)

CAM_Y = 464
render_mod = importlib.import_module("lomax_modern.engine.render")


def _state(tmp_path: Path, ticks: int, view_w: int = 320):
    state = with_art(water_state(tmp_path, feet=300.0))
    state.entities.water.ticks = ticks
    state.view_w = view_w
    return state


def _expected_wave(clip, pose, x0, cols, y_of):
    out = []
    for k in range(cols):
        for lay in clip.poses[pose]:
            out.append(
                (
                    x0 + 64 * k,
                    y_of(lay),
                    lay.width,
                    lay.height,
                    ("slot", lay.palette_slot),
                )
            )
    return out


def _head(calls):
    return [c[:5] for c in calls]


@pytest.mark.parametrize("view_w", [320, 480])
@pytest.mark.parametrize("sx", [0, 37, 64, 133])
@pytest.mark.parametrize("ticks", [0, 21, 60])
def test_back_layers_wav1_and_back(
    tmp_path: Path, view_w: int, sx: int, ticks: int
) -> None:
    state = _state(tmp_path, ticks, view_w)
    art = water_art()
    fb = RecordingFB()
    draw_water_back(fb, state, slot_palette, sx, CAM_Y)
    p = (ticks >> 2) % 12
    cols = columns(view_w)
    want = _expected_wave(
        art["BACK"], 0, -(back_scroll(sx) & 63), cols, lambda lay: S - CAM_Y + 6
    )
    want += _expected_wave(
        art["WAV1"], p, -(sx & 63), cols, lambda lay: S - CAM_Y + lay.dy
    )
    assert _head(fb.calls) == want
    assert cols == (6 if view_w == 320 else 9)  # never a fixed 320


@pytest.mark.parametrize("view_w", [320, 480])
@pytest.mark.parametrize("sx", [0, 37, 64, 133])
def test_front_layers_wav2_and_wav3(tmp_path: Path, view_w: int, sx: int) -> None:
    state = _state(tmp_path, 28, view_w)
    art = water_art()
    fb = RecordingFB()
    draw_water_front(fb, state, slot_palette, sx, CAM_Y)
    cols = columns(view_w)
    want = _expected_wave(art["WAV3"], 0, -(sx & 63), cols, lambda lay: S - CAM_Y + 6)
    want += _expected_wave(
        art["WAV2"], 7, -(sx & 63), cols, lambda lay: S - CAM_Y + lay.dy
    )
    assert _head(fb.calls) == want


def test_every_pose_layer_goes_through_its_own_slot(tmp_path: Path) -> None:
    state = _state(tmp_path, 0)
    fb = RecordingFB()
    draw_water_back(fb, state, slot_palette, 0, CAM_Y)
    wav1 = [c for c in fb.calls if c[3] == 2]
    assert {c[4] for c in wav1} == {("slot", 5), ("slot", 3)}  # two layers, two slots
    back = [c for c in fb.calls if c[3] == 3 and c[2] == 4]
    assert {c[4] for c in back} == {("slot", 6)}  # BACK slot 6, WAV3 slot 5
    fb = RecordingFB()
    draw_water_front(fb, state, slot_palette, 0, CAM_Y)
    assert {c[4] for c in fb.calls if c[3] == 3 and c[2] == 4} == {("slot", 5)}


def test_wav3_is_the_alpha_layer_and_the_other_layers_are_plain(tmp_path: Path) -> None:
    state = _state(tmp_path, 0)
    fb = RecordingFB()
    draw_water_front(fb, state, slot_palette, 0, CAM_Y)
    wav3 = [c for c in fb.calls if c[3] == 3 and c[2] == 4]
    assert wav3 and all(c[5] == (7,) * 12 for c in wav3)  # no stipple
    assert [a for c, a in zip(fb.calls, fb.alphas) if c in wav3] == [138] * len(wav3)
    assert all(set(c[5]) in ({3}, {4}) for c in fb.calls if c[3] == 2)
    assert [a for c, a in zip(fb.calls, fb.alphas) if c[3] == 2] == [None] * (
        len(fb.calls) - len(wav3)
    )


def test_no_art_draws_nothing(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=300.0)
    fb = RecordingFB()
    for fn in (draw_water_back, draw_water_front):
        fn(fb, state, slot_palette, 0, CAM_Y)
    draw_water_children(fb, state, slot_palette, 0, CAM_Y, front=True)
    draw_water_children(fb, state, slot_palette, 0, CAM_Y, front=False)
    assert fb.calls == []


def test_splash_children_are_drawn_at_the_surface(tmp_path: Path) -> None:
    state = _state(tmp_path, 0)
    add_splash(state, state.entities.water, 500)
    fb = RecordingFB()
    draw_water_children(
        fb, state, slot_palette, 100, CAM_Y, front=False
    )  # SPLA, behind
    assert [c[:2] for c in fb.calls] == [(500 - 100 + 1, S + 5 - CAM_Y - 2)]
    fb = RecordingFB()
    draw_water_children(
        fb, state, slot_palette, 100, CAM_Y, front=True
    )  # SPL2, in front
    assert len(fb.calls) == 1


def test_water_is_hidden_from_the_generic_placement_draw() -> None:
    assert "Wate" in PLACEMENT_HIDDEN


def test_the_render_order_is_back_tiles_hero_front(tmp_path: Path, monkeypatch) -> None:
    """WAV1 + BACK (134) < the tiles (144) < the hero (150) < WAV2 + WAV3 (158)."""
    state = with_art(water_state(tmp_path, feet=300.0))
    log: list[str] = []

    def spy(owner, name, label):
        real = getattr(owner, name)

        def wrapper(*a, **k):
            log.append(label)
            return real(*a, **k)

        monkeypatch.setattr(owner, name, wrapper)

    spy(render_mod, "draw_water_back", "back")
    spy(render_mod, "draw_water_front", "front")
    spy(render_mod.Framebuffer, "blit_tile", "tile")
    spy(render_mod.Framebuffer, "fill_rect", "hero")
    state.tick(Input())
    render_tiles(state.level, state)
    assert (
        log.index("back") < log.index("tile") < log.index("hero") < log.index("front")
    )
