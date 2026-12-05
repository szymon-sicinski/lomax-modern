"""FL28: Lorock - the wizard's hat, the wizard and the text box (file-formats §2.18).

Synthetic levels, GAME.TXT and fonts only.  Expected numbers come from the spec (§2.18.b-f,
§2.18.h known answers), never from calling the code under test.  The synthetic floor surface is
528 (the spec's L1 floor is 534; every y below is the spec's minus 6).
"""

from __future__ import annotations

import itertools
import json
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine import lorock as lk
from lomax_modern.engine.contact import hero_box
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.fixtures.synth import (
    anim_frames_payload,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_records_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 80, 40, 32
FLOOR = 528  # synthetic floor surface under the wizard
HAT_X, HAT_Y = 301, 451
IDLE = Input()
GAME_TXT = b"ALPHA BETA\r\nGAMMA 12\r\n#\r\n@\r\nOTHER\r\n#\r\n&"
CLIPS = {
    "HAT": 6,
    "STAR": 6,
    "APPE": 12,
    "LAND": 3,
    "EXHA": 4,
    "TALK": 4,
    "STAY": 4,
    "BLAH": 4,
    "DISA": 15,
}


def _sub(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    path.mkdir()
    return path


def _anim() -> bytes:
    return anim_frames_payload(0, (bytes([5]) * 16,), width=4, height=4)


def _world(
    tmp_path: Path, *, lorock: bool = True, clips: bool = False, p1: int = 0
) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, FLOOR - 24 + 40, 0, (1,), None)]
    if lorock:
        entries.append((1, HAT_X, HAT_Y, 0, (p1,), None))
    lor_clips = (
        [(t, [(1, i + 1, 0, 0, 0x80) for i in range(n)]) for t, n in CLIPS.items()]
        if clips
        else []
    )
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        (
            "NMY",
            nmy_records_payload([("Start", 0x10, []), ("Lorock", 0x10, lor_clips)]),
        ),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", _anim()),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _main_world(tmp_path: Path) -> None:
    """A synthetic ``MAIN.WLD`` with a 46-keyframe ``Cset``/``CSET`` of tiny solid glyphs."""
    kfs = [(1, 1, 0, 0, 0)] * 46
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload([("Cset", 0, [("CSET", kfs)])])),
        ("ANIM", _anim()),
        ("END", b""),
    ]
    (tmp_path / "MAIN.WLD").write_bytes(build_container(chunks, endian=">"))


def _state(tmp_path: Path, *, text: bytes | None = GAME_TXT, font: bool = True, **kw):
    if text is not None:
        (tmp_path / "game.txt").write_bytes(text)
    if font:
        _main_world(tmp_path)
    return new_game_state(load_level(_world(tmp_path, **kw)))


def _place(state, feet_x: int, feet_y: int) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, float(feet_y - p.height)
    p.vx = p.vy = 0.0
    p.on_ground = False
    p.jump_hold = -1


def _lor(state):
    return state.entities.lorocks[0]


def _hop_start(state, y0: int) -> lk.Lorock:
    """A spawned wizard at the start of its hop from y ``y0`` (what a touch sets up)."""
    lor = _lor(state)
    lk._init_hat(lor)
    lor.state, lor.clip, lor.vy16 = lk.HOP, "APPE", -0x38000
    lor.y16 = y0 << 16
    return lor


def _talking(state, x: int = HAT_X, y: int = FLOOR) -> lk.Lorock:
    lor = _lor(state)
    lk._init_hat(lor)
    lor.state, lor.clip, lor.pos, lor.timer = lk.TALK, "EXHA", 0, 120
    lor.x16, lor.y16 = x << 16, y << 16
    return lor


def _tick_to(state, pred, limit: int = 400) -> None:
    while not pred():
        state.tick(IDLE)
        assert state.tick_count < limit


# --- placement, idle hat (§2.18.b) ---------------------------------------------------------


def test_one_lorock_per_placement_and_none_without(tmp_path: Path) -> None:
    state = _state(_sub(tmp_path, "a"))
    assert [
        (e.px, e.py, e.message, e.state, e.spawned) for e in state.entities.lorocks
    ] == [(HAT_X, HAT_Y, 0, lk.HAT, False)]
    assert _state(_sub(tmp_path, "b"), lorock=False).entities.lorocks == []


