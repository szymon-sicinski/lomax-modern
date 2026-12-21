"""S0-20 part A: weapon selection 4 (``BUI1``) — the key, the gate, the use, the hop, the clip.

``docs/file-formats.md`` §2.45.b-d / §2.45.l.  Synthetic levels and art only; the numbers are the
spec's known answers.  ``U`` is the tick the use ran (U+j = j ticks later).
"""

from __future__ import annotations

import dataclasses
import json
import math
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, select_clip
from lomax_modern.engine.bui1 import BUI1_SPAWN_POS
from lomax_modern.engine.render import camera, pose_origin, render_tiles
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.input import (
    DEFAULT_KEYMAP,
    ORIGINAL_KEYMAP,
    SDL_SCANCODE_Q,
    SDLK_q,
    scancode_key,
)
from lomax_modern.renderer import head_palette565
from tests.fixtures.synth import (
    anim_frames_payload,
    backdrop_world,
    main_world_with_clips,
)
from tests.unit.test_contact import _enemy, _hero
from tests.unit.test_wheel_state import _state as _grounded_state

PRESS = Input(weapon=True)
IDLE = Input()
SND = 0x31
HOP_VY = [
    -237568, -212992, -188416, -163840, -139264, -114688, -90112, -65536, -40960, -16384,
    8192, 32768, 57344, 81920, 106496, 131072, 155648, 180224, 204800, 229376, 253952,
]  # fmt: skip
HOP_DY = [
    -4,
    -7,
    -10,
    -13,
    -15,
    -17,
    -18,
    -19,
    -20,
    -20,
    -20,
    -19,
    -18,
    -17,
    -15,
    -13,
    -11,
    -8,
    -5,
    -2,
]


def _armed(tmp_path: Path, *, count: int = 5, select: int = 4):
    state = _grounded_state(tmp_path)
    state.weapon_select = select
    state.weapon_counts[4] = count
    state.sounds.clear()
    return state


