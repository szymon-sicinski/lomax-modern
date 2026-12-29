"""The L1 Thief against a real installation (opt-in, read-only, FL50).

Numbers only (docs/file-formats.md §2.30); no pixel data is stored.  The draw guard compares
two frames of one run in memory and keeps only the count of differing pixels.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.state import CameraRig, GameState, capture, restore

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def _medieval() -> Path:
    path = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    if not path.is_file():
        pytest.skip("MEDIEVAL.WLD not present in this install")
    return path


def test_l1_thief_spawns_and_walks_toward_the_hero() -> None:
    path = _medieval()
    level = load_level(path, playfield=0)
    assert set(level.thief_clips) == {"STAY", "WALK", "JUMP", "GRAB"}
    floor = level.floor_probe(2250, 538, 4)
    assert floor is not None
    state = new_game_state(level, spawn_x=2250 - 6, spawn_y=floor[0] - 14)
    (thief,) = state.entities.thieves
    assert (thief.place_x, thief.place_y) == (2298, 538)
    for _ in range(20):
        state.tick(Input())
    assert thief.spawned
    assert thief.x < 2298


def _teleport(state: GameState) -> None:
    """Put the hero on the floor at feet x 1900 with 25 coins."""
    floor = state.level.floor_probe(1900, 538, 4)
    assert floor is not None
    state.player.x = 1900 - 6
    state.player.y = floor[0] - 14
    state.camera = CameraRig.snap(state.level, state.player, state.view_w)  # FIX-T2: pit rule reads it
    state.coins = 25


@pytest.mark.parametrize("skip_entry,max_ticks", [(True, 260), (False, 520)])
def test_l1_walk_in_lunges_clings_and_flings(skip_entry: bool, max_ticks: int) -> None:
    path = _medieval()
    teleported: list[int] = []

    def script(tick: int, state: GameState) -> Input:
        if not teleported:
            if state.entry is not None and state.entry.frozen:
                return Input()
            _teleport(state)
            teleported.append(tick)
        return Input(right=True)

    report, _frame = run_slice(
        GAME_DIR or "",
        world_path=path,
        entry=True,
        skip_entry=skip_entry,
        script=script,
        on_frame=lambda _tick, _frame: None,  # the draw path runs every tick
        max_ticks=max_ticks,
    )
    # the entry holds the hero ~240 ticks unless it is skipped
    assert teleported[0] == 0 if skip_entry else teleported[0] > 200
    lines = report.thief.splitlines()
    for word in ("noticed", "lunge", "clung"):
        assert any(line.startswith(f"thief: {word} at tick ") for line in lines), word
    flung = [int(x.split()[5]) for x in lines if x.startswith("thief: coin flung ")]
    assert len(flung) >= 3
    assert all(tick % 16 == 0 for tick in flung)


def _pixels_the_thief_adds(state: GameState) -> int:
    """Pixels that change when the (only) Thief is unspawned in a copy of ``state``."""
    shown = render_tiles(state.level, state).pixels
    copy = new_game_state(state.level)
    restore(copy, capture(state))
    # the snapshot does not carry the hero's animation position
    copy.player.anim_frame = state.player.anim_frame
    copy.player.anim_phase = state.player.anim_phase
    # control: the copy itself draws the same frame, so the diff below is the Thief's
    assert render_tiles(copy.level, copy).pixels == shown
    copy.entities.thieves[0].spawned = False
    hidden = render_tiles(copy.level, copy).pixels
    return sum(a != b for a, b in zip(shown, hidden, strict=True))


def test_l1_thief_is_drawn_free_and_clinging() -> None:
    level = load_level(_medieval(), playfield=0)
    state = new_game_state(level)
    _teleport(state)
    (thief,) = state.entities.thieves
    for _ in range(260):
        state.tick(Input(right=True))
        if thief.clip == "WALK" and thief.near and not thief.clinging:
            break
    assert thief.clip == "WALK" and thief.near and not thief.clinging
    assert _pixels_the_thief_adds(state) >= 200
    for _ in range(260):
        state.tick(Input(right=True))
        if thief.clinging:
            break
    assert thief.clinging
    assert _pixels_the_thief_adds(state) >= 200
