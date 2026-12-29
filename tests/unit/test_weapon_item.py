"""S0-19: the pot's weapon icon (``docs/file-formats.md`` §2.44).  Synthetic data only.

Known answers are the tables of §2.44.b/d/e/f: the 0.2 pot (4742, 624), ``p1`` = 3, an injected
floor probe that finds 624 for 576 <= y <= 639 and nothing elsewhere.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import hits, hud, pot_items, wheel
from lomax_modern.engine.debug import WEAPON_GRANTS
from lomax_modern.engine.entities import Pot
from lomax_modern.engine.hud import HudClip, HudSprite
from lomax_modern.engine.lemming import pool_used
from lomax_modern.engine.pot_items import (
    NO_CLIP,
    WEAPON,
    WEAPON_AMOUNTS,
    WEAPON_ITEM,
    WEAPON_RATES,
    PotItem,
    spawn_item,
    step_pot_items,
    weapon_touch,
)
from lomax_modern.engine.sound import SND_PICKUP4
from lomax_modern.engine.sparkle import SparkleTrail
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.renderer import Framebuffer
from tests.unit.test_contact import _state

POT = SimpleNamespace(x=4742, y=624, p1=3)


def _probe(self, x, y, rows=4):
    return (624, 0, False) if 576 <= y <= 639 else None


@pytest.fixture
def state(tmp_path: Path, monkeypatch):
    st = _state(tmp_path)
    monkeypatch.setattr(type(st.level), "floor_probe", _probe)
    st.death_timer = 1  # nobody can pick the item up unless a test wants it
    return st


def _step(st) -> None:
    step_pot_items(st)
    st.tick_count += 1


# --- B1 the map --------------------------------------------------------------------------------


def test_the_whole_table_of_2_44_b() -> None:
    assert WEAPON_ITEM == {
        2: (0, "EINS", 3, 10),
        3: (1, "ZWEI", 4, 5),
        4: (2, "DREI", 5, 10),
        5: (3, "VIER", 0, 5),
        6: (4, "FUNF", 1, 5),
        7: (5, "SECH", 2, 5),
    }
    assert WEAPON_ITEM[3] == (1, "ZWEI", 4, 5)


def test_the_table_agrees_with_every_other_table() -> None:
    for p1, (index, clip, slot, amount) in WEAPON_ITEM.items():
        assert index == p1 - 2
        assert slot == hits.ONE_TIME_WEAPON_SLOT[p1]
        assert clip == hud.WEAPON_CLIPS[slot]  # item clip == HUD clip of the selection it grants
        assert clip == wheel.ICON_CLIPS[index]
        assert WEAPON_RATES[index] == wheel.ICON_RATES[index]
        assert WEAPON_AMOUNTS[index] == amount
        assert pot_items.WEAPON_ITEM_TAGS[index] == clip
        assert amount == [5, 5, 5, 10, 5, 10][slot]  # "by counter slot" of §2.44.b
    assert set(WEAPON_ITEM) == set(hits.ONE_TIME_WEAPON_SLOT)


def test_debug_grants_note_the_pickup_amounts() -> None:
    assert [slot for slot, _n, _c in WEAPON_GRANTS] == [0, 1, 2, 3, 4, 5]


# --- B2 spawn -----------------------------------------------------------------------------------


def test_the_pot_release_creates_the_icon(state) -> None:
    state.player.vx = 1.0
    pot = Pot(0, 0, 4742, 624, 3)
    hits._release_pot(state, pot)
    (item,) = state.entities.pot_items
    assert item.kind == WEAPON and item.index == 1 and item.slot == 4
    assert (item.x, item.y, item.clip_y) == (4742, 608, 601)
    assert (item.vx16, item.vy16, item.delay) == (0x14000, -0x58000, 40)
    assert not item.latched and not item.taken
    assert [p[2] for p in item.trail.parts] == [-1, -7, -13, -19]
    assert state.weapon_counts == [0] * 6  # nothing is granted by the release
    state.player.vx = -0.5
    spawn_item(state, POT, WEAPON)
    assert state.entities.pot_items[1].vx16 == -0x14000


def test_pool_full_returns_none(state, monkeypatch) -> None:
    from lomax_modern.engine import lemming

    monkeypatch.setattr(lemming, "pool_used", lambda s: lemming.POOL_SLOTS)
    assert spawn_item(state, POT, WEAPON) is None


def test_no_water_splash_for_the_weapon(state) -> None:
    from lomax_modern.engine.water import _flagged

    spawn_item(state, POT, WEAPON)
    spawn_item(state, POT, pot_items.HELM)
    kinds = [o.kind for o, *_ in _flagged(state)]
    assert kinds == [pot_items.HELM]


# --- B3 the update: the 16 rows of §2.44.d -----------------------------------------------------

ROWS = [  # update, x (hero vx >= 0), x (hero vx < 0), y, |vx|, vy, L, clip line
    (0, 4742, 4742, 608, 81920, -360448, 0, 601),
    (1, 4743, 4740, 602, 80384, -348160, 0, 601),
    (10, 4753, 4730, 563, 66560, -237568, 0, 601),
    (20, 4762, 4721, 537, 51200, -114688, 0, 601),
    (29, 4768, 4715, 530, 37376, -4096, 0, 601),
    (30, 4768, 4715, 530, 35840, 8192, 0, 601),
    (31, 4769, 4714, 530, 34304, 20480, 0, NO_CLIP),
    (41, 4773, 4710, 543, 18944, 143360, 0, NO_CLIP),
    (54, 4774, 4709, 589, 0, 303104, 0, NO_CLIP),
    (55, 4774, 4709, 594, 0, 315392, 1, NO_CLIP),
    (56, 4774, 4709, 594, 0, 16384, 1, NO_CLIP),
    (60, 4774, 4709, 595, 0, 16384, 1, NO_CLIP),
    (80, 4774, 4709, 600, 0, 16384, 1, NO_CLIP),
    (100, 4774, 4709, 598, 0, -16384, 1, NO_CLIP),
    (120, 4774, 4709, 594, 0, 16384, 1, NO_CLIP),
    (140, 4774, 4709, 599, 0, 16384, 1, NO_CLIP),
]


@pytest.mark.parametrize("direction", [1, -1])
def test_flight_latch_and_hover_known_answers(state, direction) -> None:
    state.player.vx = 1.0 * direction
    item = spawn_item(state, POT, WEAPON)
    rows = {r[0]: r for r in ROWS}
    for n in range(141):
        if n:
            _step(state)
        if n in rows:
            _n, xp, xn, y, vx, vy, latched, line = rows[n]
            want_x = xp if direction > 0 else xn
            got = (item.x, item.y, item.vx16, item.vy16, int(item.latched), item.clip_y)
            assert got == (want_x, y, direction * vx, vy, latched, line), n


def test_the_latch_update_still_moves_and_nothing_collides(state, monkeypatch) -> None:
    monkeypatch.setattr(type(state.level), "floor_probe", lambda s, x, y, r=4: None)
    item = spawn_item(state, POT, WEAPON)
    for _ in range(200):
        _step(state)
    assert not item.latched and item.y > 1000  # no floor: falls without limit, not removed
    assert state.entities.pot_items == [item]


def test_class_3_is_not_despawned(state) -> None:
    item = spawn_item(state, POT, WEAPON)
    state.camera.cam_x, state.camera.cam_y_fp = 0, 0  # the item is far off-screen
    for _ in range(12):
        _step(state)
    assert state.entities.pot_items == [item]
    helm = spawn_item(state, POT, pot_items.HELM)
    for _ in range(12):
        _step(state)
    assert helm not in state.entities.pot_items and item in state.entities.pot_items


# --- B4 pickup ---------------------------------------------------------------------------------


def test_inclusive_edges() -> None:
    box = (-8, -30, 8, 0)
    for hx, hit in ((986, False), (987, True), (1012, True), (1013, False)):
        assert weapon_touch(box, (hx, 500), 1000, 500) is hit, hx
    for hy, hit in ((494, False), (495, True), (534, True), (535, False)):
        assert weapon_touch(box, (1000, hy), 1000, 500) is hit, hy


def _hero_at(monkeypatch, where):
    """The hero's box (-8, -30, 8, 0) at ``where()`` (a ``(x, y)`` or ``None`` = far away)."""
    from lomax_modern.engine import state as state_mod

    monkeypatch.setattr(pot_items, "hero_box", lambda tag, facing: (-8, -30, 8, 0))
    monkeypatch.setattr(state_mod, "_feet", lambda player: where() or (0, 0))


