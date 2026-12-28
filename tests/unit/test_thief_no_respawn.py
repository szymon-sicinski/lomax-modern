"""A ``Thief`` that has been on screen never appears again (maintainer, 2026-12-28; §2.30.j).

Synthetic level only.  The hero is moved so the real camera and ``state.tick`` do the rest.
"""

from __future__ import annotations

from lomax_modern.engine import Input
from lomax_modern.engine import thief as th
from lomax_modern.engine.planelife import FAR
from lomax_modern.engine.state import GameState, capture, restore
from tests.fixtures.crossings import cross_bridge
from tests.unit.test_thief_play import THIEF_X, _place_hero, state  # noqa: F401
from tests.unit.test_zoom_planes import _state

SEEN_X = THIEF_X - 130  # on screen, outside the thief's 100 px notice radius
AWAY_X = 50  # camera at 0: the thief is beyond the 320 + 160 px release window
MARGIN_X = 200  # camera [40, 360] + 160: beyond the view; spawn needs a nearer camera


def _visit(s: GameState, x: int, ticks: int = 12) -> None:
    _place_hero(s, x)
    for _ in range(ticks):
        s.tick(Input())


def _step(s: GameState, ticks: int = 8) -> None:
    """The thief pass alone, so that the camera stays where it was put."""
    for _ in range(ticks):
        s.tick_count += 1
        th.step_thieves(s)


def test_a_seen_thief_that_left_the_window_stays_gone(state: GameState) -> None:  # noqa: F811
    (t,) = state.entities.thieves
    _visit(state, SEEN_X)
    assert t.spawned
    _visit(state, AWAY_X)
    assert not t.spawned and t.released
    for x in (SEEN_X, AWAY_X, THIEF_X - 130):
        _visit(state, x, 40)
        assert not t.spawned


def test_a_thief_never_on_screen_still_appears(state: GameState) -> None:  # noqa: F811
    (t,) = state.entities.thieves
    state.camera.cam_x = THIEF_X - state.view_w - 60  # spawn margin, not on screen
    _step(state)
    assert t.spawned and not t.seen
    state.camera.cam_x = 0
    _step(state)
    assert not t.spawned
    _visit(state, SEEN_X)
    assert t.spawned and t.seen


def test_a_generator_does_not_bring_a_gone_thief_back(state: GameState) -> None:  # noqa: F811
    (t,) = state.entities.thieves
    _visit(state, SEEN_X)
    _visit(state, AWAY_X)
    th.generate_thief(state, t.gnmy_index)
    assert not t.spawned


def test_the_level_rebuild_after_a_death_brings_him_back(state: GameState) -> None:  # noqa: F811
    _visit(state, SEEN_X)
    _visit(state, AWAY_X)
    state.rebuild_level()  # 0x412416 clears every placement's spawned bit
    (t,) = state.entities.thieves
    assert not (t.spawned or t.released)
    _visit(state, SEEN_X)
    assert t.spawned


def test_a_snapshot_keeps_him_gone(state: GameState) -> None:  # noqa: F811
    _visit(state, SEEN_X)
    _visit(state, AWAY_X)
    saved = capture(state)
    state.rebuild_level()
    restore(state, saved)
    _visit(state, SEEN_X, 40)
    (t,) = state.entities.thieves
    assert not t.spawned


def test_a_smaller_zoom_plane_counts_as_on_screen(state: GameState) -> None:  # noqa: F811
    """It shows more than the 320 x 240 rectangle of its camera (§2.69.f)."""
    (t,) = state.entities.thieves
    state.sight = FAR
    state.camera.cam_x = THIEF_X - state.view_w - 60
    _step(state)
    assert t.spawned and t.seen


def test_a_gone_thief_stays_gone_across_a_bridge_and_back(tmp_path) -> None:
    """The planes of a zoom section keep their own objects through a crossing (§2.69.f)."""
    zoomed = _state(tmp_path)
    # A Thief of the hero's plane that has been seen and released.
    gone = th.Thief(0, 0, 420, 192, released=True, seen=True)
    zoomed.entities.thieves = [gone]
    bridge = zoomed.entities.bridges[0]
    assert cross_bridge(zoomed, 0, bridge, min_near=50, min_far=50) == []
    assert zoomed.entities.thieves == [gone] and not gone.spawned
