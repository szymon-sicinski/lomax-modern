"""1.0-M0-4: a ``solve``-generated tape takes level 0.0 to its Exit (opt-in, read-only).

Set ``LOMAX_GAME_DIR`` to run.  Enemies are off: this proves a route through the level's
geometry and the runner, not that the level can be won.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine import tape as tapes
from lomax_modern.engine.solve import _SETTLE

RIGHT, LEFT = Input(right=True), Input(left=True)


def _jump(side: Input, hold: int, keep: int) -> tuple:
    return [
        (Input(left=side.left, right=side.right, jump=True), hold),
        (side, keep),
    ], _SETTLE


#: Six macro-moves reach the Exit of 0.0 in about a minute; the default set takes over six.
PLANS = [
    ([(RIGHT, 8)], 0),
    ([(LEFT, 8)], 0),
    _jump(RIGHT, 6, 10),
    _jump(RIGHT, 14, 25),
    _jump(RIGHT, 20, 45),
    _jump(LEFT, 14, 25),
]

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_a_solve_tape_reaches_the_exit_of_0_0(tmp_path: Path, capsys) -> None:
    level = tapes.load_tape_level(GAME_DIR or "", "0.0")
    tape = tapes.solve_tape(level, "0.0", plans=PLANS, time_limit=600)
    path = tmp_path / "0.0-exit.json"
    path.write_text(tapes.dump_tape(tape), encoding="utf-8")
    assert tapes.main([str(path), "--game-dir", GAME_DIR or ""]) == 0, (
        capsys.readouterr().out
    )
    assert "1/1 tapes passed" in capsys.readouterr().out
