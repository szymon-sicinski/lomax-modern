"""BON-B5b against the user's install: the lift's ``Bonus`` ``TRAP`` clip (§2.67.h).

Set ``LOMAX_GAME_DIR`` to run.  Read-only; names and integers only.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import anim_clip, wld
from lomax_modern.engine import level as level_mod

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_the_lifts_trap_clip_has_84_keyframes_and_loads() -> None:
    main = Path(GAME_DIR or "") / "WORLDS" / "MAIN.WLD"
    records = level_mod._records_by_name(wld.parse_file(main))
    anim = level_mod._clip_of(records.get("Bonus"), "TRAP")
    assert anim is not None
    assert len(anim.frames) == 84
    assert len(anim_clip.pose_runs(anim.frames)) == 28
    clips = level_mod.load_entry_clips(main)
    assert clips["TRAP"].rate == 64
    assert len(clips["TRAP"].poses) == len(clips["ZWEI"].poses) == 28
