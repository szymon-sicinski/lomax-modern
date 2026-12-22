"""FL17: Rope (docs/file-formats.md §2.15.a-e, §2.15.i).

Synthetic levels only.  The hero is placed in the air by hand (the rope update runs before
the hero and sees the previous tick's position, §2.15.a), then each rule is asserted by the
behaviour the engine produces.
"""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine.run import parse_input_script, parse_input_ticks
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 40, 15, 10
FLOOR_Y = FLOOR_ROW * 16  # 160
NAMES = ("Start", "Rope")
START, ROPE = range(2)
ROPE_X, ROPE_Y, ROPE_P1 = 320, 0, 4  # span 128: feet y 20..148
TOP, BOTTOM = ROPE_Y + 20, ROPE_Y + ROPE_P1 * 32 + 20
IDLE = Input()


def _world(tmp_path: Path, ropes=((ROPE_X, ROPE_Y, ROPE_P1),)) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(START, 64, FLOOR_Y - 24 + 40, 0, (1,), None)]
    entries += [(ROPE, x, y, 0x100, (p1,), None) for x, y, p1 in ropes]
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


def _state(tmp_path: Path, ropes=((ROPE_X, ROPE_Y, ROPE_P1),)):
    return new_game_state(load_level(_world(tmp_path, ropes)))


def _place(state, feet_x: int, feet_y: int, *, on_ground: bool = False) -> None:
    """Put the hero's feet point at (feet_x, feet_y), at rest."""
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, float(feet_y - p.height)
    p.vx = p.vy = 0.0
    p.on_ground = on_ground


def _feet(state) -> tuple[int, int]:
    p = state.player
    return int(p.x + p.width / 2), int(p.y + p.height)


def _held(tmp_path: Path, feet_y: int = 80):
    """A state whose hero grabbed the rope at ``feet_y`` on tick 0."""
    state = _state(tmp_path)
    _place(state, ROPE_X, feet_y)
    state.tick(IDLE)
    assert state.player.on_rope
    return state


# --- the placement ---------------------------------------------------------------


def test_one_rope_per_placement_with_span(tmp_path: Path) -> None:
    state = _state(tmp_path, ((100, 0, 3), (200, 16, 5)))
    ropes = state.entities.ropes
    assert [(r.x, r.y, r.p1, r.length, r.delay) for r in ropes] == [
        (100, 0, 3, 96, 0),
        (200, 16, 5, 160, 0),
    ]


# --- the grab window (§2.15.a) -----------------------------------------------------


@pytest.mark.parametrize(
    "dx,grabs", [(-3, False), (-2, True), (0, True), (2, True), (3, False)]
)
def test_grab_window_x_edges(tmp_path: Path, dx: int, grabs: bool) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X + dx, 80)
    state.tick(IDLE)
    assert state.player.on_rope is grabs


@pytest.mark.parametrize(
    "feet_y,grabs",
    [(TOP - 1, False), (TOP, True), (BOTTOM, True), (BOTTOM + 1, False)],
)
def test_grab_window_y_edges(tmp_path: Path, feet_y: int, grabs: bool) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X, feet_y)
    state.tick(IDLE)
    assert state.player.on_rope is grabs


def test_a_hero_on_the_ground_cannot_grab(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X, 80, on_ground=True)
    state.tick(IDLE)
    assert not state.player.on_rope


@pytest.mark.parametrize("field,value", [("hurt_timer", 3), ("death_timer", 250)])
def test_a_hurt_or_dying_hero_cannot_grab(
    tmp_path: Path, field: str, value: int
) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X, 80)
    setattr(state, field, value)
    state.tick(IDLE)
    assert not state.player.on_rope


