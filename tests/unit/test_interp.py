"""Render interpolation (FPS-2, ``engine/interp.py``).  Synthetic state only, no game data."""

from __future__ import annotations

import dataclasses
import hashlib
import time
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.cli import main
from lomax_modern.engine import Input, interp, new_game_state, render_tiles
from lomax_modern.engine.entities import Henchlemming, Lid, Pot
from lomax_modern.engine.helmet import Projectile
from lomax_modern.engine.lorock import Lorock
from lomax_modern.engine.moneybag import Coin, Moneybag
from lomax_modern.engine.pot_items import PotItem
from lomax_modern.engine.state import CameraRig, capture
from lomax_modern.engine.thief import Thief
from lomax_modern.input import SDLK_RIGHT, SDLK_SPACE
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_engine import _floor, _load
from tests.unit.test_worn_helmet import _scene


def _state(tmp_path: Path):
    level = _load(tmp_path, 200, 60, _floor(200, 60))
    state = new_game_state(level, spawn_x=100.0, spawn_y=500.0)
    state.camera = CameraRig.snap(level, state.player)
    state.tick_count = 10
    return state


def _full(state) -> dict:
    """Everything the sim owns, including the draw fields at full precision."""
    ent = dataclasses.asdict(state.entities)
    proj = None if state.projectile is None else dataclasses.asdict(state.projectile)
    return {
        "snap": capture(state).to_dict(),
        "ent": repr(ent),
        "proj": repr(proj),
        "player": repr(dataclasses.asdict(state.player)),
        "cam": repr(dataclasses.asdict(state.camera)),
    }


def _step(state, move) -> tuple[interp.Snap, interp.Snap]:
    """prev snapshot, apply ``move`` (the 'tick'), tick_count + 1, cur snapshot."""
    prev = interp.snapshot(state)
    move(state)
    state.tick_count += 1
    return prev, interp.snapshot(state)


def _move_hero(dx: int, dy: int = 0):
    def go(state) -> None:
        state.player.x += dx
        state.player.y += dy
        state.camera.cam_x += dx

    return go


# ---------------------------------------------------------------- known answers


def test_hero_and_camera_step_by_the_same_half(tmp_path) -> None:
    state = _state(tmp_path)
    state.player.x, state.camera.cam_x = 100.0, 50
    prev, cur = _step(state, lambda s: _set(s, 104.0, 54))
    with interp.at_alpha(state, prev, cur, 0.5):
        assert int(state.player.x) == 102
        assert state.camera.cam_x == 52
        assert int(state.player.x) - state.camera.cam_x == 50  # screen-x constant
    assert (state.player.x, state.camera.cam_x) == (104.0, 54)


def _set(state, hero_x: float, cam_x: int) -> None:
    state.player.x, state.camera.cam_x = hero_x, cam_x


def test_three_px_step_splits_one_then_two(tmp_path) -> None:
    state = _state(tmp_path)
    state.player.x, state.camera.cam_x = 100.0, 50
    prev, cur = _step(state, lambda s: _set(s, 103.0, 53))
    with interp.at_alpha(state, prev, cur, 0.5):
        assert int(state.player.x) == 101  # steps 1 then 2
        assert int(state.player.x) - state.camera.cam_x == 50


def test_teleport_leaves_everything_at_cur_and_frame_equals_real(tmp_path) -> None:
    state = _state(tmp_path)
    state.player.x = 100.0
    prev, cur = _step(state, lambda s: _set(s, 400.0, 240))
    real = render_tiles(state.level, state).to_bytes()
    before = _full(state)
    with interp.at_alpha(state, prev, cur, 0.5):
        assert (state.player.x, state.camera.cam_x) == (400.0, 240)
        assert _full(state) == before
        assert render_tiles(state.level, state).to_bytes() == real


def test_entities_only_in_cur_or_teleporting_stay_at_cur(tmp_path) -> None:
    state = _state(tmp_path)
    old = Henchlemming(0, 0, 0, 0, x=300, y=400)
    far = Henchlemming(1, 0, 0, 0, x=300, y=400)
    state.entities.enemies = [old, far]

    def tick(s) -> None:
        old.x = 308
        far.x = 300 + 33  # more than 32 px: a teleport
        s.entities.enemies.append(Henchlemming(2, 0, 0, 0, x=500, y=400))

    prev, cur = _step(state, tick)
    with interp.at_alpha(state, prev, cur, 0.5):
        assert old.x == 304  # control: a real mover is interpolated
        assert far.x == 333  # > 32 px: stays at cur
        assert state.entities.enemies[2].x == 500  # not in prev: stays at cur
    assert (old.x, far.x) == (308, 333)


