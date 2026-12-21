"""S0-10b: ``Water`` (docs/file-formats.md §2.41).  Synthetic fixtures only; no weapon needed.

The constants are the known answers of §2.41.e/f (surface S = 669).
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entities import (
    BREATH_MAX,
    GRAVITY,
    JUMP_HOLD_RELEASED,
    MAX_FALL,
)
from lomax_modern.engine.moneybag import Coin
from lomax_modern.engine.state import capture, restore
from lomax_modern.engine.water import (
    RULES_LINE,
    back_scroll,
    columns,
    entity_rule,
    new_water,
    step_water,
    stipple,
    water_report,
)
from tests.fixtures.water import SURFACE, water_state, water_world

S = SURFACE
ONE = 65536


def fp(v: float) -> int:
    return int(v * ONE)


# --- level build ------------------------------------------------------------------------------


def test_new_water_is_the_placement_y_minus_20(tmp_path: Path) -> None:
    level = load_level(water_world(tmp_path))
    water = new_water(level)
    assert water is not None and (water.x, water.y, water.blend) == (125, 669, 0x8A)
    assert (water.ticks, water.cooldown) == (0, 0)


def test_no_water_placement_or_no_build_flag_means_no_water(tmp_path: Path) -> None:
    assert new_water(load_level(water_world(tmp_path, with_water=False))) is None
    assert new_water(load_level(water_world(tmp_path, flags=0))) is None
    state = new_game_state(load_level(water_world(tmp_path, with_water=False)))
    assert state.entities.water is None and water_report(state) == ""


# --- the entity loop (§2.41.e) ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("y", "vy", "want"),
    [
        (669, 1.0, "splash"),
        (669, 0.5, None),
        (668, 2.0, "splash"),
        (685, -1.0, "splash"),
        (686, -1.0, None),
        (702, 1.0, "sink"),
        (702, 0.5, "sink"),  # vx := 0 (vy is already 0.5)
        (701, 0.5, None),
        (700, 0.25, None),
    ],
)
def test_entity_rule_known_answers(y: int, vy: float, want: str | None) -> None:
    splash, sink = entity_rule(S, y << 16, fp(vy))
    assert ("splash" if splash else "sink" if sink else None) == want


def test_a_coin_crossing_the_surface_splashes_and_sinks(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=300.0)
    water = state.entities.water
    state.entities.coins.append(
        Coin(x16=500 << 16, y16=702 << 16, vx16=fp(1.5), vy16=fp(1.0))
    )
    step_water(state, Input())
    coin = state.entities.coins[0]
    assert (coin.vx16, coin.vy16) == (0, fp(0.5))
    state.entities.coins[0] = Coin(x16=500 << 16, y16=669 << 16, vx16=0, vy16=fp(1.0))
    step_water(state, Input())
    assert water.n_splashes == 1
    sp = water.splashes[0]
    assert (sp.x, sp.y, sp.age) == (500, S + 5, 0)  # SPL2 + SPLA at (e.x, S + 5)


# --- the hero part (§2.41.f) ------------------------------------------------------------------


def hero(
    tmp_path: Path, feet: float, vy: float, *, cd: int = 0, jump: bool = False, **set_
):
    state = water_state(tmp_path, feet=feet, vy=vy)
    water = state.entities.water
    water.cooldown = cd
    for key, value in set_.items():
        if key == "death":
            state.death_timer = value
        elif key == "hurt":
            state.hurt_timer = value
        else:
            setattr(state.player, key, value)
    out = step_water(state, Input(jump=jump, left=True))
    return state, water, out


@pytest.mark.parametrize(
    ("feet", "vy", "splashes", "cd"),
    [
        (665, 3.0, 0, 0),
        (666, 3.0, 1, 30),  # block 1
        (669, 0.0, 1, 30),
        (670, 3.0, 0, 0),
        (684, 3.0, 1, 30),  # block 2
        (686, 3.0, 0, 0),
        (685, -4.0, 1, 30),  # block 3
        (691, -4.0, 0, 0),
    ],
)
def test_hero_splash_blocks(
    tmp_path: Path, feet: float, vy: float, splashes: int, cd: int
) -> None:
    _, water, _ = hero(tmp_path, feet, vy)
    assert (water.n_splashes, water.cooldown) == (splashes, cd)


def test_block_3_sets_breath_zero_whether_or_not_it_splashed(tmp_path: Path) -> None:
    state, water, _ = hero(tmp_path, 685, -4.0)
    assert state.player.breath == 0
    state, water, _ = hero(
        tmp_path, 685, -4.0, cd=20
    )  # cooled down: no splash, still 0
    assert (water.n_splashes, state.player.breath) == (0, 0)
    state, _, _ = hero(tmp_path, 691, -4.0)
    assert state.player.breath == BREATH_MAX


def test_cooldown_blocks_the_splash_and_counts_down(tmp_path: Path) -> None:
    _, water, _ = hero(tmp_path, 666, 3.0, cd=5)
    assert (water.n_splashes, water.cooldown) == (0, 4)


def test_terminal_speed(tmp_path: Path) -> None:
    state, _, _ = hero(tmp_path, 689, 5.0)
    assert state.player.vy == 3.0
    state, _, _ = hero(tmp_path, 600, 5.0)  # far above: not slowed (S + 24 < P fails)
    assert state.player.vy == 5.0


@pytest.mark.parametrize(
    ("feet", "vy", "captured", "kw"),
    [
        (700, 0.0, False, {}),
        (701, 0.0, True, {}),
        (701, -1 / 65536, False, {}),
        (702, 3.0, True, {}),
        (701, 0.0, False, {"death": 300}),
    ],
)
def test_capture_edges(tmp_path: Path, feet, vy, captured, kw) -> None:
    state, _, _ = hero(tmp_path, feet, vy, **kw)
    assert state.player.in_water is captured


def test_capture_state(tmp_path: Path) -> None:
    state, water, out = hero(tmp_path, 701, 0.0, vx=2.0, jump_hold=0x9000)
    p = state.player
    assert (p.in_water, p.breath, p.vx, p.vy, p.jump_hold) == (
        True,
        119,
        0.0,
        0.0,
        JUMP_HOLD_RELEASED,
    )
    assert out == Input()  # 0x52C52C := 1: the hero's input is zeroed this tick
    assert water.capture_tick == 0


def test_capture_clamps_y_to_s_plus_32(tmp_path: Path) -> None:
    state, _, _ = hero(tmp_path, 702.5, 3.0)
    assert state.player.y + state.player.height == 701.0 and state.player.vy == 0.0


def test_capture_negates_the_hurt_timer(tmp_path: Path) -> None:
    state, _, _ = hero(tmp_path, 701, 0.0, hurt=180)
    assert state.hurt_timer == -180
    state, _, _ = hero(tmp_path, 701, 0.0, hurt=-40)  # already negative: kept
    assert state.hurt_timer == -40


def test_jump_out(tmp_path: Path) -> None:
    state, water, out = hero(tmp_path, 701, 0.0, jump=True)
    p = state.player
    assert (p.vy, p.jump_hold, p.breath, p.in_water, p.jump_straight, p.on_ground) == (
        -4.0,
        0xB000,
        0,
        False,
        True,
        False,
    )
    assert p.jump_lockout == 11 and out == Input(jump=True, left=True)
    assert water.jump_out_tick == 0


def test_jump_held_with_the_lock_set_is_a_plain_capture(tmp_path: Path) -> None:
    state, _, _ = hero(tmp_path, 701, 0.0, jump=True, water_lock=True)
    assert (state.player.in_water, state.player.breath, state.player.vy) == (
        True,
        119,
        0.0,
    )


def test_drowning_at_breath_zero(tmp_path: Path) -> None:
    state, water, out = hero(tmp_path, 701, 0.0, jump=True, breath=0)
    p = state.player
    assert (p.vy, p.water_lock, p.breath, p.in_water) == (0.25, True, 0, True)
    assert out == Input() and water.drown_tick == 0
    # the lock is re-derived every tick, wherever the hero is (0x59F174)
    state2 = water_state(tmp_path, feet=300.0)
    state2.player.water_lock = True
    assert step_water(state2, Input(left=True, jump=True)) == Input()


def test_breath_counts_down_one_per_tick_and_the_sawtooth(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=701.0)
    p = state.player
    ys = []
    for n in range(9):
        state.tick_count = n
        step_water(state, Input())
        p.vy += GRAVITY
        p.y += p.vy
        ys.append(int(p.y + p.height))
    assert ys == [701, 701, 702] * 3  # S + 32, S + 32, S + 33 (3-tick period)
    assert p.breath == BREATH_MAX - 9


# --- the stub-hero traces (§2.41.f) -----------------------------------------------------------

CAM_TOP = 464  # the pin of 0.2: 704 - 240
DOC_PIT = (
    240 + 30
)  # §2.41.f: the water branch's threshold; the engine's pit rule is 240 + 60


def stub_trace(tmp_path: Path, *, hold: bool) -> dict[str, int]:
    """Fall from y 569 with only gravity (capped like the hero) and ``y += vy``."""
    state = water_state(tmp_path, feet=569.0)
    p, water = state.player, state.entities.water
    seen: dict[str, int] = {}
    for n in range(1, 400):
        state.tick_count = n - 1
        before = water.n_splashes
        step_water(state, Input(jump=hold))
        if water.n_splashes > before:
            seen.setdefault("splash", n)
        if p.in_water:
            seen.setdefault("capture", n)
            if p.breath == 0:
                seen.setdefault("zero", n)
        if water.jump_out_tick >= 0:
            seen.setdefault("bounce", n)
        frozen = p.jump_lockout > 1  # the physics gate of step_player
        if p.jump_lockout > 0:
            p.jump_lockout -= 1
        if not frozen:
            p.vy = min(p.vy + GRAVITY, MAX_FALL)
            p.y += p.vy
        if int(p.y + p.height) - CAM_TOP > DOC_PIT and p.vy >= 0:
            seen["death"] = n
            break
    return seen


def test_stub_trace_falling_in(tmp_path: Path) -> None:
    seen = stub_trace(tmp_path, hold=False)
    assert seen["splash"] == 25 and seen["capture"] == 32 and seen["zero"] == 151
    assert seen["death"] == 204 == seen["capture"] + 172


def test_stub_trace_holding_jump(tmp_path: Path) -> None:
    seen = stub_trace(tmp_path, hold=True)
    assert seen["bounce"] == 32 and seen["death"] == 112


def drown_run(tmp_path: Path, ticks: int = 300) -> dict:
    """Drive the real tick loop from a fall into the water and log what the drowning does."""
    from lomax_modern.engine.contact import SND_OHNO

    state = water_state(tmp_path, feet=569.0)
    log: dict = {"fade": {}, "ohno": [], "burst": False, "hidden": False, "hurt": False}
    lives0 = state.lives
    for n in range(ticks):
        state.tick(Input())
        if "cap" not in log and state.player.in_water:
            log["cap"] = n
        if "loss" not in log and state.lives < lives0:
            log["loss"] = n
            log["loss_state"] = (state.player.in_water, state.player.hurt_clip, state.transition)
        if state.fade_eval:
            log["fade"][n] = state.fade_eval
        log["ohno"] += [n for e in state.sounds if e.id == SND_OHNO]
        state.sounds.clear()
        log["burst"] |= state.death_burst is not None
        log["hidden"] |= state.player.hidden
        log["hurt"] |= state.death_timer > 0 or state.hurt_timer != 0
        if state.rebuilds and "rebuild" not in log:
            log["rebuild"] = n
            break
    log["state"] = state
    return log


def test_drowning_is_the_water_branch_known_answer_ticks(tmp_path: Path) -> None:
    """§2.50.a: capture C, life lost + black-out at C + 172, rebuild at C + 235 (0.2 numbers)."""
    log = drown_run(tmp_path)
    cap, loss = log["cap"], log["loss"]
    assert state_cam_top(log) == CAM_TOP
    assert loss - cap == 172
    assert log["rebuild"] - cap == 235
    assert list(log["fade"]) == list(range(loss, loss + 64))  # -64 ... -1, one per tick
    assert log["fade"][loss] == -64 and log["fade"][loss + 63] == -1


def state_cam_top(log: dict) -> int:
    return log["state"].camera.cam_y if not log["state"].rebuilds else CAM_TOP


def test_drowning_has_no_ohno_hop_burst_confetti_or_hidden_hero(tmp_path: Path) -> None:
    log = drown_run(tmp_path)
    assert log["ohno"] == [] and not log["burst"] and not log["hidden"] and not log["hurt"]
    # at the loss the hero is still in the water state, with no OHNO clip, black-out started
    assert log["loss_state"] == (True, "", -63)  # -64 set and evaluated, then counted up (0x40F530)


def test_the_drowned_hero_keeps_sinking_in_drow_through_the_blackout(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=569.0)
    cap = loss = None
    ys = []
    for n in range(300):
        state.tick(Input())
        if cap is None and state.player.in_water:
            cap = n
        if loss is None and state.lives < 3:
            loss = n
        if loss is not None and not state.rebuilds:
            assert state.player.in_water and not state.player.hidden
            assert state.player.vy > 0 and state.death_timer == 0
            ys.append(state.player.y + state.player.height)
        if cap is not None and n == cap + 234:
            break
    assert len(ys) == 63 and all(b - a == pytest.approx(0.625) for a, b in zip(ys, ys[1:]))


def test_drowning_leaves_the_music_level_intact(tmp_path: Path) -> None:
    """FIX-X: a lost life's black-out neither fades nor stops the music."""
    state = water_state(tmp_path, feet=569.0)
    seen = False
    for _ in range(300):
        state.tick(Input())
        seen |= state.fade_eval != 0
        assert not state.ending
        if state.rebuilds:
            break
    assert seen and state.rebuilds