def test_message_is_p1(tmp_path: Path) -> None:
    assert _lor(_state(tmp_path, p1=7)).message == 7


def test_idle_bob_8px_range_64_tick_period(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, 80, FLOOR)
    ys = []
    for _ in range(200):
        state.tick(IDLE)
        ys.append(_lor(state).y16)
    assert _lor(state).state == lk.HAT
    assert (max(ys) - min(ys)) / 65536 == 8.0  # +-0.25 px/tick, 32 ticks each way
    assert all(abs(b - a) == 0x4000 for a, b in itertools.pairwise(ys))
    assert all(ys[i] == ys[i + 64] for i in range(len(ys) - 64))
    assert ys[0] - HAT_Y * 65536 == 0x4000  # counter 1: bit 5 clear -> +0.25
    assert ys[32] < ys[31]  # counter 33: bit 5 set -> -0.25


def test_particles_count_life_and_velocity_ranges(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, 80, FLOOR)
    state.tick(IDLE)
    lor = _lor(state)
    assert len(lor.parts) == 4 and len(lor.pvel) == 4
    for vx, vy in lor.pvel:
        assert -15360 <= vx <= 31 * 1024 - 15360 and (vx + 15360) % 1024 == 0
        assert 0x18000 <= vy <= 15 * 4096 + 0x18000 and (vy - 0x18000) % 4096 == 0
    # tick 0: ages -1, -7, -13, -19 -> 0 (respawned, age 0), -6, -12, -18
    assert [p[2] for p in lor.parts] == [0, -6, -12, -18]
    spawn_ticks: list[list[int]] = [[], [], [], []]
    last = [p[2] for p in lor.parts]
    for t in range(1, 80):
        state.tick(IDLE)
        ages = [p[2] for p in lor.parts]
        assert all(-19 <= a < 24 for a in ages)
        for i, (a, b) in enumerate(zip(last, ages)):
            if b == 0:
                spawn_ticks[i].append(t)
            else:
                assert b == a + 1
        last = ages
    # particle 0 respawns every 24 ticks, particle 1 six ticks after its first age 0, ...
    assert spawn_ticks[0][:3] == [24, 48, 72]
    assert spawn_ticks[1][:2] == [6, 30]
    assert spawn_ticks[3][:2] == [18, 42]


def test_particle_respawn_position_box(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, 80, FLOOR)
    state.tick(IDLE)
    lor = _lor(state)
    for t in range(1, 120):
        before = [list(p) for p in lor.parts]
        hat_y = lor.y
        state.tick(IDLE)
        for (x0, y0, a0), p, (vx, vy) in zip(before, lor.parts, lor.pvel):
            if p[2] == 0:  # respawned this tick, then moved by its fixed velocity
                rx, ry = p[0] - vx, p[1] - vy
                assert HAT_X - 9 <= rx >> 16 <= HAT_X - 6
                assert hat_y - 11 <= ry >> 16 <= hat_y - 8
            elif a0 >= 0:
                assert (p[0] - x0, p[1] - y0) == (vx, vy)


def test_touch_at_exact_box_edges(tmp_path: Path) -> None:
    # hat box (-20,-20,20,10) about (301, 451): x from 281 to 321, y from 431 to 461.  The hat
    # is at y 451.25 after the first bob step, so its box is read at int y 451.
    probe = _state(_sub(tmp_path, "p"))
    _place(probe, HAT_X, HAT_Y)
    _l, top, right, _b = hero_box(select_clip(probe.player)[0], probe.player.facing)
    for dx, hit in ((0, False), (1, True)):
        state = _state(_sub(tmp_path, f"x{dx}"))
        _place(state, HAT_X - 20 - right + dx, HAT_Y)  # hero right edge = 281 + dx
        state.tick(IDLE)
        assert (_lor(state).state == lk.HOP) is hit, dx
    for dy, hit in ((0, False), (-1, True)):
        state = _state(_sub(tmp_path, f"y{dy}"))
        _place(state, HAT_X, HAT_Y + 10 - top + dy)  # hero top edge = 461 + dy
        state.tick(IDLE)
        assert (_lor(state).state == lk.HOP) is hit, dy


def test_no_touch_when_hero_dying(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, HAT_X, HAT_Y)
    state.death_timer = 5
    state.tick(IDLE)
    assert _lor(state).state == lk.HAT


