"""TTL-T2: the title drawn from a real installation (opt-in, game folder read-only).

Sizes and "not blank" only; no pixels leave memory.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import audio
from lomax_modern.engine import titlescreen as title
from lomax_modern.engine.titlescene import TITLE_SCENE_END_TICK, load_title_scene
from tests.unit.test_audio import FakeBackend

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_the_title_sounds_from_the_users_files() -> None:
    """Every sound of the scene comes from ``SFX/`` at its tick; no sample leaves memory."""
    root = Path(GAME_DIR or "")
    backend, warnings, asked = FakeBackend(), [], []
    backend.playing = lambda _channel: False  # type: ignore[method-assign]
    mixer = audio.open_sound(root, backend=backend, warn=warnings.append)
    assert mixer is not None
    update = mixer.update

    def spy(state) -> None:
        asked.extend((event.tick, event.id) for event in state.sounds)
        update(state)

    mixer.update = spy  # type: ignore[method-assign]
    polls: list[int] = []

    def poll(_asking) -> set:
        polls.append(1)
        window.close_requested = len(polls) > 1000
        return set()

    window = SimpleNamespace(
        close_requested=False, set_source_size=lambda size: None, present=lambda frame: None
    )
    title.run_title(
        window, load_title_scene(root), True, title_input=SimpleNamespace(poll=poll),
        pacer=SimpleNamespace(wait=lambda: None), sound=mixer,
    )  # fmt: skip

    assert asked[-4:] == [(600, 0x2F), (721, 0x45), (744, 0x0C), (745, 0x1A)]
    cries = asked[:-4]
    # The original's code gives 22-28 audible cries (eight random seeds, §2.70.l).
    assert 18 <= len(cries) <= 32 and {i for _, i in cries} == {0x48, 0x49}
    assert [p["id"] for p in backend.plays] == [i for _, i in asked]  # none was refused
    assert warnings == []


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