def test_grab_effects_and_no_motion_while_held(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X + 2, 80)
    p = state.player
    p.vx, p.vy, p.facing, p.spin_air, p.jump_hold = 1.5, 3.0, -1, True, 0x4000
    state.tick_count = 7
    state.tick(IDLE)
    assert state.rope_log == ["rope: grabbed at tick 7 (320, 80)"]
    assert _feet(state) == (ROPE_X, 80)  # feet x := rope x
    assert (p.vx, p.vy, p.facing, p.on_ground) == (0.0, 0.0, -1, False)
    assert not p.spin_active and p.jump_hold == -1
    before = (p.x, p.y)
    for _ in range(30):  # gravity adds, then vx = vy = 0: nothing moves, no landing
        state.tick(Input(left=True, right=False))  # Left/Right do not move a held hero
    assert (p.x, p.y) == before and p.on_rope


def test_a_rising_hero_grabs_alike(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X, 80)
    state.player.vy = -4.0
    state.tick(IDLE)
    assert state.player.on_rope and state.player.vy == 0.0


# --- climbing (§2.15.b) ---------------------------------------------------------------


def test_up_climbs_one_px_per_tick_and_stops_at_the_top(tmp_path: Path) -> None:
    state = _held(tmp_path, feet_y=TOP + 5)
    seen = []
    for _ in range(8):
        state.tick(Input(up=True))
        seen.append(_feet(state)[1])
    assert seen == [TOP + 4, TOP + 3, TOP + 2, TOP + 1, TOP, TOP, TOP, TOP]
    assert state.player.on_rope  # no step-off at the top


def test_down_descends_one_px_per_tick(tmp_path: Path) -> None:
    state = _held(tmp_path, feet_y=80)
    for i in range(1, 6):
        state.tick(Input(down=True))
        assert _feet(state)[1] == 80 + i


def test_up_and_down_together_cancel(tmp_path: Path) -> None:
    state = _held(tmp_path, feet_y=80)
    state.tick(Input(up=True, down=True))
    assert _feet(state)[1] == 80 and state.player.on_rope


def test_the_x_fraction_and_y_fraction_are_untouched_by_climbing(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X, 80)
    state.player.y += 0.25
    state.tick(IDLE)
    y0 = state.player.y
    state.tick(Input(up=True))
    assert state.player.y == y0 - 1.0


# --- release: bottom (§2.15.d) -----------------------------------------------------------


def test_leaving_the_bottom_releases_and_falls_from_rest(tmp_path: Path) -> None:
    state = _held(tmp_path, feet_y=BOTTOM - 1)
    state.tick(Input(down=True))  # feet = BOTTOM: still inside
    assert state.player.on_rope and _feet(state)[1] == BOTTOM
    tick = state.tick_count
    state.tick(Input(down=True))  # feet = BOTTOM + 1: release
    p = state.player
    assert not p.on_rope
    assert state.rope_log[-1] == f"rope: released at tick {tick}: bottom"
    assert (p.vx, p.vy) == (0.0, 0.375)  # from rest: this tick's gravity only
    assert state.entities.ropes[0].delay == 10
    state.tick(IDLE)
    assert p.vy == 0.75 and not p.on_rope  # it keeps falling


# --- release: jump (§2.15.d, §2.15.g) ---------------------------------------------------------


@pytest.mark.parametrize(
    "facing,keys,vx",
    [
        (1, {}, 2.0),
        (-1, {}, -2.0),  # facing kept when no key is held
        (1, {"left": True}, -2.0),
        (-1, {"right": True}, 2.0),
        (1, {"left": True, "right": True}, 2.0),  # Right wins when both are held
    ],
)
def test_jump_release_vx_sign_and_hop(
    tmp_path: Path, facing: int, keys: dict, vx: float
) -> None:
    state = _held(tmp_path)
    state.player.facing = facing
    tick = state.tick_count
    y0 = state.player.y
    state.tick(Input(jump=True, **keys))
    p = state.player
    assert not p.on_rope
    assert state.rope_log[-1] == f"rope: released at tick {tick}: jump"
    assert state.entities.ropes[0].delay == 10
    # The same tick's launch: the -2.0 hop (not -4.0), vx +-2.0, lockout 5 (moving jump).
    assert (p.vx, p.vy, p.y) == (vx, -2.0, y0)
    assert not p.on_ground and p.jump_lockout == 5 and not p.jump_straight
    assert p.facing == (1 if vx > 0 else -1)