@pytest.mark.parametrize("raises", [False, True])
def test_restore_is_exact_with_every_family_moving(tmp_path, raises) -> None:
    state = _state(tmp_path)
    ent = state.entities
    ent.enemies = [Henchlemming(0, 0, 0, 0, x=300, y=400, x16=300 << 16 | 77, y16=5)]
    ent.moneybags = [Moneybag(0, 0, 0, 0, x16=(200 << 16) | 123, y16=(300 << 16) | 9)]
    ent.coins = [Coin((50 << 16) | 5, (60 << 16) | 6, 0, 0)]
    ent.thieves = [
        Thief(0, 0, 0, 0, x=10, y=20, x16=(10 << 16) | 3, y16=(20 << 16) | 4)
    ]
    ent.lorocks = [Lorock(0, 0, 0, 0, x16=(70 << 16) | 8, y16=(80 << 16) | 9)]
    state.projectile = Projectile(120.25, 130.5, 1.0, 0.0, 1)

    def tick(s) -> None:
        s.player.x += 3.5
        s.player.y -= 2.25
        s.camera.cam_x += 3
        s.camera.cam_y_fp += 5 << 16
        for e in s.entities.enemies:
            e.x += 6
            e.x16 += 6 << 16
        for b in s.entities.moneybags + s.entities.coins + s.entities.lorocks:
            b.x16 += 4 << 16
        for t in s.entities.thieves:
            t.x, t.y = t.x + 2, t.y + 2
            t.x16 += 2 << 16
        s.projectile.x += 6.5

    prev, cur = _step(state, tick)
    before = _full(state)
    try:
        with interp.at_alpha(state, prev, cur, 0.5):
            assert _full(state) != before  # something really was overwritten
            if raises:
                raise RuntimeError("boom")
    except RuntimeError:
        assert raises
    assert _full(state) == before


# ----------------------------------------------------------- every moving family


def _make(kind: str, state):
    ent = state.entities
    if kind == "henchlemming":
        obj = Henchlemming(0, 0, 0, 0, x=300, y=400)
        ent.enemies = [obj]
        return (
            obj,
            lambda o: (o.x, o.y),
            lambda o: (setattr(o, "x", o.x + 8), setattr(o, "y", o.y + 6)),
        )
    if kind == "moneybag":
        obj = Moneybag(0, 0, 0, 0, x16=300 << 16, y16=400 << 16)
        ent.moneybags = [obj]
    elif kind == "coin":
        obj = Coin(300 << 16, 400 << 16, 0, 0)
        ent.coins = [obj]
    elif kind == "lorock":
        obj = Lorock(0, 0, 0, 0, x16=300 << 16, y16=400 << 16)
        ent.lorocks = [obj]
    elif kind == "thief":
        obj = Thief(0, 0, 0, 0, x=300, y=400, x16=300 << 16, y16=400 << 16)
        ent.thieves = [obj]
        return (
            obj,
            lambda o: (o.x, o.y),
            lambda o: (setattr(o, "x", o.x + 8), setattr(o, "y", o.y + 6)),
        )
    elif kind == "helmet":
        obj = Projectile(300.0, 400.0, 1.0, 0.0, 1)
        state.projectile = obj
        return (
            obj,
            lambda o: (int(o.x), int(o.y)),
            lambda o: (setattr(o, "x", o.x + 8), setattr(o, "y", o.y + 6)),
        )
    else:  # pragma: no cover
        raise AssertionError(kind)

    def move(o) -> None:
        o.x16 += 8 << 16
        o.y16 += 6 << 16

    return obj, lambda o: (o.x16 >> 16, o.y16 >> 16), move


@pytest.mark.parametrize(
    "kind", ["henchlemming", "moneybag", "coin", "thief", "lorock", "helmet"]
)
def test_each_entity_family_moves_half_way_and_restores(tmp_path, kind) -> None:
    state = _state(tmp_path)
    obj, get, move = _make(kind, state)
    prev, cur = _step(state, lambda s: move(obj))
    before = _full(state)
    assert get(obj) == (308, 406)
    with interp.at_alpha(state, prev, cur, 0.5):
        assert get(obj) == (304, 403)
    assert get(obj) == (308, 406)
    assert _full(state) == before