def test_drowning_the_last_life_is_game_over_with_no_black_out(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=569.0)
    state.lives = 1
    for _ in range(300):
        state.tick(Input())
        if state.game_over:
            break
    assert state.game_over and state.lives == 0
    assert state.transition == 0 and not state.rebuilds


def test_the_dry_pit_rule_still_fires_at_300_with_the_hop(tmp_path: Path) -> None:
    from tests.unit.test_pit_death import pit_y

    state = water_state(tmp_path, feet=569.0, with_water=False)
    state.player.y = pit_y(state)
    state.player.vy, state.player.on_ground = 6.0, False
    state.tick(Input())
    assert state.death_timer > 0 and state.player.vy < 0


# --- bookkeeping: landing, rebuild, respawn, hurt, platforms -----------------------------------


def test_every_landing_resets_the_breath(tmp_path: Path) -> None:
    state = water_state(
        tmp_path, feet=470.0, vy=2.0, floor_row=30
    )  # floor surface y 496
    state.player.breath = 5
    for _ in range(40):
        state.tick(Input())
        if state.player.on_ground:
            break
    assert state.player.on_ground and state.player.breath == BREATH_MAX


def test_rebuild_resets_breath_and_lock_and_keeps_the_stream(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=701.0)
    state.player.breath, state.player.water_lock, state.player.in_water = 3, True, True
    state.entities.water.rng()  # advance the stream
    stream = state.entities.water.rng.state
    state.rebuild_level()
    p = state.player
    assert (p.breath, p.water_lock, p.in_water) == (BREATH_MAX, False, False)
    assert state.entities.water.rng.state == stream and state.entities.water.ticks == 0


