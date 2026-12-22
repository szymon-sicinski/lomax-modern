"""FL41: slope movement rows, the floor latch, the steep slide, DUCK and TUMB
(``docs/file-formats.md`` §2.26).

Synthetic levels only.  Floor bytes: ``0xC0`` flat, ``0xD0``/``0xE0`` shallow lower/upper half,
``0xF0`` steep; ``+0x08`` mirrors (the cell rises to the right).  All speeds are binary
fractions, so every comparison is exact.
"""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine import (
    Input,
    Player,
    load_level,
    new_game_state,
    run_slice,
    select_clip,
    step_player,
)
from lomax_modern.engine.entities import (
    MOVE_ROW_AIR,
    MOVE_ROW_DYING,
    MOVE_ROW_FLAT,
    MOVE_ROW_FLAT_RUN,
    MOVE_ROW_SHALLOW,
    MOVE_ROW_STEEP,
    MOVE_ROW_STEEP_RUN,
    MoveRow,
    mirror_row,
    select_move_row,
)
from lomax_modern.engine.run import _note_slope, _slope_report
from lomax_modern.engine.state import (
    Snapshot,
    _feet,
    capture,
    pose_rate_px256,
    restore,
)
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_payload,
    head_payload,
    map_payload,
    ttab_payload,
)

FLAT, SHALLOW_LOW, SHALLOW_HIGH, STEEP, MIRROR = 0xC0, 0xD0, 0xE0, 0xF0, 0x08
RIGHT, LEFT, DOWN, NONE = Input(right=True), Input(left=True), Input(down=True), Input()
RUN_RIGHT = Input(right=True, run=True)
WIDTH, HEIGHT = 40, 48