# --- the hop (§2.18.c) ---------------------------------------------------------------------


@pytest.mark.parametrize(("y0", "ticks"), [(475, 68), (483, 66)])
def test_hop_known_answers(tmp_path: Path, y0: int, ticks: int) -> None:
    # spec §2.18.h (e): from y 481 the hop lands on tick 68, from 489 on tick 66 (floor 534);
    # both shifted by -6 for the synthetic floor 528.
    state = _state(tmp_path)
    _place(state, 80, FLOOR)
    lor = _hop_start(state, y0)
    n = 0
    while lor.clip != "LAND":
        lk.step_lorocks(state)
        n += 1
        assert n < 200
    assert (n, lor.y, lor.vy16) == (ticks, FLOOR, 0)


def test_touch_drops_30_and_sets_vy(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, HAT_X, HAT_Y)
    state.tick(IDLE)
    lor = _lor(state)
    assert (lor.state, lor.clip, lor.touch_tick) == (lk.HOP, "APPE", 0)
    # the touch tick skips the bob: y = 451 + 30 exactly, vy = -3.5
    assert lor.y16 == (HAT_Y + 30) << 16
    assert lor.vy16 == -229376 and lor.parts == [] and lor.puff_age == 0


def test_clip_poses_group_by_0x80_flag(tmp_path: Path) -> None:
    from lomax_modern import anim_clip, wld
    from lomax_modern.engine.level import _clip_of, _records_by_name, _sprite_clip

    kfs = [(1, s, 0, 0, f) for s, f in zip((1, 1, 2, 2, 3), (0, 128, 0, 128, 128))]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload([("R", 0, [("TEST", kfs)])])),
        ("ANIM", _anim()),
        ("END", b""),
    ]
    path = tmp_path / "G.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    world = wld.parse_file(path)
    anim = _clip_of(_records_by_name(world)["R"], "TEST")
    clip = _sprite_clip(anim, anim_clip.sprite_map(world), per_keyframe=False)
    assert [len(p) for p in clip.poses] == [2, 2, 1]


def test_land_12_ticks_and_touch_to_box_83_to_85(tmp_path: Path) -> None:
    state = _state(tmp_path, clips=True)
    lor = _lor(state)
    counts = [
        lk._pose_count(state.level, lor, t) for t in ("HAT", "APPE", "LAND", "DISA")
    ]
    assert counts == [6, 12, 3, 15]
    _place(state, HAT_X, HAT_Y)
    state.tick(IDLE)  # touch
    assert lor.state == lk.HOP
    start = state.tick_count
    hop = land = 0
    while not lor.box_visible:
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
        if lor.clip == "LAND":
            land += 1
        elif land == 0:
            hop += 1
        assert state.tick_count - start < 200
    assert 66 <= hop <= 68 and land == 12
    assert 83 <= state.tick_count - start <= 85


# --- talking and leaving (§2.18.d) ---------------------------------------------------------


def test_leave_edges(tmp_path: Path) -> None:
    # spec (d) with the wizard at (301, 528): |x - hx| > 100, |y - hy - 20| > 80
    cases = [
        ((401, FLOOR), False),
        ((402, FLOOR), True),
        ((HAT_X, FLOOR - 100), False),
        ((HAT_X, FLOOR - 101), True),
        ((HAT_X, FLOOR + 60), False),
        ((HAT_X, FLOOR + 61), True),
    ]
    for i, ((hx, hy), leaves) in enumerate(cases):
        state = _state(_sub(tmp_path, str(i)))
        lor = _talking(state)
        _place(state, hx, hy)
        state.tick(IDLE)
        assert (lor.state == lk.DISA) is leaves, (hx, hy)


def test_no_leave_test_during_hop(tmp_path: Path) -> None:
    state = _state(tmp_path)
    lor = _hop_start(state, 475)
    while lor.state == lk.HOP:
        _place(state, 900, FLOOR)  # far away in x all the time
        state.tick(IDLE)
        assert lor.state in (lk.HOP, lk.TALK)
    assert lor.state == lk.TALK and lor.clip == "EXHA"
    state.tick(IDLE)  # the first talking tick leaves at once
    assert lor.state == lk.DISA


