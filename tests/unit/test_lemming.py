"""FL36: the freed lemming, the thumbs-up and the odd-x coin (docs/file-formats.md §2.23).

Synthetic levels and enemies only; every number is a known answer of §2.23.i or a direct
reading of §2.23.b/c.  The lemming is stepped with ``step_freed`` alone (the hero is not
ticked) except where a test says it drives real ticks.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entities import Henchlemming
from lomax_modern.engine.hits import FLASH_TICKS, FREED_BONUS_AT, kill_enemy
from lomax_modern.engine.hud import HUD_ELEMENTS, Hud, HudClip, HudSprite, load_hud
from lomax_modern.engine.lemming import (
    DEPTH_FRONT,
    LEMMING_SEED,
    POOL_SLOTS,
    FreedLemming,
    LemmingRng,
    step_freed,
)
from lomax_modern.engine.moneybag import COIN_DELAY_TICKS, Coin
from lomax_modern.engine.sound import SND_DIEXPLOS, SND_YIPPEE
from lomax_modern.engine.state import CameraRig, Snapshot, capture, restore
from lomax_modern.renderer import Framebuffer
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)
from tests.unit import test_hud
from tests.unit.test_attack_hits import _spin
from tests.unit.test_contact import START_FEET_Y, H, W, _enemy

FLOOR_ROW = 10
ONE = 1 << 16
IDLE = Input()


def _world(tmp_path: Path, cell_byte) -> Path:
    cells = [(0, cell_byte(row, col)) for row in range(H) for col in range(W)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in ("Start", "Henchlemming")], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload([(0, 64, START_FEET_Y + 40, 0, (1,), None)])),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _flat(row: int, _col: int) -> int:
    return 0xC0 if row == FLOOR_ROW else 0


def _state(tmp_path: Path, cell_byte=_flat):
    state = new_game_state(load_level(_world(tmp_path, cell_byte)))
    for _ in range(30):
        state.tick(IDLE)
        if state.player.on_ground:
            break
    assert state.player.on_ground
    state.tick_count = 0
    state.camera = CameraRig(cam_y_fp=16 << 16, speed_fp=0, cam_x=0)
    return state


def _floor(state, x: int) -> int:
    found = state.level.floor_probe(x, FLOOR_ROW * 16 + 16, 4)
    assert found is not None
    return found[0]


def _kill(state, x: int, hero_vx: float = 0.0, y: int | None = None) -> Henchlemming:
    """Defeat a parked Henchlemming at ``(x, floor)`` the way ``step_attack_hits`` does."""
    y = _floor(state, x) if y is None else y
    e = Henchlemming(len(state.entities.enemies), x, y, 0, x=x, y=y, spawned=True)
    state.entities.enemies.append(e)
    state.player.vx = hero_vx
    kill_enemy(state, e, "spin")
    return e


def _step(state, n: int = 1) -> None:
    for _ in range(n):
        step_freed(state)
        state.tick_count += 1


def _lemming(state) -> FreedLemming:
    assert len(state.freed) == 1
    return state.freed[0]


def _walk_to_ground(state) -> int:
    """Step until the lemming has landed; the number of updates that took."""
    for n in range(1, 80):
        _step(state)
        if not _lemming(state).airborne:
            return n
    raise AssertionError("never landed")


# --- spawn (§2.23.b) -----------------------------------------------------------------


def test_spawn_state_even_x_no_coin(tmp_path: Path) -> None:
    state = _state(tmp_path)
    floor = _floor(state, 100)
    state.sounds.clear()
    _kill(state, 100)
    lem = _lemming(state)
    assert (lem.x, lem.y) == (100, floor - 2)
    assert (lem.vx16, lem.vy16) == (0, -4 * ONE)
    assert (lem.clip, lem.one_shot, lem.mirrored, lem.depth_index) == (
        "CLA1",
        True,
        False,
        1,
    )
    assert (lem.squat, lem.airborne, lem.alive) == (7, True, True)
    assert state.freed_lemmings == 1 and state.flash_timer == FLASH_TICKS
    assert state.entities.coins == [] and state.coins == 0
    assert [s.id for s in state.sounds] == [SND_DIEXPLOS, SND_YIPPEE]
    assert state.hit_log[1:] == [
        "lemming: freed at tick 0 (henchlemming 0), counter 1, thumbs-up until tick 60",
        "lemming: no coin (even x)",
    ]


def test_odd_x_makes_a_real_coin_and_speeds_the_lemming(tmp_path: Path) -> None:
    state = _state(tmp_path)
    floor = _floor(state, 101)
    _kill(state, 101, hero_vx=-3.0)
    lem = _lemming(state)
    assert lem.mirrored and lem.vx16 == -2 * ONE  # -1.5 - 0.5
    (coin,) = state.entities.coins
    assert (coin.x, coin.y) == (101, floor - 16)
    assert coin.vx16 == -87381 and coin.vy16 == -6 * ONE  # C truncation of -262144 / 3
    assert coin.delay == COIN_DELAY_TICKS
    assert state.coins == 0  # the count moves on pickup only
    assert state.hit_log[-1] == f"lemming: coin at (101, {floor - 16})"


def test_hero_vx_rounds_toward_zero_not_down(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 100)
    state.freed.clear()
    state.player.vx = -3 / 65536
    e = Henchlemming(5, 100, _floor(state, 100), 0, x=100, y=_floor(state, 100))
    kill_enemy(state, e, "spin")
    assert _lemming(state).vx16 == -1  # C, not Python's -2


def test_positive_odd_x_lemming_speed(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 101, hero_vx=2.0)
    assert _lemming(state).vx16 == ONE + 0x8000  # 1.0 + 0.5
    assert state.entities.coins[0].vx16 == (2 * (ONE + 0x8000)) // 3


def test_walk_count_uses_the_own_stream_and_never_state_rand(tmp_path: Path) -> None:
    state = _state(tmp_path)

    class NoRand:
        def __getattr__(self, name):
            raise AssertionError("gameplay rand touched")

    state.rand = NoRand()
    state.lemming_fx.rng = SimpleNamespace(next=lambda: 0x1234)
    _kill(state, 100)
    assert _lemming(state).walk == 40 + (0x1234 & 63)
    assert LemmingRng(LEMMING_SEED).next() == LemmingRng(LEMMING_SEED).next()


# --- the per-tick update (§2.23.c) ------------------------------------------------------


def test_lands_on_the_32nd_update_with_walk_speed_then_squat_then_walk(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    floor = _floor(state, 100)
    _kill(state, 100)
    lem = _lemming(state)
    lem.walk = 1000
    assert _walk_to_ground(state) == 32
    assert (lem.y, lem.vy16, lem.vx16, lem.clip) == (floor, 0, 5 * ONE // 2, "CLA2")
    _step(state, 6)  # ground ticks 1-7 count the squat down; the walk starts on the 8th
    assert lem.clip == "CLA2" and lem.squat == 1
    _step(state)
    assert lem.clip == "CLA2" and lem.squat == 0
    _step(state)
    assert lem.clip == "CLA3"


def test_cla3_from_the_8th_ground_tick(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 100)
    lem = _lemming(state)
    lem.walk = 1000
    _walk_to_ground(state)
    for ground_tick in range(1, 9):
        _step(state)
        assert (lem.clip == "CLA3") == (ground_tick >= 8)


def test_walk_forced_to_40_goes_100_px_then_leaves_with_the_umbrella(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    _kill(state, 100)
    lem = _lemming(state)
    lem.walk = 40
    _walk_to_ground(state)
    x0 = lem.x16
    for _ in range(39):
        _step(state)
        assert not lem.airborne
    assert lem.x16 - x0 == 39 * 5 * ONE // 2
    _step(state)  # the 40th ground tick
    assert lem.x16 - x0 == 100 * ONE and lem.airborne and lem.walk == 0
    assert (lem.vy16, lem.vx16, lem.clip, lem.one_shot) == (
        -4 * ONE,
        5 * ONE // 4,
        "CLA1",
        True,
    )
    _step(state, 19)
    assert lem.clip == "CLA1" and lem.depth_index == 1
    _step(state)  # 20 ticks of the one-shot
    assert lem.clip == "CLA6" and lem.depth_index == DEPTH_FRONT
    _step(state)
    y = lem.y16
    for _ in range(5):
        _step(state)
        assert lem.y16 - y == 2 * ONE  # exactly 2.0 px/tick, no floor stops it
        y = lem.y16


def test_leave_facing_left_halves_the_speed_toward_zero(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 300, hero_vx=-1.0)
    lem = _lemming(state)
    assert lem.mirrored
    lem.walk = 3
    _walk_to_ground(state)
    assert lem.vx16 == -5 * ONE // 2
    _step(state, 3)
    assert lem.vx16 == -5 * ONE // 4 and lem.mirrored


def test_step_up_of_16_px_hops(tmp_path: Path) -> None:
    def cells(row: int, col: int) -> int:
        # A raised floor 16 px higher from column 10 on; the probe starts at row (y - 16) // 16,
        # so it sees no floor under the lemming there (the step is the "no floor" hop).
        if (row == FLOOR_ROW and col < 10) or (row == FLOOR_ROW - 1 and col >= 10):
            return 0xC0
        return 0

    state = _state(tmp_path, cells)
    _kill(state, 120)  # walks right into the step at x = 160
    lem = _lemming(state)
    lem.walk = 1000
    _walk_to_ground(state)
    for _ in range(40):
        _step(state)
        if lem.airborne:
            break
    assert lem.airborne and lem.vy16 == -3 * ONE and lem.clip == "CLA5"
    _walk_to_ground(state)  # lands on the upper floor and its speed is reset
    assert abs(lem.vx16) == 5 * ONE // 2 and lem.y == FLOOR_ROW * 16


def test_walking_off_a_ledge_hops(tmp_path: Path) -> None:
    def cells(row: int, col: int) -> int:
        return 0xC0 if row == FLOOR_ROW and col < 10 else 0

    state = _state(tmp_path, cells)
    _kill(state, 100)
    lem = _lemming(state)
    lem.walk = 1000
    _walk_to_ground(state)
    for _ in range(40):
        _step(state)
        if lem.airborne:
            break
    assert lem.airborne and lem.vy16 == -3 * ONE and lem.clip == "CLA5"
    assert lem.x >= 160


def test_walk_count_is_decremented_per_ground_tick_only(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 100)
    lem = _lemming(state)
    lem.walk = 50
    _walk_to_ground(state)
    assert lem.walk == 50
    _step(state, 5)
    assert lem.walk == 45


# --- release --------------------------------------------------------------------------------


def test_released_outside_the_class_1_window(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 100)
    cam = state.camera
    cam.cam_x = 100 + 161  # the lemming is 161 px left of the view -> outside x - 160
    _step(state)
    assert state.freed == []
    assert state.hit_log[-1] == "lemming: left at tick 0"


def test_stays_inside_the_window(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 100)
    state.camera.cam_x = 100 + 160
    _step(state)
    assert len(state.freed) == 1


# --- the shared pool --------------------------------------------------------------------------


def test_full_pool_drops_lemming_sounds_and_coin_but_not_counter_or_flash(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    state.entities.coins.extend(Coin(0, 0, 0, 0) for _ in range(POOL_SLOTS - 1))
    state.freed.append(FreedLemming(0, 0, 0, 0))
    state.sounds.clear()
    _kill(state, 101)
    assert len(state.freed) == 1 and len(state.entities.coins) == POOL_SLOTS - 1
    assert state.sounds == []
    assert state.freed_lemmings == 1 and state.flash_timer == FLASH_TICKS
    assert state.hit_log[-1].startswith("kill at tick 0")


# --- counter, bonus flag -----------------------------------------------------------------------


def test_fifty_kills_wrap_the_counter_and_latch_the_bonus_flag(tmp_path: Path) -> None:
    state = _state(tmp_path)
    for i in range(FREED_BONUS_AT):
        assert not state.bonus_flag
        _kill(state, 100 + 2 * i)
        state.freed.clear()
    assert (state.freed_lemmings, state.bonus_flag) == (0, True)
    _kill(state, 300)
    assert (state.freed_lemmings, state.bonus_flag) == (1, True)


# --- HUD (§2.23.f) -------------------------------------------------------------------------


def _drei_part():
    return next(p for el in HUD_ELEMENTS for p in el.parts if p.clip == "Display.DREI")


def _kill_by_spin(state, x: int = 64):
    # The hero's feet stand on the floor line; the spin box reaches the enemy placed at the
    # row's top (the convention of test_attack_hits).
    e = _enemy(state, x, FLOOR_ROW * 16)
    _spin(state)
    state.tick(IDLE)
    return e


def test_thumbs_up_for_the_kill_tick_and_59_more(tmp_path: Path) -> None:
    state = _state(tmp_path)
    part = _drei_part()
    assert part.pose_of(state) == 0
    _kill_by_spin(state)
    kill_tick = state.tick_count - 1
    assert state.freed_lemmings == 1
    seen = []
    for _ in range(61):
        seen.append(part.pose_of(state))  # as drawn after tick kill_tick + n
        state.tick(IDLE)
    assert seen[:60] == [1] * 60  # K .. K + 59
    assert seen[60] == 0  # K + 60
    assert kill_tick == 0


def test_second_kill_restarts_the_thumbs_up(tmp_path: Path) -> None:
    state = _state(tmp_path)
    part = _drei_part()
    _kill_by_spin(state)
    for _ in range(30):
        state.tick(IDLE)
    _kill_by_spin(state, 66)  # at K + 30
    poses = []
    for _ in range(61):
        poses.append(part.pose_of(state))
        state.tick(IDLE)
    assert poses[:60] == [1] * 60 and poses[60] == 0  # until K + 30 + 59 = K + 89


def test_hud_draws_keyframe_1_and_live_digits(tmp_path: Path) -> None:
    main = test_hud._write_main(tmp_path)
    hud = load_hud(main)
    clips = dict(hud.clips)
    base = clips["Display.DREI"].poses[0][0]
    other = HudSprite(0, 0, 1, 1, (99,))
    clips["Display.DREI"] = HudClip("Display", "DREI", ((base,), (other,)))
    hud = Hud(clips)
    state = new_game_state(test_hud._level(tmp_path))
    fb = Framebuffer(320, 240, fill=0)
    hud.draw(fb, state, test_hud._Pal())
    assert (
        test_hud._px(fb, 130, 51) == 0x1000 + test_hud.DREI_B
        and test_hud._px(fb, 138, 41) == 0x1000 + 1
    )
    state.freed_lemmings, state.flash_timer = 7, 5
    fb = Framebuffer(320, 240, fill=0)
    hud.draw(fb, state, test_hud._Pal())
    assert test_hud._px(fb, 130, 51) == 0x1000 + 99
    assert test_hud._px(fb, 138, 41) == 0x1000 + test_hud.KLEI_BASE + 7  # units digit 7
    state.freed_lemmings = 123  # shown mod 100
    assert HUD_ELEMENTS[1].value(state) % 100 == 23


def test_the_flash_mutation_guard(tmp_path: Path) -> None:
    """60, not 59: the pose is 1 on K + 59 and the timer is exactly 60 after the kill tick."""
    state = _state(tmp_path)
    _kill_by_spin(state)
    assert state.flash_timer == 60
    for _ in range(59):
        state.tick(IDLE)
    assert state.flash_timer == 1 and _drei_part().pose_of(state) == 1
    state.tick(IDLE)
    assert _drei_part().pose_of(state) == 0


# --- snapshot -----------------------------------------------------------------------------------


def test_snapshot_round_trip_mid_walk_gives_the_same_position(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 101, hero_vx=1.0)
    _step(state, 45)
    lem = _lemming(state)
    assert not lem.airborne and lem.clip in {"CLA2", "CLA3"}
    snap = capture(state)
    assert Snapshot.from_dict(json.loads(json.dumps(snap.to_dict()))) == snap
    assert snap.freed and snap.lemming_fx["blocks"]

    (tmp_path / "x").mkdir()
    other = _state(tmp_path / "x")
    restore(other, Snapshot.from_dict(json.loads(json.dumps(snap.to_dict()))))
    assert (
        capture(other).freed == snap.freed
        and capture(other).lemming_fx == snap.lemming_fx
    )
    _step(state, 10)
    _step(other, 10)
    assert dataclasses.astuple(_lemming(other)) == dataclasses.astuple(_lemming(state))
    assert other.lemming_fx.rng.state == state.lemming_fx.rng.state
    assert capture(other).lemming_fx == capture(state).lemming_fx


def test_old_snapshot_dicts_load_without_the_freed_fields(tmp_path: Path) -> None:
    data = capture(_state(tmp_path)).to_dict()
    del data["freed"], data["lemming_fx"]
    snap = Snapshot.from_dict(data)
    assert snap.freed == () and snap.lemming_fx == {}
    fresh = _state(tmp_path)
    fresh.freed.append(FreedLemming(1, 2, 3, 4))
    restore(fresh, snap)
    assert fresh.freed == [] and fresh.lemming_fx.rng.state == LEMMING_SEED


# --- corpse and sparkles (§2.23.e) --------------------------------------------------------------


def test_corpse_and_145_draws(tmp_path: Path) -> None:
    state = _state(tmp_path)
    calls = []
    real = state.lemming_fx.rng

    def counting() -> int:
        calls.append(1)
        return real.next()

    state.lemming_fx.rng = SimpleNamespace(next=counting, state=real.state)
    floor = _floor(state, 100)
    _kill(state, 100)
    assert (
        len(calls) == 1 + 2 * 16 * 4 + 16
    )  # walk count, 32 particles x 4, 16 counters
    fx = state.lemming_fx
    assert [(c.x, c.y) for c in fx.corpses] == [(100, floor - 10)]
    assert len(fx.blocks) == 2 and all(len(b.parts) == 16 for b in fx.blocks)
    for b in fx.blocks:
        for x16, y16, vx16, vy16, counter in b.parts:
            assert 88 <= x16 >> 16 <= 103 and floor - 15 <= y16 >> 16 <= floor
            assert -8 * 0x3000 <= vx16 <= 7 * 0x3000
            assert -(51 * 0x1800) <= vy16 <= -(20 * 0x1800) and 0 <= counter < 16
    assert [p[4] for p in fx.blocks[0].parts] == [p[4] for p in fx.blocks[1].parts]
    _step(state, 14)
    assert fx.corpses == []  # PLOP wraps on its 14th advance


def test_sparkles_fall_and_are_released_off_screen(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _kill(state, 100)
    fx = state.lemming_fx
    y0 = fx.blocks[0].parts[0][1]
    _step(state)
    assert fx.blocks[0].parts[0][3] > -(51 * 0x1800) and fx.blocks[0].parts[0][1] != y0
    state.camera.cam_x = 5000  # nothing of the burst is in view any more
    state.freed.clear()
    _step(state)
    assert fx.blocks == []


def test_sparkle_blocks_use_their_own_stream_and_never_state_rand(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)

    class NoRand:
        def __getattr__(self, name):
            raise AssertionError("gameplay rand touched")

    state.rand = NoRand()
    _kill(state, 100)
    _step(state, 3)
    assert state.lemming_fx.rng.state != LEMMING_SEED


# --- slice report -------------------------------------------------------------------------------


def test_slice_report_has_the_lemming_lines(tmp_path: Path) -> None:
    from lomax_modern.engine import run_slice
    from tests.unit.test_attack_hits import FLOOR_Y, HENC, _e
    from tests.unit.test_attack_hits import _world as attack_world

    world = attack_world(tmp_path, [_e(HENC, 100, FLOOR_Y)])

    def script(tick: int, state) -> Input:
        return Input(throw=(tick == 3))

    report, _frame = run_slice(
        tmp_path, world_path=world, max_ticks=140, script=script, start_helmet=True
    )
    text = report.format()
    assert "kill at tick " in text and "henchlemming 0 by helmet, effect" in text
    assert (
        "lemming: freed at tick " in text
        and ", counter 1, thumbs-up until tick " in text
    )
    assert "lemming: no coin (even x)" in text or "lemming: coin at (" in text


# --- drawing ---------------------------------------------------------------------------------------


def test_draw_depth_pose_and_mirror(tmp_path: Path) -> None:
    from lomax_modern.engine.lemming import DEPTH_BEHIND, draw_lemmings
    from lomax_modern.engine.level import SpriteClip

    def pose(*values: int):
        # one 2x1 layer at (-1, -1): pixel values given left to right
        return ((HudSprite(-1, -1, 2, 1, tuple(values)),),)

    cla = SpriteClip(64, (*pose(1, 2), *pose(3, 4)), 0)
    state = _state(tmp_path)
    state.level = dataclasses.replace(state.level, lemming_clips={"Classic.CLA3": cla})
    lem = FreedLemming(10 << 16, 10 << 16, 0, 0, airborne=False, clip="CLA3", pos=256)
    state.freed.append(lem)

    class Pal:
        @staticmethod
        def word(i: int) -> int:
            return 0x100 + i

    def draw(depth: int) -> Framebuffer:
        fb = Framebuffer(32, 32, fill=0)
        draw_lemmings(fb, state, lambda _slot: Pal, 0, 0, depth)
        return fb

    fb = draw(DEPTH_BEHIND)
    assert (fb.pixels[9 * 32 + 9], fb.pixels[9 * 32 + 10]) == (
        0x103,
        0x104,
    )  # pose = pos >> 8
    assert all(
        v == 0 for v in draw(DEPTH_FRONT).pixels
    )  # depth 3 draws after the hero only
    lem.mirrored = True  # dx' = 1 - w - dx = 0, columns reversed
    fb = draw(DEPTH_BEHIND)
    assert (fb.pixels[9 * 32 + 10], fb.pixels[9 * 32 + 11]) == (0x104, 0x103)
    lem.depth_index = DEPTH_FRONT
    assert any(draw(DEPTH_FRONT).pixels) and not any(draw(DEPTH_BEHIND).pixels)