def test_first_touch_test_is_the_41st_update(state, monkeypatch) -> None:
    item = spawn_item(state, POT, WEAPON)
    state.death_timer = 0
    _hero_at(monkeypatch, lambda: (item.x, item.y))
    state.weapon_select = 3
    state.weapon_counts = [1, 2, 3, 4, 8, 6]
    for n in range(1, 41):
        _step(state)
        assert not item.taken, n
    assert state.weapon_counts[4] == 8
    _step(state)  # update 41
    assert item.taken
    assert state.weapon_counts == [1, 2, 3, 4, 5, 6]  # a SET: 8 -> 5; others untouched
    assert state.weapon_select == 3
    (ev,) = [e for e in state.sounds if e.id == SND_PICKUP4]
    assert (ev.x, ev.y) == (item.x, item.y)


def test_set_not_add_99_to_10(state, monkeypatch) -> None:
    state.death_timer = 0
    item = spawn_item(state, SimpleNamespace(x=4742, y=624, p1=2), WEAPON)
    _hero_at(monkeypatch, lambda: (item.x, item.y))
    state.weapon_counts[3] = 99
    for _ in range(41):
        _step(state)
    assert state.weapon_counts[3] == 10


def test_dead_hero_picks_nothing_up(state, monkeypatch) -> None:
    item = spawn_item(state, POT, WEAPON)
    _hero_at(monkeypatch, lambda: (item.x, item.y))
    assert state.death_timer != 0
    for _ in range(60):
        _step(state)
    assert not item.taken and state.weapon_counts[4] == 0