def test_timer_bounds_and_chatter(tmp_path: Path) -> None:
    state = _state(tmp_path)
    lor = _talking(state)
    seen: set[tuple[str, int]] = set()
    last = lor.timer
    for _ in range(4000):
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
        assert lor.state == lk.TALK
        if lor.timer > last:  # a new timer was just drawn
            seen.add((lor.clip, lor.timer))
        last = lor.timer
    assert len(seen) > 5
    assert all(60 <= t <= 183 for _c, t in seen)
    assert {c for c, _t in seen} <= {"TALK", "EXHA", "STAY", "BLAH"}
    assert all(60 <= t <= 123 for c, t in seen if c == "EXHA")
    assert all(120 <= t <= 183 for c, t in seen if c in ("TALK", "STAY", "BLAH"))


def test_disa_60_ticks_box_killed_same_tick_and_rearm(tmp_path: Path) -> None:
    state = _state(tmp_path, clips=True)
    lor = _talking(state)
    lor.box_alive, lor.box_visible, lor.lines = True, True, (b"X",)
    _place(state, HAT_X + 500, FLOOR)
    state.tick(IDLE)
    assert (lor.state, lor.clip, lor.left_tick) == (
        lk.DISA,
        "DISA",
        state.tick_count - 1,
    )
    assert not lor.box_alive and not lor.box_visible
    n = 0
    while lor.spawned:
        state.tick(IDLE)
        n += 1
        assert n < 100
    assert n == 60  # DISA: 15 poses at rate 64 (0.25 pose/tick)
    assert lor.released and not lor.box_alive
    # re-armed: hero at x 520 -> camera x ~360: the spot (301) is inside the 80 px spawn
    # margin and left of the inner box [cam x - 40, ...], so a fresh hat appears
    for _ in range(8):
        _place(state, 520, FLOOR)
        state.tick(IDLE)
        if lor.spawned:
            break
    assert lor.spawned and (lor.state, lor.clip) == (lk.HAT, "HAT")
    assert lor.y16 >> 16 in (HAT_Y, HAT_Y + 1) and lor.x == HAT_X


def test_released_hat_waits_for_inner_box_to_clear(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, 80, FLOOR)
    lor = _lor(state)
    lor.released = True
    for _ in range(8):  # the camera shows the spot (inner box): no re-spawn
        state.tick(IDLE)
    assert not lor.spawned


# --- GAME.TXT and the box (§2.18.e/f) ------------------------------------------------------


def test_loader_known_answer() -> None:
    entries = lk.parse_game_text(b"AB\r\nCD\r\n#\r\nEF\r\n#\r\n@\r\nGH\r\n#\r\n&")
    assert entries == {0: (b"AB", b"CD"), 1: (b"EF",), 90: (b"GH",)}


def test_glyph_table_ends() -> None:
    cases = {
        "A": 0,
        "Z": 25,
        "0": 26,
        "9": 35,
        ".": 36,
        ",": 37,
        "!": 38,
        "?": 39,
        "+": 40,
        "-": 41,
        "'": 42,
        "(": 43,
        ")": 44,
        "/": 45,
        " ": None,
        "a": None,
    }
    for ch, k in cases.items():
        assert lk.glyph_index(ord(ch)) == k, ch


def test_box_layout_rows() -> None:
    (w, h), rows = lk.box_layout(9)
    assert (w, h) == (192, 64) and rows == tuple(56 + 8 * i for i in range(9))
    (w, h), rows = lk.box_layout(8)
    assert (w, h) == (192, 64) and rows == tuple(60 + 8 * i for i in range(8))


def test_message_index_uses_p1_and_language(tmp_path: Path) -> None:
    (tmp_path / "game.txt").write_bytes(
        b"ONE\r\n#\r\nTWO\r\nTHREE\r\n#\r\n@\r\nX\r\n#\r\n&"
    )
    level = load_level(_world(tmp_path, p1=1))
    assert lk.lookup_lines(level, 1) == (b"TWO", b"THREE")
    assert lk.lookup_lines(level, 0, 1) == (b"X",)
    assert lk.lookup_lines(level, 5) is None
    assert lk.LANGUAGE == 0


