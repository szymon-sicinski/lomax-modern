"""FL102 (§2.47.d): the tree-push pose is held by a sticky pointer.  Synthetic worlds only."""

from __future__ import annotations

import json

from lomax_modern.engine import Input
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from lomax_modern.engine.trees import FALL_VEL
from tests.unit.test_push_pose import _pushing_state, _walk_until_armed
from tests.unit.test_trees_world import IDLE, RIGHT

LEFT = Input(left=True)


def _tags_while_pushing(state, ticks):
    out = []
    for _ in range(ticks):
        state.tick(RIGHT)
        out.append((select_clip(state.player), state.support.push_flag))
    return out


def test_pose_never_drops_to_walk_or_stand_between_push_ticks(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    seen = _tags_while_pushing(state, 50)
    tree = state.entities.falling_trees[0]
    assert tree.vel < FALL_VEL  # still the solid-box stage: a sustained push
    assert any(flag for _clip, flag in seen)  # the engine's 0x200000 ticks do occur
    assert all(clip[0] == "PUSH" for clip, _flag in seen[: -1 if tree.vel else None]), seen


def test_without_the_flag_tick_hold_the_0x200000_tick_shows_the_ordinary_pose(
    tmp_path, monkeypatch
):
    from lomax_modern.engine import state as state_module

    monkeypatch.setattr(state_module, "PUSH_HOLD_THROUGH_FLAG_TICK", False)
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    seen = _tags_while_pushing(state, 12)
    assert any(clip[0] != "PUSH" and flag for clip, flag in seen)


def test_a_fresh_contact_on_a_0x200000_tick_does_not_show_push(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    state.player.push_shown, state.player.push_phase, state.player.push_tree = False, 0, -1
    state.support.push_flag = True
    state._step_push(True)
    assert not state.player.push_shown


def test_unarmed_tick_with_moving_hero_keeps_the_pose_and_the_clip_phase(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    for _ in range(12):
        state.tick(RIGHT)
    # find a tick where the contact is not armed this tick but the pointer is held
    held = []
    for _ in range(40):
        state.tick(RIGHT)
        if state.support.pushed is None:
            held.append(select_clip(state.player))
    assert held, "the engine no longer has an unarmed tick: re-derive the test"
    assert all(tag == "PUSH" for tag, _ in held)


def test_pose_advances_one_pose_per_four_shown_ticks_without_restarting(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    poses = [select_clip(state.player)[1]]  # the first armed tick shows pose 0
    for _ in range(40):
        state.tick(RIGHT)
        if state.player.push_shown:
            poses.append(select_clip(state.player)[1])
    shown = len(poses)
    assert poses == [(t // 4) % 14 for t in range(shown)]
    assert max(poses) >= 6  # more than the 2 poses of the per-tick contact


def test_release_clears_only_when_vx_is_zero_and_the_tree_is_still(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    for _ in range(3):
        state.tick(RIGHT)
    cleared_at = None
    for i in range(60):
        state.tick(IDLE)
        if state.player.push_tree < 0:
            cleared_at = i
            break
        # the pointer is held: the hero is still sliding or the trunk is moving
        tree = state.entities.falling_trees[0]
        assert state.player.vx != 0.0 or tree.speed != 0
    assert cleared_at is not None
    assert state.player.vx == 0.0
    state.tick(IDLE)
    assert select_clip(state.player) == ("STA1", 0)


def test_a_moving_tree_holds_the_pointer_with_vx_zero(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    tree = state.entities.falling_trees[0]
    state.tick(RIGHT)
    assert state.player.push_tree == 0
    state.player.vx = 0.0
    tree.speed = 5  # +0x4C != 0 [H]
    state.support.pushed, state.support.push_flag = None, False
    state._step_push(True)
    assert state.player.push_tree == 0 and state.player.push_shown
    tree.speed = 0
    state._step_push(True)
    assert state.player.push_tree < 0  # the tick that ends vx = 0 and +0x4C = 0 clears it
    state._step_push(True)
    assert not state.player.push_shown


def test_turning_away_from_the_trunk_ends_the_pose(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    for _ in range(3):
        state.tick(RIGHT)
    assert state.player.push_tree == 0
    for _ in range(12):
        state.tick(LEFT)
    assert state.player.push_tree < 0
    assert select_clip(state.player)[0] != "PUSH"


def test_jumping_while_pushing_drops_the_pointer(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    for _ in range(3):
        state.tick(RIGHT)
    assert state.player.push_tree == 0
    state.player.on_ground = False
    state._step_push(True)
    assert state.player.push_tree < 0 and not state.player.push_shown
    assert state.player.push_phase == 0


def test_the_pointer_ends_when_the_tree_leaves_its_solid_stage(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    state.tick(RIGHT)
    assert state.player.push_tree == 0
    state.entities.falling_trees[0].vel = FALL_VEL
    state._step_push(True)
    assert state.player.push_tree < 0


def test_sound_cadence_is_unchanged_while_the_pointer_holds(tmp_path):
    from lomax_modern.engine.sound import SND_PUSH

    state = _pushing_state(tmp_path)
    for _ in range(120):
        before = len(state.sounds)
        t = state.tick_count
        state.tick(RIGHT)
        got = [s for s in state.sounds[before:] if s.id == SND_PUSH]
        want = 1 if state.player.push_shown and t & 0x1F == 0 else 0
        assert len(got) == want, t


def test_snapshot_round_trip_keeps_the_pointer(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    for _ in range(3):
        state.tick(RIGHT)
    assert state.player.push_tree == 0
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    state.player.push_tree = -1
    restore(state, snap)
    assert state.player.push_tree == 0
    old = capture(state).to_dict()
    del old["push_tree"]
    assert Snapshot.from_dict(old).push_tree == -1  # old saves still load
