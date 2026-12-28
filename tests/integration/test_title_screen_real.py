"""TTL-T2: the title drawn from a real installation (opt-in, game folder read-only).

Sizes and "not blank" only; no pixels leave memory.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import titlescreen as title
from lomax_modern.engine.titlescene import TITLE_SCENE_END_TICK, load_title_scene

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_the_title_renders_and_runs_to_an_outcome() -> None:
    scene = load_title_scene(GAME_DIR or "")
    art = title.load_title_art(scene)
    assert len(art.logo_points) == 12

    renderer = title.TitleRenderer(scene, art)
    while renderer.tick < TITLE_SCENE_END_TICK:
        renderer.advance()
        if renderer.tick in (100, 250, 620, 730, TITLE_SCENE_END_TICK):
            frame = renderer.picture()
            assert (frame.width, frame.height) == (320, 240)
            assert len(set(frame.pixels)) > 16

    script = {100: {title.TitleAction.ANY}, 102: {title.TitleAction.ACCEPT}}
    polls, sizes = [], set()
    window = SimpleNamespace(
        close_requested=False,
        set_source_size=sizes.add,
        present=lambda frame: sizes.add(len(frame.pixels)),
    )
    source = SimpleNamespace(
        poll=lambda _asking: (polls.append(1), script.get(len(polls) - 1, set()))[1]
    )

    outcome = title.run_title(
        window, scene, True, art=art, title_input=source, view_w=426,
        pacer=SimpleNamespace(wait=lambda: None),
    )  # fmt: skip

    assert outcome is title.TitleOutcome.CONTINUE
    assert sizes == {(426, 240), 426 * 240}
