"""Count what a piece of code does instead of timing it: the calls the interpreter makes."""

from __future__ import annotations

import sys
from collections.abc import Callable


def count_calls(run: Callable[[], object]) -> int:
    """Python and C function calls made by ``run()``: the same number on any machine."""
    calls = 0

    def note(_frame, event: str, _arg) -> None:
        nonlocal calls
        calls += event in ("call", "c_call")

    before = sys.getprofile()
    sys.setprofile(note)
    try:
        run()
    finally:
        sys.setprofile(before)
    return calls
