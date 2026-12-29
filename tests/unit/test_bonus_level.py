"""BON-B4: a bonus level is loaded with the carried state and left three ways (§2.67.c, e).

Synthetic worlds and tables only, driven through :func:`play_bonus` with injected inputs.  The
tick offsets (B + 182, E + 183, P + 63) are the card's known answers.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.bonus_end import BonusEnd, draw_time_out_banner
from lomax_modern.engine.bonus_play import BonusSession, play_bonus
from lomax_modern.engine.contact import hurt_hero
from lomax_modern.engine.moneybag import Coin
from lomax_modern.engine.progress import CarriedState
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sound import (
    SND_JINGLE_GAMEOVER,
    SND_JINGLE_LEVELEND,
    SND_JINGLE_WORLDEND,
    SND_OHNO,
)
from lomax_modern.engine.state import CameraRig, Snapshot, capture, restore
from lomax_modern.exe_tables import SectionEntry, SectionTable
from tests.fixtures.timer import FLOOR_ROW, LIFT_X, digit_clip, timer_state, timer_world
from tests.unit.test_music_levels import _director

IDLE = Input()
JINGLES = {SND_JINGLE_GAMEOVER, SND_JINGLE_LEVELEND, SND_JINGLE_WORLDEND}
FLOOR_Y = (FLOOR_ROW + 1) * 16  # feet of a standing hero
PIT_COL = 60
CARRIED = CarriedState(
    lives=5,
    coins=37,
    freed_lemmings=12,
    helmet=False,
    spare_helmet=False,
    weapon_select=2,
    weapon_counts=(0, 1, 2, 3, 0, 0),
    bonus_cursor=3,
)


def _table() -> SectionTable:
    """Twenty-two sections; only 21 is read: five sub-levels, all on the fixture's plane 0."""
    empty = SectionEntry(0, 0, 0, ((0,),))
    bonus = SectionEntry(1, 0, 1, ((0,),) * 5)
    return SectionTable(("MEDIEVAL.WLD", "BONUS.WLD"), (empty,) * 21 + (bonus,))


class _Sounds:
    """A sound sink: every request with its tick, and the live state."""

    def __init__(self) -> None:
        self.ids: list[tuple[int, int]] = []
        self.state = None

    def update(self, state) -> None:
        self.state = state
        self.ids += [(state.tick_count - 1, e.id) for e in state.sounds]


def _stand(state, x: float) -> None:
    state.player.x = x - state.player.width / 2
    state.player.y = float(FLOOR_Y - state.player.height)
    state.player.on_ground = True
    state.camera = CameraRig.snap(state.level, state.player, state.view_w)


def _play(
    tmp_path: Path,
    script=lambda tick, state: IDLE,
    *,
    carried: CarriedState = CARRIED,
    p1: int = 2,
    lift: bool = False,
    sublevel: int = 0,
    seen: list | None = None,
):
    world = timer_world(tmp_path, p1=p1, lift=lift, pit_col=PIT_COL)
    sounds = _Sounds()

    def world_path(resolved):
        if seen is not None:
            seen.append(resolved)
        return world

    result = play_bonus(
        tmp_path,
        _table(),
        sublevel,
        carried,
        world_path,
        script=script,
        sound=sounds,
        skip_entry=True,
        max_ticks=2000,
    )
    return result, sounds


# --- loading -------------------------------------------------------------------------------


@pytest.mark.parametrize("sublevel", [0, 4])
def test_sublevel_k_of_section_21_is_loaded(tmp_path: Path, sublevel: int) -> None:
    seen: list = []
    result, sounds = _play(tmp_path, sublevel=sublevel, seen=seen)
    ((resolved),) = seen
    assert (resolved.section, resolved.sublevel, resolved.world) == (21, sublevel, "BONUS")
    assert sounds.state.in_bonus and not sounds.state.has_next
    assert result.end is BonusEnd.TIME_OUT


@pytest.mark.parametrize("sublevel", [-1, 5])
def test_there_are_five_bonus_levels(tmp_path: Path, sublevel: int) -> None:
    with pytest.raises(ValueError, match="outside"):
        _play(tmp_path, sublevel=sublevel)


