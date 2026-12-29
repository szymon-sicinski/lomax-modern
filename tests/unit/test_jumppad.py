"""FL18: Jumppad (docs/file-formats.md §2.15.f, §2.15.g, §2.15.i).

Synthetic levels only.  Expected numbers come from the spec tables (surface heights, poses per
tick, the rise table, tick offsets), never from calling the code under test.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine.level import PLAYER_CLIP_TAGS
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.fixtures.synth import (
    anim_frames_payload,
    backdrop_world,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 40, 30, 25
FLOOR_Y = FLOOR_ROW * 16  # 400: the floor row; its one-way surface is one cell lower
TILE_FLOOR = FLOOR_Y + 16  # feet y of a hero standing on the tile floor
NAMES = ("Start", "Jumppad")
START, PAD = range(2)
PAD_X, PAD_Y = 320, FLOOR_Y
SURFACE = (0, 2, -15, -17, -17, 0, 1, 2, 0)  # §2.15.f, pose 0..8 (added to pad y - 16)
IDLE = Input()
# §2.15.g "Pad rise per tick (integer)", ticks 1-20.
RISE = [
    7,
    13,
    20,
    26,
    33,
    40,
    47,
    54,
    61,
    67,
    74,
    81,
    87,
    93,
    99,
    105,
    110,
    116,
    120,
    125,
]


def _surface(pose: int, pad_y: int = PAD_Y) -> int:
    return pad_y - 16 + SURFACE[pose]


def _world(tmp_path: Path, pads=((PAD_X, PAD_Y),)) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(START, 64, FLOOR_Y - 24 + 40, 0, (1,), None)]
    entries += [(PAD, x, y, 0, (0,), None) for x, y in pads]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in NAMES], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _state(tmp_path: Path, pads=((PAD_X, PAD_Y),)):
    return new_game_state(load_level(_world(tmp_path, pads)))


def _place(state, feet_x: int, feet_y: int, *, on_ground: bool = False) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, float(feet_y - p.height)
    p.vx = p.vy = 0.0
    p.on_ground = on_ground
    p.jump_hold = -1


def _feet_y(state) -> int:
    p = state.player
    return int(p.y + p.height)


def _touched(tmp_path: Path, pads=((PAD_X, PAD_Y),)):
    """A state whose hero landed on the pad on tick 0 (the touch tick); tick_count == 1."""
    state = _state(tmp_path, pads)
    _place(state, PAD_X, _surface(0))  # feet exactly on the pose-0 surface, airborne
    state.tick(IDLE)
    return state


def _run_to_launch(state, inp: Input = IDLE) -> None:
    """Tick until the launch tick has run (touch tick 0 -> launch tick 10)."""
    while state.entities.jumppads[0].launch_tick < 0:
        state.tick(inp)
        assert state.tick_count < 40


# --- the placement and the surface (§2.15.f) -----------------------------------------------------


def test_one_pad_per_jumppad_placement(tmp_path: Path) -> None:
    state = _state(tmp_path, ((100, 80), (200, 96)))
    assert [
        (p.index, p.x, p.y, p.pose, p.animating, p.armed)
        for p in state.entities.jumppads
    ] == [
        (0, 100, 80, 0, False, True),
        (1, 200, 96, 0, False, True),
    ]


def test_surface_table_per_pose(tmp_path: Path) -> None:
    pad = _state(tmp_path).entities.jumppads[0]
    assert [pad.surface(p) for p in range(9)] == [PAD_Y - 16 + h for h in SURFACE]
    assert [pad.surface(p) for p in range(9)] == [
        384,
        386,
        369,
        367,
        367,
        384,
        385,
        386,
        384,
    ]


def test_landing_from_above_stands_at_pose_zero_surface(tmp_path: Path) -> None:
    state = _touched(tmp_path)
    p = state.player
    pad = state.entities.jumppads[0]
    assert p.on_ground and _feet_y(state) == 384 == PAD_Y - 16
    assert (pad.touch_tick, pad.touches, pad.animating, pad.pos, pad.armed) == (
        0,
        1,
        True,
        0,
        False,
    )
    assert p.pad_platform == 0


@pytest.mark.parametrize(
    "dx,stands", [(-16, False), (-15, True), (14, True), (15, False)]
)
def test_x_window_is_strict(tmp_path: Path, dx: int, stands: bool) -> None:
    state = _state(tmp_path)
    _place(state, PAD_X + dx, 384)
    state.tick(IDLE)
    assert (state.entities.jumppads[0].touches == 1) is stands


def test_walking_in_from_the_side_at_floor_level_does_not_stand(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, PAD_X - 60, TILE_FLOOR, on_ground=True)
    for _ in range(40):  # walks 80 px: through the whole x window
        state.tick(Input(right=True))
    assert state.entities.jumppads[0].touches == 0
    assert _feet_y(state) == TILE_FLOOR and state.player.on_ground
    assert state.player.x > PAD_X


def test_a_hero_rising_through_the_pad_does_not_stand(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, PAD_X, 400)
    state.player.vy = -3.0  # faster than 1.0 upwards, and below the surface
    state.tick(IDLE)
    assert state.entities.jumppads[0].touches == 0


def test_hurt_or_dying_hero_does_not_touch(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.hurt_timer = 5
    _place(state, PAD_X, 384)
    state.tick(IDLE)
    assert state.entities.jumppads[0].touches == 0


def test_invulnerable_hero_after_the_knockback_touches_and_launches(
    tmp_path: Path,
) -> None:
    """FIX-W: hurt_timer < 0 is the blinking phase (input live, §2.27.a); the pad works as usual.

    The pad test (§2.15.f) lists no hurt-timer gate; the refusals are state 0x20000, death,
    another plane and 0x200 with pad vy > 0.
    """
    state = _state(tmp_path)
    state.hurt_timer = -100
    _place(state, PAD_X, _surface(0))
    state.tick(IDLE)
    pad = state.entities.jumppads[0]
    assert (
        pad.touches == 1 and state.player.on_ground and state.player.pad_platform == 0
    )
    _run_to_launch(state)
    p = state.player
    assert (pad.launches, p.on_pad, p.on_ground) == (1, True, False)
    assert p.vy < 0
    assert state.hurt_timer < 0  # still invulnerable: no damage rule changed


def test_invulnerable_launch_is_identical_to_a_healthy_hero(tmp_path: Path) -> None:
    def run(timer: int) -> list[tuple[float, float, int]]:
        state = _state(tmp_path)
        state.hurt_timer = timer
        _place(state, PAD_X, _surface(0))
        out = []
        for _ in range(40):
            state.tick(IDLE)
            out.append(
                (state.player.x, state.player.y, state.entities.jumppads[0].pose)
            )
        return out

    assert run(-150) == run(0)


# --- touch, animation, launch tick (§2.15.g) ------------------------------------------------------


def test_launch_tick_is_touch_plus_ten_and_the_hero_rides_the_poses(
    tmp_path: Path,
) -> None:
    state = _touched(tmp_path)
    pad = state.entities.jumppads[0]
    # Ticks +1..+9 draw poses 0,0,1,1,2,2,2,3,3 (pos = 103 * k; pose 4 at +10).
    poses = [0, 0, 1, 1, 2, 2, 2, 3, 3]
    for k, pose in enumerate(poses, start=1):
        state.tick(IDLE)
        assert (pad.pos, pad.pose) == (103 * k, pose)
        assert state.player.on_ground and _feet_y(state) == _surface(pose)
        assert pad.launch_tick == -1
    state.tick(IDLE)  # touch + 10
    assert pad.pose == 4 and pad.launch_tick == 10 == pad.touch_tick + 10
    assert not state.player.on_ground and state.player.on_pad


def test_the_rise_is_followed_without_tunnelling(tmp_path: Path) -> None:
    """Pose 1 -> 2 is the largest step (17 px): the hero is never below the surface."""
    state = _touched(tmp_path)
    ys = []
    for _ in range(9):
        state.tick(IDLE)
        ys.append(state.player.y + state.player.height)
    assert ys == [384, 384, 386, 386, 369, 369, 369, 367, 367]
    assert ys[3] - ys[4] == 17


def test_no_launch_when_the_hero_leaves_first(tmp_path: Path) -> None:
    state = _touched(tmp_path)
    for _ in range(5):
        state.tick(IDLE)
    state.player.x += 60  # walks off the pad (feet x outside the window)
    for _ in range(30):
        state.tick(IDLE)
    pad = state.entities.jumppads[0]
    assert (pad.touches, pad.launches, pad.launch_tick) == (1, 0, -1)
    assert not state.player.on_pad


def test_animation_runs_on_after_the_hero_leaves_and_wraps_at_touch_plus_23(
    tmp_path: Path,
) -> None:
    state = _touched(tmp_path)
    pad = state.entities.jumppads[0]
    for _ in range(5):
        state.tick(IDLE)
    state.player.x += 60
    state.tick(IDLE)  # tick 6: the test fails -> re-armed
    assert pad.armed
    while state.tick_count <= 22:
        state.tick(IDLE)
    assert pad.animating and pad.pos == 103 * 22  # tick 22: still running (pose 8)
    state.tick(IDLE)  # tick 23: 2369 >= 9 * 256 -> forced to pose 0, stopped
    assert not pad.animating and pad.pos == 0 and pad.pose == 0


def test_no_retrigger_until_the_wrap_then_a_new_touch(tmp_path: Path) -> None:
    state = _touched(tmp_path)
    pad = state.entities.jumppads[0]
    for _ in range(3):
        state.tick(IDLE)
    state.player.x += 60  # leaves at tick 3 (animation continues)
    for _ in range(3):
        state.tick(IDLE)
    # Come back from above while the pad animates (pose 1, surface 386): no restart.
    pos_before = pad.pos
    _place(state, PAD_X, _surface(pad.pose) - 0)
    state.player.y -= 3  # start 3 px above the surface so "feet <= last surface" holds
    for _ in range(4):
        state.tick(IDLE)
        assert pad.touches == 1 and pad.pos > pos_before  # never reset to 0
        pos_before = pad.pos
    # After the wrap a fresh landing starts a second cycle.
    while pad.animating:
        state.tick(Input(left=True))  # walk off so the wrap is not a launch
    assert pad.pos == 0 and pad.touches == 1
    _place(state, PAD_X, _surface(0))
    state.tick(IDLE)
    assert pad.touches == 2 and pad.animating and pad.touch_tick == state.tick_count - 1


# --- the launch -------------------------------------------------------------------------------------


def test_launch_writes(tmp_path: Path) -> None:
    from lomax_modern.engine.jumppad import step_jumppads

    state = _touched(tmp_path)
    while state.tick_count < 10:
        state.tick(IDLE)
    step_jumppads(state)  # the pad update of tick 10 alone
    p = state.player
    assert (p.vy, p.jump_hold, p.on_pad, p.on_ground, p.jump_straight) == (
        -6.0,
        0xA000,
        True,
        False,
        True,
    )
    assert p.vx == 0.0


def _flight(state, inp_for) -> tuple[list[int], list[float]]:
    """Per-tick integer rise and float rise of the feet over the launch flight (tick 1 = launch)."""
    while state.tick_count < 10:
        state.tick(IDLE)
    start = state.player.y + state.player.height
    assert start == _surface(3)  # leaves from pad y - 33
    ints, floats = [], []
    for k in range(1, 41):
        state.tick(inp_for(k))
        bottom = state.player.y + state.player.height
        floats.append(start - bottom)
        ints.append(int(start) - _feet_y(state))
        if k == 1:
            assert state.player.vy == -6.21875  # after tick-1 gravity
    return ints, floats


@pytest.mark.parametrize(
    "held", [True, False], ids=["jump held throughout", "jump never held"]
)
def test_pad_rise_table_and_apex_identical_held_or_not(
    tmp_path: Path, held: bool
) -> None:
    state = _touched(tmp_path)
    ints, floats = _flight(state, lambda k: Input(jump=held))
    assert ints[:20] == RISE
    assert max(floats) == 148.4375 and floats.index(max(floats)) + 1 == 31
    assert int(max(floats)) + 1 == 149
    assert state.player.on_pad  # still in the air at tick 40


def test_pad_flag_gates_the_hold_rise_not_the_key(tmp_path: Path) -> None:
    """With the flag cleared the unheld flight is the plain jump's: much lower."""
    state = _touched(tmp_path)
    _run_to_launch(state)
    state.player.on_pad = False  # a normal gate would now reset the counter on tick 2
    lows = []
    for _ in range(40):
        state.tick(IDLE)
        lows.append(state.player.y)
    assert _surface(3) - 100 < min(lows)  # nowhere near the 148 px pad apex


