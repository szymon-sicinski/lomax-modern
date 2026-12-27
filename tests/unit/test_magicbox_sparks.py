"""The ``Magic box`` sparkles are drawn and stream into the box (§2.61.c); synthetic data only."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.magicbox import draw_magic_box_sparks, step_magic_boxes
from lomax_modern.engine.render import Framebuffer, render_tiles
from lomax_modern.engine.state import CameraRig, capture
from tests.unit.test_magicbox import BX, BY, IDLE, Sim, _Pal, _world

CUT_DY = 13  # nothing is drawn at or below box y - 13

# STE1-4: one 3 x 3 layer per pose; the index names (clip, pose).
CLIPS = {
    f"STE{c + 1}": SpriteClip(
        64,
        tuple((HudSprite(-1, -1, 3, 3, (10 * c + p + 1,) * 9, 9),) for p in range(3)),
    )
    for c in range(4)
}

VIEW_X, VIEW_Y = BX - 100, BY - 130


def _sim(tmp_path: Path) -> Sim:
    sim = Sim(tmp_path)
    object.__setattr__(sim.level, "entry_clips", CLIPS)
    return sim


def _pixels(sim: Sim) -> dict[tuple[int, int], int]:
    """World position -> colour word of every pixel the sparkles put down."""
    fb = Framebuffer(200, 200)
    draw_magic_box_sparks(fb, sim.state, _Pal, VIEW_X, VIEW_Y)
    return {
        (x + VIEW_X, y + VIEW_Y): fb.pixel(x, y)
        for y in range(200)
        for x in range(200)
        if fb.pixel(x, y)
    }


def test_one_sparkle_every_4_ticks_is_drawn_above_the_mouth(tmp_path: Path) -> None:
    sim = _sim(tmp_path)
    assert not _pixels(sim)
    alive = []
    for _ in range(200):
        sim.tick()
        alive.append(len(sim.box.sparks))
        drawn = _pixels(sim)
        assert all(y < sim.box.cy - CUT_DY for _, y in drawn)
        assert all(v // 1000 == 9 for v in drawn.values())  # the layer's own slot
    assert alive[:12] == [0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3]  # ticks 2..13
    assert set(alive[60:]) <= set(range(11, 15))  # ~50 updates of life, one per 4 ticks
    assert _pixels(sim)


def test_each_sparkle_travels_into_the_box_and_disappears_there(
    tmp_path: Path,
) -> None:
    sim = _sim(tmp_path)
    for _ in range(4):
        sim.tick()
    (first,) = sim.box.sparks
    sim.state.tick_count = 1  # no further spawn while this one is followed
    track = []
    poses = set()
    while sim.box.sparks:
        track.append((sim.box.sparks[0][0] >> 16, sim.box.sparks[0][1] >> 16))
        poses.update(v % 1000 for v in _pixels(sim).values())
        step_magic_boxes(sim.state, IDLE)
    assert track[0] == (first[0] >> 16, first[1] >> 16)
    assert track[0][1] <= BY - 64 + 4  # born well above the box (which bobs)
    dist = [abs(x - BX) for x, _ in track]
    assert all(b <= a for a, b in pairwise(dist))  # homes on the opening
    assert dist[-1] < dist[0]
    ys = [y for _, y in track]
    assert all(b >= a for a, b in pairwise(ys))  # falls in
    assert ys[-1] > sim.box.cy  # ends inside the box, below the cut line
    assert not _pixels(sim)
    assert len(poses) == 3  # the clip advances


def test_the_sparkles_are_deterministic(tmp_path: Path) -> None:
    runs = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        sim = _sim(tmp_path / name)
        for _ in range(90):
            sim.tick()
        runs.append((sim.box.sparks, _pixels(sim)))
    assert runs[0] == runs[1]


def test_the_frame_shows_them_and_the_draw_changes_no_state(tmp_path: Path) -> None:
    sim = _sim(tmp_path)
    for _ in range(90):
        sim.tick()
    before = capture(sim.state), list(sim.box.sparks), sim.box.rng_state
    with_sparks = list(render_tiles(sim.level, sim.state).pixels)
    assert (capture(sim.state), sim.box.sparks, sim.box.rng_state) == before
    object.__setattr__(sim.level, "entry_clips", {})
    assert list(render_tiles(sim.level, sim.state).pixels) != with_sparks


def test_a_level_without_boxes_draws_the_same_frame(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path, ()))
    state = new_game_state(level)
    state.camera = CameraRig(cam_y_fp=(BY - 100) << 16, cam_x=BX - 160)
    plain = list(render_tiles(level, state).pixels)
    object.__setattr__(level, "entry_clips", CLIPS)
    assert list(render_tiles(level, state).pixels) == plain
