"""Text snapshots of a game state that compare equal across runs, on every platform.

A default ``repr`` names the object's address (``<... object at 0x...>``).  Its digits are
CPython's ``%p``: lowercase on Linux, uppercase and zero-padded on Windows.
"""

from __future__ import annotations

import re

# only the tail of a ``<...>`` repr: an "at 0x411F79" inside a string stays
_ADDRESS = re.compile(r" at 0x[0-9A-Fa-f]+(?=>)")


def stable_repr(value: object) -> str:
    """``repr(value)`` without object addresses."""
    return _ADDRESS.sub("", repr(value))


def snapshot(state) -> str:
    """Every field of ``state`` but the level and object addresses."""
    return stable_repr({k: v for k, v in vars(state).items() if k != "level"})