@pytest.mark.parametrize("pick, release", [(41, 62), (55, 80), (60, 80), (100, 122)])
def test_release_after_the_pickup(state, monkeypatch, pick, release) -> None:
    item = spawn_item(state, POT, WEAPON)
    state.death_timer = 0
    _hero_at(monkeypatch, lambda: (item.x, item.y) if item.age >= pick else None)
    gone = None
    for n in range(1, 200):
        _step(state)
        if item not in state.entities.pot_items:
            gone = n
            break
    assert item.taken and gone == release
    assert state.entities.pot_items == []


def test_second_pickup_sets_again(state, monkeypatch) -> None:
    state.death_timer = 0
    state.weapon_counts[4] = 3  # 5 -> 3 after two uses
    item = spawn_item(state, POT, WEAPON)
    _hero_at(monkeypatch, lambda: (item.x, item.y))
    for _ in range(41):
        _step(state)
    assert state.weapon_counts[4] == 5


# --- B5 sparkles -------------------------------------------------------------------------------


def test_mask_15_scatter_bounds_and_the_formula() -> None:
    for r in range(16):
        t = SparkleTrail()
        t.step(1000, 500, True, 15, iter([r, r]).__next__)
        x, y = t.parts[0][0] >> 16, t.parts[0][1] >> 16
        assert x == r + 1000 - 7 - 8 and y == r + 500 - 7 - 10
        assert 985 <= x <= 1000 and 483 <= y <= 498
    t = SparkleTrail()
    t.step(4774, 595, True, 15, iter([0x13, 0x25]).__next__)  # rand & 15 = 3 then 5
    assert (t.parts[0][0] >> 16, t.parts[0][1] >> 16) == (4762, 583)


