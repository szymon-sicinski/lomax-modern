"""FL31: the sound table, the request rule, the event queue and the slice lines (§2.21).

Names and ids only; no sample data.  Expected numbers are worked from the spec's table and
rules (§2.21.a/c/e), not read back from the code under test.  Synthetic levels only.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

from lomax_modern.cli import main
from lomax_modern.engine import Input
from lomax_modern.engine.moneybag import Coin, step_moneybags
from lomax_modern.engine.sound import (
    SOUND_TABLE,
    SoundEvent,
    sound_file,
    sound_volume_pan,
)
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.unit import test_contact as tc
from tests.unit import test_entry as te
from tests.unit import test_helmet as th
from tests.unit import test_jumppad as tj
from tests.unit import test_moneybag as tm
from tests.unit import test_solve as ts
from tests.unit.test_spin import _air

IDLE = Input()
JUMP = Input(jump=True)
#: Ids the engine must never request: footsteps, a rope grab (§2.21.e).  A level end has no
#: effect and no jingle (the Exit requests nothing; corrected by S0-02, §2.38).
NEVER = {0x10, 0x29, 0x38, 0x0E, 0x00, 0x0F, 0x23, 0x24, 0x28}


def _ids(state) -> list[tuple[int, int]]:
    return [(s.tick, s.id) for s in state.sounds]


# --- §2.21.a the table ---------------------------------------------------------------------------


def test_table_has_99_rows_67_stems_32_aliases() -> None:
    assert len(SOUND_TABLE) == 99
    assert [r.id for r in SOUND_TABLE] == list(range(99))
    named = [r for r in SOUND_TABLE if r.alias is None]
    assert len(named) == 67 and len({r.stem for r in named}) == 67
    assert sum(r.alias is not None for r in SOUND_TABLE) == 32


def test_table_rows_aliases_and_loops() -> None:
    for i in (0x0F, 0x23, 0x24, 0x28):  # aliases of record 0 at 200/256
        r = SOUND_TABLE[i]
        assert (r.alias, r.stem, r.volume, r.rate) == (0, "BOUNCE1", 200, 256)
    assert {r.id for r in SOUND_TABLE if r.loop} == {0x13, 0x42}
    assert SOUND_TABLE[0x13][1:5] == ("HELMSPN2", 60, 200, True)
    assert SOUND_TABLE[0x2B][1:4] == ("SPIN02", 120, 200)
    assert SOUND_TABLE[0x0C][1:4] == ("FALL1", 80, 256)
    assert SOUND_TABLE[0x4B][1:] == ("EXPLOS2", 255, 80, False, 0x0B)
    assert SOUND_TABLE[0x62][1:] == ("MTLBNCE2", 200, 132, False, 0x1E)
    assert sound_file(0x4A) == "POTBNCE2" and sound_file(0x16) == "HUP"
    assert sound_file(0x03) == "1UP"


# --- §2.21.c the request rule --------------------------------------------------------------------

CENTRE = (160, 120)  # screen centre with scroll (0, 0): dx = dy = 0


def test_unpositioned_and_alias_rate() -> None:
    assert sound_volume_pan(0x16, None) == (200, 15, 256)
    assert sound_volume_pan(0x4A, None) == (200, 15, 300)
    # unpositioned skips the depth gate entirely
    assert sound_volume_pan(0x16, None, plane_depth=16) == (200, 15, 256)


@pytest.mark.parametrize(
    "depth, expected",
    [(76, None), (77, (200 * 77 // 144, 15, 256)), (144, (200, 15, 256)),
     (176, (200, 15, 256)), (177, None)],
)  # fmt: skip
def test_plane_depth_gate_and_scale(depth, expected) -> None:
    assert sound_volume_pan(0x16, CENTRE, plane_depth=depth) == expected


def test_dx_falloff_and_pan_side() -> None:
    hero_x = 160
    assert sound_volume_pan(0x16, (160 + 96, 120), hero_x=hero_x) == (
        200,
        15,
        256,
    )  # dx 12
    # dx 13: k 1, 200 * 14 // 15 = 186; hero left of the entity -> pan 16
    assert sound_volume_pan(0x16, (160 + 104, 120), hero_x=hero_x) == (186, 16, 256)
    assert sound_volume_pan(0x16, (160 - 104, 120), hero_x=hero_x) == (186, 14, 256)
    assert (
        sound_volume_pan(0x16, (160 + 216, 120), hero_x=hero_x) is None
    )  # dx 27: k 15
    # the scroll moves the centre
    assert sound_volume_pan(0x16, (1160 + 104, 520), scroll=(1000, 400), hero_x=0) == (
        186, 16, 256,
    )  # fmt: skip


@pytest.mark.parametrize(
    "dy, expected",
    [(12, 200), (13, 180), (21, 20), (22, None), (23, None)],
)
def test_dy_falloff(dy, expected) -> None:
    got = sound_volume_pan(0x16, (160, 120 + dy * 8))
    assert (got[0] if got else None) == expected


def test_combined_order_dx_then_depth_then_dy() -> None:
    # 200 -> dx 13: 186 -> depth 77: 186*77//144 = 99 -> dy 13: 99*9//10 = 89
    assert sound_volume_pan(0x16, (264, 224), plane_depth=77, hero_x=0) == (89, 16, 256)


def test_ohno_gets_its_volume_back_but_keeps_the_pan() -> None:
    assert sound_volume_pan(0x20, (264, 224), plane_depth=77, hero_x=0) == (
        200,
        16,
        256,
    )
    assert sound_volume_pan(0x20, (160 + 216, 120), hero_x=0) == (200, 30, 256)
    assert (
        sound_volume_pan(0x20, CENTRE, plane_depth=76) is None
    )  # step 3 still drops it


@pytest.mark.parametrize(
    "fade, volume", [(32, 100), (-32, 100), (16, 150), (-16, 50), (0, 200), (64, None)]
)
def test_transition_fade(fade, volume) -> None:
    got = sound_volume_pan(0x16, None, fade=fade)
    assert (got[0] if got else None) == volume


def test_master_volume_and_the_floor_of_10() -> None:
    assert sound_volume_pan(0x13, None) == (60, 15, 200)  # default master 100
    assert sound_volume_pan(0x13, None, master=17) == (10, 15, 200)  # 60*17//100 = 10
    assert sound_volume_pan(0x13, None, master=16) is None  # 9 < 10
    assert sound_volume_pan(0x16, None, master=0) is None


def test_event_line_and_loop_suffixes() -> None:
    assert SoundEvent(5, 0x4A, 1, 2, 0).line() == "sound: tick 5 id 0x4A POTBNCE2"
    start = SoundEvent(7, 0x13, 0, 0, 0, "helmet", "start_loop")
    stop = SoundEvent(9, 0x13, 0, 0, 0, "helmet", "stop_loop")
    assert start.line() == "sound: tick 7 id 0x13 HELMSPN2 loop-start"
    assert stop.line() == "sound: tick 9 id 0x13 HELMSPN2 loop-stop"


# --- §2.21.g.3 the queue and the lock ------------------------------------------------------------


def test_emit_lock_semantics(tmp_path: Path) -> None:
    state = tc._state(tmp_path)
    state.sounds.clear()
    assert state.emit_sound(0x05, (10, 20), 10) is True
    assert state.sound_locks == {0x05: 10}
    assert state.emit_sound(0x05, (10, 20), 10) is False  # refused while armed
    assert state.emit_sound(0x05, None) is True  # lock 0 (0x40D5F0) ignores the counter
    ev = state.sounds[0]
    assert (ev.id, ev.x, ev.y, ev.plane, ev.action) == (0x05, 10, 20, 0, "play")
    assert (state.sounds[1].x, state.sounds[1].plane) == (None, None)
    for _ in range(9):
        state.tick(IDLE)
    assert state.sound_locks == {0x05: 1}
    assert state.emit_sound(0x05, (0, 0), 10) is False
    state.tick(IDLE)
    assert state.sound_locks == {}  # 10 ticks later the id is free again
    assert state.emit_sound(0x05, (0, 0), 10) is True


def test_sound_locks_are_snapshot_state_sounds_are_not(tmp_path: Path) -> None:
    state = tc._state(tmp_path)
    base = capture(state)
    state.sounds.append(SoundEvent(0, 0x16, 0, 0, 0))
    assert capture(state) == base  # the queue is output, not state
    state.sound_locks[0x2B] = 12
    snap = capture(state)
    assert snap != base and snap.sound_locks == ((0x2B, 12),)
    assert Snapshot.from_dict(json.loads(json.dumps(snap.to_dict()))) == snap
    state.sound_locks.clear()
    restore(state, snap)
    assert state.sound_locks == {0x2B: 12}
    assert Snapshot.from_dict({**base.to_dict(), "sound_locks": []}) == base


# --- §2.21.e emit sites --------------------------------------------------------------------------


def test_jump_on_flat_floor_is_hup_then_fall1(tmp_path: Path) -> None:
    state = tc._state(tmp_path)
    for _ in range(30):
        state.tick(IDLE)
    assert state.player.on_ground
    state.sounds.clear()
    launch = state.tick_count
    state.tick(JUMP)
    assert _ids(state) == [(launch, 0x16)]
    while not state.player.on_ground:
        state.tick(IDLE)
        assert state.tick_count < launch + 200
    assert _ids(state) == [(launch, 0x16), (state.tick_count - 1, 0x0C)]


def test_spin_requests_spin02_at_most_every_30_ticks(tmp_path: Path) -> None:
    state = _air(tmp_path)
    state.sounds.clear()
    start = state.tick_count
    spinning = 0
    for t in range(64):
        state.tick(JUMP if t % 2 == 0 else IDLE)  # fresh edges keep it spinning
        spinning += state.player.spin_active
    assert spinning >= 60
    ticks = [s.tick for s in state.sounds if s.id == 0x2B]
    assert len(ticks) >= 2
    assert all(b - a >= 30 for a, b in itertools.pairwise(ticks))
    # the first request is the first tick the SPIN position is above 0x200: 5 ticks of 128
    assert ticks[0] == start + 5


def test_coin_bounce_pickup_and_the_10_tick_lock(tmp_path: Path) -> None:
    state = tm._state(tmp_path)
    state.entities.moneybags = []
    state.entities.coins = [Coin(200 << 16, 10 << 16, 0, 0)]
    state.sounds.clear()
    for _ in range(140):  # no pickup (the hero is dead): the coin bounces
        step_moneybags(state)
        state.tick_count += 1
    assert {s.id for s in state.sounds} == {0x04}
    assert (state.sounds[0].x, state.sounds[0].y) == (200, tm.SURFACE)
    state.sounds.clear()
    state.death_timer = 0
    state.entities.coins = [Coin(300 << 16, 100 << 16, 0, 0, delay=0)]
    tm._hero(state, 300, 100)
    step_moneybags(state)
    assert _ids(state) == [(state.tick_count, 0x05)] and state.coins == 1
    for _ in range(5):  # 5 ticks later: picked up, counted, but no sound (lock 10)
        state.tick_count += 1
        state._tick_sound_locks()
    state.entities.coins = [Coin(300 << 16, 100 << 16, 0, 0, delay=0)]
    tm._hero(state, 300, 100)
    step_moneybags(state)
    assert state.coins == 2 and [s.id for s in state.sounds] == [0x05]


def test_moneybag_landing_requests_the_0x4a_alias(tmp_path: Path) -> None:
    state = tm._state(tmp_path)
    tm._hit_by_spin(state, 88, 150)
    state.death_timer = 1
    state.sounds.clear()
    bag = state.entities.moneybags[0]
    for _ in range(200):
        step_moneybags(state)
        state.tick_count += 1
        if bag.landings:
            break
    assert bag.landings
    assert [(s.tick, s.id) for s in state.sounds if s.id == 0x4A] == [
        (bag.landings[0], 0x4A)
    ]


def test_jumppad_touch_then_launch(tmp_path: Path) -> None:
    state = tj._state(tmp_path)
    tj._place(state, tj.PAD_X, tj._surface(0))
    state.sounds.clear()
    state.tick(IDLE)  # the touch tick 0
    tj._run_to_launch(state)
    pad = state.entities.jumppads[0]
    pad_ids = [(s.tick, s.id) for s in state.sounds if s.id in (0x3F, 0x35)]
    assert pad_ids == [(0, 0x3F), (pad.launch_tick, 0x35)] and pad.launch_tick == 10
    assert state.sound_locks.get(0x35) == 39  # lock 40, one tick counted down


def test_helmet_throw_and_catch(tmp_path: Path) -> None:
    state = th._armed(tmp_path)
    for _ in range(15):
        state.tick(IDLE)
    state.sounds.clear()
    spawn = th._spawn_tick(state)
    while state.helmet_flying:
        state.tick(IDLE)
        assert state.tick_count < spawn + 200
    caught = state.tick_count - 1
    got = [
        (s.tick, s.id, s.action, s.key)
        for s in state.sounds
        if s.id in (0x13, 0x30, 0x37)
    ]
    assert got == [
        (spawn, 0x13, "start_loop", "helmet"),
        (spawn, 0x30, "play", None),
        (caught, 0x13, "stop_loop", "helmet"),
        (caught, 0x37, "play", None),
    ]


def test_henchlemming_stomp_requests_bounce3(tmp_path: Path) -> None:
    state, _e = tc._stomp_setup(tmp_path, feet_y=141, vy=1.0)
    state.sounds.clear()
    tc.step_contact(state)
    assert [s.id for s in state.sounds] == [0x02]


def test_hurt_with_and_without_the_helmet(tmp_path: Path) -> None:
    state = tc._state(tmp_path)
    e = tc._enemy(state, 70)
    tc._hero(state, 64, tc.FLOOR_Y, ground=True)
    state.helmet = True
    state.sounds.clear()
    tc.step_contact(state)
    assert [s.id for s in state.sounds] == [0x22]
    (tmp_path / "b").mkdir()
    state = tc._state(tmp_path / "b")
    e = tc._enemy(state, 70)
    tc._hero(state, 64, tc.FLOOR_Y, ground=True)
    state.sounds.clear()
    tc.step_contact(state)
    assert [(s.id, s.x, s.y) for s in state.sounds] == [
        (0x20, e.x, e.y)
    ]  # E = the toucher
    for _ in range(60):
        state.tick(IDLE)
    assert [s.id for s in state.sounds].count(0x43) == 1  # the death burst at timer 250


def test_henchlemming_take_off_and_landing(tmp_path: Path) -> None:
    state = tc._state(tmp_path)
    e = tc._enemy(state, 200)
    e.rest = 1  # unparked: the next ground count ends in a take-off
    tc._hero(state, 40, tc.FLOOR_Y, ground=True)
    state.sounds.clear()
    for _ in range(120):
        state.tick(IDLE)
    got = [(s.id, s.y) for s in state.sounds if s.id in (0x19, 0x0D)]
    assert e.hops >= 1 and [i for i, _y in got[:2]] == [0x19, 0x0D]
    assert got[0][1] == tc.FLOOR_Y  # self: the enemy's position at the take-off


def test_entry_puff_release_and_landing(tmp_path: Path) -> None:
    state = te._state(tmp_path)
    control = te._run_to_control(state)
    got = [(s.tick, s.id) for s in state.sounds if s.id in (0x2F, 0x45, 0x1A)]
    # the 120th update (tick 119), the 240th (tick 239), the landing tick
    assert got == [(119, 0x2F), (239, 0x45), (control - 1, 0x1A)]
    # the hero's own touchdown is one tick earlier: the entry update runs before the hero's
    assert (control - 2, 0x0C) in _ids(state)


def test_long_scripted_run_has_no_footsteps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = ts._game(tmp_path, [ts.START_ENTRY, ts.EXIT_ENTRY])
    script = tmp_path / "walk.json"
    steps = ([["right"]] * 40 + [["right", "jump"]] * 3) * 30
    script.write_text(json.dumps(steps))
    assert main(["slice", str(game), "--world", "TEST", "--input", str(script)]) == 0
    text = capsys.readouterr().out
    lines = [ln for ln in text.splitlines() if ln.startswith("sound: ")]
    ids = [int(ln.split(" id ")[1].split()[0], 16) for ln in lines]
    ticks = [int(ln.split()[2]) for ln in lines]
    assert ticks == sorted(ticks)
    assert "sound: tick 119 id 0x2F TDOREXPL" in lines
    assert "sound: tick 239 id 0x45 TDOROPEN" in lines
    assert 0x16 in ids and 0x0C in ids
    assert not NEVER & set(ids)
    # the slice lines come last, after the existing report
    assert text.rstrip().splitlines()[-1].startswith("sound: ")
