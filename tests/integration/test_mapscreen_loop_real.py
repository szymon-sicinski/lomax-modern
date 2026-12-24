"""MAP-08: the map loop on a real installation (opt-in).  The game folder is read-only.

The window is a stand-in that injects key presses; the music player is a recorder, so no disc
image is read.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import progress as rules
from lomax_modern.engine.level import disc_track
from lomax_modern.engine.mapscreen_loop import SDLK_RETURN, load_map_assets, run_map
from lomax_modern.input import SDLK_RIGHT
from lomax_modern.music import MusicDirector

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


class _Window:
    focus_events: tuple = ()
    close_requested = esc_pressed = False

    def __init__(self, script: dict) -> None:
        self.script = script
        self.polls = 0
        self.presented = 0
        self.first = self.last = b""

    def poll_input(self):
        assert self.polls < 600, "the map loop did not end"
        pressed = frozenset(self.script.get(self.polls, ()))
        self.polls += 1
        return pressed, pressed, False

    def set_source_size(self, size) -> None:
        self.size = size

    def present(self, frame) -> None:
        self.presented += 1
        self.last = frame.to_bytes()
        if self.presented == 65:
            self.first = self.last  # the first frame at full brightness


class _Player:
    level_byte = 0

    def __init__(self) -> None:
        self.tracks: list[int] = []
        self.stopped = 0

    def play(self, track: int, loop: bool = True) -> bool:
        self.tracks.append(track)
        return True

    def stop(self) -> None:
        self.stopped += 1


class _NoWait:
    def wait(self) -> None:
        pass


@pytest.mark.parametrize("view_w", [320, 426])
def test_real_map_loop_right_then_enter(view_w: int) -> None:
    assets = load_map_assets(GAME_DIR or "", view_w)
    assert disc_track(assets.level.music_cue.requested) == 19
    window = _Window({70: {SDLK_RIGHT}, 200: {SDLK_RETURN}})
    player = _Player()

    result = run_map(
        window,
        assets,
        rules.Progress(furthest=1),
        rules.MapEvent(rules.Outcome.LEFT, 0),
        music=MusicDirector(player),
        pacer=_NoWait(),
    )

    assert (result.kind, result.section) == ("start", 1)
    assert window.size == (view_w, 240)
    assert window.presented == 200 + 64 + 1
    assert result.state.miniature(200) == assets.data.nodes[1]
    assert window.first != window.last
    assert set(window.last) == {0}  # faded to black
    assert player.tracks == [19]
    assert player.stopped >= 1
    print(f"map loop {view_w}: section {result.section} after {window.presented} frames")
