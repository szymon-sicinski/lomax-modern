"""LV-32: the ``Airship``'s part 2 (docs/file-formats.md §2.64): the hit, the defeat, the end of 5.1.

Synthetic fixtures only (:mod:`tests.fixtures.lv31`): the numbers are §2.64's known answers, the
pixels are made up.  The random stream is stubbed wherever a value depends on it: a test fixes the
draw, never the original's value (§2.63.o f).
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine import airship as ak
from lomax_modern.engine.airship import (
    BANNER_AT,
    BANNER_LIFETIME,
    BOSS,
    banner_anchor,
    blast_rate,
    defeat_threshold,
    feedback_kind,
    fx_jitter,
    fx_size,
    hit_counts,
    piece_jitter,
    piece_vx16,
    piece_vy16,
    vent_mask,
)
from lomax_modern.engine.contact import hero_hurtable
from lomax_modern.engine.finale import force_stopped
from lomax_modern.engine.sound import (
    SND_AIRSHIP_BLAST,
    SND_JINGLE_WORLDEND,
    sound_record,
)
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.renderer import Framebuffer
from tests.fixtures.finish import POSE_LAYERS, asym_clip
from tests.fixtures.lv14a import place_hero
from tests.fixtures.lv31 import FLOOR, airship_level, started
from tests.unit.test_airship import Stub


@pytest.fixture
def level(tmp_path):
    return airship_level(tmp_path)


def boss_ready(level, *, timer: int = 700):
    """A started ``BOSS`` form, centred, with a hover timer that lets a hit count."""
    state, a = started(level, cam_x=150)
    a.rng = Stub(0)
    a.timer = timer
    return state, a


def next_boss_form(state, a) -> None:
    """5.1's table is BOSS, BIG, BOSS ...: two steps reach the next BOSS form (§2.63.d)."""
    ak.start_form(state, a)
    ak.start_form(state, a)
    a.rng = Stub(0)
    assert a.form == BOSS


def flag_and_step(state, a) -> None:
    """A bomb's return flags the Airship; the next ``BOSS`` update reads it (step 11)."""
    a.hit_pending = True
    state.tick_count += 1
    ak.step_airship(state)


# --- the pure laws: §2.64.b ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pending", "window", "timer", "death", "counts"),
    [
        (True, 0, 31, 0, True),  # hover timer 31: counts
        (True, 0, 30, 0, False),  # 30: does not (cmp 0x1E; jle)
        (True, 0, 780, 0, True),
        (True, 1, 780, 0, False),  # a window is running
        (True, 0, 780, 1, False),  # the hero is dying: the returning bomb is wasted
        (False, 0, 780, 0, False),  # no flag
    ],
)
def test_hit_counts_known_answers(pending, window, timer, death, counts) -> None:
    assert hit_counts(pending=pending, window=window, timer=timer, death_timer=death) is counts


def test_defeat_threshold_by_world_kind() -> None:
    assert defeat_threshold(0) == 2 and defeat_threshold() == 2  # 5.1 is kind 0
    assert defeat_threshold(2) == 3 and defeat_threshold(3) == 4  # data only
    assert all(defeat_threshold(k) is None for k in (1, 4, 5, 6, 7))


@pytest.mark.parametrize(
    ("hits", "mask"), [(0, 0x0E), (1, 0x0C), (2, 0x08), (3, 0x00), (4, 0x00)]
)
def test_the_vent_mask_opens_one_vent_per_hit(hits: int, mask: int) -> None:
    assert vent_mask(hits) == mask


