"""UPS-8: a level change at ``--sprite-scale 2|4`` prepares its art before the first frame.

Synthetic worlds only.  Two things are pinned:

* **the frames do not change**: every frame of a run across a sub-level swap (Exit) and across
  a section hand-over (Finish) hashes to a known answer that was taken from the code *before*
  UPS-8, at k = 2 and 4, with and without the warm-up draw;
* **the work moved**: the first frame drawn after the swap builds no tile band and no scaled
  stamp, because the swap's own preparation (the one stderr line, then one discarded draw of
  the new level's first frame, as at the first level) has already built them.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from lomax_modern.engine import bake
from lomax_modern.engine import run as run_mod
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sequence import EXIT_RUN_TICKS
from lomax_modern.engine.state import Input
from lomax_modern.renderer import STAMPS
from tests.unit.test_sections_chain import _chain, _lift_end_ticks, _lift_script
from tests.unit.test_sequence import _two_level_cursor

IDLE = Input()

#: blake2b-8 over every frame's bytes, in order; taken before UPS-8 (unchanged code).
KNOWN = {
    ("exit", 2): "7ce6d587d32e6662",
    ("exit", 4): "b7f1c79be68ca4a1",
    ("section", 2): "649d569c125a8a8b",
    ("section", 4): "9cd455a2817bcc0c",
}


def _digest(frames: list[bytes]) -> str:
    h = hashlib.blake2b(digest_size=8)
    for f in frames:
        h.update(f)
    return h.hexdigest()


def _run_exit(
    tmp_path: Path, monkeypatch, k: int, warm: bool, sink=None, perf=None
) -> list[bytes]:
    tmp_path.mkdir(exist_ok=True)
    cursor, paths = _two_level_cursor(tmp_path, monkeypatch)
    frames: list[bytes] = []

    def script(tick, state):
        if tick == 0:  # the hero into the Exit zone of level 0
            p = state.player
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        return IDLE

    run_slice(
        tmp_path,
        world_path=paths[0],
        max_ticks=EXIT_RUN_TICKS + 30,
        script=script,
        cursor=cursor,
        entry=False,
        warm_up=warm,
        sprite_scale=k,
        perf=perf,
        on_frame=lambda _t, f: (frames.append(f.to_bytes()), sink and sink()),
    )
    return frames


def _run_section(
    tmp_path: Path, monkeypatch, k: int, warm: bool, sink=None, perf=None
) -> list[bytes]:
    tmp_path.mkdir(exist_ok=True)
    cursor, paths = _chain(tmp_path, monkeypatch, limit=(1, 0))
    frames: list[bytes] = []
    run_slice(
        tmp_path,
        world_path=paths[(0, 1)],
        max_ticks=_lift_end_ticks(),
        script=_lift_script([]),
        cursor=cursor,
        entry=False,
        stop_on_end=False,
        warm_up=warm,
        sprite_scale=k,
        perf=perf,
        on_frame=lambda _t, f: (frames.append(f.to_bytes()), sink and sink()),
    )
    return frames


@pytest.mark.parametrize("k", [2, 4])
@pytest.mark.parametrize("kind", ["exit", "section"])
def test_frames_across_a_level_change_are_known_and_warm_up_independent(
    kind: str, k: int, tmp_path: Path, monkeypatch, capsys
) -> None:
    run = _run_exit if kind == "exit" else _run_section
    cold = run(tmp_path / "a", monkeypatch, k, False)
    warm = run(tmp_path / "b", monkeypatch, k, True)
    capsys.readouterr()
    assert len(cold) == len(warm) > 100
    assert _digest(cold) == _digest(warm)
    assert _digest(cold) == KNOWN[(kind, k)]


def _builds() -> int:
    """Every kind of art build so far: scaled stamps plus tile bands (all live bakes)."""
    return STAMPS.builds + sum(b[1].builds for b in bake._BAKES.values())


@pytest.mark.parametrize("kind", ["exit", "section"])
def test_the_first_frame_after_the_change_builds_nothing(
    kind: str, tmp_path: Path, monkeypatch, capsys
) -> None:
    """Per draw of the new level: builds done by it.  The swap's warm draw takes them all."""
    seen: list[tuple[str, int]] = []  # every draw: (level, builds it did)
    shown: list[tuple[str, int]] = []  # the draws that became a frame
    real = run_mod.render_tiles

    def spy(level, state, **kw):
        before = _builds()
        out = real(level, state, **kw)
        seen.append((level.name, _builds() - before))
        return out

    monkeypatch.setattr(run_mod, "render_tiles", spy)
    run = _run_exit if kind == "exit" else _run_section
    run(tmp_path / "a", monkeypatch, 4, True, sink=lambda: shown.append(seen[-1]))
    err = capsys.readouterr().err
    new = "L1" if kind == "exit" else "S1M0"
    all_draws = [n for name, n in seen if name == new]
    frames = [n for name, n in shown if name == new]
    assert len(frames) > 3
    assert all_draws[0] > 0, "the swap's warm draw is where the new level's art gets built"
    assert frames[0] == 0, "the first frame shown of the new level builds nothing"
    assert len(all_draws) == len(frames) + 1  # exactly one extra, discarded draw
    # one 'preparing art' line for the first level, one more for the change (k > 1 only)
    assert err.count("sprite scale 4: preparing art") == 2
    assert err.count("... done in") == 2


def test_k1_is_untouched_no_message_no_extra_draw(tmp_path: Path, monkeypatch, capsys) -> None:
    calls: list[str] = []
    real = run_mod.render_tiles

    def spy(level, state, **kw):
        calls.append(level.name)
        return real(level, state, **kw)

    monkeypatch.setattr(run_mod, "render_tiles", spy)
    frames = _run_exit(tmp_path / "a", monkeypatch, 1, True)
    assert capsys.readouterr().err == ""
    assert calls.count("L0") == EXIT_RUN_TICKS + 1  # one per tick plus the first warm-up
    assert calls.count("L1") == 30  # one per tick, no warm draw at the swap
    assert len(frames) == EXIT_RUN_TICKS + 30
