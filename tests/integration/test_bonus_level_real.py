"""BON-B4: the five real bonus levels through :func:`play_bonus` (opt-in, ``LOMAX_GAME_DIR``).

Read-only on the install; asserts names, counts, positions and tick numbers only (no game bytes,
no digests).  The hero is placed by the test for the lift, the pit and the camera checks: no
route to any of them is proven here.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import pytest

from lomax_modern.anim_nmy import placement_role
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.bonus_end import BonusEnd
from lomax_modern.engine.bonus_play import play_bonus
from lomax_modern.engine.progress import CarriedState
from lomax_modern.engine.state import CameraRig
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: sub-level -> the tick the clock reaches 0, §2.67.d [M] (tick 1 = the first after the build)
ZERO = {0: 3505, 1: 3506, 2: 3503, 3: 3502, 4: 3503}
#: sub-level -> an x inside one of its open pits, §2.67.g [M]
PIT_X = {0: 432, 2: 64, 3: 440, 4: 470}
CARRIED = CarriedState(lives=4, coins=21, freed_lemmings=9, weapon_select=2, bonus_cursor=2)


@lru_cache
def _table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


class _Seen:
    state = None
    jingles: int = 0

    def update(self, state) -> None:
        self.state = state
        self.jingles += sum(e.id >= 0x100 for e in state.sounds)


def _play(k: int, script=lambda tick, state: Input(), **options):
    seen = _Seen()
    result = play_bonus(
        GAME_DIR,
        _table(),
        k,
        CARRIED,
        _world_path,
        script=script,
        sound=seen,
        max_ticks=5000,
        **options,
    )
    return result, seen


def _place(state, x: float, feet: float, *, ground: bool) -> None:
    p = state.player
    p.x, p.y, p.on_ground = x - p.width / 2, feet - p.height, ground
    p.vx = p.vy = 0.0
    state.camera = CameraRig.snap(state.level, p, state.view_w)


@pytest.mark.parametrize("k", sorted(ZERO))
def test_it_loads_and_ends_by_time_out_on_the_originals_tick(k: int) -> None:
    result, seen = _play(k)
    state = seen.state
    roles = [placement_role(e.name) for e in state.level.gnmy]
    assert state.level.name.upper() == "BONUS"
    assert (roles.count("start"), roles.count("finish"), roles.count("timer")) == (1, 1, 1)
    assert roles.count("exit") == 0 and roles.count("revive") == 0
    assert "VIER" in state.level.entry_clips
    assert state.level.hud is not None and not state.level.hud.bonus_level
    assert state.timed_out_tick == ZERO[k] - 1
    assert result.end is BonusEnd.TIME_OUT
    assert result.report.ticks == ZERO[k] + 183
    assert result.carried == CARRIED and seen.jingles == 0


@pytest.mark.parametrize("k", sorted(PIT_X))
def test_a_forced_pit_ends_it_without_a_life_lost(k: int) -> None:
    def script(tick, state):
        if tick == 0:
            _place(state, PIT_X[k], state.level.height_px - 16, ground=False)
        return Input()

    result, seen = _play(k, script, skip_entry=True)
    assert result.end is BonusEnd.PIT
    assert result.report.ticks == seen.state.bonus_pit_tick + 64
    assert result.carried == CARRIED


@pytest.mark.parametrize("k", sorted(ZERO))
def test_a_hero_put_under_the_lift_ends_it_at_banner_plus_182(k: int) -> None:
    def script(tick, state):
        if tick == 0:
            (lift,) = state.entities.finishes
            probe = state.level.floor_at(lift.x, lift.y + 60, 8)
            assert probe is not None
            _place(state, lift.x, probe[0], ground=True)
        return Input(up=True)

    result, seen = _play(k, script, skip_entry=True)
    (lift,) = seen.state.entities.finishes
    assert result.end is BonusEnd.LIFT
    assert lift.end_tick == lift.banner_tick + 182
    assert result.carried == CARRIED


@pytest.mark.parametrize("view_w", [320, 426])
def test_the_camera_follows_along_the_wide_flat_plane(view_w: int) -> None:
    level = load_level(Path(GAME_DIR or "") / "WORLDS" / "BONUS.WLD", playfield=3)
    assert (level.width_px, level.height_px) == (2960, 320)
    state = new_game_state(level, view_w=view_w)
    for x in (40, 700, 1480, 2400, 2940):
        _place(state, x, 200, ground=False)
        state.camera = CameraRig.snap(level, new_game_state(level).player, view_w)  # stale
        state.tick(Input())
        feet_x = int(state.player.x + state.player.width / 2)
        assert state.camera.cam_x == min(max(feet_x - view_w // 2, 0), 2960 - view_w)