def test_the_random_ranges_of_the_hit_feedback() -> None:
    sizes = {fx_size(r) for r in range(64)}
    assert min(sizes) == 700 and max(sizes) == 1010 and len(sizes) == 32
    assert {fx_jitter(r) for r in range(256)} == set(range(-32, 32))
    assert {blast_rate(r) for r in range(256)} == set(range(164, 196))
    vx = {piece_vx16(r) for r in range(256)}
    assert min(vx) == -4 * 0x10000 and max(vx) == 0x40000 - 0x2000  # -4.0 ... +3.875
    assert len(vx) == 64 and all(b - a == 0x2000 for a, b in zip(sorted(vx), sorted(vx)[1:]))
    vy = {piece_vy16(r) for r in range(256)}
    assert max(vy) == -4 * 5 * 2048 and min(vy) == -35 * 5 * 2048  # -0.625 ... -5.469 px/tick
    assert abs(max(vy) / 0x10000 + 0.625) < 1e-9 and abs(min(vy) / 0x10000 + 5.46875) < 1e-9
    assert {piece_jitter(r) for r in range(256)} == set(range(-15, 17))


def test_feedback_kind_by_tick() -> None:
    assert [feedback_kind(t) for t in (0, 1, 2, 14, 15, 16, 17, 18)] == [
        "blast", "", "puff", "puff", "", "blast", "", "puff",
    ]  # fmt: skip


def test_the_banner_of_kind_6_sits_at_a_third_of_the_view_height() -> None:
    assert banner_anchor(320) == (160, 80) and banner_anchor(480) == (240, 80)


def test_the_hit_sound_is_the_explosion_record_and_the_world_end_jingle_exists() -> None:
    assert sound_record(SND_AIRSHIP_BLAST).stem == "EXPLOS1"
    assert sound_record(SND_JINGLE_WORLDEND).stem == "WORLDEND"


# --- the counter on a real update (§2.64.b) --------------------------------------------------------


def test_a_flag_is_counted_once_and_sets_the_window(level) -> None:
    state, a = boss_ready(level)
    flag_and_step(state, a)
    assert state.airship_hits == 1 and a.hits_counted == 1
    assert a.hit_countdown == 119 and not a.hit_pending and not a.defeated  # 120, then this tick's -1
    assert not state.airship_defeated  # the first hit never defeats


def test_a_flag_at_hover_timer_30_is_cleared_and_not_counted(level) -> None:
    state, a = boss_ready(level, timer=31)  # step 6 takes one off: the test reads 30
    flag_and_step(state, a)
    assert a.timer == 30 or a.timer == 31  # the update's own countdown
    state, a = boss_ready(level, timer=31)
    a.state = 1  # leaving: the same test, no decrement before step 11 of this form
    a.timer = 30
    flag_and_step(state, a)
    assert state.airship_hits == 0 and not a.hit_pending  # the flag is cleared, counted or not


def test_a_flag_during_the_window_is_cleared_and_ignored(level) -> None:
    state, a = boss_ready(level)
    flag_and_step(state, a)
    flag_and_step(state, a)  # the next tick: the window runs
    assert state.airship_hits == 1 and not a.hit_pending and not a.defeated


def test_a_dying_hero_wastes_the_returning_bomb(level) -> None:
    state, a = boss_ready(level)
    state.death_timer = 5
    flag_and_step(state, a)
    assert state.airship_hits == 0 and not a.hit_pending


def test_one_hit_per_boss_form_the_timer_is_pinned_to_20(level) -> None:
    """After a counted hit step 2 pins the hover timer to 20 on every update: a second flag at
    T + 120 (the window is over) finds the timer at most 20 and is not counted (§2.64.b)."""
    state, a = boss_ready(level)
    flag_and_step(state, a)
    for _ in range(119):  # T + 1 ... T + 119: the window runs out
        state.tick_count += 1
        ak.step_airship(state)
    assert a.hit_countdown == 0 and a.timer <= 20
    flag_and_step(state, a)  # T + 120
    assert state.airship_hits == 1 and not a.defeated


def test_the_second_counted_hit_defeats_in_a_later_boss_form(level) -> None:
    state, a = boss_ready(level)
    flag_and_step(state, a)
    assert not a.defeated
    next_boss_form(state, a)  # the timer is 780 again, the window is 0
    a.rng = Stub(0)
    assert a.form == BOSS and a.timer == 780 and a.hit_countdown == 0
    flag_and_step(state, a)
    assert state.airship_hits == 2 and a.defeated and state.airship_defeated
    assert a.hit_countdown == 599  # 600, then this update's -1 (§2.64.c item 4)
    assert a.defeat_tick == state.tick_count


