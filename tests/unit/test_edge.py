"""FL56: the hero's ledge teeter ``EDGE`` and the ledge probe (docs/file-formats.md §2.33).

The probe table and the sequence are the §2.33.d known answers, written as literals so a
changed rate or threshold fails here.  Every level is synthetic.
"""

from __future__ import annotations

import pytest

from lomax_modern.engine import (
    Input,
    Player,
    load_level,
    new_game_state,
    select_clip,
    step_player,
)
from lomax_modern.engine.run import _note_edge
from lomax_modern.engine.sound import SND_WOOAAH
from lomax_modern.engine.state import (
    Snapshot,
    capture,
    ledge_probe,
    platform_ledge_probe,
    restore,
)
from tests.unit.test_idle import _world_bytes

Y = 100
FLOOR = 0xC0  # one-way flat floor: its surface is the bottom of the cell
SURFACE = 48  # row 2
HERO_Y = SURFACE - 14
NO_EDGE = (False, None)
LEFT = (True, True)
RIGHT = (True, False)


@pytest.mark.parametrize(
    ("left", "right", "kind", "expected"),
    [
        (Y, Y, 0, NO_EDGE),
        (Y, Y, 2, NO_EDGE),
        (Y, None, 0, RIGHT),
        (None, Y, 0, LEFT),
        (None, None, 0, LEFT),
        (Y + 10, Y, 0, NO_EDGE),
        (Y + 11, Y, 0, LEFT),
        (Y - 11, Y, 0, LEFT),
        (Y, Y + 10, 0, NO_EDGE),
        (Y, Y + 11, 0, RIGHT),
        (Y + 1, Y, 2, LEFT),
        (Y - 5, Y, 2, NO_EDGE),
    ],
)
def test_ledge_probe_truth_table(left, right, kind, expected) -> None:
    floors = {200 - 7: left, 200 + 7: right}

    def floor_at_px(px: int):
        return None if floors[px] is None else (floors[px], kind)

    assert ledge_probe(floor_at_px, 200, Y) == expected


@pytest.mark.parametrize(
    ("si", "expected"), [(-8, NO_EDGE), (-9, LEFT), (8, NO_EDGE), (9, RIGHT)]
)
def test_platform_ledge_probe(si, expected) -> None:
    assert platform_ledge_probe(si, -16, 16) == expected


def _level(tmp_path, floor_cols, *, walls=()):
    grid = [[0] * 12 for _ in range(5)]
    for col in floor_cols:
        grid[2][col] = FLOOR
    for col, row in walls:
        grid[row][col] = 1
    path = tmp_path / "edge.WLD"
    path.write_bytes(_world_bytes(12, 5, grid))
    return load_level(path)


def _right_ledge(tmp_path):
    """Floor on columns 0-5 (x < 96); the hero's feet are 2 px short of the drop."""
    level = _level(tmp_path, range(6))
    return level, Player(x=88.0, y=HERO_Y, on_ground=True, facing=-1)


class Driver:
    def __init__(self, level, player):
        self.level, self.player, self.sounds = level, player, []

    def step(self, inp: Input | None = None, **kw):
        step_player(
            self.level,
            self.player,
            inp or Input(),
            rand=lambda: 1,
            emit=lambda sound, lock: self.sounds.append((sound, lock)),
            **kw,
        )
        return select_clip(self.player)

    @property
    def teeters(self) -> int:
        return self.sounds.count((0x35, 40))