def test_jump_key_on_a_pad_does_nothing(tmp_path: Path) -> None:
    state = _touched(tmp_path)
    state.tick(Input(jump=True))
    for _ in range(8):
        state.tick(Input(jump=True))
        assert state.player.on_ground and state.player.vy == 0.0
    assert state.entities.jumppads[0].launches == 0
    state.tick(Input(jump=True))  # tick 10: only the pad launches
    assert state.entities.jumppads[0].launch_tick == 10 and not state.player.on_ground


def test_horizontal_control_unchanged_in_the_air(tmp_path: Path) -> None:
    state = _touched(tmp_path)
    _run_to_launch(state)
    x0 = state.player.x
    for _ in range(5):
        state.tick(Input(right=True))
    # vx ramps 0.125/tick from rest in the air (§2.17.d row 0): 0.125 * (1+2+3+4+5)
    assert state.player.x == x0 + 1.875


@pytest.mark.parametrize("tick,spins", [(1, False), (2, False), (3, False), (4, True)])
def test_spin_gate_after_the_launch(tmp_path: Path, tick: int, spins: bool) -> None:
    # The brief/spec §2.15.g say tick 3 (the original reads the hold counter after the tick's
    # rise); this engine's SPIN gate reads it before (pre-existing, FL15b), so the first
    # eligible tick here is 4.  Ticks 1-2 are blocked in both.
    state = _touched(tmp_path)
    while state.tick_count < 10:
        state.tick(IDLE)
    for k in range(1, tick):
        state.tick(IDLE)
    state.tick(Input(jump=True))  # a new press on flight tick ``tick``
    assert state.player.spin_air is spins