def test_the_hit_count_survives_a_plain_death_and_a_fresh_level_zeroes_it(level) -> None:
    state, a = boss_ready(level)
    flag_and_step(state, a)
    state.respawn()  # the rebuild makes a new Airship; the count is the node's, kept
    assert state.airship_hits == 1
    b = state.entities.airship
    assert b is not a and not b.spawned
    ak.init_airship(state, b)
    assert b.vent_mask == 0x0C  # a respawned Airship reads the kept count (§2.63.c item 4)
    from lomax_modern.engine import new_game_state

    assert new_game_state(level).airship_hits == 0  # a level load: whole again


def test_the_vent_mask_opens_at_k_60_after_a_hit(level) -> None:
    state, a = boss_ready(level)
    flag_and_step(state, a)  # T
    t = state.tick_count
    seen = {}
    for _ in range(100):
        state.tick_count += 1
        ak.step_airship(state)
        seen[state.tick_count - t] = a.vent_mask
    assert all(seen[k] == 0x0E for k in range(1, 60))
    assert seen[60] == 0x0C and seen[100] == 0x0C


# --- the feedback of a non-fatal hit: counts per phase (§2.64.b) -----------------------------------


@pytest.mark.parametrize(
    ("phase", "blasts", "puffs"), [(0, 8, 52), (1, 7, 52), (2, 7, 53), (15, 8, 51)]
)
def test_the_counts_of_puffs_and_explosions_in_119_updates(level, phase, blasts, puffs) -> None:
    state, a = boss_ready(level)
    t = 16 * 40 + phase
    state.tick_count = t
    a.hit_pending = True
    for k in range(119):  # updates T ... T + 118 run the block
        state.tick_count = t + k
        ak.hit_step(state, a)
    assert (a.blasts_made, a.puffs_made) == (blasts, puffs)
    assert a.hit_countdown == 1  # T + 119 brings it to 0 and returns
    state.tick_count = t + 119
    ak.hit_step(state, a)
    assert a.hit_countdown == 0 and (a.blasts_made, a.puffs_made) == (blasts, puffs)
    assert len(a.pieces) == 4 * blasts  # 28 ... 32 debris pieces
    blast_sounds = [e for e in state.sounds if e.id == SND_AIRSHIP_BLAST]
    assert len(blast_sounds) == blasts


def test_the_children_of_a_hit_use_the_ranges_of_the_section(level) -> None:
    state, a = boss_ready(level)
    a.x16, a.y16 = 600 << 16, 100 << 16
    a.rng = Stub(0x3F, 0x00, 0x1F, 0x1F, 0x3F, 0x00, 0x00, 0x1F, 0x1F, 0x3F)
    state.tick_count = 32  # a blast tick
    ak._make_blast(state, a)
    blast = a.blasts[0]
    assert (blast.x16 >> 16, blast.y16 >> 16) == (600 + 31, 100 - 32)  # (rnd & 63) - 32
    assert blast.size == 2 * (350 + 5 * 0x1F) == 1010
    assert a.blast_rate == 164 + 0x1F
    piece = a.pieces[0]
    # draws after the blast's five: x 0x3F -> +16, y 0x00 -> -15, vx 0x00, vy 0x1F
    assert piece.kind == 1 and (piece.x16 >> 16, piece.y16 >> 16) == (631 + 16, 68 - 15)
    assert piece.vx16 == -0x40000 and piece.vy16 == (-4 - 0x1F) * 5 * 2048
    assert [p.kind for p in a.pieces] == [1, 0, 1, 0]  # i odd: DEB1 (kind 0)


def test_a_piece_falls_with_gravity_and_drifts_with_the_camera() -> None:
    from lomax_modern.engine.airship import Piece

    p = Piece(0, 0, 0, 0x10000, -0x20000)
    state_art = type("Art", (), {"eins": None})()
    a = ak.Airship(0, 0, 0)
    a.pieces.append(p)
    ak._advance_hit_fx(a, state_art)
    assert p.vy16 == -0x20000 + 0x1800 and p.x16 == 0x10000 + 0x10000 and p.y16 == p.vy16
    for _ in range(ak.PIECE_LIFE):
        ak._advance_hit_fx(a, state_art)
    assert a.pieces == []  # [H] the life


