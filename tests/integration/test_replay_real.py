"""``replay`` on the user's own recordings: it runs and the integers are plausible.

Set ``LOMAX_GAME_DIR`` to a game folder with ``DEMOS/``.  Read-only; the output is integers.
"""

from __future__ import annotations

import os

import pytest

from lomax_modern import cli
from lomax_modern.engine.demo import find_recordings

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not (GAME_DIR and find_recordings(GAME_DIR)),
        reason="set LOMAX_GAME_DIR to a Lomax installation with DEMOS/ to run",
    ),
]


def test_replay_of_demo04n1_prints_plausible_integers(capsys) -> None:
    # 2,166 ticks: where the original's demo of 3.0 ends (docs/demo-replay.md).
    args = ["replay", GAME_DIR, "--demo", "DEMO04N1", "--max-ticks", "2166", "--no-log"]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    print(out)
    got = dict(line.split(": ", 1) for line in out.splitlines())
    assert (got["ticks run"], got["alive until tick"]) == ("2166", "2166")
    assert got["result"] == "alive at the end"
    x, y, _plane = (int(word) for word in got["final"].split()[1::2])
    # The original ends at (504, 1299) and reaches x 572; one map cell (16 px) as in G4.
    assert abs(x - 504) <= 16 and abs(y - 1299) <= 16
    assert abs(int(got["furthest x"]) - 572) <= 16
