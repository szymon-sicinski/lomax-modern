"""1.0-M0-5: the committed tapes cross every built traversal kind on 0.0-5.1 (opt-in, read-only).

Set ``LOMAX_GAME_DIR`` to run.  Enemies are off: a tape proves that input can cross the geometry
and the object, not that the level can be won.  The table of kinds is in ``docs/gates.md``.
"""

from __future__ import annotations

import dataclasses
import os
from functools import cache
from pathlib import Path

import pytest

from lomax_modern.engine import tape as tapes

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")
TAPE_DIR = Path(__file__).resolve().parents[1] / "data" / "tapes"

#: The done levels, each with its ``route-S.K.json`` to the ``Exit``, ``Finish`` or boss end.
LEVELS = (
    "0.0", "0.1", "0.2", "1.0", "1.1", "1.2", "2.0",
    "2.1", "3.0", "3.1", "3.2", "4.0", "5.0", "5.1",
)  # fmt: skip
KIND_TAPES = ("bridge-2.0", "jumppad-0.0", "magicbox-3.2")
TAPES = tuple(f"route-{level}" for level in LEVELS) + KIND_TAPES

#: Tape, object name, and the one placement's ``x`` to remove (``None``: every placement).
CONTROLS = (
    ("route-0.0", "Exit", None),
    ("route-0.2", "Finish", None),
    ("jumppad-0.0", "Jumppad", None),
    (
        "magicbox-3.2",
        "Magic box",
        1407,
    ),  # without the others the save cannot be replayed
    ("bridge-2.0", "Bridge", None),
    ("route-5.1", "Airship", None),
)

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


@cache
def _level(level_id: str):
    return tapes.load_tape_level(GAME_DIR or "", level_id)


def _tape(name: str) -> tapes.Tape:
    return tapes.parse_tape((TAPE_DIR / f"{name}.json").read_text(encoding="utf-8"))


def test_the_folder_holds_exactly_the_listed_tapes() -> None:
    assert sorted(p.stem for p in TAPE_DIR.glob("*.json")) == sorted(TAPES)


@pytest.mark.parametrize("name", TAPES)
def test_tape_passes(name: str) -> None:
    tape = _tape(name)
    assert tape.level == name.rsplit("-", 1)[1]
    assert tape.goal.never_died
    assert tape.goal.level_end or name in KIND_TAPES
    result = tapes.run_tape(tape, _level(tape.level))
    assert result.passed, result


@pytest.mark.parametrize(("name", "role", "x"), CONTROLS)
def test_tape_fails_without_its_object(name: str, role: str, x: int | None) -> None:
    """The control: the tape crosses the object, it does not merely pass near it."""
    tape = _tape(name)
    level = _level(tape.level)
    kept = tuple(
        e for e in level.gnmy if e.name != role or (x is not None and e.x != x)
    )
    assert len(kept) < len(level.gnmy), f"no {role!r} to remove"
    assert not tapes.run_tape(tape, dataclasses.replace(level, gnmy=kept)).passed