def test_respawn_after_a_drowning_death(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=569.0)
    for _ in range(900):
        state.tick(Input())
        if state.lives < 3 or state.complete:
            break
    assert state.lives < 3, "the drowned hero lost a life"
    for _ in range(600):  # the dissolve, then the respawn rebuild
        state.tick(Input())
        if state.rebuilds:
            break
    assert state.rebuilds and state.death_timer == 0
    p = state.player
    assert (p.breath, p.water_lock, p.in_water) == (BREATH_MAX, False, False)


def test_a_platform_moving_down_is_refused_in_the_water_state(tmp_path: Path) -> None:
    from lomax_modern.engine import platforms
    from lomax_modern.engine.platforms import ObjectSupport, Platform

    state = water_state(tmp_path, feet=698.0, vy=5.0)
    cases = (
        (False, 0x8000, True),
        (True, 0x8000, False),
        (True, 0, True),
        (True, -0x8000, True),
    )
    for in_water, vy16, want in cases:
        state.player.in_water = in_water
        support = ObjectSupport()
        platforms.begin_pass(support, state)
        platform = Platform(
            x16=1000 << 16, y16=700 << 16, vy16=vy16, box=(-20, 0, 20, 10)
        )
        assert platforms.claim(support, state, platform) is want, (in_water, vy16)


