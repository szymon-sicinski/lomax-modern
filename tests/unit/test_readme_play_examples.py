"""Every `play` command in the user docs must start the demo level.

Bare `play <folder>` starts the VILLAGE world, not the demo (section 0,
sublevel 0), so a copy-pasted example must say which level it wants.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = [ROOT / "README.md", ROOT / "docs" / "usage.md"]
PLAY = re.compile(r"lomax-modern play\s+[^`\n]*")


def _commands(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    # Strip a trailing backtick-delimited span or comment so only the command stays.
    return [m.group(0).split("#")[0] for m in PLAY.finditer(text)]


def test_play_examples_pick_a_level() -> None:
    bad = []
    for path in DOCS:
        for cmd in _commands(path):
            if "<dir>" in cmd or "<install>" in cmd and "--" not in cmd:
                continue  # prose / table references, not runnable examples
            if "--world" in cmd or "--playfield" in cmd:
                continue
            if "--section" not in cmd:
                bad.append(f"{path.name}: {cmd.strip()}")
    assert not bad, "play examples that would start VILLAGE:\n" + "\n".join(bad)


def test_the_check_sees_the_examples() -> None:
    assert sum(len(_commands(p)) for p in DOCS) >= 4