def test_box_timing_5th_draw(tmp_path: Path) -> None:
    state = _state(tmp_path)
    lor = _hop_start(state, 475)
    n = 0
    while lor.state == lk.HOP:
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
        n += 1
    wrap_tick = state.tick_count - 1
    assert n == 68 + 12  # hop 68 ticks, LAND 12 ticks
    assert lor.box_alive and not lor.box_visible and lor.timer == 120
    assert lor.lines == (b"ALPHA BETA", b"GAMMA 12")
    while not lor.box_visible:
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
    assert lor.box_tick == wrap_tick + 4  # created on draw 1, shown on draw 5


def test_box_flow_from_touch_and_leave(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, HAT_X, HAT_Y)
    state.tick(IDLE)
    lor = _lor(state)
    while lor.box_tick < 0:
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
        assert state.tick_count < 300
    assert lor.touch_tick == 0
    assert 83 <= lor.box_tick - lor.touch_tick <= 85  # §2.18.g
    _place(state, HAT_X + 150, FLOOR)
    state.tick(IDLE)
    assert lor.left_tick == state.tick_count - 1 and not lor.box_alive


def test_missing_game_txt_and_font_degrade(tmp_path: Path) -> None:
    state = _state(_sub(tmp_path, "a"), text=None)
    lor = _hop_start(state, 475)
    while lor.state == lk.HOP:
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
    assert not lor.box_alive and "GAME.TXT" in lor.note
    assert "note:" in lk.lorocks_report(state)
    state = _state(_sub(tmp_path, "b"), font=False)
    lor = _hop_start(state, 475)
    while lor.state == lk.HOP:
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
    assert not lor.box_alive and "font" in lor.note


# --- hero untouched, snapshot, report ------------------------------------------------------


def _hero(state):
    p = state.player
    return (
        p.x,
        p.y,
        p.vx,
        p.vy,
        p.on_ground,
        state.lives,
        state.coins,
        state.death_timer,
    )


