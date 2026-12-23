"""LV-08: ``Spikes`` and the per-source contact loop against docs/file-formats.md §2.56.c.
Synthetic fixtures only: the box of record 37 is a test constant, read back through a synthetic
world's ``OUCH`` clip."""

from __future__ import annotations

import pytest

from lomax_modern.engine import new_game_state
from lomax_modern.engine.contact import (
    HURT_BY_SPIKES,
    boxes_overlap,
    boxes_touch,
    step_contact,
)
from lomax_modern.engine.spikes import new_spikes, spikes_report
from tests.fixtures.lv08 import CEIL_BOX, FLOOR_BOX, SPIKE, SPIKE_CEIL, lv08_level

FLOOR_AT = (2, 1475, 735, 0x0, (), None)  # record 37 at 1.2's (1475, 735)
CEIL_AT = (3, 900, 300, 0x0, (), None)


def _state(tmp_path, *placements):
    level = lv08_level(tmp_path, list(placements) or [FLOOR_AT])
    state = new_game_state(level)
    state.helmet = True
    return state


def _hero_at(state, fx, fy, *, vy=0.0, on_ground=True):
    p = state.player
    p.x = fx - p.width / 2
    p.y = fy - p.height
    p.vy, p.on_ground = vy, on_ground


@pytest.mark.parametrize(
    ("feet", "hurt"),
    [
        ((1443, 735), True),  # K10: the closed test: the edges touch
        ((1442, 735), False),
        ((1508, 735), True),
        ((1509, 735), False),
        ((1475, 716), True),
        ((1475, 715), False),
        ((1475, 775), True),  # the far end of hy in [Y - 19, Y + 40]
        ((1475, 776), False),
    ],
)
def test_the_closed_box_edges_of_record_37(tmp_path, feet, hurt) -> None:
    state = _state(tmp_path)
    assert state.entities.spikes[0].box == FLOOR_BOX
    _hero_at(state, *feet)
    step_contact(state)
    assert (state.hurt_timer == 180) is hurt
    assert bool(state.contacts) is hurt


def test_the_open_test_of_the_other_sources_is_unchanged() -> None:
    hero, spike = (-9, -41, 9, -1), (-23, -20, 24, -1)
    assert boxes_touch(hero, (1443, 735), spike, (1475, 735))
    assert not boxes_overlap(
        hero, (1443, 735), spike, (1475, 735)
    )  # one px short, kept


@pytest.mark.parametrize("attr", ["spin_seen_by_targets", "tumb_seen_by_targets"])
def test_spin_and_tumble_do_not_protect_against_spikes(tmp_path, attr) -> None:
    state = _state(tmp_path)
    setattr(state, attr, True)
    _hero_at(state, 1475, 735)
    step_contact(state)
    assert state.hurt_timer == 180 and "spikes 0" in state.contacts[-1]


def test_other_sources_keep_the_spin_exemption(tmp_path) -> None:
    from lomax_modern.engine.contact import hurt_sources

    state = _state(tmp_path)
    sources = list(hurt_sources(state))
    assert [s.ignores_spin_exemption for s in sources] == [True]
    assert sources[0].closed and not sources[0].stompable


def test_a_landing_from_above_is_hurt_not_bounced(tmp_path) -> None:
    state = _state(tmp_path)
    _hero_at(state, 1475, 716, vy=3.0, on_ground=False)  # descending onto the strip
    step_contact(state)
    assert state.hurt_timer == 180 and not state.helmet
    assert state.player.vy == -5.0  # the hurt's hop, not the stomp's -4.0 bounce
    assert "effect helmet lost" in state.contacts[-1]


def test_knock_back_is_away_from_the_spike_x(tmp_path) -> None:
    left, right = _state(tmp_path), _state(tmp_path)
    _hero_at(left, 1460, 735)  # left of x = 1475: pushed left
    _hero_at(right, 1490, 735)
    step_contact(left)
    step_contact(right)
    assert left.player.knockback_vx == -2.5 and right.player.knockback_vx == 2.5


def test_without_a_helmet_the_hero_dies_with_the_strip_as_cause(tmp_path) -> None:
    state = _state(tmp_path)
    state.helmet = state.helmet_flying = False
    _hero_at(state, 1475, 735)
    step_contact(state)
    assert state.death_timer == 300 and state.hurt_by == HURT_BY_SPIKES


def test_an_immune_or_dying_hero_is_skipped(tmp_path) -> None:
    state = _state(tmp_path)
    state.hurt_timer = 50  # inside the 180 ticks
    _hero_at(state, 1475, 735)
    step_contact(state)
    assert state.hurt_timer == 50 and not state.contacts


def test_the_ceiling_strip_uses_its_own_box_and_is_drawn_mirrored(tmp_path) -> None:
    state = _state(tmp_path, FLOOR_AT, CEIL_AT)
    floor, ceil = state.entities.spikes
    assert (floor.box, ceil.box) == (FLOOR_BOX, CEIL_BOX)
    _hero_at(
        state, 900, 300 + 3 + 41
    )  # hero top = ceiling box bottom (y + 3), touching
    step_contact(state)
    assert "spikes 1" in state.contacts[-1]
    # drawn through the generic placed-sprite path: rows reversed for the 0x10 keyframe flag
    sprites = {
        sp.entry.y: sp for sp in state.level.placed_sprites if sp.entry.name == "Spikes"
    }
    assert SPIKE[6] == bytes([1, 2, 3, 4, 5, 6]) and SPIKE_CEIL[7] == 0x10
    assert sprites[735].indices == (1, 2, 3, 4, 5, 6)
    assert sprites[300].indices == (4, 5, 6, 1, 2, 3)  # a swapped mirror fails
    assert sprites[735].palette_slot == sprites[300].palette_slot == 6
    assert (sprites[735].x, sprites[735].y) == (1475 - 23, 735 - 40)
    assert (sprites[300].x, sprites[300].y) == (900 - 24, 300 - 18)


def test_census_counts_spikes_as_drawn_not_missing(tmp_path) -> None:
    level = lv08_level(tmp_path, [FLOOR_AT, CEIL_AT])
    report = level.placement_report
    assert report is not None and not report.missing
    assert (report.drawn, report.hidden_count) == (
        2,
        1,
    )  # both strips; the Start is hidden


def test_new_spikes_and_report(tmp_path) -> None:
    state = _state(tmp_path, FLOOR_AT, CEIL_AT)
    strips = new_spikes(state.level)
    assert [(s.index, s.x, s.y) for s in strips] == [(0, 1475, 735), (1, 900, 300)]
    assert all(s.ignores_spin_exemption for s in strips)
    assert "spikes: 2 placements" in spikes_report(state)
    assert (
        spikes_report(_state(tmp_path, (1, 250, 150, 0, (1, 2, 3, 4, 0), None))) == ""
    )