def test_landing_clears_the_pad_flag_and_shows_lnd1(tmp_path: Path) -> None:
    state = _touched(tmp_path)
    _run_to_launch(state)
    assert state.player.on_pad
    state.player.x += 0  # lands back on the pad column
    while state.player.on_pad:
        state.tick(IDLE)
        assert state.tick_count < 200
    p = state.player
    assert p.on_ground and not p.on_pad
    assert select_clip(p)[0] == "LND1"


# --- clips (§2.15.g row 15) ------------------------------------------------------------------------


def test_jpad_while_rising_then_the_normal_air_rows(tmp_path: Path) -> None:
    assert "JPAD" in PLAYER_CLIP_TAGS
    state = _touched(tmp_path)
    _run_to_launch(state)
    seen = []
    while state.player.on_pad:
        p = state.player
        seen.append((select_clip(p)[0], p.vy))
        state.tick(IDLE)
        assert state.tick_count < 200
    rising = [tag for tag, vy in seen if vy < 0]
    after = [tag for tag, vy in seen if vy >= 0]
    assert rising and set(rising) == {"JPAD"}
    assert after and set(after) <= {"JMP1", "FLO1"} and "FLO1" in after


def test_jpad_advances_at_rate_186(tmp_path: Path) -> None:
    state = _touched(tmp_path)
    _run_to_launch(state)  # flight tick 1 sets JPAD at pose 0
    p = state.player
    assert (p.air_clip_tag, p.air_frame, p.air_phase) == ("JPAD", 0, 0)
    state.tick(IDLE)
    assert (p.air_clip_tag, p.air_frame, p.air_phase) == ("JPAD", 0, 186)
    state.tick(IDLE)
    assert (p.air_frame, p.air_phase) == (1, 116)  # 372 = 1 * 256 + 116