def test_a_held_jump_key_does_not_release(tmp_path: Path) -> None:
    """Only a *newly pressed* jump releases: a key held through the grab is no edge."""
    state = _state(tmp_path)
    _place(state, ROPE_X, 80)
    state.tick(Input(jump=True))  # grab tick: the hero's own jump code sees no key
    assert state.player.on_rope
    state.tick(Input(jump=True))
    assert state.player.on_rope
    state.tick(IDLE)
    state.tick(Input(jump=True))  # a new press
    assert not state.player.on_rope


def _hop_rise(tmp_path: Path, hold_ticks: int) -> float:
    state = _held(tmp_path, feet_y=80)
    y0 = state.player.y
    top = y0
    for i in range(40):
        state.tick(Input(jump=i < hold_ticks, right=True))
        top = min(top, state.player.y)
    return y0 - top


def test_jump_off_a_rope_rises_less_than_a_normal_jump(tmp_path: Path) -> None:
    tap = _hop_rise(tmp_path, 1)
    held = _hop_rise(tmp_path, 40)
    assert tap == 4.375  # §2.15.g: tap
    assert held == 38.0  # §2.15.g: held throughout


def test_regrab_delay_is_ten_ticks_after_the_release_tick(tmp_path: Path) -> None:
    state = _held(tmp_path)
    state.tick(Input(jump=True))
    released_at = state.tick_count - 1
    first = None
    for _ in range(20):
        _place(state, ROPE_X, 80)  # keep the hero in the window, airborne
        state.tick(IDLE)
        if state.player.on_rope:
            first = state.tick_count - 1
            break
    assert first == released_at + 11  # the grab test runs again on the 11th tick
    assert state.rope_log[-1] == f"rope: grabbed at tick {first} (320, 80)"


def test_the_delay_is_per_rope(tmp_path: Path) -> None:
    state = _state(
        tmp_path, ((ROPE_X, ROPE_Y, ROPE_P1), (ROPE_X + 100, ROPE_Y, ROPE_P1))
    )
    state.entities.ropes[0].delay = 10
    _place(state, ROPE_X, 80)
    state.tick(IDLE)
    assert not state.player.on_rope  # rope 0 is counting down
    _place(state, ROPE_X + 100, 80)
    state.tick(IDLE)
    assert state.player.on_rope and state.player.rope == 1  # rope 1 grabs at once


# --- release: hurt (§2.15.d) -------------------------------------------------------------


def test_hurt_releases_with_the_facing_vx_and_blocks_a_regrab(tmp_path: Path) -> None:
    state = _held(tmp_path)
    state.player.facing = -1
    state.hurt_timer = 180  # the helmet-lost window the contact code starts
    tick = state.tick_count
    state.tick(IDLE)
    assert not state.player.on_rope
    assert state.rope_log[-1] == f"rope: released at tick {tick}: hurt"
    assert state.entities.ropes[0].delay == 10
    for _ in range(15):  # delay over, hero back in the window: still hurt, so no grab
        _place(state, ROPE_X, 80)
        state.hurt_timer = 100
        state.tick(IDLE)
    assert not state.player.on_rope


def test_death_releases_too(tmp_path: Path) -> None:
    state = _held(tmp_path)
    state.death_timer, state.hurt_timer = 300, 1000
    state.tick(IDLE)
    assert not state.player.on_rope and state.rope_log[-1].endswith(": hurt")


# --- throw on a rope (§2.15.d) -----------------------------------------------------------------