def test_a_hit_blast_drifts_and_ends_with_its_clip(level) -> None:
    state, a = boss_ready(level)
    a.blasts.append(ak.Blast(0, 0, 1000))
    art = level.airship_art
    for _ in range(3):
        ak._advance_hit_fx(a, art)
    assert a.blasts and a.blasts[0].x16 == 3 * 0x10000
    for _ in range(10):
        ak._advance_hit_fx(a, art)
    assert a.blasts == []  # four poses at rate 94 / 256: gone after 11 updates


# --- the defeat (§2.64.c) --------------------------------------------------------------------------


def test_the_defeated_fall_follows_the_table_of_the_section(level) -> None:
    """§2.64.c: chase 100 px left and 50 below, start (1000, 100) with vx +1.0, vy 0."""
    state, a = boss_ready(level)
    a.defeated = True
    a.hit_countdown = 0
    a.x16, a.y16, a.vx16, a.vy16 = 1000 << 16, 100 << 16, 0x10000, 0
    rows = {}
    for tick in range(1, 301):
        ak.update_boss(state, a, 0)
        rows[tick] = (a.x, a.y, a.vx16, a.vy16)
    assert rows[1] == (1000, 100, 63_488, 2_048)
    assert rows[5][:2] == (1004, 100) and rows[10][:2] == (1008, 101)
    assert rows[20][:2] == (1013, 105) and rows[30] == (1015, 109, 4_096, 25_600)
    assert rows[40][:2] == (1014, 113) and rows[60][:3] == (1003, 121, -51_200)
    assert rows[100][:2] == (971, 136) and rows[150][:2] == (932, 156)
    assert rows[200][:2] == (893, 175) and rows[300][:2] == (815, 214)
    assert rows[300][2:] == (-51_200, 25_600)  # the steady state


def test_the_defeated_form_never_ends_and_keeps_dropping_bombs(level) -> None:
    state, a = boss_ready(level)
    flag_and_step(state, a)
    next_boss_form(state, a)
    a.rng = Stub(0)
    forms = a.forms
    flag_and_step(state, a)
    assert a.defeated
    for _ in range(400):
        state.tick_count += 1
        ak.step_airship(state)
    assert a.form == BOSS and a.forms == forms and a.state == 0  # no hover/leave, no step change
    assert a.distance == 1000 and a.timer == 20  # +0x98 := 1000, the timer pinned
    assert a.bombs_made >= 1  # the bomb drop runs on (step 10)


def test_the_defeat_makes_the_hero_immune_and_stops_the_scroll(level) -> None:
    state, a = boss_ready(level)
    place_hero(state, 250, FLOOR)
    assert hero_hurtable(state) and not force_stopped(state)
    a.hits_counted = 0
    state.airship_hits = 1
    ak.count_hit(state, a)
    assert a.defeated and state.airship_defeated and state.hurt_immune
    assert not hero_hurtable(state)  # 0x59E938 := -1 and the no-life-lost bit
    assert force_stopped(state)  # 0x59E75C stops ForceScrolling
    assert not state.complete and not state.level_over  # the level has not ended yet


def test_the_defeated_hero_is_not_killed_by_the_pit_either(level) -> None:
    state, a = boss_ready(level)
    state.airship_hits = 1
    ak.count_hit(state, a)
    place_hero(state, 250, FLOOR + 2000, vy=1.0, ground=False)
    lives = state.lives
    state._check_fail()
    assert state.death_timer == 0 and state.lives == lives  # [H] the original's pit kills, no life


# --- the end of 5.1 as a state machine (§2.64.d) ---------------------------------------------------