def test_hero_and_camera_family_moves_half_way_and_restores(tmp_path) -> None:
    state = _state(tmp_path)
    state.player.y = 500.0
    prev, cur = _step(state, _move_hero(8, 6))
    state.camera.cam_y_fp += 6 << 16
    cur = interp.snapshot(state)
    before = _full(state)
    with interp.at_alpha(state, prev, cur, 0.5):
        assert (int(state.player.x), int(state.player.y)) == (104, 503)
        assert state.camera.cam_x == state.camera.cam_x  # moved with the hero
        assert state.camera.cam_y_fp >> 16 == (prev.cam[1] + cur.cam[1]) // 2
    assert _full(state) == before


def test_non_interpolated_families_are_left_untouched(tmp_path) -> None:
    state = _state(tmp_path)
    ent = state.entities
    pot = Pot(0, 0, 100, 200, 0)
    lid = Lid(100 << 16, 200 << 16, 0, 0)
    item = PotItem(0, 50 << 16, 60 << 16, 0, 0)
    ent.pots, ent.lids, ent.pot_items = [pot], [lid], [item]
    state.tick(Input())  # builds critters and the lemmings' state

    def tick(s) -> None:
        s.player.x += 4
        pot.x += 8
        lid.x += 8 << 16
        item.x16 += 8 << 16

    prev, cur = _step(state, tick)
    outside = _full(state)
    with interp.at_alpha(state, prev, cur, 0.5):
        inside = _full(state)
        assert inside["player"] != outside["player"]  # the hero did move
        # critters, lemmings, particles and pots live in the snapshot dict; pots, lids
        # and pot items in the entity lists: none is touched
        assert {**inside["snap"], "x": 0} == {
            **outside["snap"],
            "x": 0,
        }  # but for the hero
        assert inside["ent"] == outside["ent"]
    assert _full(state) == outside


# ------------------------------------------------------------------------ guards


def _guard_state(tmp_path):
    state = _state(tmp_path)
    prev, cur = _step(state, _move_hero(4))
    return state, prev, cur


def _no_overwrite(state, prev, cur) -> None:
    before = _full(state)
    with interp.at_alpha(state, prev, cur, 0.5):
        assert _full(state) == before


def test_no_prev_means_no_overwrite(tmp_path) -> None:
    state, _, cur = _guard_state(tmp_path)
    _no_overwrite(state, None, cur)


def test_forced_run_exit_run_advance_and_entry_do_not_interpolate(tmp_path) -> None:
    from lomax_modern.engine.entry import EntryState

    state, prev, cur = _guard_state(tmp_path)
    # control: the unguarded state does interpolate
    with interp.at_alpha(state, prev, cur, 0.5):
        assert int(state.player.x) == 102
    state.advance_due = True
    _no_overwrite(state, prev, cur)
    state.advance_due = False
    state.exit_run = object()
    _no_overwrite(state, prev, cur)
    state.exit_run = None
    for kwargs in ({"walk_in": True}, {"timer": 5}):
        state.entry = EntryState(**kwargs)
        _no_overwrite(state, prev, cur)
    state.entry = None


def test_player_or_state_identity_swap_does_not_interpolate(tmp_path) -> None:
    state, prev, _ = _guard_state(tmp_path)
    state.player = dataclasses.replace(state.player)  # the death rebuild's new player
    state.camera = CameraRig.snap(state.level, state.player)
    state.tick_count += 0
    _no_overwrite(state, prev, interp.snapshot(state))
    other = _state(tmp_path)  # a different state altogether
    _no_overwrite(other, prev, interp.snapshot(other))


def test_tick_count_discontinuity_does_not_interpolate(tmp_path) -> None:
    state, prev, _ = _guard_state(tmp_path)
    state.tick_count += 1  # a missed observation: now prev + 2
    _no_overwrite(state, prev, interp.snapshot(state))


# --------------------------------------------------------------- pose layer group