def test_throw_on_a_rope_is_thr3_without_a_hop(tmp_path: Path) -> None:
    state = _held(tmp_path)
    state.helmet = True
    y0 = state.player.y
    state.tick(Input(throw=True))
    p = state.player
    assert p.throw_active and select_clip(p)[0] == "THR3"
    assert p.on_rope and p.y == y0 and p.vy == 0.0
    for _ in range(12):
        state.tick(IDLE)
    assert state.projectile is not None or state.helmet_flying
    assert p.on_rope and p.y == y0


def test_no_helmet_no_throw(tmp_path: Path) -> None:
    state = _held(tmp_path)
    state.tick(Input(throw=True))
    assert not state.player.throw_active


# --- the clips (§2.15.c) ----------------------------------------------------------------------------


def _tags(state, inputs):
    out = []
    for inp in inputs:
        state.tick(inp)
        out.append(select_clip(state.player)[0])
    return out


def test_grab_plays_cli4_for_12_ticks_then_the_cli3_hang(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, ROPE_X, 80)
    tags = _tags(state, [IDLE] * 40)
    assert tags[:12] == ["CLI4"] * 12
    assert tags[12:] == ["CLI3"] * 28  # a 128-tick loop: no further change


def test_climbing_starts_with_cli2_for_13_ticks_then_clim_forward(
    tmp_path: Path,
) -> None:
    state = _held(tmp_path, feet_y=140)
    state.tick(IDLE)
    tags = _tags(state, [Input(up=True)] * 30)
    assert tags[:13] == ["CLI2"] * 13
    assert tags[13:] == ["CLIM"] * 17
    assert state.player.rope_rate == 128


def test_descending_plays_clim_backward(tmp_path: Path) -> None:
    state = _held(tmp_path, feet_y=30)
    tags = _tags(state, [Input(down=True)] * 30)
    assert tags[:13] == ["CLI2"] * 13 and set(tags[13:]) == {"CLIM"}
    assert state.player.rope_rate == -128
    frames = []
    for _ in range(4):  # backward: 2 ticks per pose, descending index
        state.tick(Input(down=True))
        frames.append(select_clip(state.player)[1])
    assert all((b - a) % 16 == 15 or b == a for a, b in pairwise(frames))


def test_down_then_up_keeps_the_backward_rate(tmp_path: Path) -> None:
    """§2.15.c: going from Down straight to Up while CLIM plays keeps the negative rate."""
    state = _held(tmp_path, feet_y=60)
    _tags(state, [Input(down=True)] * 20)
    assert state.player.rope_clip == "CLIM" and state.player.rope_rate == -128
    state.tick(Input(up=True))
    assert state.player.rope_clip == "CLIM" and state.player.rope_rate == -128


def test_stopping_climbing_returns_to_cli4_then_cli3(tmp_path: Path) -> None:
    state = _held(tmp_path, feet_y=140)
    _tags(state, [Input(up=True)] * 20)
    tags = _tags(state, [IDLE] * 14)
    assert tags[:12] == ["CLI4"] * 12 and tags[12:] == ["CLI3"] * 2


def test_the_rope_clips_are_data_in_the_clip_table() -> None:
    from lomax_modern.engine.level import PLAYER_CLIP_TAGS

    assert {"CLIM", "CLI2", "CLI3", "CLI4"} <= set(PLAYER_CLIP_TAGS)


# --- snapshot (§2.15, one input list = one run) -----------------------------------------------------


def test_snapshot_round_trips_while_on_a_rope(tmp_path: Path) -> None:
    a = _held(tmp_path, feet_y=100)
    a.player.facing = -1
    for _ in range(6):
        a.tick(Input(up=True))
    snap = capture(a)
    assert snap.rope == 0 and snap.rope_clip == "CLI2" and snap.facing == -1
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again == snap

    b = new_game_state(a.level)
    restore(b, again)
    assert b.player.on_rope and b.player.facing == -1
    assert capture(b) == snap
    script = (
        [Input(up=True)] * 4
        + [IDLE] * 3
        + [Input(down=True)] * 3
        + [Input(jump=True)]
        + [IDLE] * 5
    )
    for inp in script:
        a.tick(inp)
        b.tick(inp)
        assert capture(a) == capture(b)
    assert not a.player.on_rope  # the run ended with the jump release