def run_defeat(level, ticks: int):
    """The second hit at tick T, then ``ticks`` more ticks of the Airship pass and its end step."""
    state, a = boss_ready(level)
    state.airship_hits = 1
    place_hero(state, 250, FLOOR)
    a.hit_pending = True
    state.tick_count += 1
    t = state.tick_count
    log: dict[int, dict] = {}
    ak.step_airship(state)
    ak.step_airship_end(state)
    for k in range(1, ticks + 1):
        state.tick_count = t + k
        place_hero(state, 250, FLOOR)
        ak.step_airship(state)
        ak.step_airship_end(state)
        log[k] = {
            "banner_tick": a.banner_tick,
            "ttl": a.banner_ttl,
            "transition": state.transition,
            "dissolving": a.dissolving,
            "complete": state.complete,
            "section_end": state.section_end,
            "countdown": a.hit_countdown,
        }
    return state, a, t, log


def test_the_banner_comes_60_ticks_after_the_defeat_with_the_world_end_jingle(level) -> None:
    state, a, t, log = run_defeat(level, 70)
    assert a.defeated and a.defeat_tick == t
    assert all(log[k]["banner_tick"] == -1 for k in range(1, 60))  # 59: no banner
    assert log[60]["banner_tick"] == t + 60 and log[60]["ttl"] == BANNER_LIFETIME  # 60: banner
    jingles = [e for e in state.sounds if e.id == SND_JINGLE_WORLDEND]
    assert [e.tick for e in jingles] == [t + 60] and jingles[0].x is None  # unpositioned, once
    assert BANNER_AT == 540 and BANNER_LIFETIME == 180
    assert log[61]["ttl"] == 179 and log[70]["ttl"] == 170


def test_the_dissolve_starts_at_240_and_the_level_ends_at_303(level) -> None:
    state, a, t, log = run_defeat(level, 320)
    assert log[239]["transition"] == 0 and not log[239]["dissolving"]  # 239
    assert log[240]["dissolving"] and log[240]["ttl"] == 0  # 240: the banner's life is over
    assert log[240]["transition"] == -63  # the counter was set to -64 and evaluated once
    assert not log[302]["section_end"] and not log[302]["complete"]  # 302
    assert log[303]["section_end"] and log[303]["complete"]  # 303 (T + 304 +- 2 in the original)
    assert a.end_tick == t + 303 and not a.dissolving
    assert state.level_over  # no next section within the cap: the End-of-demo stand-in
    assert state.transition == 0


def test_the_hand_over_is_the_end_of_demo_not_a_section(level) -> None:
    state, a, t, log = run_defeat(level, 303)
    assert state.section_end and not state.has_next_section and state.level_over
    state.has_next_section = True  # a session with a section after 5.1 would hand over instead
    assert not state.level_over


def test_the_countdown_reaches_zero_and_the_banner_survives_it(level) -> None:
    state, a, t, log = run_defeat(level, 60)
    assert log[1]["countdown"] == 598 and log[60]["countdown"] == 539  # 600 - 1 - k


def test_the_end_dialog_gate_sees_the_end_of_5_1(level) -> None:
    from lomax_modern.end_dialog import EndDialogGate

    state, a, t, log = run_defeat(level, 303)
    gate = EndDialogGate()
    verdicts = [gate.step(state.level_over, frozenset(), False, i) for i in range(400)]
    assert "show" in verdicts


def test_the_music_does_not_fade_on_the_airship_dissolve(level) -> None:
    state, a, t, log = run_defeat(level, 250)
    assert a.dissolving and state.ending is False  # the jingle ducked it; no exit fade


# --- a full tick keeps the order: the end step runs in GameState.tick ------------------------------


def test_a_full_state_tick_ends_the_level_through_the_real_step(level) -> None:
    state, a = boss_ready(level)
    state.airship_hits = 1
    a.hit_pending = True
    for _ in range(400):
        state.tick(Input())
        if state.section_end:
            break
    assert a.defeated and state.section_end and state.level_over
    assert a.end_tick - a.defeat_tick == 303


# --- the banner's draw: palette slot and mirror of every layer -------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):
        return (self.slot or 0) * 1000 + i