def test_a_bonus_takes_no_cursor(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no level cursor"):
        run_slice(
            tmp_path,
            world_path=timer_world(tmp_path),
            cursor=SimpleNamespace(section=0, sublevel=0),
            bonus=BonusSession(CARRIED),
        )


def test_the_waiting_sign_is_off_inside(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    hud = SimpleNamespace(bonus_level=True)
    state.level = replace(state.level, hud=hud)
    BonusSession(CARRIED).enter(state)
    assert hud.bonus_level is False


# --- the three ways out ----------------------------------------------------------------------


def test_the_lift_ends_it_with_the_fill_at_banner_plus_182(tmp_path: Path) -> None:
    def script(tick, state):
        if tick == 0:
            _stand(state, LIFT_X)
        return Input(up=True)

    result, sounds = _play(tmp_path, script, lift=True, p1=54)
    (lift,) = sounds.state.entities.finishes
    assert result.end is BonusEnd.LIFT
    assert lift.end_tick == lift.banner_tick + 182
    assert result.report.ticks == lift.end_tick + 1
    assert [(t, i) for t, i in sounds.ids if i in JINGLES] == [
        (lift.banner_tick, SND_JINGLE_LEVELEND)
    ]
    assert result.carried == CARRIED


def test_a_story_level_lift_keeps_its_tick(tmp_path: Path) -> None:
    state = timer_state(tmp_path, lift=True)
    _stand(state, LIFT_X)
    for _ in range(400):
        state.tick(Input(up=True))
    (lift,) = state.entities.finishes
    assert lift.end_tick == lift.banner_tick + 183 and state.bonus_end == ""


def test_the_time_out_ends_it_at_expiry_plus_183_without_a_jingle(tmp_path: Path) -> None:
    result, sounds = _play(tmp_path)
    expiry = sounds.state.timed_out_tick
    assert expiry > 0 and result.end is BonusEnd.TIME_OUT
    assert result.report.ticks == expiry + 183 + 1
    assert sounds.state.transition == 0 and sounds.state.complete
    assert not [i for _, i in sounds.ids if i in JINGLES]
    assert result.carried == CARRIED


def test_the_black_out_of_a_time_out_is_the_last_64_ticks(tmp_path: Path) -> None:
    fades = []

    def script(tick, state):
        fades.append((state.tick_count, state.fade_eval, state.timed_out_tick))
        return IDLE

    _result, sounds = _play(tmp_path, script)
    expiry = sounds.state.timed_out_tick
    # the script of tick t + 1 sees what tick t evaluated
    seen = {t - 1: fade for t, fade, _ in fades}
    assert seen[expiry + 119] == 0
    assert seen[expiry + 120] == -64
    assert seen[expiry + 182] == -2


def test_the_state_is_ending_during_the_black_out_only(tmp_path: Path) -> None:
    seen = {}

    def script(tick, state):
        seen[state.tick_count - 1] = state.ending  # what the last tick left for the music
        return IDLE

    _result, sounds = _play(tmp_path, script)
    start = sounds.state.timed_out_tick + 120
    assert not seen[start - 1]
    assert seen[start] and seen[start + 62]


def test_a_coin_touched_after_the_time_out_counts(tmp_path: Path) -> None:
    dropped = []

    def script(tick, state):
        if state.timed_out and not dropped:
            p = state.player
            x, y = int(p.centre_x), int(p.y + p.height) - 8
            state.entities.coins.append(Coin(x << 16, y << 16, 0, 0, delay=0))
            dropped.append(tick)
        return IDLE

    result, _sounds = _play(tmp_path, script)
    assert dropped and result.carried == replace(CARRIED, coins=38)


def test_a_pit_ends_it_at_trigger_plus_63_and_takes_no_life(tmp_path: Path) -> None:
    def script(tick, state):
        if tick == 0:
            _stand(state, (PIT_COL + 10) * 16)
            state.player.on_ground = False
        return IDLE

    result, sounds = _play(tmp_path, script, p1=54)
    trigger = sounds.state.bonus_pit_tick
    assert trigger > 0 and result.end is BonusEnd.PIT
    assert result.report.ticks == trigger + 63 + 1
    assert not [i for _, i in sounds.ids if i in JINGLES | {SND_OHNO}]
    assert sounds.state.death_timer == 0 and not sounds.state.rebuilds
    assert result.carried == CARRIED


def test_the_same_pit_outside_a_bonus_takes_a_life(tmp_path: Path) -> None:
    state = timer_state(tmp_path, pit_col=PIT_COL)
    _stand(state, (PIT_COL + 10) * 16)
    state.player.on_ground = False
    for _ in range(100):
        state.tick(IDLE)
    assert state.death_timer > 0 and state.bonus_pit_tick == -1


def test_a_story_state_with_a_run_out_timer_does_not_end(tmp_path: Path) -> None:
    state = timer_state(tmp_path, p1=1)
    for _ in range(400):
        state.tick(IDLE)
    assert state.timed_out and not state.complete and state.transition == 0


# --- death inside ----------------------------------------------------------------------------


def _kill(state) -> None:
    p = state.player
    feet = (int(p.centre_x), int(p.y + p.height))
    hurt_hero(state, feet, feet[0] + 10, feet, 0)


def test_a_death_takes_a_life_and_restarts_with_the_clock_full(tmp_path: Path) -> None:
    ticks = []

    def script(tick, state):
        if tick == 30:
            state._add_coins(3)
            _kill(state)
        ticks.append((len(state.rebuilds), state.entities.timers[0].ticks))
        return IDLE

    result, sounds = _play(tmp_path, script, p1=10)
    after = [left for rebuilds, left in ticks if rebuilds == 1]
    assert after[0] == 600  # full again
    assert len(sounds.state.rebuilds) == 1 and result.end is BonusEnd.TIME_OUT
    assert result.carried == replace(CARRIED, lives=4, coins=40)


def test_the_last_life_returns_to_the_map_with_the_lives_topped_up(tmp_path: Path) -> None:
    carried = replace(CARRIED, lives=1)

    def script(tick, state):
        if tick == 30:
            state._add_coins(3)  # a game over writes nothing: not kept
            _kill(state)
        return IDLE

    result, sounds = _play(tmp_path, script, carried=carried, p1=54)
    over = next(t for t, i in sounds.ids if i == SND_JINGLE_GAMEOVER)
    assert result.end is BonusEnd.GAME_OVER
    assert result.carried == replace(carried, lives=3)  # bonus_cursor 3 as carried in
    assert not sounds.state.rebuilds  # no restart
    assert result.report.ticks == over + 120 + 1  # held for the jingle


def test_a_run_that_stops_early_hands_back_the_carried_in_state(tmp_path: Path) -> None:
    session = BonusSession(CARRIED)
    run_slice(tmp_path, world_path=timer_world(tmp_path), bonus=session, max_ticks=5)
    assert session.end is BonusEnd.QUIT and session.carried == CARRIED


# --- picture, sound, snapshot ----------------------------------------------------------------


def test_the_time_out_banner_is_up_for_120_ticks_in_a_bonus(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    state.level = replace(state.level, entry_clips={"VIER": digit_clip()})
    state.timed_out_tick = 100

    def drawn() -> set[tuple[int, int]]:
        points: list[tuple[int, int]] = []
        fb = SimpleNamespace(blit_sprite=lambda *a: points.append((a[4], a[5])))
        draw_time_out_banner(fb, state, None)
        return set(points)

    state.tick_count = 101
    assert drawn() == set()  # not a bonus level
    state.in_bonus = True
    assert drawn() == {(159, 79)}  # (160, 80) plus the layer's offset
    state.tick_count = 220
    assert drawn()
    state.tick_count = 221
    assert drawn() == set()


def test_a_snapshot_keeps_the_pit_trigger(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    state.bonus_pit_tick = 41
    data = capture(state).to_dict()
    state.bonus_pit_tick = -1
    restore(state, Snapshot.from_dict(data))
    assert state.bonus_pit_tick == 41


def _music_state(**kw) -> SimpleNamespace:
    base = {
        "sounds": [],
        "rebuilds": [],
        "lives": 3,
        "complete": False,
        "ending": False,
        "in_bonus": True,
        "bonus_pit_tick": -1,
        "timed_out": False,
        "wheel": None,
    }
    return SimpleNamespace(**{**base, **kw})


def test_the_wheel_pauses_the_music_in_a_bonus_only(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.request(23)
    director.update(_music_state(wheel=object(), in_bonus=False))
    assert not backend.is_paused
    director.update(_music_state(wheel=object()))
    assert backend.is_paused
    director.update(_music_state())
    assert not backend.is_paused


@pytest.mark.parametrize("why", [{"bonus_pit_tick": 9}, {"timed_out": True}])
def test_a_pit_or_a_time_out_fades_the_music(tmp_path: Path, why: dict) -> None:
    director, _backend = _director(tmp_path)
    director.request(23)
    for _ in range(8):
        director.update(_music_state(**why))
    full = director.player.level_byte
    for _ in range(40):
        director.update(_music_state(ending=True, **why))
    assert director.player.level_byte < full
