"""FL30: level entry (file-formats §2.20): synthetic levels only.

Expected numbers come from the spec's known answers (§2.20.g.9), not from the code under test.
Start (89, 407), floor surface 480, no enemies.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine import entry as en
from lomax_modern.engine.entry import fast_forward_entry
from lomax_modern.engine.run import parse_input_script, parse_input_ticks
from lomax_modern.engine.state import GameState, Snapshot, capture, restore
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
from tests.unit.test_pit_death import pit_y

W, H, FLOOR_ROW = 80, 40, 29
FLOOR = 480
START = (89, 407)
IDLE = Input()


def _world(tmp_path: Path) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(0, *START, 0, (1,), None)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload([("Start", 0x10, [])])),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", anim_frames_payload(0, (bytes([5]) * 16,), width=4, height=4)),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _state(tmp_path: Path) -> GameState:
    return new_game_state(load_level(_world(tmp_path)), entry=True)


def _feet(state: GameState) -> tuple[float, float]:
    p = state.player
    return p.x + p.width / 2, p.y + p.height


def _sounds(state: GameState) -> list[tuple[int, int]]:
    """The ``(tick, id)`` pairs of the logged sound requests (FL31 queue)."""
    return [(s.tick, s.id) for s in state.sounds]


def _run_to_control(state: GameState) -> int:
    while state.entry.control_tick < 0 or state.tick_count < state.entry.control_tick:
        state.tick(IDLE)
    return state.tick_count


def test_constants() -> None:
    assert en.ENTRY_HOLD_TICKS == 240
    assert en.PUFF_AT == 120
    assert en.BOX_VISIBLE_AT == 104
    assert en.LOCK_TICKS == 60
    assert en.RELEASE_VY == 4.0
    assert en.BANNER_TICKS == 120
    assert en.FADE_TICKS == 64


def test_legacy_state_has_no_entry(tmp_path: Path) -> None:
    state = new_game_state(load_level(_world(tmp_path)))
    assert state.entry is None
    state.tick(IDLE)
    assert _feet(state)[1] > 367  # not frozen: it falls by itself


def test_fresh_state_per_spec(tmp_path: Path) -> None:
    state = _state(tmp_path)
    e = state.entry
    assert _feet(state) == (89.0, 367.0)
    assert state.player.jump_straight and not state.player.on_ground
    assert (e.timer, e.lock, e.box_visible, e.box_clip) == (240, 60, False, "EINS")
    assert e.respawn_point == (89, FLOOR)
    assert e.hero_clip_top == 399  # Start y - 8: the sprite above it is hidden


def test_frozen_hero_puff_box_and_release(tmp_path: Path) -> None:
    state = _state(tmp_path)
    e = state.entry
    for n in range(1, 240):
        state.tick(IDLE)
        assert _feet(state) == (89.0, 367.0), n
        assert state.player.vx == state.player.vy == 0.0
        assert e.hero_clip_top is not None and e.hero_clip_top >= 395  # follows the box
        assert e.box_visible is (n >= 136), n
        assert (e.puff_age >= 0) is (120 <= n < 144), n  # 24 fallback ticks [H]
        assert bool(state.sounds) is (n >= 120)
    assert _sounds(state) == [(119, 0x2F)]
    state.tick(IDLE)  # the 240th update
    assert (239, 0x45) in _sounds(state) and e.timer == en.PHASE_FALL


def test_release_sets_vy_4(tmp_path: Path) -> None:
    state = _state(tmp_path)
    for _ in range(239):
        state.tick(IDLE)
    en.step_entry(state, IDLE)  # the 240th update, before the hero update
    assert state.player.vy == 4.0 and state.entry.timer == -100


def test_landing_and_control_tick(tmp_path: Path) -> None:
    state = _state(tmp_path)
    control = _run_to_control(state)
    assert 258 <= control <= 263  # 240 + ~20 (+0..1) [derived, §2.20.f]
    assert state.entry.control_tick == control
    assert _feet(state)[1] == FLOOR
    assert (control - 1, 0x1A) in _sounds(state)
    assert state.entry.timer == -200
    assert (
        state.entry.box_clip == "EINS"
    )  # 8 poses at rate 64 = 32 ticks from the release
    for _ in range(20):
        state.tick(IDLE)
    assert state.entry.box_clip == "ZWEI" and state.entry.hero_clip_top is None


def test_banner_alive_exactly_120_ticks(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _run_to_control(state)
    alive = 1  # the landing tick's own frame
    while state.entry.banner_ttl > 0:
        state.tick(IDLE)
        alive += state.entry.banner_ttl > 0
    assert alive == 120
    assert 0 <= state.entry.banner_c <= 30


def test_input_ignored_before_control_and_not_buffered(tmp_path: Path) -> None:
    held = Input(right=True, jump=True)
    state = _state(tmp_path)
    ref = _state(tmp_path)
    for _ in range(255):  # keys held from tick 0, released before control
        state.tick(held)
        ref.tick(IDLE)
    assert (state.player.x, state.player.y) == (ref.player.x, ref.player.y)
    while state.tick_count < 300:
        state.tick(IDLE)
        ref.tick(IDLE)
    assert (state.player.x, state.player.y) == (ref.player.x, ref.player.y)
    # held through control: moves only after it
    run = _state(tmp_path)
    moved_at = None
    for _ in range(300):
        run.tick(Input(right=True))
        if moved_at is None and run.player.x + 6 > 89:
            moved_at = run.tick_count
    assert moved_at is not None and moved_at >= run.entry.control_tick


def test_respawn_standing_without_drop_and_60_locked_ticks(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _run_to_control(state)
    state.player.y = pit_y(state)  # the pit rule
    state.tick(IDLE)
    e = state.entry
    # FIX-T: the fall plays the death first; the black-out (the respawn's fade) comes after it
    assert state.death_timer == 300 and e.fade != 64 and not state.rebuilds
    while state.death_timer:
        state.tick(IDLE)
    assert any(
        ev.startswith("life lost at tick ") and "respawn (89, 480)" in ev
        for ev in state.events
    )
    assert _feet(state) == (89.0, 480.0) and state.player.on_ground
    assert not state.player.jump_straight
    assert (e.timer, e.box_clip, e.box_visible, e.fade) == (-200, "ZWEI", True, 64)
    rebuilt = state.tick_count  # the next entry step is tick `rebuilt`
    locked = 0
    while e.respawn_control_tick < 0:
        state.tick(Input(right=True))
        locked += 1
        assert state.player.x + 6 == 89, "locked ticks must not move the hero"
    assert locked == 60 and e.respawn_control_tick == rebuilt + 60
    assert e.banner_ttl == 120
    state.tick(Input(right=True))
    assert state.player.x + 6 > 89  # first free tick
    assert _feet(state)[1] == 480


def test_snapshot_round_trip_mid_entry(tmp_path: Path) -> None:
    state = _state(tmp_path)
    for _ in range(150):
        state.tick(IDLE)
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    for _ in range(130):
        state.tick(IDLE)
    after = capture(state)
    restore(state, snap)
    assert state.tick_count == 150 and state.entry.timer == 90
    for _ in range(130):
        state.tick(IDLE)
    assert capture(state) == after


def test_old_snapshot_without_entry_loads(tmp_path: Path) -> None:
    state = new_game_state(load_level(_world(tmp_path)))
    data = capture(state).to_dict()
    data.pop("entry")
    snap = Snapshot.from_dict(data)
    assert snap.entry is None
    restore(state, snap)
    assert state.entry is None


def test_skip_equivalence(tmp_path: Path) -> None:
    witness = (
        [Input(right=True)] * 20 + [Input(right=True, jump=True)] * 25 + [IDLE] * 10
    )
    a = _state(tmp_path)
    n = fast_forward_entry(a)
    assert (
        a.tick_count == 0
        and a.entry.skipped_ticks == n
        and 258 <= n <= 275
        and n % 12 == 0
    )
    b = _state(tmp_path)
    for _ in range(n):
        b.tick(IDLE)
    for inp in witness:
        a.tick(inp)
        b.tick(inp)
        assert (a.player.x, a.player.y, a.player.vx, a.player.vy) == (
            b.player.x,
            b.player.y,
            b.player.vx,
            b.player.vy,
        )
        assert a.events == b.events
    assert a.tick_count + n == b.tick_count


def test_witness_object_form_and_legacy() -> None:
    ticks = parse_input_ticks(
        json.dumps({"mode": "skip-entry", "ticks": [["right"], []]})
    )
    assert len(ticks) == 2 and ticks[0].right
    assert parse_input_ticks('[["jump"]]')[0].jump
    script = parse_input_script(json.dumps({"mode": "entry", "ticks": [["left"]]}))
    assert script(0, None).left
    with pytest.raises(ValueError):
        parse_input_ticks(json.dumps({"mode": "bogus", "ticks": []}))
    with pytest.raises(ValueError):
        parse_input_ticks(json.dumps({"ticks": "x"}))


def _slice(tmp_path: Path, **kw):
    from lomax_modern.engine.run import run_slice

    return run_slice(tmp_path, world_path=_world(tmp_path), entry=True, **kw)[0]


def test_slice_report_lines(tmp_path: Path) -> None:
    text = _slice(tmp_path, max_ticks=300).format()
    control = int(text.split("entry: control at tick ")[1].split()[0])
    assert 258 <= control <= 263
    assert "entry hold 240 ticks + vy +4.0 drop modelled" in text
    skipped = _slice(tmp_path, max_ticks=5, skip_entry=True).format()
    assert (
        "entry: skipped (control at tick 0; the real entry gives control at tick "
        f"{control}, the skip runs "
    ) in skipped


def test_slice_witness_prefix_rules(tmp_path: Path) -> None:
    script = parse_input_script('[["right"]]')
    kw = {"script": script, "max_ticks": 1, "max_ticks_from_script": True}
    legacy = _slice(tmp_path, script_mode="legacy", **kw)
    assert legacy.ticks == 1 + 233
    assert (
        "witness: no mode field (legacy, skip-entry); prefixing 233 idle entry ticks"
        in (legacy.format())
    )
    n = (
        _slice(tmp_path, max_ticks=1, skip_entry=True)
        .entry.split("the skip runs ")[1]
        .split()[0]
    )
    exact = _slice(tmp_path, script_mode="skip-entry", **kw)
    assert (
        exact.ticks == 1 + int(n)
        and f"prefixing {n} idle entry ticks" in exact.format()
    )
    plain = _slice(tmp_path, script_mode="entry", **kw)
    assert plain.ticks == 1 and "mode entry; no prefix" in plain.format()
    unchanged = _slice(tmp_path, script_mode="legacy", skip_entry=True, **kw)
    assert unchanged.ticks == 1 and "witness:" not in unchanged.format()


@pytest.mark.realgame
def test_real_l1_control_tick() -> None:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR not set")
    root = Path(game)
    path = next(
        p for p in (root / "WORLDS").iterdir() if p.name.upper() == "VILLAGE.WLD"
    )
    state = new_game_state(load_level(path), entry=True)
    skipped = fast_forward_entry(state)
    assert 255 <= skipped <= 270
    assert state.entry.control_tick == 0