# --- snapshot ---------------------------------------------------------------------------------


def test_snapshot_round_trip_mid_breath(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = water_state(tmp_path / "a", feet=569.0)
    for _ in range(60):
        a.tick(Input())
    snap = capture(a)
    assert snap.water["breath"] < BREATH_MAX
    for _ in range(60):
        a.tick(Input())
    b = water_state(tmp_path / "b", feet=300.0)
    restore(b, snap)
    for _ in range(60):
        b.tick(Input())
    assert capture(b).water == capture(a).water
    assert (b.player.y, b.player.vy, b.tick_count) == (
        a.player.y,
        a.player.vy,
        a.tick_count,
    )


def test_an_old_snapshot_without_water_loads(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=300.0)
    snap = capture(state)
    old = replace(snap, water={})
    state.player.breath = 7
    restore(state, old)
    assert state.player.breath == BREATH_MAX


# --- draw helpers -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("view_w", "cols"), [(320, 6), (321, 7), (384, 7), (480, 9), (64, 2)]
)
def test_columns_follow_the_view_width(view_w: int, cols: int) -> None:
    assert columns(view_w) == cols


@pytest.mark.parametrize(
    ("sx", "want"), [(0, 0), (37, 27), (64, 48), (100, 75), (-100, -75), (1, 0)]
)
def test_back_scroll_is_sx_times_75_over_100_toward_zero(sx: int, want: int) -> None:
    assert back_scroll(sx) == want


def test_stipple_keeps_the_odd_sprite_local_pixels() -> None:
    out = stipple((5,) * 12, 4)  # 4 x 3
    kept = [(i % 4, i // 4) for i, v in enumerate(out) if v]
    assert kept and all((x + y) % 2 == 1 for x, y in kept) and len(kept) == 6


def test_the_report_names_every_guess(tmp_path: Path) -> None:
    state = water_state(tmp_path, feet=300.0)
    text = water_report(state)
    assert text.startswith("water: surface 669") and RULES_LINE in text
    for word in ("alpha 138/255", "pit rule", "DROW", "SPL4", "seed", "no pool limit"):
        assert word in RULES_LINE