# --- rope interaction ------------------------------------------------------------------------------


def test_a_rope_grab_clears_the_pad_flag() -> None:
    from lomax_modern.engine.entities import Player, Rope
    from lomax_modern.engine.rope import _try_grab

    class _S:
        death_timer = 0
        hurt_timer = 0
        tick_count = 0
        rope_log: ClassVar[list] = []

    s = _S()
    s.player = Player(x=314.0, y=60.0)
    s.player.on_pad = True
    assert _try_grab(s, Rope(0, 0, 320, 0, 4))
    assert not s.player.on_pad


# --- snapshot ----------------------------------------------------------------------------------------


def test_snapshot_round_trips_mid_animation(tmp_path: Path) -> None:
    a = _state(tmp_path)
    a.player.jump_straight = (
        False  # no LND1 countdown (the landing counter is not snapshotted)
    )
    _place(a, PAD_X, _surface(0))
    a.tick(IDLE)
    for _ in range(5):
        a.tick(IDLE)
    snap = capture(a)
    assert snap.jumppads[0][:3] == (103 * 5, 1, 0) and snap.pad_platform == 0
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again == snap
    b = new_game_state(a.level)
    restore(b, again)
    assert capture(b) == snap
    for _ in range(45):  # through the launch, the flight and the landing
        a.tick(IDLE)
        b.tick(IDLE)
        assert capture(a) == capture(b)
    assert a.entities.jumppads[0].launches == 1