def _sub(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    path.mkdir()
    return path


def _uses(state) -> int:
    return sum(1 for s in state.sounds if s.id == SND)


def _use_then(state, ticks: int) -> list[tuple[str, int]]:
    """Press at U, then ``ticks`` idle ticks; the clip drawn after U, U+1, ..."""
    seen = []
    state.tick(PRESS)
    seen.append(select_clip(state.player))
    for _ in range(ticks):
        state.tick(IDLE)
        seen.append(select_clip(state.player))
    return seen


# --- B1: the key ----------------------------------------------------------------------------


@pytest.mark.parametrize("keymap", [DEFAULT_KEYMAP, ORIGINAL_KEYMAP])
def test_q_is_the_weapon_key_in_both_layouts_by_keysym_and_scancode(keymap) -> None:
    assert keymap.update({SDLK_q}, set()).weapon
    assert keymap.update({scancode_key(SDL_SCANCODE_Q)}, set()).weapon
    assert keymap.update(set(), {SDLK_q}).weapon  # a tap inside one poll
    assert keymap.update(set(), set()) == Input()
    assert keymap.update({SDLK_q}, set()) == Input(
        weapon=True
    )  # nothing else rides along


def test_a_held_key_uses_one_charge_only(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    for _ in range(80):  # held through the whole clip and past it
        state.tick(PRESS)
    assert state.weapon_counts[4] == 4 and _uses(state) == 1


def test_the_press_edge_is_taken_from_the_true_previous_raw_tick(
    tmp_path: Path,
) -> None:
    state = _armed(tmp_path)
    state.prev_weapon_raw = True  # held from before
    state.tick(PRESS)
    assert state.weapon_counts[4] == 5
    state.tick(IDLE)
    state.tick(PRESS)
    assert state.weapon_counts[4] == 4


# --- B2: the gate and the use ---------------------------------------------------------------


def test_the_hop_table(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    p = state.player
    y0 = p.y
    assert p.on_ground
    state.tick(PRESS)  # j = 0
    for j in range(20):
        assert round(p.vy * 65536) == HOP_VY[j], j
        assert math.floor(p.y - y0) == HOP_DY[j], j
        assert not p.on_ground, j
        state.tick(IDLE)
    # j = 20: the pre-landing row is vy +253 952 / y0 + 2, which snaps to the floor
    assert HOP_VY[20] == 253952
    assert p.on_ground and p.y == y0


def test_the_use_spends_one_charge_plays_the_sound_and_launches(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS)
    p = state.player
    assert state.weapon_counts[4] == 4
    assert [(s.id, s.tick) for s in state.sounds] == [(SND, 0)]
    assert state.sounds[0].x is not None  # positional at the hero
    assert p.bui1_active and not p.on_ground
    assert p.vy == -4.0 + 0.375  # the launch, then this tick's gravity
    assert p.jump_lockout == 0 and p.jump_straight is False


def test_the_launch_resets_the_hold_counter_the_lockout_and_the_jump_kind(
    tmp_path: Path,
) -> None:
    """Stale values would show: a lockout > 1 freezes gravity, a positive hold lifts vy."""
    state = _armed(tmp_path)
    p = state.player
    p.jump_hold, p.jump_lockout, p.jump_straight = 0x4000, 7, True
    state.tick(Input(weapon=True, jump=True))
    assert p.vy == -4.0 + 0.375  # not frozen (lockout 0), no hold-to-rise (hold 0)
    assert p.jump_lockout == 0 and p.jump_hold == 0 and p.jump_straight is False


def test_charges_count_down_5_to_0_then_nothing_happens(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    for expected in (4, 3, 2, 1, 0):
        state.tick(PRESS)
        assert state.weapon_counts[4] == expected
        for _ in range(25):  # the next press is 26 ticks after this one: a full use
            state.tick(IDLE)
    assert _uses(state) == 5
    sounds, y = len(state.sounds), state.player.y
    state.tick(PRESS)
    p = state.player
    assert state.weapon_counts[4] == 0  # no wrap to 65535 / -1
    assert len(state.sounds) == sounds and not p.bui1_active and not p.bui1_tag
    assert p.on_ground and p.y == y and p.vy == 0.0
    assert state.weapon_select == 4  # the weapon stays selected


def test_a_selection_other_than_4_does_nothing(tmp_path: Path) -> None:
    state = _armed(tmp_path, select=1)
    state.weapon_counts[1] = 3
    state.tick(PRESS)
    assert state.weapon_counts[4] == 5 and state.weapon_counts[1] == 3
    assert not state.sounds and not state.player.bui1_active and state.player.on_ground


def test_no_helmet_is_needed(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    assert not state.helmet
    state.tick(PRESS)
    assert state.weapon_counts[4] == 4 and state.player.bui1_active
    state2 = _armed(_sub(tmp_path, "h"))
    state2.helmet = True
    state2.tick(PRESS)
    assert state2.weapon_counts[4] == 4 and state2.player.bui1_active


def test_airborne_use_spends_a_charge_and_changes_no_velocity(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _hero(state, 64, 30, vy=-1.0, vx=1.5)
    state.tick(PRESS)
    p = state.player
    assert state.weapon_counts[4] == 4 and _uses(state) == 1 and p.bui1_active
    assert p.vy == -1.0 + 0.375  # gravity only, no -4.0
    assert not p.on_ground


def test_ducking_launches(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(Input(down=True))
    assert state.player.duck_shown and state.player.on_ground
    state.tick(Input(down=True, weapon=True))
    p = state.player
    assert not p.on_ground and p.vy == -4.0 + 0.375  # unlike the helmet throw's hop
    assert state.weapon_counts[4] == 4


def test_the_gate_ignores_spin(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _hero(state, 64, 30, vy=0.0)
    state.player.spin_air = True
    assert state.player.spin_active
    state.tick(PRESS)
    assert state.weapon_counts[4] == 4 and state.player.bui1_active
    assert select_clip(state.player)[0] == "BUI1"  # row 5 outranks SPIN (row 7)


def test_refused_while_a_throw_is_in_flight(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.helmet = True
    state.tick(Input(throw=True))
    assert state.player.throw_active
    state.tick(PRESS)
    assert (
        state.weapon_counts[4] == 5
        and not state.player.bui1_active
        and _uses(state) == 0
    )
    # and a throw started on the very tick of the press wins: the throw block runs first
    other = _armed(_sub(tmp_path, "b"))
    other.helmet = True
    other.tick(Input(throw=True, weapon=True))
    assert other.weapon_counts[4] == 5 and not other.player.bui1_active


def test_a_press_while_the_wheel_is_open_is_lost_not_buffered(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(Input(select=True))
    assert state.wheel is not None
    for _ in range(31):  # the key goes down while the wheel is open and stays down
        state.tick(PRESS)
        assert state.weapon_counts[4] == 5 and not state.player.bui1_active
    state.tick(Input(select=True, weapon=True))  # Tab again closes it
    for _ in range(100):
        if state.wheel is None:
            break
        state.tick(PRESS)
    assert state.wheel is None
    for _ in range(3):  # the hero runs again with the key still held: not a new press
        state.tick(PRESS)
    assert state.weapon_counts[4] == 5 and _uses(state) == 0
    state.tick(IDLE)
    state.tick(PRESS)  # a real new press now fires
    assert state.weapon_counts[4] == 4 and _uses(state) == 1


def _hurt(tmp_path: Path, *, helmet: bool):
    state = _armed(tmp_path)
    state.helmet = helmet
    e = _enemy(state, int(state.player.centre_x) - 6)
    assert e is not None
    state.tick(IDLE)
    return state


def test_refused_while_hurt_and_the_held_key_does_not_fire_afterwards(
    tmp_path: Path,
) -> None:
    state = _hurt(tmp_path, helmet=True)
    assert state.hurt_timer > 0
    state.tick(PRESS)  # lost, not buffered
    assert state.weapon_counts[4] == 5 and not state.player.bui1_active
    for _ in range(300):  # hold the key through the whole window and after it
        state.tick(PRESS)
    assert (
        state.hurt_timer == 0
    )  # the window is over, the key is still held: not a new press
    assert state.weapon_counts[4] == 5 and _uses(state) == 0


def test_refused_while_dying(tmp_path: Path) -> None:
    state = _hurt(tmp_path, helmet=False)
    assert state.death_timer > 0
    state.tick(PRESS)
    assert (
        state.weapon_counts[4] == 5
        and not state.player.bui1_active
        and _uses(state) == 0
    )


# --- B3: the clip ---------------------------------------------------------------------------


def test_the_clip_runs_6_poses_at_rate_64_and_holds(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    p = state.player
    assert select_clip(p)[0] != "BUI1"
    seen = []
    state.tick(PRESS)
    seen.append((select_clip(p), p.bui1_pos, p.bui1_active))
    for _ in range(24):
        state.tick(IDLE)
        seen.append((select_clip(p), p.bui1_pos, p.bui1_active))
    for j, (clip, pos, active) in enumerate(seen):
        want_pos = min(64 * j, 0x5FF)
        assert pos == want_pos, j  # U+24 holds at 0x5FF (not 0x600)
        assert clip == ("BUI1", min(want_pos >> 8, 5)), j
        assert active is (j < 24), j  # cleared at the end of U+24
    assert [s[0][1] for s in seen][::4] == [0, 1, 2, 3, 4, 5, 5]  # a pose per 4 ticks
    assert seen[3][1] == 192 and seen[4][1] == 256  # U+4 starts pose 1
    assert seen[23][1] == 0x5C0 and seen[24][1] == 0x5FF


def test_the_clip_is_replaced_by_the_normal_selector_at_u_plus_25(
    tmp_path: Path,
) -> None:
    state = _armed(tmp_path)
    seen = _use_then(state, 26)
    assert seen[24][0] == "BUI1"  # drawn through U+24 (the clear leaves the clip alone)
    assert seen[25][0] != "BUI1" and seen[26][0] != "BUI1"


def test_the_spawn_tick_predicate_is_u_plus_18_only(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    hits = []
    state.tick(PRESS)
    for j in range(1, 60):
        state.tick(IDLE)
        if state.player.bui1_spawn_tick:
            hits.append((j, state.player.bui1_pos))
    assert hits == [(18, BUI1_SPAWN_POS)] and BUI1_SPAWN_POS == 0x480


@pytest.mark.parametrize("j", range(2, 25))
def test_a_fresh_press_during_the_clip_is_refused(tmp_path: Path, j: int) -> None:
    """U+2 .. U+24 (U+1 cannot be a fresh edge: the use tick held the key)."""
    state = _armed(tmp_path)
    state.tick(PRESS)
    for _ in range(j - 1):
        state.tick(IDLE)
    state.tick(PRESS)  # U+j, a new press
    assert state.weapon_counts[4] == 4 and _uses(state) == 1
    assert state.player.bui1_active is (
        j < 24
    )  # the selector clears it at the end of U+24


def test_u_plus_25_wastes_a_charge_and_starts_no_clip(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS)
    for _ in range(24):
        state.tick(IDLE)
    p = state.player
    assert (
        not p.bui1_active and p.on_ground
    )  # U+24 done; the hero has stood again since U+20
    state.tick(PRESS)  # U+25: the gate passes
    assert state.weapon_counts[4] == 3 and _uses(state) == 2  # a charge for nothing
    assert p.vy == -4.0 + 0.375 and not p.on_ground  # it still launches
    assert not p.bui1_active  # the selector cleared the bit again at once
    assert select_clip(p) == (
        "BUI1",
        5,
    )  # no new clip was set: the finished one is still drawn
    spawns = 0
    for _ in range(60):
        state.tick(IDLE)
        spawns += state.player.bui1_spawn_tick
    assert spawns == 0  # pos never reaches 0x480 again: no bubble


def test_a_full_use_is_possible_at_u_plus_26(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS)
    for _ in range(25):
        state.tick(IDLE)
    state.tick(PRESS)  # U+26
    assert state.weapon_counts[4] == 3 and state.player.bui1_active
    hits = 0
    for _ in range(40):
        state.tick(IDLE)
        hits += state.player.bui1_spawn_tick
    assert hits == 1


def test_row_5_priority_in_the_pure_selector(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    p = state.player
    p.bui1_tag, p.bui1_pos = True, 0x2C0
    p.hurt_clip = "OUCH"
    assert select_clip(p) == ("BUI1", 2)  # above the hurt clip
    p.hurt_clip, p.spin_air, p.on_ground = "", True, False
    assert select_clip(p) == ("BUI1", 2)  # above SPIN and the air clips
    p.throw_active, p.throw_clip, p.throw_phase = True, "THR1", 0
    assert select_clip(p) == ("THR1", 0)  # below the throw
    p.throw_active, p.spin_air = False, False
    p.on_pad, p.jump_straight, p.vy = True, True, -2.0
    assert select_clip(p)[0] == "JPAD"  # below JPAD
    p.wheel_shown = True
    assert select_clip(p)[0] == "WAHL"  # below WAHL


def test_a_throw_over_the_clip_restarts_it_at_pose_0(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.helmet = True
    state.tick(PRESS)
    for _ in range(5):
        state.tick(IDLE)
    assert state.player.bui1_pos == 320
    state.tick(Input(throw=True))
    assert select_clip(state.player)[0].startswith("THR") and not state.player.bui1_tag
    for _ in range(40):
        state.tick(IDLE)
        if select_clip(state.player)[0] == "BUI1":
            break
    assert (
        state.player.bui1_pos < 320
    )  # 0x416110: a clip that is not BUI1 is set from pose 0


def test_hurt_does_not_stop_the_clip_nor_clear_the_bit(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.helmet = True
    state.tick(PRESS)
    for _ in range(3):
        state.tick(IDLE)
    p = state.player
    _enemy(state, int(p.centre_x), y=int(p.y + p.height))  # on top of the hopping hero
    state.tick(IDLE)
    assert state.hurt_timer > 0 and state.player.bui1_active
    pos = state.player.bui1_pos
    state.tick(IDLE)
    assert state.player.bui1_pos == pos + 64  # keeps running while hurt
    assert select_clip(state.player)[0] == "BUI1"  # and outranks OUCH


# --- Snapshot -------------------------------------------------------------------------------


def test_snapshot_round_trips_the_bui1_fields(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS)
    for _ in range(9):
        state.tick(IDLE)
    snap = capture(state)
    assert (
        snap.bui1_active
        and snap.bui1_tag
        and snap.bui1_pos == 576
        and snap.prev_weapon_raw is False
    )
    assert Snapshot.from_dict(json.loads(json.dumps(snap.to_dict()))) == snap
    fresh = _armed(_sub(tmp_path, "f"))
    restore(fresh, Snapshot.from_dict(json.loads(json.dumps(snap.to_dict()))))
    p = fresh.player
    assert (p.bui1_active, p.bui1_tag, p.bui1_pos) == (True, True, 576)
    assert capture(fresh) == snap
    old = snap.to_dict()
    for key in ("bui1_active", "bui1_tag", "bui1_pos", "bui1_fin", "prev_weapon_raw"):
        del old[key]
    assert not Snapshot.from_dict(old).bui1_active  # old saves load


# --- layers: every layer of a BUI1-like pose through its own chunk's palette slot -------------

BODY0, BODY1, BODY2 = 4, 5, 7
OVERLAY_SLOT, EXTRA_A, EXTRA_B = 6, 2, 3


def _bui1_clip() -> tuple:
    body = lambda s, at: (s, 1, *at, 0x80)  # closes the pose
    overlay = lambda s, at: (s, 1, *at, 0x01)  # flag slot 1: the worn helmet
    extra = lambda s, at: (s, 1, *at, 0x00)
    return (
        # pose 0: overlay first, then the closing body layer
        overlay(4, (-2, -6)),
        body(1, (-3, -4)),
        # pose 1: one extra, then the body
        extra(5, (2, -6)),
        body(2, (-3, -4)),
        # pose 2: overlay, two extras on different slots, the body last
        overlay(4, (-1, -6)),
        extra(5, (-6, -5)),
        extra(6, (3, -7)),
        body(3, (-3, -4)),
    )


def _bui1_sprites() -> tuple[bytes, ...]:
    def body(base, _slot):
        return bytes(base + c + 6 * r for r in range(4) for c in range(6))

    return (
        anim_frames_payload(0, (body(20, 0),), width=6, height=4, flags=BODY0),
        anim_frames_payload(1, (body(40, 0),), width=6, height=4, flags=BODY1),
        anim_frames_payload(2, (body(60, 0),), width=6, height=4, flags=BODY2),
        anim_frames_payload(
            3, (bytes([90, 91, 92, 93, 94, 95]),), width=3, height=2, flags=OVERLAY_SLOT
        ),
        anim_frames_payload(
            4, (bytes([100, 101, 102, 103]),), width=2, height=2, flags=EXTRA_A
        ),
        anim_frames_payload(
            5, (bytes([110, 111, 112, 113]),), width=2, height=2, flags=EXTRA_B
        ),
    )


def _layer_scene(tmp_path: Path, pose: int, *, helmet: bool):
    (tmp_path / "MAIN.WLD").write_bytes(
        main_world_with_clips((("BUI1", _bui1_clip()),), _bui1_sprites())
    )
    path = tmp_path / "D.WLD"
    path.write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    level = load_level(path)
    state = new_game_state(level, spawn_x=64.0, spawn_y=64.0)
    state.helmet = helmet
    state.player.bui1_tag, state.player.bui1_pos = True, pose << 8
    assert select_clip(state.player) == ("BUI1", pose)
    return level, state


def _expected(level, pose: int, *, helmet: bool):
    body = level.clip_pose("BUI1", pose)
    layers = [
        (o.dx, o.dy, o.pixels.width, o.pixels.indices, o.palette_slot)
        for o in level.clip_extras("BUI1", pose)
    ]
    if helmet:
        layers += [
            (o.dx, o.dy, o.pixels.width, o.pixels.indices, o.palette_slot)
            for o in level.clip_overlay("BUI1", pose)
        ]
    layers.append(
        (body.dx, body.dy, body.pixels.width, body.pixels.indices, body.palette_slot)
    )
    return layers


def _paint(level, state, frame, layers) -> dict[tuple[int, int], int]:
    head = level.sections[level.playfield].head
    cam_x, cam_y = camera(level, state.player, 320, 240, state.camera)
    ox, oy = pose_origin(state.player)
    painted: dict[tuple[int, int], int] = {}
    for dx, dy, width, indices, slot in layers:
        palette = head_palette565(head, slot)
        for k, index in enumerate(indices):
            if index:
                painted[(ox + dx + k % width - cam_x, oy + dy + k // width - cam_y)] = (
                    palette.word(index)
                )
    return painted


def test_bui1_is_a_per_pose_clip_with_each_layer_on_its_own_slot(
    tmp_path: Path,
) -> None:
    level, _ = _layer_scene(tmp_path, 0, helmet=True)
    assert len(level.clips["BUI1"]) == 3  # one pose per 0x80-closed run
    assert [len(level.clip_extras("BUI1", i)) for i in range(3)] == [0, 1, 2]
    assert [len(level.clip_overlay("BUI1", i)) for i in range(3)] == [1, 0, 1]
    assert [level.clip_pose("BUI1", i).palette_slot for i in range(3)] == [
        BODY0,
        BODY1,
        BODY2,
    ]
    assert level.clip_overlay("BUI1", 0)[0].palette_slot == OVERLAY_SLOT
    assert {o.palette_slot for o in level.clip_extras("BUI1", 2)} == {EXTRA_A, EXTRA_B}


@pytest.mark.parametrize("pose", range(3))
def test_every_layer_of_every_pose_is_drawn_through_its_own_slot(
    tmp_path: Path, pose: int
) -> None:
    level, state = _layer_scene(tmp_path, pose, helmet=True)
    frame = render_tiles(level, state)
    painted = _paint(level, state, frame, _expected(level, pose, helmet=True))
    assert painted
    for (x, y), word in painted.items():
        assert frame.pixels[y * frame.width + x] == word, (pose, x, y)


def test_the_helmet_overlay_is_drawn_only_while_the_helmet_is_worn(
    tmp_path: Path,
) -> None:
    level, state = _layer_scene(tmp_path, 2, helmet=False)
    bare = render_tiles(dataclasses.replace(level, overlays={}), state)
    assert (
        render_tiles(level, state).pixels == bare.pixels
    )  # no helmet: the overlay is skipped
    state.helmet = True
    assert render_tiles(level, state).pixels != bare.pixels


def test_bui1_mirrors_with_the_facing(tmp_path: Path) -> None:
    level, state = _layer_scene(tmp_path, 1, helmet=False)
    right = render_tiles(level, state)
    state.player.facing = -1
    assert render_tiles(level, state).pixels != right.pixels