def test_mask_0_is_the_old_behaviour() -> None:
    a, b = SparkleTrail(), SparkleTrail()
    a.step(100, 200, True)
    b.step(100, 200, True, 0, lambda: 0xFFFF)
    assert a.parts == b.parts and a.parts[0][:2] == [92 << 16, 190 << 16]


def test_the_items_own_sparkles_follow_2_44_f(state) -> None:
    item = spawn_item(state, POT, WEAPON)
    seen = {}
    for n in range(1, 56):
        _step(state)
        for k, p in enumerate(item.trail.parts):
            if p[2] == 0:
                seen[n] = (k, p[0] >> 16, p[1] >> 16)
    assert seen[1] == (0, 4734, 598)
    assert [n for n, (k, *_r) in seen.items() if k == 1][:3] == [7, 31, 55]
    assert seen[55] == (1, 4766, 579)  # the latch is set after the emitter: still mask 0


def test_scatter_starts_after_the_latch(state) -> None:
    item = spawn_item(state, POT, WEAPON)
    for _ in range(61):
        _step(state)
    assert item.latched
    x, y = item.trail.parts[2][0] >> 16, item.trail.parts[2][1] >> 16  # respawned at update 61
    assert item.trail.parts[2][2] == 0
    assert 4774 - 15 <= x <= 4774 and 595 - 17 <= y <= 595 - 2


def test_scatter_offsets_reach_both_ends_of_the_mask(state) -> None:
    """Every respawn offset is relative to the integer position the previous update left (§2.44.f)."""
    item = spawn_item(state, POT, WEAPON)
    before, after = set(), set()
    for _ in range(800):
        ix, iy, was_latched = item.x, item.y, item.latched
        _step(state)
        for p in item.trail.parts:
            if p[2] == 0:
                off = ((p[0] >> 16) - ix, (p[1] >> 16) - iy)
                (after if was_latched else before).add(off)
    assert before == {(-8, -10)}
    assert after
    xs, ys = {o[0] for o in after}, {o[1] for o in after}
    assert min(xs) == -15 and max(xs) == 0
    assert min(ys) == -17 and max(ys) == -2


# --- B6 draw -----------------------------------------------------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot
        self.words = tuple(0x100 * (slot + 1) + i for i in range(256))
        self.transparent_index = 0

    def word(self, i):
        return self.words[i]


def _fb_px(fb, x, y):
    return fb.pixels[y * fb.width + x]


