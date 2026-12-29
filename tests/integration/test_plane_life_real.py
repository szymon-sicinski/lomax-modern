"""Life on the other planes of 2.0, 2.1 and 4.0, and the cost of drawing a crossing (opt-in).

Set ``LOMAX_GAME_DIR`` to run; the install is only read.  Counts and comparisons only: no frame and no
digest is stored.  The hero is made immune, so the walk is not a test of the fight.
"""

from __future__ import annotations

import pytest

from lomax_modern.engine import (
    Input,
    bake,
    new_game_state,
    render_tiles,
    zoombake,
    zoomplane,
    zoomrender,
)
from lomax_modern.engine.planelife import SHUT, sight_of
from lomax_modern.engine.render import prepare_scaled_art
from tests.fixtures.calls import count_calls
from tests.fixtures.crossings import put
from tests.integration.test_bridge_real import _load, pytestmark  # noqa: F401 (the skip marks)

LEVELS = ("2.0", "2.1", "4.0")
IDLE = Input()


def _objects(plane_state) -> dict[int, tuple]:
    """Identity -> what moves, for the kinds that these levels place."""
    e = plane_state.entities
    out = {id(x): (x.x, x.y, x.pose) for x in e.enemies if x.spawned}
    out |= {id(x): (x.x, x.y, x.pos) for x in e.barrels if x.living}
    out |= {id(x): (x.theta,) for x in e.swings if x.spawned}
    out |= {id(x): (x.x, x.y) for x in e.megas if x.spawned}
    critters = plane_state.critters
    out |= {id(b): (b.x, b.y) for b in critters.bugs}
    out |= {id(b): (b.x16, b.y16) for b in critters.beestjes if b.alive}
    return out


def _start(level_id: str, plane: int, index: int, view_w: int = 426):
    s = new_game_state(_load(level_id), view_w=view_w)
    s.airship_defeated = True  # immune
    if plane != s.player.plane:
        s.enter_plane(plane)
    bridge = s.entities.bridges[index]
    put(s, bridge.x, bridge.y + 4)
    for _ in range(30):
        s.tick(IDLE)
    put(s, bridge.x, bridge.y + 4)
    return s


@pytest.mark.parametrize("level_id", LEVELS)
def test_the_other_island_moves_while_he_stands_and_while_he_crosses(level_id) -> None:
    home = _load(level_id).playfield
    s = _start(level_id, home, 0)
    moved = {"standing": set(), "crossing": set(), "there": set()}
    for phase, first, ticks in (
        ("standing", IDLE, 120), ("crossing", Input(up=True), 125), ("there", IDLE, 120),
    ):  # fmt: skip
        if phase == "crossing":
            b = s.entities.bridges[0]
            put(s, b.x, b.y + 4)
        last: dict[int, tuple] = {}
        for t in range(ticks):
            s.tick(first if t == 0 else IDLE)
            now = {}
            for n in s.dormant:
                if sight_of(s, n) != SHUT:
                    now |= _objects(s.plane_state(n))
            if phase == "crossing":  # he is out of both
                now |= _objects(s.plane_state(s.player.plane))
            moved[phase] |= {i for i, v in now.items() if last.get(i, v) != v}
            last = now
    assert s.player.plane == home + 1
    for phase in ("standing", "crossing"):
        assert moved[phase], f"{level_id}: nothing moved on the other planes ({phase})"


@pytest.mark.parametrize("level_id", LEVELS)
def test_a_crossing_draws_the_plain_picture_and_scales_nothing(level_id, monkeypatch) -> None:
    k = 2
    s = _start(level_id, _load(level_id).playfield, 0)
    prepare_scaled_art(s.level, k)
    for _ in range(12):
        s.tick(IDLE)
        render_tiles(s.level, s, sprite_scale=k)
    b = s.entities.bridges[0]
    put(s, b.x, b.y + 4)
    art = zoombake.zoom_art(s.level, k, None)
    plain = zoomrender.draw_zoom_tiles
    monkeypatch.setattr(zoomrender, "draw_zoom_tiles", lambda *_a: pytest.fail("a tile was scaled"))
    s.tick(Input(up=True))
    late = 0
    for t in range(124):
        before = art.builds
        fast = render_tiles(s.level, s, sprite_scale=k).to_bytes()
        if s.zoom_offset not in (0, -335):
            late += art.builds - before
        if t % 13 == 0:
            with monkeypatch.context() as m:
                m.setattr(zoomrender, "draw_zoom_tiles", plain)
                m.setattr(bake, "ENABLED", False)
                assert render_tiles(s.level, s, sprite_scale=k).to_bytes() == fast, f"tick {t}"
        s.tick(IDLE)
    assert late <= 8  # the slide finds its pieces ready


#: ``(level, zoom plane, camera x, camera y)`` of the maintainer's slowest samples (2026-12-29, 426 px)
#: and the calls a frame may make there.  Before the fix 2.1 made 163,000 at (0, 80); now 15,000.
SLOW_SPOTS = (
    ("2.0", 1, 1286, 93, 40_000),
    ("2.0", 0, 1420, 96, 40_000),
    ("2.1", 2, 0, 80, 40_000),
    ("2.1", 2, 213, 56, 40_000),
    ("2.1", 3, 411, 52, 40_000),
    ("2.1", 4, 0, 48, 40_000),
)


@pytest.mark.parametrize(("level_id", "plane", "x", "y", "limit"), SLOW_SPOTS)
def test_a_walked_frame_stays_cheap(level_id, plane, x, y, limit, monkeypatch) -> None:
    """Counted, not timed: the calls of a drawn frame while he walks, and no pixel put alone."""
    s = new_game_state(_load(level_id), view_w=426)
    s.airship_defeated = True  # immune
    if plane != s.player.plane:
        s.enter_plane(plane)
    single = []
    monkeypatch.setattr(zoomplane.ZoomFramebuffer, "set", lambda *_a: single.append(1))
    p, calls = s.player, []
    p.x = x + 213 - p.width / 2
    for t in range(50):
        p.y, p.vy = float(y + 160 - p.height), 0.0  # held at the height of the sample
        s.tick(Input(right=t % 30 < 15, left=t % 30 >= 15))
        if t == 0:
            s.camera = type(s.camera).snap(s.level, p, 426)
        calls.append(count_calls(lambda: render_tiles(s.level, s).to_bytes()))
    assert single == []
    assert sum(calls[20:]) / len(calls[20:]) < limit