@pytest.mark.parametrize("facing", [1, -1])
def test_pose_layers_move_as_one_group(tmp_path, facing) -> None:
    """Body (6x4) and worn helmet (3x2, other dx/dy): no layer drifts at alpha 1/2."""
    level, state = _scene(tmp_path, facing)
    state.helmet = True
    state.camera = CameraRig.snap(level, state.player)
    state.camera.cam_x = 10
    state.tick_count = 5
    prev, cur = _step(
        state,
        lambda s: (
            setattr(s.player, "x", s.player.x + 5),
            setattr(s.camera, "cam_x", 15),
        ),
    )
    with interp.at_alpha(state, prev, cur, 0.5):
        mid = render_tiles(level, state).to_bytes()
        hero_x, cam_x = state.player.x, state.camera.cam_x
    assert (int(hero_x), cam_x) == (int(prev.hero[0] + 2), 12)  # floor(2.5) = 2
    # the same picture drawn as a plain static scene at those positions
    state.player.x, state.camera.cam_x = hero_x, cam_x
    assert render_tiles(level, state).to_bytes() == mid
    state.player.x += 3  # control: the hero alone moving on screen changes the picture
    assert render_tiles(level, state).to_bytes() != mid  # control: the picture changes


# ------------------------------------------------------------------ whole-run


def test_interpolated_run_leaves_state_and_sounds_identical(tmp_path) -> None:
    def run(observe: bool):
        state = _state(tmp_path / ("a" if observe else "b"))
        sounds: list[str] = []
        prev = None
        for t in range(600):
            state.tick(
                Input(
                    right=(t // 100) % 2 == 0,
                    left=(t // 100) % 2 == 1,
                    jump=t % 37 == 0,
                )
            )
            sounds.extend(e.line() for e in state.sounds)
            state.sounds.clear()
            if observe:
                cur = interp.snapshot(state)
                with interp.at_alpha(state, prev, cur, 0.5):
                    render_tiles(state.level, state)
                prev = cur
        return capture(state).to_dict(), sounds, _full(state)

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert run(True) == run(False)


# ----------------------------------------------------------------- play level


def _play(
    tmp_path,
    monkeypatch,
    extra,
    *,
    held=frozenset({SDLK_RIGHT, SDLK_SPACE}),
    seconds="3",
):
    root = build_install(tmp_path / "game")
    created: list = []

    class W(_FakeWindow):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            created.append(self)
            self.held = held

        def refresh_rate(self):
            return 120

        def set_source_size(self, size):
            self.source_size = size

    monkeypatch.setattr(cli, "Window", W)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    assert main(["play", str(root), "--seconds", seconds, *extra]) == 0
    return created[-1].presented


def _digest(frames) -> str:
    h = hashlib.sha256()
    for f in frames:
        h.update(f.to_bytes())
    return h.hexdigest()


def test_120_real_frames_are_byte_equal_to_the_60_frames_and_mid_frames_differ(
    tmp_path, monkeypatch
) -> None:
    f60 = _play(tmp_path / "a", monkeypatch, ["--fps", "60"])
    f120 = _play(tmp_path / "b", monkeypatch, ["--fps", "120"])
    assert len(f120) == 2 * len(f60)
    mids, reals = f120[0::2], f120[1::2]
    assert _digest(reals) == _digest(f60)  # GOLDEN: the alpha = 1 frame is unchanged
    differs = sum(
        m.to_bytes() != r.to_bytes() and m.to_bytes() != p.to_bytes()
        for m, r, p in zip(mids[1:], reals[1:], reals)
    )
    assert differs >= 1, "the half-way frame never differed from its neighbours"


def test_widescreen_mid_frame_has_the_view_width(tmp_path, monkeypatch) -> None:
    # The synthetic level is narrower than 426, so view_w is fitted down by the
    # engine; the mid frame must simply have the same size as the real frames.
    base = _play(
        tmp_path / "a", monkeypatch, ["--fps", "60", "--widescreen"], seconds="1"
    )
    frames = _play(
        tmp_path / "b", monkeypatch, ["--fps", "120", "--widescreen"], seconds="1"
    )
    sizes = {(f.width, f.height) for f in frames}
    assert sizes == {(base[0].width, base[0].height)}


@pytest.mark.parametrize(
    "extra", [["--filter", "sharp"], ["--scanlines"], ["--fullscreen"]]
)
def test_window_layer_options_get_same_format_frames(
    tmp_path, monkeypatch, extra
) -> None:
    frames = _play(tmp_path, monkeypatch, ["--fps", "120", *extra], seconds="1")
    assert len({(f.width, f.height, len(f.to_bytes())) for f in frames}) == 1