def test_hero_identical_with_and_without_lorock(tmp_path: Path) -> None:
    with_l = _state(_sub(tmp_path, "a"))
    without = _state(_sub(tmp_path, "b"), lorock=False)
    for st in (with_l, without):
        _place(st, HAT_X, HAT_Y)
    for t in range(300):
        inp = Input(right=(t // 40) % 2 == 0, jump=t % 50 == 5)
        with_l.tick(inp)
        without.tick(inp)
        assert _hero(with_l) == _hero(without), t
    assert _lor(with_l).touch_tick == 0


def _drive(state, n: int) -> list:
    out = []
    for _ in range(n):
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
        out.append(capture(state).lorocks)
    return out


def test_snapshot_round_trip_and_determinism(tmp_path: Path) -> None:
    state = _state(_sub(tmp_path, "a"))
    _place(state, HAT_X, HAT_Y)
    state.tick(IDLE)
    _drive(state, 100)  # now in TALK, box up, chatter running
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    assert snap.lorocks == capture(state).lorocks
    assert _lor(state).state == lk.TALK and _lor(state).box_alive
    ref = _drive(state, 150)
    state2 = _state(_sub(tmp_path, "b"))
    restore(state2, snap)
    assert _drive(state2, 150) == ref


def test_snapshot_keeps_particles_rng_timers_and_box(tmp_path: Path) -> None:
    state = _state(_sub(tmp_path, "a"))
    lor = _talking(state)
    lor.box_alive, lor.box_visible, lor.box_delay = True, True, 0
    lor.timer, lor.rng = 77, 12345
    snap = capture(state)
    state2 = _state(_sub(tmp_path, "b"))
    restore(state2, snap)
    got = _lor(state2)
    assert (got.timer, got.rng, got.box_alive, got.box_visible, got.state) == (
        77,
        12345,
        True,
        True,
        lk.TALK,
    )
    assert got.parts == lor.parts and got.pvel == lor.pvel
    assert got.lines == (b"ALPHA BETA", b"GAMMA 12")


def test_report_lines_numbers_only(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _place(state, HAT_X, HAT_Y)
    state.tick(IDLE)
    lor = _lor(state)
    while lor.box_tick < 0:
        _place(state, HAT_X, FLOOR)
        state.tick(IDLE)
    text = lk.lorocks_report(state)
    first, second = text.splitlines()[:2]
    assert (
        first
        == f"lorock: touched at tick 0, box at tick {lor.box_tick}, left at tick -"
    )
    assert second.startswith("  lines 2, interior 192x16, language 0 [H]")
    assert "lorock rules" in text and "[H]" in text
    assert "ALPHA" not in text and "BETA" not in text


def test_report_dashes_before_anything_happens(tmp_path: Path) -> None:
    state = _state(_sub(tmp_path, "a"))
    assert lk.lorocks_report(state).startswith(
        "lorock: touched at tick -, box at tick -, left at tick -"
    )
    assert lk.lorocks_report(_state(_sub(tmp_path, "b"), lorock=False)) == ""


# --- clips resolved from data, drawing -------------------------------------------------------


def test_pose_counts_come_from_the_clips(tmp_path: Path) -> None:
    level = _state(tmp_path, clips=True).level
    assert {t: len(c.poses) for t, c in level.lorock_clips[1].items()} == CLIPS
    assert level.cset_font is not None and len(level.cset_font.poses) == 46


def test_render_draws_box_and_hat(tmp_path: Path) -> None:
    from lomax_modern.engine import render

    state = _state(tmp_path, clips=True)
    lor = _talking(state)
    lor.box_alive, lor.box_visible, lor.lines = True, True, (b"AB", b"CD")
    _place(state, HAT_X, FLOOR)
    state.tick(IDLE)
    narrow = render(state.level, state)
    wide = render(state.level, state, viewport=(432, 240))
    assert (narrow.width, wide.width) == (320, 432)


# --- STAR sparkles: palette slot and draw origin ---------------------------------------------

STAR_D = (1, 2, 3, 4, 5, 6)
STAR_E = (2, 3, 4, 5, 6, 7)
SLOT0_WORD, SLOT9_WORD = 0x001F, 0x7C00  # synthetic 15-bit colours for index 5


def _anim_de(
    type_index: int, flags: int, ds, es, *, width: int = 2, height: int = 2
) -> bytes:
    """A synthetic raw ANIM chunk whose frames carry the given ``d``/``e`` words."""
    import struct

    out = bytearray(struct.pack("<6H", 1, 2, len(ds), flags, type_index, 0))
    for d, e in zip(ds, es):
        out += struct.pack("<hhHH", width, height, d & 0xFFFF, e & 0xFFFF)
        out += bytes([5]) * width * height
    return bytes(out)


def _star_state(tmp_path: Path):
    palettes = [[0] * 256 for _ in range(10)]
    palettes[0][5], palettes[9][5] = SLOT0_WORD, SLOT9_WORD
    hat = [(1, 1, 0, 0, 0x80)]
    star = [(2, i + 1, -7, -8, 0x80) for i in range(6)]
    cells = [(0, 0xC0 if r == FLOOR_ROW else 0) for r in range(H) for _ in range(W)]
    entries = [
        (0, 64, FLOOR - 24 + 40, 0, (1,), None),
        (1, HAT_X, HAT_Y, 0, (0,), None),
    ]
    lorock = nmy_records_payload(
        [("Start", 0x10, []), ("Lorock", 0x10, [("HAT", hat), ("STAR", star)])]
    )
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", lorock),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2, palettes=palettes)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", _anim_de(0, 0, (0,), (0,))),
        ("ANIM", _anim_de(1, 9, STAR_D, STAR_E)),
        ("END", b""),
    ]
    path = tmp_path / "STAR.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return new_game_state(load_level(path))


def test_star_clip_identity_by_name_and_bank(tmp_path: Path) -> None:
    """[V] palette slot is per ANIM chunk (§2.11.e, ``0x40AAA0`` path): STAR slot 9, HAT None."""
    clips = _star_state(tmp_path).level.lorock_clips[1]
    assert clips["STAR"].palette_slot == 9
    assert clips["HAT"].palette_slot is None
    assert len(clips["STAR"].poses) == 6


def test_star_origin_is_frame_d_e_not_keyframe_dx_dy(tmp_path: Path) -> None:
    """[V] ``0x42BAD0``: a particle blits at (particle + frame d/e), not the keyframe dx/dy."""
    from lomax_modern.engine.lorock import draw_lorocks
    from lomax_modern.renderer import Framebuffer, head_palette565

    state = _star_state(tmp_path)
    clip = state.level.lorock_clips[1]["STAR"]
    assert [(p[0].dx, p[0].dy) for p in clip.poses] == list(zip(STAR_D, STAR_E))
    _place(state, 80, FLOOR)
    state.tick(IDLE)
    lor = _lor(state)
    assert lor.state == lk.HAT
    pal = head_palette565(state.level.sections[state.level.playfield].head, 0)
    lor.clip = "NONE"  # only the particle is drawn
    for frame in range(6):
        px, py = 100 + frame, 60
        lor.parts = [[px << 16, py << 16, frame * 4]]
        calls: list[tuple[int, int]] = []
        fb = Framebuffer(320, 240)
        fb.blit_sprite = lambda idx, w, h, p, x, y, _c=calls: _c.append((x, y))
        draw_lorocks(fb, state.level, state, pal, 0, 0)
        assert calls == [(px + STAR_D[frame], py + STAR_E[frame])]


@pytest.mark.parametrize("r1", range(4))
@pytest.mark.parametrize("r2", range(4))
def test_particle_spawn_known_answer(
    tmp_path: Path, monkeypatch, r1: int, r2: int
) -> None:
    """[V] disassembly 0x42BA0C–0x42BA46; [M] original recording measurements are consistent:
    sparkle column centred under the hat to within ~2 game px at 3.70 screen px/game px."""
    state = _state(tmp_path)
    _place(state, 80, FLOOR)
    state.tick(IDLE)
    lor = _lor(state)
    lor.pvel = [(0, 0)] * len(lor.parts)
    for part in lor.parts:
        part[2] = -100
    lor.parts[0][2] = -1  # becomes age 0 this tick -> respawn
    seq = iter((r1, r2))
    monkeypatch.setattr(lk, "_bits", lambda _lor: next(seq))
    lk._step_hat(state, lor)
    assert lor.parts[0][2] == 0
    assert lor.parts[0][0] >> 16 == lor.x + r1 - 9
    assert lor.parts[0][1] >> 16 == lor.y + r2 - 11


def test_star_drawn_through_its_own_palette_slot(tmp_path: Path) -> None:
    """[V] §2.11.e + ``0x40AAA0``: STAR pixels convert through slot 9, not the slot-0 argument."""
    from lomax_modern.engine.lorock import draw_lorocks
    from lomax_modern.renderer import Framebuffer, head_palette565, rgb15_to_rgb565

    state = _star_state(tmp_path)
    _place(state, 80, FLOOR)
    state.tick(IDLE)
    lor = _lor(state)
    lor.clip = "NONE"
    lor.parts = [[100 << 16, 60 << 16, 0]]
    pal0 = head_palette565(state.level.sections[state.level.playfield].head, 0)
    fb = Framebuffer(320, 240)
    draw_lorocks(fb, state.level, state, pal0, 0, 0)
    x, y = 100 + STAR_D[0], 60 + STAR_E[0]
    assert fb.pixels[y * 320 + x] == rgb15_to_rgb565(SLOT9_WORD)
    assert fb.pixels[y * 320 + x] != rgb15_to_rgb565(SLOT0_WORD)


# --- real install (numbers only) -----------------------------------------------------------


@pytest.mark.realgame
def test_real_install_text_and_font_counts() -> None:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR not set")
    from lomax_modern import wld
    from lomax_modern.engine.level import _clip_of, _records_by_name

    root = Path(game)
    txt = next(p for p in root.iterdir() if p.name.lower() == "game.txt")
    entries = lk.parse_game_text(txt.read_bytes())
    assert [len(line) for line in entries[0]] == [24, 24, 24, 22, 23, 22, 22, 22, 24]
    main = next(p for p in (root / "WORLDS").iterdir() if p.name.upper() == "MAIN.WLD")
    cset = _records_by_name(wld.parse_file(main))["Cset"]
    counts = [len(_clip_of(cset, tag).frames) for tag in ("CSET", "WIN1", "WIN2")]
    assert counts == [46, 9, 8]
    for path in sorted((root / "WORLDS").iterdir()):
        if path.suffix.upper() != ".WLD" or path.name.upper() == "MAIN.WLD":
            continue
        for per in load_level(path).lorock_clips.values():
            got = {
                t: len(per[t].poses)
                for t in ("HAT", "APPE", "LAND", "DISA")
                if t in per
            }
            assert got == {"HAT": 6, "APPE": 12, "LAND": 3, "DISA": 15}
