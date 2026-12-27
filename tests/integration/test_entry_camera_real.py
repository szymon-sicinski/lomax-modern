"""Against the user's install: the camera does not move during any level entry (§2.20.c).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; the save files are written under
``tmp_path`` and no game data is stored.  Every modelled level, the five bonus levels and every
way in: direct start, from the map, from a save, the hand-over from the previous level (the
next section's trapdoor or the walk-in) and a respawn.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.bonus_play import BONUS_SECTION, BonusSession
from lomax_modern.engine.progress import CarriedState
from lomax_modern.engine.run import _load_resolved, run_slice
from lomax_modern.engine.savesession import SaveSession
from lomax_modern.engine.savestate import capture
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sequence import (
    MODELLED_THROUGH,
    LevelCursor,
    build_next_section_state,
    build_next_state,
)
from lomax_modern.engine.state import new_game_state
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

WIDE = 426  # a 16:9 view, as --widescreen
LEVELS = [
    (0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (2, 0), (2, 1),
    (3, 0), (3, 1), (3, 2), (4, 0), (5, 0), (5, 1),
]  # fmt: skip
BONUS = range(5)
LIMIT = 600  # ticks: an entry drop gives control around tick 263


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def test_every_modelled_level_is_listed(table) -> None:
    modelled = [
        (s, m)
        for s in range(len(table.entries))
        for m in range(len(table.entries[s].sublevels))
        if (s, m) <= MODELLED_THROUGH
    ]
    assert LEVELS == modelled


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def _level(table, section: int, sublevel: int):
    resolved = resolve_level(table, section, sublevel)
    return _load_resolved(_world_path(resolved), resolved)


def _given_control(state, attr: str) -> bool:
    if attr == "walk_in":
        return not state.entry.walk_in
    control = getattr(state.entry, attr)
    return control >= 0 and state.tick_count >= control


def _assert_still(ys: list[int], state) -> None:
    assert set(ys) == {ys[0]}, f"camera y {ys[0]} -> {ys[-1]}, range {min(ys)}..{max(ys)}"
    # not merely still: the entry's floor is the ground the hero stands on
    assert state.player.y + state.player.height == state.entry.respawn_point[1]


def _follow(state, attr: str = "control_tick") -> None:
    ys = [state.camera.cam_y]
    for _ in range(LIMIT):
        state.tick(Input())
        ys.append(state.camera.cam_y)
        if _given_control(state, attr):
            _assert_still(ys, state)
            return
    raise AssertionError("control not reached")


@pytest.mark.parametrize("view_w", [320, WIDE])
@pytest.mark.parametrize(("section", "sublevel"), LEVELS)
def test_entry_and_respawn(table, section: int, sublevel: int, view_w: int) -> None:
    state = new_game_state(_level(table, section, sublevel), entry=True, view_w=view_w)
    _follow(state)
    state.respawn()
    _follow(state, "respawn_control_tick")


@pytest.mark.parametrize(("section", "sublevel"), [lv for lv in LEVELS if lv != (0, 0)])
def test_hand_over_from_the_previous_level(table, section: int, sublevel: int) -> None:
    if sublevel:  # the walk-in after an Exit
        previous = (section, sublevel - 1)
        build, attr = build_next_state, "walk_in"
    else:  # the trapdoor of the next section, after a Finish
        previous = (section - 1, 0)
        build, attr = build_next_section_state, "control_tick"
    cursor = LevelCursor(table, *previous, _world_path, limit=MODELLED_THROUGH)
    old = new_game_state(_level(table, *previous))
    _, state, resolved = build(old, cursor, _load_resolved)
    assert (resolved.section, resolved.sublevel) == (section, sublevel)
    _follow(state, attr)
    state.respawn()
    _follow(state, "respawn_control_tick")


class _Done(Exception):
    pass


def _through_run_slice(table, section: int, sublevel: int, **options) -> None:
    """The path ``play`` takes; the camera is read before every tick until control."""
    resolved = resolve_level(table, section, sublevel)
    ys: list[int] = []
    last: list = []

    def script(tick, state):
        ys.append(state.camera.cam_y)
        if _given_control(state, "control_tick"):
            last.append(state)
            raise _Done
        return Input()

    with pytest.raises(_Done):
        run_slice(
            GAME_DIR or "",
            world_path=_world_path(resolved),
            playfield=resolved.playfield,
            backdrop_planes=resolved.backdrop,
            max_ticks=LIMIT,
            script=script,
            entry=True,  # as play
            **options,
        )
    _assert_still(ys, last[0])


@pytest.mark.parametrize("saved", [False, True], ids=["from the map", "from a save"])
@pytest.mark.parametrize("section", sorted({s for s, _ in LEVELS}))
def test_entry_from_the_map(table, tmp_path: Path, section: int, saved: bool) -> None:
    data = None
    if saved:
        data = capture(None, new_game_state(_level(table, 0, 0)), section)
    session = SaveSession(tmp_path / "save", GAME_DIR or "", data)
    cursor = LevelCursor(table, section, 0, _world_path)  # no limit: that is a debug run
    _through_run_slice(table, section, 0, cursor=cursor, save_session=session)


@pytest.mark.parametrize("sublevel", BONUS)
def test_bonus_entry(table, sublevel: int) -> None:
    bonus = BonusSession(CarriedState())
    _through_run_slice(table, BONUS_SECTION, sublevel, bonus=bonus)


@pytest.mark.parametrize("view_w", [320, WIDE])
def test_entry_with_scaled_sprites(table, view_w: int) -> None:
    _through_run_slice(table, 0, 1, sprite_scale=2, view_w=view_w)
