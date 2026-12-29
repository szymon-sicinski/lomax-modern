"""S0-19: the weapon pot of the real level 0.2 (``docs/file-formats.md`` §2.44).

Opt-in (``LOMAX_GAME_DIR``), read-only.  Only integers and names are asserted; nothing read from
the game is stored.  The hover latch is measured with the real level's ``floor_probe``:
[M] the latch is set at update 55 with the item at y 594 (the synthetic probe of
§2.44.d gives the same update).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import hits, load_level, new_game_state
from lomax_modern.engine.hud import _weapon, hud_report
from lomax_modern.engine.pot_items import HELM, UP, WEAPON, step_pot_items
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sound import SND_PICKUP4
from lomax_modern.engine.state import _feet
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

FAR = -5000  # the hero's x: nowhere near any item


def _state():
    resolved = resolve_level(read_section_table(Path(GAME_DIR) / "LOMAX.EXE"), 0, 2)
    level = load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    state = new_game_state(level)
    state.player.x = FAR
    state.player.vx = 1.0
    state.death_timer = 0
    return state


def _weapon_pot(state):
    pots = [p for p in state.entities.pots if p.p1 == 3]
    assert [(p.x, p.y) for p in pots] == [(4742, 624)]
    return pots[0]


def _step(state) -> None:
    step_pot_items(state)
    state.tick_count += 1


def _released():
    state = _state()
    hits._release_pot(state, _weapon_pot(state))
    (item,) = state.entities.pot_items
    return state, item


def _put_hero_on(state, item) -> None:
    p = state.player
    p.x = item.x - p.width / 2
    p.y = item.y - p.height
    assert _feet(p) == (item.x, item.y)


def test_weapon_pot_census_and_release() -> None:
    state, item = _released()
    assert item.kind == WEAPON
    assert (item.x, item.y) == (4742, 608)
    assert item.index == 1 and item.slot == 4 and item.clip_y == 601
    assert item.delay == 40 and item.vx16 == 81920 and item.vy16 == -360448
    clip = state.level.hud.clips["Icons.ZWEI"]
    assert len(clip.poses) == 8


def test_weapon_pot_latch_measured_with_the_real_probe() -> None:
    state, item = _released()
    latch = None
    for n in range(1, 200):
        _step(state)
        if item.latched:
            latch = (n, item.y)
            break
    print("weapon latch (update, hover y):", latch)
    assert latch is not None and 40 <= latch[0] <= 70
    assert latch == (55, 594)


def test_weapon_pot_pickup_sets_the_count_and_releases() -> None:
    state, item = _released()
    state.weapon_select = 1
    for _ in range(41):
        _step(state)
    assert not item.taken
    _put_hero_on(state, item)
    _step(state)
    assert item.taken
    assert state.weapon_counts == [0, 0, 0, 0, 5, 0]
    assert state.weapon_select == 1
    assert [e.id for e in state.sounds].count(SND_PICKUP4) == 1
    assert SND_PICKUP4 == 0x40
    n = 1  # the pickup update itself counts
    while item in state.entities.pot_items:
        _step(state)
        n += 1
        assert n < 100
    assert 21 <= n <= 25


def test_weapon_pot_pickup_sets_not_adds() -> None:
    state, item = _released()
    state.weapon_counts[4] = 8
    for _ in range(41):
        _step(state)
    _put_hero_on(state, item)
    _step(state)
    assert state.weapon_counts[4] == 5


def test_weapon_pot_hud_shows_the_count() -> None:
    state, item = _released()
    for _ in range(41):
        _step(state)
    _put_hero_on(state, item)
    _step(state)
    state.weapon_select = 4
    assert _weapon(state) == 5
    assert "weapon ZWEI, count 5" in hud_report(state.level.hud, state)
    state.weapon_select = 1  # selection 1 is FUNF, whose count is still 0
    assert _weapon(state) == 0
    assert "weapon FUNF, count 0" in hud_report(state.level.hud, state)


def test_other_pots_are_unchanged() -> None:
    """Spot-check one pot of each kind the level has (helmet, 1up, coins), by kind only."""
    from lomax_modern.engine.hits import COIN_VELOCITIES16

    checked = 0
    for p1 in (0, 1, -1, -2, -3):
        state = _state()
        pots = [p for p in state.entities.pots if p.p1 == p1]
        if not pots:
            continue
        checked += 1
        before = len(state.entities.coins)
        hits._release_pot(state, pots[0])
        kinds = [i.kind for i in state.entities.pot_items]
        if p1 == 0:
            assert kinds == [HELM]
        elif p1 == 1:
            assert kinds == [UP]
        else:
            assert kinds == []
            assert len(state.entities.coins) - before == min(-p1, len(COIN_VELOCITIES16))
    assert checked, "level 0.2 has none of the other pot kinds"
