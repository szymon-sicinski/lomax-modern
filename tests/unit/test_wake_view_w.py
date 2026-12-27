"""FL73 (B2): the wake / release windows follow ``state.view_w`` (docs/roadmap/51 §2.3).

Synthetic fixtures only.  At ``view_w = 320`` every pre-existing test is unchanged; these
pin the widened behaviour: a placement 410 px right of the camera spawns at 427, not at
320, and the boundary is exactly ``cam + view_w + 80``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine import confetti as cf
from lomax_modern.engine import critters, lemming, lorock, moneybag, planelife
from lomax_modern.engine import thief as th
from tests.unit.test_thief import SURFACE, _hero, _step, state  # noqa: F401  (fixture)


def _spawns(s, view_w: int, ahead: int) -> bool:
    s.view_w = view_w
    s.camera.cam_x = 300 - ahead
    (t,) = s.entities.thieves
    _hero(s, 900, SURFACE)
    _step(s, 6)
    return t.spawned


def test_placement_410_right_spawns_at_427_not_320(state) -> None:  # noqa: F811
    assert _spawns(state, 427, 410)


def test_placement_410_right_does_not_spawn_at_320(state) -> None:  # noqa: F811
    assert not _spawns(state, 320, 410)


@pytest.mark.parametrize("view_w", [320, 427])
@pytest.mark.parametrize("over,expected", [(0, True), (1, False)])
def test_spawn_boundary_is_cam_plus_view_w_plus_80(state, view_w, over, expected) -> None:  # noqa: F811
    assert _spawns(state, view_w, view_w + 80 + over) is expected


def test_release_window_widens_with_view_w(state) -> None:  # noqa: F811
    state.view_w = 427
    state.camera.cam_x = 300 - (427 + 160)
    _hero(state, 900, SURFACE)
    (t,) = state.entities.thieves
    th.init_thief(t)
    t.x, t.y, t.x16, t.y16 = 300, SURFACE, 300 << 16, SURFACE << 16
    state.tick_count = 0
    for _ in range(40):
        th.step_thieves(state)
        state.tick_count += 1
    assert t.spawned  # inside cam + 427 + 160; at 320 the same spot is released


def test_lorock_window_and_layout_split() -> None:
    assert lorock.DESIGN_W == 320
    assert not hasattr(lorock, "VIEW_W")


def test_helper_windows_rebase() -> None:
    assert critters.in_class0_window(427 + 80, 0, 0, 0, 427)
    assert not critters.in_class0_window(427 + 81, 0, 0, 0, 427)
    assert critters.in_class0_window(320 + 80, 0, 0, 0)
    for margin, x in ((lemming.RELEASE_MARGIN, 480), (moneybag.DESPAWN_MARGIN, 660)):
        for view_w, inside in ((427, True), (320, False)):
            state = SimpleNamespace(camera=SimpleNamespace(cam_x=0, cam_y=0), view_w=view_w)
            assert planelife.in_window(state, x + 107, 0, margin) is inside
    assert cf._in_view(400, 0, 0, 0, 427) and not cf._in_view(400, 0, 0, 0)