def _painted(fb):
    return {
        (x, y): fb.pixel(x, y)
        for y in range(fb.height)
        for x in range(fb.width)
        if fb.pixel(x, y) != 0
    }


def _expected(ox: int, oy: int) -> dict[tuple[int, int], int]:
    out = {}
    for dx, dy, w, h, slot, px in POSE_LAYERS:
        for row in range(h):
            for col in range(w):
                if px[row * w + col]:
                    out[(ox + dx + col, oy + dy + row)] = slot * 1000 + px[row * w + col]
    return out


@pytest.mark.parametrize("view_w", [320, 480])
def test_banner_kind_6_draws_every_layer_through_its_own_slot_at_a_third_of_the_height(
    level, view_w
) -> None:
    state, a = boss_ready(level)
    state.view_w = view_w
    state.level = replace(state.level, entry_clips={"SECH": asym_clip()})
    a.banner_ttl = BANNER_LIFETIME  # elapsed 0
    fb = Framebuffer(view_w, 240)
    ak.draw_airship_banner(fb, state, lambda slot: _Pal(slot))
    assert _painted(fb) == _expected(view_w // 2, 80)
    a.banner_ttl = 0  # not raised or ended: nothing
    fb = Framebuffer(view_w, 240)
    ak.draw_airship_banner(fb, state, lambda slot: _Pal(slot))
    assert _painted(fb) == {}


def test_a_missing_sech_clip_hides_the_banner_but_the_end_still_comes(level) -> None:
    state, a, t, log = run_defeat(level, 303)
    fb = Framebuffer(320, 240)
    ak.draw_airship_banner(fb, state, lambda slot: _Pal(slot))
    assert _painted(fb) == {} and state.section_end


def test_the_hit_fx_are_drawn_below_the_tiles(level) -> None:
    from tests.unit.test_airship_draw import draw

    state, a = boss_ready(level)
    a.form = BOSS
    a.x16, a.y16 = -500 << 16, -500 << 16  # the BOSS is off the frame
    a.blasts.append(ak.Blast(0, 0, 1000, pos=2 << 8))  # EINS pose 2
    got = draw(state, ak.BELOW)
    assert got == {(-3, -2): 8081, (-2, -2): 8082, (-1, -2): 8083}
    a.blasts.clear()
    a.pieces.append(ak.Piece(1, 10 << 16, 10 << 16, 0, 0))  # DEB2 through its own slot
    assert draw(state, ak.BELOW) == {(10, 10): 9091}


# --- the snapshot ---------------------------------------------------------------------------------


def test_the_part_two_state_round_trips_through_a_snapshot_and_json(level) -> None:
    state, a, t, log = run_defeat(level, 100)
    a.blasts.append(ak.Blast(1, 2, 3, 4))
    a.pieces.append(ak.Piece(1, 2, 3, 4, 5, 6, 7))
    snap = capture(state)
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again.airship == snap.airship
    before = ak.capture_airship(state)["airship"]
    a.defeated = False
    state.airship_hits, state.airship_defeated = 0, False
    a.banner_ttl = 0
    restore(state, again)
    b = state.entities.airship
    assert ak.capture_airship(state)["airship"] == before
    assert b.defeated and state.airship_defeated and state.airship_hits == 2
    assert b.banner_tick == t + 60 and b.hit_countdown == a.hit_countdown


def test_a_snapshot_of_lv31_still_restores(level) -> None:
    state, a = boss_ready(level)
    data = ak.capture_airship(state)["airship"]
    old = data[:8]  # LV-31's eight members
    snap = replace(capture(state), airship=old)
    state.airship_hits = 5
    restore(state, snap)
    assert state.airship_hits == 5  # nothing to restore: untouched
    assert state.entities.airship is not None


def test_the_report_names_the_defeat(level) -> None:
    state, a, t, log = run_defeat(level, 100)
    text = ak.airship_report(state)
    assert "2 hits counted" not in text and "hits counted (total 2)" in text
    assert f"DEFEATED at tick {t}, banner tick {t + 60}, end tick not yet" in text
    assert "NOT BUILT" not in text
