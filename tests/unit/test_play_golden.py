"""Golden for ``play``'s default output (FPS-1): the presented frames must not change.

Synthetic install, fake window, pacing frozen.  No game bytes are involved.  FIX-T
re-recorded the digest: the synthetic hero falls into the pit at tick 45, which now plays
the death sequence (hop, burst, black-out after it) instead of respawning at once.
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
GOLDEN_DIGEST = "65d234beebfa652e831078a313a9fdcd7571e847adc4e9a40c92a7743b79415a"
GOLDEN_DIGEST_AUTHENTIC = (
    "65d234beebfa652e831078a313a9fdcd7571e847adc4e9a40c92a7743b79415a"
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