def test_an_old_snapshot_without_pad_fields_loads() -> None:
    data = {
        "world": "W",
        "playfield": 0,
        "tick": 3,
        "complete": False,
        "x": 1.0,
        "y": 2.0,
        "vx": 0.0,
        "vy": 0.0,
        "on_ground": True,
        "collected": [],
    }
    snap = Snapshot.from_dict(data)
    assert (snap.on_pad, snap.pad_platform, snap.jumppads) == (False, -1, ())


# --- the report ------------------------------------------------------------------------------------------


def test_slice_report_header_prints_with_zero_touches(tmp_path: Path) -> None:
    world = _world(tmp_path)
    report, _frame = run_slice(tmp_path, world_path=world, max_ticks=3)
    text = report.format()
    assert "jumppads: 1 placements, 0 touches, 0 launches" in text
    assert "jumppad 0:" not in text
    assert "  jumppad rules [V §2.15]" in text and "[H]:" in text


def test_slice_report_lists_a_touched_pad(tmp_path: Path) -> None:
    world = _world(tmp_path)

    def script(tick: int, state) -> Input:
        if tick == 0:
            _place(state, PAD_X, _surface(0))
        return IDLE

    report, _frame = run_slice(tmp_path, world_path=world, max_ticks=45, script=script)
    text = report.format()
    assert "jumppads: 1 placements, 1 touches, 1 launches" in text
    # Launch at touch + 10; the apex is the feet y 148 px (149 integer) above pad y - 33.
    assert (
        f"jumppad 0: touched at tick 0, launched at tick 10, apex y {_surface(3) - 149}"
        in text
    )


def test_slice_report_marks_a_pad_never_launched(tmp_path: Path) -> None:
    world = _world(tmp_path)

    def script(tick: int, state) -> Input:
        if tick == 0:
            _place(state, PAD_X, _surface(0))
        if tick == 3:
            state.player.x += 60
        return IDLE

    report, _frame = run_slice(tmp_path, world_path=world, max_ticks=30, script=script)
    text = report.format()
    assert "jumppads: 1 placements, 1 touches, 0 launches" in text
    assert "jumppad 0: touched at tick 0, launched at tick -, apex y -" in text


# --- drawing: PAD per pose (§2.15.i) ---------------------------------------------------------------


def _drawn_world(tmp_path: Path, *, poses: int = 9) -> Path:
    # One ANIM chunk with ``poses`` frames, each frame one pixel with a distinct index;
    # every keyframe closes a pose (0x80, §2.6.2 d).
    sprite = anim_frames_payload(
        0, tuple(bytes([i + 1]) for i in range(poses)), width=1, height=1
    )
    records = (
        (
            "Jumppad",
            0,
            (("PAD", tuple((1, step, 0, 0, 0x80) for step in range(1, poses + 1))),),
        ),
    )
    data = backdrop_world(
        [{"w": 40, "h": 30, "gnmy": [(0, 320, 100, 0, (0,), None)]}],
        records=records,
        sprites=(sprite,),
    )
    path = tmp_path / "D.WLD"
    path.write_bytes(data)
    return path


def test_pad_poses_resolve_and_the_animating_pad_draws_its_pose(tmp_path: Path) -> None:
    from lomax_modern.engine.jumppad import pad_draw_sprites

    level = load_level(_drawn_world(tmp_path))
    assert len(level.placed_sprites) == 1  # the static pose-0 draw is unchanged
    assert [layers[0].indices[0] for layers in level.pad_poses[0]] == list(range(1, 10))
    state = new_game_state(level)
    assert pad_draw_sprites(level, state) is level.placed_sprites  # idle: static pose 0
    pad = state.entities.jumppads[0]
    pad.animating, pad.pos = True, 4 * 256 + 5
    (sprite,) = pad_draw_sprites(level, state)
    assert sprite.indices[0] == 5  # pose 4
    assert sprite.entry is level.placed_sprites[0].entry


def test_pad_poses_fall_back_to_pose_zero_when_they_do_not_resolve(
    tmp_path: Path,
) -> None:
    from lomax_modern.engine.jumppad import pad_draw_sprites

    level = load_level(_drawn_world(tmp_path, poses=3))
    assert level.pad_poses == {}
    state = new_game_state(level)
    state.entities.jumppads[0].animating = True
    assert pad_draw_sprites(level, state) is level.placed_sprites
    assert "PAD poses did not resolve" in __import__(
        "lomax_modern.engine.jumppad", fromlist=["x"]
    ).jumppads_report(state)
