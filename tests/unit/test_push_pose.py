"""FL97 (§2.46.d C): the tree push pose ``PUSH`` and sound 0x25.  Synthetic worlds only."""

from __future__ import annotations

import json

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.render import camera, pose_origin, render_tiles
from lomax_modern.engine.sound import SND_PUSH
from lomax_modern.engine.state import (
    PLAYER_PUSH_ANIM,
    CameraRig,
    Snapshot,
    capture,
    restore,
    select_clip,
)
from lomax_modern.renderer import head_palette565
from tests.fixtures.synth import backdrop_world, main_world_with_clips
from tests.unit import test_rope_hang_art as art
from tests.unit.test_trees_world import FALL, IDLE, RIGHT, TILE_FLOOR, _state


def _pushing_state(tmp_path):
    state = _state(tmp_path, [FALL])
    state.entities.falling_trees[0].spawned = True
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = 150.0, float(TILE_FLOOR - p.height), 0, 0, True
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    return state


def _walk_until_armed(state):
    for _ in range(80):
        state.tick(RIGHT)
        if state.player.push_shown:
            return
    raise AssertionError("never armed")


def test_push_pose_follows_the_tick_from_the_first_armed_tick(tmp_path, monkeypatch):
    monkeypatch.setattr("lomax_modern.engine.state.PUSH_HOLD_THROUGH_FLAG_TICK", False)  # FL97 rule
    # The engine's walk-in ramps vx by 0.125 a tick, so the contact lasts 7 ticks before
    # |vx| > 1.0 sets state 0x200000 (§2.40.c); the pose index is (t // 4) % 14 over them.
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    poses = [select_clip(state.player)]
    while True:
        state.tick(RIGHT)
        if not state.player.push_shown:
            break
        poses.append(select_clip(state.player))
    assert PLAYER_PUSH_ANIM == "PUSH"
    assert len(poses) == 7 and all(tag == "PUSH" for tag, _ in poses)
    assert [pose for _, pose in poses] == [(t // 4) % 14 for t in range(len(poses))]


def test_push_clip_loops_over_14_poses_at_4_ticks_each(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    state.player.push_shown, state.player.push_phase = False, 0
    state.player.push_tree = -1  # FL102: a fresh pointer too
    poses = []
    for _ in range(120):  # armed support kept as is: a sustained push
        state._step_push(True)
        poses.append(select_clip(state.player)[1])
    assert poses == [(t // 4) % 14 for t in range(120)]
    assert max(poses) == 13 and state.player.push_phase < 14 * 256


def test_sound_0x25_only_on_every_32nd_tick_while_pushing(tmp_path):
    state = _pushing_state(tmp_path)
    for _ in range(200):
        before = len(state.sounds)
        t = state.tick_count
        state.tick(RIGHT)
        got = [s for s in state.sounds[before:] if s.id == SND_PUSH]
        want = 1 if state.player.push_shown and t & 0x1F == 0 else 0
        assert len(got) == want, t
    assert any(s.id == SND_PUSH for s in state.sounds)


def test_releasing_the_key_returns_to_stand(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    for _ in range(3):
        state.tick(RIGHT)
    assert select_clip(state.player)[0] == "PUSH"
    for _ in range(40):  # the slide (vx decays 0.094 a tick) still presses into the box
        state.tick(IDLE)
        if not state.player.push_shown:
            break
    assert not state.player.push_shown and state.player.push_phase == 0
    assert select_clip(state.player)[0] != "PUSH"
    for _ in range(40):
        state.tick(IDLE)
    assert select_clip(state.player) == ("STA1", 0)


def test_push_flag_contact_does_not_select_push(tmp_path, monkeypatch):
    monkeypatch.setattr("lomax_modern.engine.state.PUSH_HOLD_THROUGH_FLAG_TICK", False)  # FL97 rule
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    assert state.support.pushed is state.entities.falling_trees[0]
    state.support.push_flag = True  # state 0x200000: the LND1 branch, not PUSH
    state._step_push(True)
    assert not state.player.push_shown and state.player.push_phase == 0


def test_airborne_hero_is_not_pushing(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    state.player.on_ground = False
    state._step_push(True)
    assert not state.player.push_shown


def test_snapshot_round_trip_keeps_the_push_state(tmp_path):
    state = _pushing_state(tmp_path)
    _walk_until_armed(state)
    for _ in range(3):
        state.tick(RIGHT)
    shown, phase = state.player.push_shown, state.player.push_phase
    assert shown and phase > 0
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    state.player.push_shown, state.player.push_phase = False, 0
    restore(state, snap)
    assert (state.player.push_shown, state.player.push_phase) == (shown, phase)
    old = capture(state).to_dict()
    del old["push_shown"], old["push_phase"]
    assert Snapshot.from_dict(old).push_phase == 0  # old saves still load


# --- the renderer: PUSH goes through level.clip_pose / clip_overlay like any other clip ---


def _push_scene(tmp_path, pose: int):
    clips = (
        (
            "PUSH",
            (
                art._helmet(1, art.HELMET_AT_A),
                art._body(1),
                art._helmet(2, art.HELMET_AT_B),
                art._body(2),
            ),
        ),
    )
    (tmp_path / "MAIN.WLD").write_bytes(main_world_with_clips(clips, art._sprites()))
    (tmp_path / "D.WLD").write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    level = load_level(tmp_path / "D.WLD")
    state = new_game_state(level, spawn_x=64.0, spawn_y=64.0)
    state.helmet = True
    state.player.on_ground = True
    state.player.push_shown, state.player.push_phase = True, pose << 8
    assert select_clip(state.player) == ("PUSH", pose)
    return level, state


def _helmet_expected(level, state, bare, at, value):
    palette = head_palette565(level.sections[level.playfield].head, art.HELMET_SLOT)
    cam_x, cam_y = camera(level, state.player, 320, 240, state.camera)
    ox, oy = pose_origin(state.player)
    expected = list(bare.pixels)
    for row in range(2):  # the 3x2 layer sits off the body's centre line: asymmetric
        for column in range(3):
            i = (oy - cam_y + at[1] + row) * bare.width + ox - cam_x + at[0] + column
            expected[i] = palette.word(value)
    return expected


def test_push_pose_layers_draw_each_through_its_own_palette_slot(tmp_path):
    for pose, at, value in ((0, art.HELMET_AT_A, 9), (1, art.HELMET_AT_B, 10)):
        level, state = _push_scene(tmp_path, pose)
        assert [p.step for p in level.clips["PUSH"]] == [1, 2]
        state.helmet = False
        bare = render_tiles(level, state)
        state.helmet = True
        frame = render_tiles(level, state)
        assert frame.pixels == _helmet_expected(level, state, bare, at, value)
        assert frame.pixels != bare.pixels