def test_an_old_snapshot_without_rope_fields_loads() -> None:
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
    assert (snap.rope, snap.rope_delays, snap.rope_clip, snap.facing) == (-1, (), "", 1)


# --- Input.up and the replay format --------------------------------------------------------------


def test_input_up_defaults_false_and_is_level_triggered() -> None:
    assert Input().up is False
    assert Input(up=True) != Input()


def test_replay_accepts_up_and_still_rejects_unknown_keys() -> None:
    ticks = parse_input_ticks('[["up"], ["up", "jump"], [], ["left", "down"]]')
    assert ticks == [
        Input(up=True),
        Input(up=True, jump=True),
        Input(),
        Input(left=True, down=True),
    ]
    for bad in ('[["fly"]]', '[["upp"]]', '[["Up"]]'):
        with pytest.raises(ValueError, match="unknown key"):
            parse_input_ticks(bad)
    # A pre-FL17 witness (no "up" anywhere) parses to the same inputs as before.
    old = parse_input_script('[["right"], [], ["right", "jump"]]')
    assert old(0, None) == Input(right=True) and old(2, None) == Input(
        right=True, jump=True
    )


def test_one_input_list_is_one_run(tmp_path: Path) -> None:
    """The same witness JSON replays to the same final state, twice."""
    witness = json.dumps(
        [[]] * 3
        + [["up"]] * 6
        + [[]] * 2
        + [["down"]] * 4
        + [["jump", "right"]]
        + [["right"]] * 10
    )

    def run() -> dict:
        state = _state(tmp_path)
        _place(state, ROPE_X, 80)
        script = parse_input_script(witness)
        for tick in range(len(json.loads(witness))):
            state.tick(script(tick, state))
        return capture(state).to_dict()

    assert run() == run()


# --- the slice report ---------------------------------------------------------------------------------


def test_slice_prints_rope_events_and_the_ropes_line(tmp_path: Path) -> None:
    world = _world(tmp_path)
    witness = parse_input_script(
        json.dumps(
            [["up"]] * 5 + [["down"]] * 2 + [["jump", "right"]] + [["right"]] * 40
        )
    )

    def script(tick: int, state) -> Input:
        if tick == 0:
            _place(state, ROPE_X, 80)
        return witness(max(tick - 1, 0), state) if tick else Input()

    report, _frame = run_slice(tmp_path, world_path=world, max_ticks=50, script=script)
    text = report.format()
    assert "ropes: 1 placements, 1 grabs, 1 releases (jump 1, bottom 0, hurt 0)" in text
    assert "rope: grabbed at tick 0 (320, 80)" in text
    assert "rope: released at tick 8: jump" in text
    assert "rope rules [V §2.15]" in text and "[H]:" in text


def test_slice_reports_a_bottom_release(tmp_path: Path) -> None:
    world = _world(tmp_path)

    def script(tick: int, state) -> Input:
        if tick == 0:
            _place(state, ROPE_X, BOTTOM - 1)
            return IDLE
        return Input(down=True)

    report, _frame = run_slice(tmp_path, world_path=world, max_ticks=6, script=script)
    text = report.format()
    assert "(jump 0, bottom 1, hurt 0)" in text
    assert "rope: released at tick 2: bottom" in text


def test_a_level_without_ropes_reports_zero(tmp_path: Path) -> None:
    world = _world(tmp_path, ropes=())
    report, _frame = run_slice(tmp_path, world_path=world, max_ticks=3)
    assert "ropes: 0 placements, 0 grabs, 0 releases" in report.format()
