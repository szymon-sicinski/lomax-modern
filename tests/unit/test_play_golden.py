"""Golden for ``play``'s default output (FPS-1): the presented frames must not change.

Synthetic install, fake window, pacing frozen.  No game bytes are involved.  FIX-T
re-recorded the digest: the synthetic hero falls into the pit at tick 45, which now plays
the death sequence (hop, burst, black-out after it) instead of respawning at once.
FIX-T2 re-recorded it again: the pit now fires 61 px below the plane, so frames 0-44 are
unchanged and frames 45-119 differ (the fall, the hop, the burst; the dissolve starts later).
"""

from __future__ import annotations

import hashlib
import time

from lomax_modern import cli
from lomax_modern.cli import main
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow

#: sha256 over the presented frames of ``play --seconds 2`` (count + bytes).
GOLDEN_PRESENTS = 120
GOLDEN_DIGEST = "98861977b84991a23b44ab53380249396de0a9c9e3ec45448aa31a430843dcad"
GOLDEN_DIGEST_AUTHENTIC = (
    "98861977b84991a23b44ab53380249396de0a9c9e3ec45448aa31a430843dcad"
)


def play_digest(tmp_path, monkeypatch, extra=()):
    root = build_install(tmp_path / "game")
    created: list = []

    class RecordingWindow(_FakeWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created.append(self)

    monkeypatch.setattr(cli, "Window", RecordingWindow)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    code = main(["play", str(root), "--seconds", "2", *extra])
    assert code == 0
    digest = hashlib.sha256()
    for frame in created[-1].presented:
        digest.update(frame.to_bytes())
    return len(created[-1].presented), digest.hexdigest()


def test_default_play_output_is_pinned(tmp_path, monkeypatch) -> None:
    count, digest = play_digest(tmp_path, monkeypatch)
    assert count == GOLDEN_PRESENTS
    assert digest == GOLDEN_DIGEST


def test_authentic_play_output_is_pinned(tmp_path, monkeypatch) -> None:
    count, digest = play_digest(tmp_path, monkeypatch, ("--authentic",))
    assert count == GOLDEN_PRESENTS
    assert digest == GOLDEN_DIGEST_AUTHENTIC