def test_every_layer_of_a_pose_goes_through_its_own_slot(monkeypatch) -> None:
    """Asymmetric two-layer pose: slot 2 (a 2x1 bar at (-3, -1)) and slot 5 (a 1x2 post at (1, 0))."""
    bar = HudSprite(-3, -1, 2, 1, (1, 2), 2)
    post = HudSprite(1, 0, 1, 2, (3, 4), 5)
    other = HudSprite(0, 0, 1, 1, (9,), 1)
    clip = HudClip("Icons", "ZWEI", ((bar, post), (other,)))
    level = SimpleNamespace(hud=SimpleNamespace(clips={"Icons.ZWEI": clip}), tail_clip=None)
    pals = {s: _Pal(s) for s in range(8)}
    st = SimpleNamespace(
        entities=SimpleNamespace(
            pot_items=[PotItem(WEAPON, 0, 0, 0, 0, index=1, slot=4, pos=0, trail=SparkleTrail())]
        )
    )
    item = st.entities.pot_items[0]
    item.x16, item.y16 = 20 << 16, 20 << 16
    fb = Framebuffer(40, 40, fill=0)
    pot_items.draw_pot_items(fb, level, st, lambda slot: pals[slot], 0, 0)
    assert _fb_px(fb, 17, 19) == pals[2].word(1) and _fb_px(fb, 18, 19) == pals[2].word(2)
    assert _fb_px(fb, 21, 20) == pals[5].word(3) and _fb_px(fb, 21, 21) == pals[5].word(4)
    slot0 = {pals[0].word(i) for i in range(5)}
    assert not slot0 & {fb.pixels[i] for i in range(len(fb.pixels))}
    assert _fb_px(fb, 20, 19) == 0 and _fb_px(fb, 16, 19) == 0  # nothing else painted
    # the pose follows ((rate * n) >> 8): ZWEI rate 34, 8 poses here only 2 -> pose 1 at n = 8
    item.pos = 34 * 8
    fb2 = Framebuffer(40, 40, fill=0)
    pot_items.draw_pot_items(fb2, level, st, lambda slot: pals[slot], 0, 0)
    assert _fb_px(fb2, 20, 20) == pals[1].word(9) and _fb_px(fb2, 17, 19) == 0
    # clipped above the clip line: rows below it are removed; taken: nothing but sparkles
    item.pos, item.clip_y = 0, 20
    fb3 = Framebuffer(40, 40, fill=0)
    pot_items.draw_pot_items(fb3, level, st, lambda slot: pals[slot], 0, 0)
    assert _fb_px(fb3, 21, 20) == pals[5].word(3) and _fb_px(fb3, 21, 21) == 0
    item.taken = True
    fb4 = Framebuffer(40, 40, fill=0)
    pot_items.draw_pot_items(fb4, level, st, lambda slot: pals[slot], 0, 0)
    assert set(fb4.pixels) == {0}


def test_missing_icons_clip_draws_nothing() -> None:
    level = SimpleNamespace(hud=None, tail_clip=None)
    item = PotItem(WEAPON, 0, 0, 0, 0, trail=SparkleTrail())
    st = SimpleNamespace(entities=SimpleNamespace(pot_items=[item]))
    fb = Framebuffer(8, 8, fill=0)
    pot_items.draw_pot_items(fb, level, st, lambda slot: _Pal(slot), 0, 0)
    assert set(fb.pixels) == {0}


# --- B8 persistence ----------------------------------------------------------------------------


def test_death_respawn_and_rebuild(state) -> None:
    state.weapon_counts = [0, 0, 0, 0, 5, 0]
    state.weapon_select = 4
    spawn_item(state, POT, WEAPON)
    state.respawn()
    assert state.weapon_counts == [0, 0, 0, 0, 5, 0] and state.weapon_select == 4
    assert state.entities.pot_items == []  # a flying icon is dropped by the rebuild
    # the 0.2 pot has no one-time bit: it is never withheld, whatever the count is
    pot = Pot(0, 0, 4742, 624, 3, one_time=False, persist_bit=True)
    assert not hits.pot_withheld(state, pot)


# --- B10 snapshot ------------------------------------------------------------------------------


def test_snapshot_round_trip(state) -> None:
    item = spawn_item(state, POT, WEAPON)
    for _ in range(70):
        _step(state)
    assert item.latched
    snap = Snapshot.from_dict(capture(state).to_dict())
    state.entities.pot_items = []
    restore(state, snap)
    (back,) = state.entities.pot_items
    for f in ("kind", "x16", "y16", "vx16", "vy16", "delay", "clip_y", "slot", "index",
              "latched", "bob", "pos", "taken", "rng"):
        assert getattr(back, f) == getattr(item, f), f
    assert back.trail.capture() == item.trail.capture()
    assert pool_used(state) >= 1
    # an older (11-column) row still restores, as a plain item
    old = dataclasses.replace(snap, pot_items=(tuple(snap.pot_items[0][:11]),))
    restore(state, old)
    assert state.entities.pot_items[0].slot == -1