def test_one_pass_of_38_ticks_then_frozen_sta1(tmp_path) -> None:
    assert SND_WOOAAH == 0x35
    drive = Driver(*_right_ledge(tmp_path))
    player = drive.player
    start = (player.x, player.y)
    for tick in range(38):
        assert drive.step() == ("EDGE", tick * 68 // 256), tick
        assert (player.x, player.y, player.vx, player.vy) == (*start, 0.0, 0.0)
        assert player.facing == 1 and player.idle_counter == 0
        assert not player.edge_spent
        assert drive.sounds == [(0x35, 40)]
    assert drive.step() == ("STA1", 0)
    assert player.edge_spent and player.idle_counter == 0
    for _ in range(300):
        assert drive.step()[0] != "EDGE"
    assert drive.teeters == 1
    assert (player.x, player.y) == start


def test_left_ledge_turns_the_hero_left(tmp_path) -> None:
    level = _level(tmp_path, range(6, 12))
    drive = Driver(level, Player(x=92.0, y=HERO_Y, on_ground=True, facing=1))
    assert drive.step() == ("EDGE", 0)
    assert drive.player.facing == -1


def test_flat_ground_and_the_map_edge_do_not_teeter(tmp_path) -> None:
    level = _level(tmp_path, range(12))
    for x in (0.0, 60.0, 180.0):
        drive = Driver(level, Player(x=x, y=HERO_Y, on_ground=True))
        assert drive.step() == ("STA1", 0)
        assert drive.sounds == []


@pytest.mark.parametrize(
    "rearm", [Input(left=True), Input(jump=True), Input(down=True)]
)
def test_move_jump_or_duck_rearms(tmp_path, rearm) -> None:
    drive = Driver(*_right_ledge(tmp_path))
    for _ in range(60):
        drive.step()
    assert drive.player.edge_spent and drive.teeters == 1
    assert drive.step(rearm)[0] != "EDGE"
    assert not drive.player.edge_spent
    for _ in range(120):
        drive.step()
    assert drive.teeters == 2


def test_moving_ends_it_at_once(tmp_path) -> None:
    drive = Driver(*_right_ledge(tmp_path))
    for _ in range(10):
        drive.step()
    assert drive.step(Input(left=True))[0] == "WALK"
    assert not drive.player.edge_shown and not drive.player.edge_spent


def test_pushing_into_a_wall_does_not_teeter(tmp_path) -> None:
    level = _level(tmp_path, range(6), walls=[(6, 2)])
    drive = Driver(level, Player(x=84.0, y=HERO_Y, on_ground=True))
    for _ in range(5):
        assert drive.step(Input(right=True))[0] != "EDGE"
    assert drive.sounds == []
    assert drive.step()[0] == "EDGE"


def test_standing_on_a_pad_skips_the_ground_probe(tmp_path) -> None:
    drive = Driver(*_right_ledge(tmp_path))
    assert drive.step(pad_surface=SURFACE, pad_standing=True)[0] == "STA1"
    assert drive.sounds == []


@pytest.mark.parametrize(
    ("fields", "tag"),
    [
        ({"hurt_clip": "OUCH"}, "OUCH"),
        ({"throw_active": True, "throw_clip": "THR1"}, "THR1"),
        ({"spin_air": True}, "SPIN"),
        ({"on_ground": False, "jump_straight": True}, "JMP1"),
        ({"tumb_active": True}, "TUMB"),
        ({"duck_shown": True}, "DUCK"),
        ({"lnd1_shown": True}, "LND1"),
    ],
)
def test_higher_rows_outrank_edge(fields, tag) -> None:
    player = Player(
        **{"x": 0.0, "y": 0.0, "on_ground": True, "edge_shown": True, **fields}
    )
    assert select_clip(player)[0] == tag


@pytest.mark.parametrize("inp", [Input(down=True), Input(jump=True), Input(throw=True)])
def test_input_interrupts_a_playing_edge(tmp_path, inp) -> None:
    drive = Driver(*_right_ledge(tmp_path))
    drive.step()
    assert drive.step(inp, can_throw=True)[0] != "EDGE"
    assert not drive.player.edge_shown


@pytest.mark.parametrize(
    "idle",
    [
        {"idle_clip_tag": "STA1"},
        {"idle_clip_tag": "STA2"},
        {"dizzy_loops": 3, "dizzy_ticks": 180},
    ],
)
def test_edge_outranks_the_idle_clips_and_dizz(tmp_path, idle) -> None:
    level, player = _right_ledge(tmp_path)
    for name, value in idle.items():
        setattr(player, name, value)
    assert Driver(level, player).step() == ("EDGE", 0)
    assert player.idle_clip_tag == "" and not player.dizzy_shown


def test_report_line_names_the_drop(tmp_path) -> None:
    drive = Driver(*_right_ledge(tmp_path))
    drive.step()
    lines: list[str] = []
    _note_edge(drive.level, drive.player, 7, lines)
    assert lines == ["edge: EDGE started at tick 7 (feet x 94, drop void)"]


def test_snapshot_round_trip_and_old_saves(tmp_path) -> None:
    level, _player = _right_ledge(tmp_path)
    state = new_game_state(level)
    player = state.player
    player.edge_spent = player.edge_shown = True
    player.edge_frame, player.edge_phase = 4, 17
    data = capture(state).to_dict()

    other = new_game_state(level)
    restore(other, Snapshot.from_dict(data))
    got = other.player
    assert (got.edge_spent, got.edge_shown, got.edge_frame, got.edge_phase) == (
        True,
        True,
        4,
        17,
    )

    for key in ("edge_spent", "edge_shown", "edge_frame", "edge_phase"):
        del data[key]
    restore(other, Snapshot.from_dict(data))
    assert (got.edge_spent, got.edge_shown, got.edge_frame, got.edge_phase) == (
        False,
        False,
        0,
        0,
    )