def _world_bytes(grid: list[list[int]]) -> bytes:
    w, h = len(grid[0]), len(grid)
    cells = [(0, grid[y][x]) for y in range(h) for x in range(w)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", b"\0" * 16),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(w * 2, h * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(w * 2, h * 2, cells=cells)),
        ("GNMY", gnmy_payload((0,))),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    return build_container(chunks, endian=">")


def _load(tmp_path: Path, grid: list[list[int]], name: str = "slope.WLD"):
    path = tmp_path / name
    path.write_bytes(_world_bytes(grid))
    return load_level(path)


def _empty() -> list[list[int]]:
    return [[0] * WIDTH for _ in range(HEIGHT)]


def _flat_grid() -> list[list[int]]:
    grid = _empty()
    grid[10] = [FLAT] * WIDTH  # surface y = 176
    return grid


def _steep_grid(mirror: bool = False) -> list[list[int]]:
    """A 45 degree ramp over the whole width: down to the right, or up to the right."""
    grid = _empty()
    for cx in range(WIDTH):
        if mirror:
            grid[HEIGHT - 3 - cx][cx] = STEEP | MIRROR
        else:
            grid[3 + cx][cx] = STEEP
    return grid


def _shallow_grid(mirror: bool) -> list[list[int]]:
    """A continuous 2:1 ramp: pairs of cells, one row per pair; rises to the right if mirror."""
    grid = _empty()
    for pair in range(WIDTH // 2):
        if mirror:
            row = 30 - pair
            grid[row][2 * pair], grid[row][2 * pair + 1] = (
                SHALLOW_LOW | MIRROR,
                SHALLOW_HIGH | MIRROR,
            )
        else:
            row = 3 + pair
            grid[row][2 * pair], grid[row][2 * pair + 1] = SHALLOW_HIGH, SHALLOW_LOW
    return grid


def _surface(level, feet_x: int) -> int:
    for row in range(HEIGHT):
        byte = level.collision_at(feet_x >> 4, row)
        if level.collision.one_way(byte):
            return row * 16 + level.collision.floor_offset(byte, feet_x & 15)
    raise AssertionError("no floor in column")


def _hero(level, feet_x: int, **kw) -> Player:
    return Player(x=feet_x - 6.0, y=float(_surface(level, feet_x) - 14), on_ground=True, **kw)


def _settled(level, feet_x: int) -> Player:
    """A hero at rest on the floor with the latch filled in by one idle tick."""
    hero = _hero(level, feet_x)
    step_player(level, hero, NONE)
    assert hero.vx == 0.0 and hero.on_ground
    return hero


def _trace(level, hero: Player, inp: Input, ticks: int) -> list[float]:
    out = []
    for _ in range(ticks):
        step_player(level, hero, inp)
        assert hero.on_ground
        out.append(hero.vx)
    return out


def _fall(n: int, step: float, cap: float) -> list[float]:
    return [min(step * i, cap) for i in range(1, n + 1)]


# The table -----------------------------------------------------------------------------


def test_new_rows_are_the_table_values() -> None:
    assert MOVE_ROW_SHALLOW == MoveRow(-2.0, 3.5, 0.125, 0.0078125, 0.09375)
    assert MOVE_ROW_STEEP == MoveRow(4.0, 4.0, 0.125, 0.0625, 0.09375, rest=4.0)
    assert MOVE_ROW_STEEP_RUN == MoveRow(5.0, 5.0, 0.125, 0.0625, 0.125, rest=5.0)
    assert MOVE_ROW_DYING == MoveRow(-1.0, 1.0, 0.125, 0.0078125, 0.09375)  # row 9


def test_mirror_swaps_and_negates_the_maxima_and_the_rest_target() -> None:
    assert mirror_row(MOVE_ROW_SHALLOW) == MoveRow(-3.5, 2.0, 0.125, 0.0078125, 0.09375)
    assert mirror_row(MOVE_ROW_STEEP) == MoveRow(-4.0, -4.0, 0.125, 0.0625, 0.09375, rest=-4.0)
    assert mirror_row(MOVE_ROW_STEEP_RUN).rest == -5.0
    assert mirror_row(MOVE_ROW_FLAT_RUN) == MOVE_ROW_FLAT_RUN  # symmetric


def test_select_move_row() -> None:
    assert select_move_row(True, 2, True, False) is MOVE_ROW_AIR
    assert select_move_row(False, 0, False, False) is MOVE_ROW_FLAT
    assert select_move_row(False, 1, False, False) is MOVE_ROW_SHALLOW
    assert select_move_row(False, 2, False, False) is MOVE_ROW_STEEP
    assert select_move_row(False, 1, True, False) == mirror_row(MOVE_ROW_SHALLOW)
    assert select_move_row(False, 1, False, True) == MOVE_ROW_FLAT_RUN  # row 6 = row 5
    assert select_move_row(False, 2, False, True) is MOVE_ROW_STEEP_RUN
    assert select_move_row(False, 2, True, True) == mirror_row(MOVE_ROW_STEEP_RUN)
    assert select_move_row(False, 0, True, False) is MOVE_ROW_FLAT  # no mirror on flat
    assert select_move_row(False, 2, False, True, dying=True) is MOVE_ROW_DYING


# Flat and shallow ----------------------------------------------------------------------


def test_flat_from_rest_right_is_0125_per_tick_to_3(tmp_path: Path) -> None:
    level = _load(tmp_path, _flat_grid())
    hero = _settled(level, 20)
    vxs = _trace(level, hero, RIGHT, 30)
    assert vxs == _fall(30, 0.125, 3.0)
    assert vxs[23] == 3.0 and vxs[22] == 2.875  # tick 24


def test_shallow_uphill_right_caps_at_2_on_tick_16(tmp_path: Path) -> None:
    level = _load(tmp_path, _shallow_grid(mirror=True))
    hero = _settled(level, 20)
    assert (hero.floor_kind, hero.floor_mirror) == (1, True)
    vxs = _trace(level, hero, RIGHT, 28)
    assert vxs == _fall(28, 0.125, 2.0)
    assert vxs[15] == 2.0 and vxs[14] == 1.875  # tick 16


def test_shallow_downhill_left_caps_at_minus_3_5_on_tick_28(tmp_path: Path) -> None:
    level = _load(tmp_path, _shallow_grid(mirror=True))
    hero = _settled(level, 20 * 16)
    vxs = _trace(level, hero, LEFT, 32)
    assert vxs == [-v for v in _fall(32, 0.125, 3.5)]
    assert vxs[27] == -3.5 and vxs[26] == -3.375  # tick 28


def test_shallow_downhill_unmirrored_is_the_same_mirror_image(tmp_path: Path) -> None:
    level = _load(tmp_path, _shallow_grid(mirror=False))
    hero = _settled(level, 20)
    assert (hero.floor_kind, hero.floor_mirror) == (1, False)
    assert _trace(level, hero, RIGHT, 30) == _fall(30, 0.125, 3.5)


def test_shallow_uphill_with_run_has_no_penalty(tmp_path: Path) -> None:
    level = _load(tmp_path, _shallow_grid(mirror=True))
    hero = _settled(level, 20)
    vxs = _trace(level, hero, RUN_RIGHT, 36)
    assert vxs == _fall(36, 0.125, 4.0)
    assert vxs[31] == 4.0  # tick 32


def test_over_speed_carries_onto_a_shallow_uphill(tmp_path: Path) -> None:
    """A hero at 3.0 on the uphill cell decays 0.0078125/tick: 128 ticks to 2.0."""
    level = _load(tmp_path, _shallow_grid(mirror=True))
    hero = _hero(level, 20, vx=3.0, floor_kind=1, floor_mirror=True)
    vxs = _trace(level, hero, RIGHT, 130)
    assert vxs[:3] == [3.0 - 0.0078125 * n for n in (1, 2, 3)]
    assert vxs[127] == 2.0 and vxs[126] > 2.0  # tick 128
    assert vxs[128:] == [2.0, 2.0]


def test_the_latch_flat_then_shallow_uses_row_1_for_one_more_tick(tmp_path: Path) -> None:
    """Flat cells 0-3 (x < 64), then a rising shallow pair: the crossing tick still runs row 1
    (vx stays 3.0), the next tick row 2 mirrored (3.0 decays by 0.0078125)."""
    grid = _empty()
    grid[10] = [FLAT] * 4 + [SHALLOW_LOW | MIRROR, SHALLOW_HIGH | MIRROR] + [0] * (WIDTH - 6)
    level = _load(tmp_path, grid)
    hero = _hero(level, 40, vx=3.0)
    crossing = None
    for tick in range(20):
        before = _feet(hero)[0]
        step_player(level, hero, RIGHT)
        if _feet(hero)[0] >= 64 > before:
            crossing = tick
            break
    assert crossing is not None
    assert hero.vx == 3.0 and (hero.floor_kind, hero.floor_mirror) == (1, True)
    step_player(level, hero, RIGHT)
    assert hero.vx == 3.0 - 0.0078125


# Steep ---------------------------------------------------------------------------------


def test_steep_from_rest_no_key_slides_to_4_on_tick_43(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = _settled(level, 8)
    assert (hero.floor_kind, hero.floor_mirror) == (2, False)
    x0 = hero.x
    vxs = _trace(level, hero, NONE, 44)
    assert vxs == _fall(44, 0.09375, 4.0)
    assert vxs[41] == 3.9375 and vxs[42] == 4.0  # tick 43
    assert hero.x == x0 + sum(vxs)
    assert x0 + sum(vxs[:43]) - x0 == 88.65625  # 4 + 0.09375 * (1 + ... + 42) = 88.66 px


def test_steep_with_the_downhill_key_reaches_4_on_tick_32(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = _settled(level, 8)
    x0 = hero.x
    vxs = _trace(level, hero, RIGHT, 32)
    assert vxs == _fall(32, 0.125, 4.0) and vxs[31] == 4.0
    assert hero.x - x0 == 0.125 * sum(range(1, 33)) == 66.0


def test_steep_uphill_key_never_climbs(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = _settled(level, 8)
    vxs = _trace(level, hero, LEFT, 70)
    assert vxs == _fall(70, 0.0625, 4.0)  # approaches +4.0 at the over-speed decay
    assert min(vxs) > 0.0


def test_steep_with_run_is_row_7(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = _settled(level, 8)
    vxs = _trace(level, hero, Input(run=True), 44)
    assert vxs == _fall(44, 0.125, 5.0)  # no key: 0.125 per tick, 5.0 on tick 40
    assert vxs[39] == 5.0


def test_steep_mirrored_slides_to_the_left(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid(mirror=True))
    hero = _settled(level, 30 * 16)
    assert (hero.floor_kind, hero.floor_mirror) == (2, True)
    assert _trace(level, hero, NONE, 44) == [-v for v in _fall(44, 0.09375, 4.0)]


def test_steep_floor_following_keeps_the_hero_grounded_at_4_and_5(tmp_path: Path) -> None:
    """§2.26.e item 5: 4.0 and 5.0 px/tick down a 45 degree ramp never leave the floor."""
    level = _load(tmp_path, _steep_grid())
    for inp, top in ((RIGHT, 4.0), (Input(run=True), 5.0)):
        hero = _settled(level, 8)
        vxs = _trace(level, hero, inp, 60)  # _trace asserts on_ground each tick
        assert vxs[-1] == top
        assert hero.y + hero.height == _surface(level, _feet(hero)[0])


def test_ru45_pose_rate_and_clip(tmp_path: Path) -> None:
    assert pose_rate_px256(4.0, steep=True) == 113
    assert pose_rate_px256(4.0) == 4 * 65536 // 0x800 == 128  # RUN on the flat, unchanged
    level = _load(tmp_path, _steep_grid())
    hero = _hero(level, 8, vx=4.0, floor_kind=2)
    step_player(level, hero, NONE)
    assert hero.anim_frame * 256 + hero.anim_phase == 113
    assert select_clip(hero)[0] == "RU45"
    flat = _load(tmp_path, _flat_grid(), "flat.WLD")
    runner = _hero(flat, 20, vx=1.0)
    step_player(flat, runner, RIGHT)
    assert select_clip(runner)[0] == "WALK"


def test_missing_new_clips_degrade_like_any_missing_clip(tmp_path: Path) -> None:
    level = _load(tmp_path, _flat_grid())
    assert level.clips == {}
    for tag in ("TUMB", "RU45", "DIZZ"):
        assert level.clip_pose(tag, 0) is None


# Duck ----------------------------------------------------------------------------------


def test_duck_from_3_skids_to_zero_in_32_ticks(tmp_path: Path) -> None:
    level = _load(tmp_path, _flat_grid())
    hero = _hero(level, 20, vx=3.0)
    sounds = []
    vxs = []
    for _ in range(34):
        step_player(level, hero, Input(down=True, right=True), emit=lambda i, n: sounds.append(i))
        vxs.append(hero.vx)
    assert vxs[0] == 3.0 - 0.09375  # not zeroed; Right is ignored while ducking
    assert vxs[31] == 0.0 and vxs[30] == 0.09375  # tick 32
    assert hero.duck_shown and select_clip(hero)[0] == "DUCK"
    assert sounds == [0x09]  # DUCK1 once
    assert not hero.tumb_active


def test_down_on_flat_ground_never_tumbles(tmp_path: Path) -> None:
    level = _load(tmp_path, _flat_grid())
    hero = _hero(level, 20)
    step_player(level, hero, DOWN)
    assert hero.duck_shown and not hero.tumb_active


# TUMB ----------------------------------------------------------------------------------


def test_down_on_steep_is_tumb_with_sound_once_and_it_outlives_the_key(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = _settled(level, 8)
    sounds: list[tuple[int, int]] = []

    def emit(sound_id: int, lock: int) -> None:
        sounds.append((sound_id, lock))

    states = []
    for tick in range(40):
        step_player(level, hero, DOWN if tick < 3 else NONE, emit=emit)
        states.append(hero.tumb_active)
        if tick == 0:
            assert select_clip(hero) == ("TUMB", 0)
            assert not hero.duck_shown  # Down on kind 2 never ducks
            assert (hero.dizzy_ticks, hero.dizzy_loops) == (180, 3)
    assert sounds == [(0x33, 30)]
    # drawn for 36 ticks (9 poses at rate 64), then the clip wraps although Down is gone
    assert states == [True] * 36 + [False] * 4
    # the slide is the steep row, key or no key: vx rose 0.09375 per tick throughout
    assert hero.vx == 0.09375 * 40


def test_tumb_keeps_looping_while_down_is_held(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = _settled(level, 8)
    for _ in range(80):
        step_player(level, hero, DOWN)
    assert hero.tumb_active and 0 <= hero.tumb_phase < 9 * 256


def test_tumb_ends_when_airborne(tmp_path: Path) -> None:
    grid = _steep_grid()
    for cx in range(8, WIDTH):  # the ramp ends: nothing below
        grid[3 + cx][cx] = 0
    level = _load(tmp_path, grid)
    hero = _settled(level, 8)
    for _ in range(80):
        step_player(level, hero, DOWN)
        if not hero.on_ground:
            break
    assert not hero.on_ground and not hero.tumb_active


def test_tumb_keeps_its_attack_box_for_as_long_as_it_is_held(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    state = new_game_state(level)
    state.player = _hero(level, 8)
    state.tick(DOWN)
    state.tick(DOWN)
    state.tick(NONE)  # Down released, roll continues
    assert state.player.tumb_active and capture(state).attack == "tumb"


# DIZZ ----------------------------------------------------------------------------------


def test_dizz_three_loops_with_the_sound_at_pose_3(tmp_path: Path) -> None:
    level = _load(tmp_path, _flat_grid())
    hero = _hero(level, 20)
    hero.dizzy_ticks, hero.dizzy_loops = 180, 3
    sounds: list[tuple[int, int, int]] = []
    shown = 0
    for tick in range(120):
        step_player(level, hero, NONE, emit=lambda i, n, t=tick: sounds.append((t, i, n)))
        if hero.dizzy_shown:
            shown += 1
            assert select_clip(hero)[0] == "DIZZ"
    assert shown == 81  # 3 loops of 8 poses at rate 76 = ceil(3 * 2048 / 76) ticks
    assert sounds[0] == (11, 0x07, 60)  # 76 * 11 = 836 -> pose 3
    assert select_clip(hero)[0] == "STA1" and hero.dizzy_loops == 0


def test_dizz_stops_when_the_180_counter_runs_out(tmp_path: Path) -> None:
    level = _load(tmp_path, _flat_grid())
    hero = _hero(level, 20)
    hero.dizzy_ticks, hero.dizzy_loops = 10, 3
    shown = 0
    for _ in range(40):
        step_player(level, hero, NONE)
        shown += hero.dizzy_shown
    assert shown == 9 and hero.dizzy_loops == 0


def test_moving_hero_is_not_dizzy(tmp_path: Path) -> None:
    level = _load(tmp_path, _flat_grid())
    hero = _hero(level, 20)
    hero.dizzy_ticks, hero.dizzy_loops = 180, 3
    step_player(level, hero, RIGHT)
    assert not hero.dizzy_shown and select_clip(hero)[0] == "WALK"


# Snapshot and report -------------------------------------------------------------------


def test_snapshot_round_trips_the_latch_and_the_roll(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    state = new_game_state(level)
    state.player = _hero(level, 8)
    for _ in range(5):
        state.tick(DOWN)
    p = state.player
    assert (p.floor_kind, p.floor_mirror, p.tumb_active) == (2, False, True)
    snap = Snapshot.from_dict(capture(state).to_dict())
    other = new_game_state(level)
    restore(other, snap)
    q = other.player
    assert (q.floor_kind, q.floor_mirror, q.tumb_active) == (2, False, True)
    assert (q.tumb_phase, q.dizzy_ticks, q.dizzy_loops) == (p.tumb_phase, 180, 3)


def test_slope_report_lines() -> None:
    peaks: dict[str, float] = {}
    spans: list[list[int]] = []

    def hero(vx, kind, mirror=False, tumb=False):
        return Player(
            x=0.0, y=0.0, vx=vx, on_ground=True, floor_kind=kind, floor_mirror=mirror,
            tumb_active=tumb,
        )

    ticks = [
        hero(2.0, 1, True),  # right on a rising cell: uphill
        hero(-3.5, 1, True),  # left on it: downhill
        hero(1.0, 1, True),
        hero(3.0, 0),  # flat: no class
        hero(2.0, 2, tumb=True),
        hero(4.0, 2, tumb=True),
        hero(4.0, 2),
        hero(0.0, 0),
        hero(1.0, 2, tumb=True),
    ]
    for tick, p in enumerate(ticks):
        _note_slope(p, tick, peaks, spans)
    assert _slope_report(peaks, spans).splitlines() == [
        "slope: uphill speed 2.0",
        "slope: downhill speed 3.5",
        "slope: steep slide speed 4.0",
        "tumb: roll from tick 4 to 5",
        "tumb: roll from tick 8 to 8",
    ]
    assert _slope_report({}, []) == ""


def test_slice_prints_the_slope_lines_only_when_there_are_some(tmp_path: Path) -> None:
    flat = _load(tmp_path, _flat_grid(), "FLAT.WLD")
    steep = _load(tmp_path, _steep_grid(), "STEEP.WLD")
    assert flat is not None and steep is not None

    def on_ramp(level):
        def script(tick, state):
            if tick == 0:
                state.player = _hero(level, 8)
            return DOWN if tick < 3 else NONE

        return script

    report, _ = run_slice(
        tmp_path, world_path=tmp_path / "STEEP.WLD", max_ticks=45, script=on_ramp(steep)
    )
    lines = report.format().splitlines()
    assert "slope: steep slide speed 4.0" in lines
    assert "tumb: roll from tick 0 to 35" in lines
    quiet, _ = run_slice(
        tmp_path, world_path=tmp_path / "FLAT.WLD", max_ticks=5, script=lambda t, s: NONE
    )
    assert not [ln for ln in quiet.format().splitlines() if ln.startswith(("slope:", "tumb:"))]
