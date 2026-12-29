"""FL95: the thrown helmet marks what it touches, turns into ``ZWEI`` and returns (§2.46.a/b).

The plain helmet (``EINS``) marks every markable target it overlaps on the first such tick, then
becomes ``ZWEI`` (vy -3.0, vx 0, return phase, no rising stage), is never tested again and is
caught as usual.  Only weapon selection 5 (``DREI``) never leaves its clip.  Synthetic levels
only; the numbers are the §2.46.b [derived] tick table.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from lomax_modern.engine import Input, attack_sources, load_level, new_game_state
from lomax_modern.engine.helmet import Projectile
from lomax_modern.engine.moneybag import FALL
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.state import capture, restore
from lomax_modern.renderer import head_palette565
from tests.fixtures.synth import (
    anim_frames_payload,
    backdrop_world,
    build_container,
    nmy_records_payload,
)
from tests.unit import test_moneybag as mb
from tests.unit.test_attack_hits import (
    FLOOR_Y,
    IDLE,
    THIEF,
    _e,
    _enemy_at,
    _feet,
    _settled,
)
from tests.unit.test_contact import _hero

# §2.46.b table: hero feet at the origin, helmet hit at (60, -30) -> ticks 1..3.
TABLE = [
    (-0.34375, -2.8125, 59.65625, -32.8125),
    (-0.6875, -2.625, 58.96875, -35.4375),
    (-1.03125, -2.4375, 57.9375, -37.875),
]


def _thrown(state, dx=60.0, dy=-30.0, **kw) -> Projectile:
    """An outbound plain helmet at ``(hero feet) + (dx, dy)``."""
    fx, fy = _feet(state)
    state.helmet, state.helmet_flying = False, True
    state.projectile = Projectile(x=fx + dx, y=fy + dy, vx=5.0, vy=0.0, facing=1, **kw)
    return state.projectile


def _lemming_at_helmet(state, dx=0):
    p = state.projectile
    return _enemy_at(state, int(p.x) + dx, int(p.y) + 5)


def test_a_hit_turns_the_helmet_into_zwei_with_the_tick_table(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    p = _thrown(state)
    fx, fy = _feet(state)
    e = _lemming_at_helmet(state)

    rows = []
    for _ in TABLE:
        state.tick(IDLE)
        rows.append((p.vx, p.vy, p.x - fx, p.y - fy))

    assert e.killed
    assert (p.clip, p.phase, p.counter) == ("ZWEI", 1, 0)
    assert rows == TABLE


def test_the_bounce_is_one_hit_per_throw_and_never_tested_again(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    _thrown(state)
    first = _lemming_at_helmet(state)
    second = _lemming_at_helmet(state, dx=3)  # both overlap at the same tick
    state.tick(IDLE)
    late = _lemming_at_helmet(state)  # appears on the ZWEI helmet afterwards
    state.tick(IDLE)

    assert first.killed and second.killed  # two reactions, one bounce
    assert not late.killed
    assert state.freed_lemmings == 2
    assert [s for s, _b, _v in attack_sources(capture(state)) if s == "helmet"] == []


def test_the_bounced_helmet_is_caught_and_the_lemming_freed_once(
    tmp_path: Path,
) -> None:
    state = _settled(tmp_path)
    state.helmet = True
    e = _enemy_at(state, 120, _feet(state)[1])
    for tick in range(200):
        state.tick(Input(throw=(tick == 0)))
        if e.killed and state.helmet and state.projectile is None:
            break

    assert e.killed and state.freed_lemmings == 1
    assert state.helmet and not state.helmet_flying and state.projectile is None


def test_a_hit_during_the_return_also_turns_zwei(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    p = _thrown(state, phase=1, counter=5)
    p.vx, p.vy = -3.0, 1.0
    _lemming_at_helmet(state)
    state.tick(IDLE)

    assert (p.clip, p.phase, p.counter) == ("ZWEI", 1, 0)
    assert p.vy == pytest.approx(-2.8125)  # restarted at -3.0, then steered once


def test_no_hit_leaves_the_helmet_a_plain_one(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    p = _thrown(state)
    for _ in range(30):
        state.tick(IDLE)
    assert p.clip == "EINS" and p.phase in (0, 1)


def test_a_dead_target_does_not_mark(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    p = _thrown(state)
    e = _lemming_at_helmet(state)
    e.killed = True
    state.tick(IDLE)
    assert p.clip == "EINS" and p.phase == 0


def test_a_thief_is_marked_even_though_it_is_only_knocked_away(tmp_path: Path) -> None:
    state = _settled(tmp_path, [_e(THIEF, 124, FLOOR_Y)])
    p = _thrown(state)
    for _ in range(12):  # let the windowed spawn run, helmet parked on the thief
        p.x, p.y = 124.0, float(FLOOR_Y - 8)
        state.tick(IDLE)
        if p.clip == "ZWEI":
            break
    assert p.clip == "ZWEI"


def test_a_hanging_moneybag_marks_and_the_bag_falls(tmp_path: Path) -> None:
    state = mb._state(tmp_path)
    state.death_timer = 0
    bag = state.entities.moneybags[0]
    _hero(state, 600, 150)
    state.helmet_flying = True
    p = state.projectile = Projectile(
        x=float(bag.px + 5), y=float(bag.py + 30), vx=5.0, vy=0.0, facing=1
    )
    state.tick(IDLE)
    assert bag.state == FALL and p.clip == "ZWEI" and p.phase == 1

    # the falling bag is no longer markable: another plain helmet passes it
    q = state.projectile = Projectile(
        x=float(bag.px + 5), y=float(bag.py + 30), vx=5.0, vy=0.0, facing=1
    )
    state.tick(IDLE)
    assert q.clip == "EINS"


def test_a_falling_bag_is_not_marked(tmp_path: Path) -> None:
    state = mb._state(tmp_path)
    state.death_timer = 0
    bag = state.entities.moneybags[0]
    mb.hit_bag(state, bag, 1.0)
    _hero(state, 600, 150)
    state.helmet_flying = True
    p = state.projectile = Projectile(
        x=float(bag.x), y=float(bag.y - 10), vx=5.0, vy=0.0, facing=1
    )
    state.tick(IDLE)
    assert p.clip == "EINS"


def test_a_fire_helmet_pierces_every_tick_and_never_leaves_its_clip(
    tmp_path: Path,
) -> None:
    state = _settled(tmp_path)
    p = _thrown(state, clip="DREI")
    first = _lemming_at_helmet(state)
    state.tick(IDLE)
    second = _enemy_at(state, int(p.x) + 5, int(p.y) + 5)  # next tick's target
    state.tick(IDLE)

    assert first.killed and second.killed
    assert (p.clip, p.phase) == ("DREI", 0)


def test_selection_5_throws_the_fire_helmet(tmp_path: Path) -> None:
    for select, clip in ((1, "EINS"), (5, "DREI")):
        sub = tmp_path / str(select)
        sub.mkdir()
        state = _settled(sub)
        state.helmet = True
        state.weapon_select = select
        for tick in range(40):
            state.tick(Input(throw=(tick == 0)))
            if state.projectile is not None:
                break
        assert state.projectile is not None and state.projectile.clip == clip


def test_snapshot_round_trip_keeps_the_clip(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    p = _thrown(state)
    _lemming_at_helmet(state)
    state.tick(IDLE)
    snap = capture(state)
    assert snap.projectile["clip"] == "ZWEI"

    restore(state, snap)
    assert state.projectile.clip == "ZWEI"
    assert capture(state).projectile == snap.projectile
    assert p.clip == "ZWEI"


def test_an_unhit_helmet_snapshot_has_no_new_key(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    _thrown(state)
    assert "clip" not in capture(state).projectile  # default output byte-identical


# --- the ZWEI art: every layer through its own chunk palette slot -------------------------

BODY_SLOT, EXTRA_SLOT = 0, 5
BODY_AT, EXTRA_AT = (-3, -3), (-1, -5)  # body 6x4; extra 2x1 sits above it
EXTRA_PX = bytes([20, 21])  # asymmetric: a flip or a wrong column shows


def _helmet_main(tmp_path: Path) -> None:
    sprites = (
        anim_frames_payload(
            0, (bytes([5] * 24),) * 2, width=6, height=4, flags=BODY_SLOT
        ),
        anim_frames_payload(1, (EXTRA_PX,) * 2, width=2, height=1, flags=EXTRA_SLOT),
    )
    eins = (("EINS", ((1, 1, *BODY_AT, 0x80),)),)
    zwei = (("ZWEI", ((1, 1, *BODY_AT, 0x00), (2, 1, *EXTRA_AT, 0x80))),)
    chunks = [
        ("WRLD", b"PS-X" + b"\x00" * 4),
        ("NMY", nmy_records_payload([("Helmet", 0, (*eins, *zwei))])),
        *[("ANIM", s) for s in sprites],
        ("END", b""),
    ]
    (tmp_path / "MAIN.WLD").write_bytes(build_container(chunks, endian=">"))


def test_zwei_draws_each_layer_through_its_own_slot(tmp_path: Path) -> None:
    _helmet_main(tmp_path)
    (tmp_path / "D.WLD").write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    level = load_level(tmp_path / "D.WLD")
    state = new_game_state(level, spawn_x=64.0, spawn_y=64.0)
    state.player.on_ground = True

    bare = render_tiles(level, state).pixels

    p = Projectile(x=200.0, y=120.0, vx=0.0, vy=0.0, facing=1, clip="ZWEI")
    state.projectile = p
    from lomax_modern.engine.render import camera

    cam_x, cam_y = camera(level, state.player, 320, 240, state.camera)
    frame = render_tiles(level, state)

    head = level.sections[level.playfield].head
    body_pal = head_palette565(head, BODY_SLOT)
    extra_pal = head_palette565(head, EXTRA_SLOT)
    ox, oy = 200 - cam_x, 120 - cam_y
    w = frame.width

    def px(x, y):
        return frame.pixels[(oy + y) * w + ox + x]

    assert px(BODY_AT[0], BODY_AT[1] + 3) == body_pal.word(5)
    assert [px(EXTRA_AT[0] + i, EXTRA_AT[1]) for i in range(2)] == [
        extra_pal.word(20),
        extra_pal.word(21),
    ]
    assert extra_pal.word(20) != body_pal.word(20)  # the slot matters
    assert frame.pixels != bare
    # the plain EINS clip has no extra layer: the pixel above the body stays background
    state.projectile = dataclasses.replace(p, clip="EINS")
    plain = render_tiles(level, state)
    assert (
        plain.pixels[(oy + EXTRA_AT[1]) * w + ox + EXTRA_AT[0]]
        == bare[(oy + EXTRA_AT[1]) * w + ox + EXTRA_AT[0]]
    )
