"""1.0-M0-9: the per-world cap table and everything that reads the caps (synthetic only)."""

from __future__ import annotations

import importlib.util
import sys

import pytest

from lomax_modern import worldcaps
from lomax_modern.engine import progress as rules
from lomax_modern.engine import sequence
from lomax_modern.launcher import core
from lomax_modern.worldcaps import MODELLED_LIMIT, WORLD_CAPS, passed_end


def _passing(*names: str) -> tuple[worldcaps.WorldCap, ...]:
    return tuple(w._replace(passed_gates=w.name in names) for w in WORLD_CAPS)


def test_the_table() -> None:
    assert [tuple(w) for w in WORLD_CAPS] == [
        ("MEDIEVAL/VILLAGE", (5, 1), True),
        ("HAUNTED", (12, 1), False),
        ("WEST", (17, 1), False),
        ("ED", (20, 1), False),
    ]


def test_the_caps_today() -> None:
    assert sequence.MODELLED_THROUGH == passed_end(WORLD_CAPS) == (5, 1)
    assert sequence.MODELLED_LIMIT == MODELLED_LIMIT == (5, 1)
    assert sequence.MODELLED_THROUGH <= sequence.MODELLED_LIMIT
    assert MODELLED_LIMIT in [w.end for w in WORLD_CAPS]


def test_haunted_passed_moves_the_cap_through_the_table_only() -> None:
    assert passed_end(_passing("MEDIEVAL/VILLAGE", "HAUNTED")) == (12, 1)
    assert passed_end(WORLD_CAPS) == (5, 1)


def _fresh(monkeypatch, module):
    """A second copy of ``module``, executed now, so it reads the patched table."""
    name = module.__name__ + "_copy"
    spec = importlib.util.spec_from_file_location(name, module.__file__)
    copy = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, copy)
    spec.loader.exec_module(copy)
    return copy


def test_engine_and_launcher_take_their_caps_from_the_table(monkeypatch) -> None:
    monkeypatch.setattr(worldcaps, "WORLD_CAPS", _passing("MEDIEVAL/VILLAGE", "HAUNTED"))
    monkeypatch.setattr(worldcaps, "MODELLED_LIMIT", (17, 1))
    engine = _fresh(monkeypatch, sequence)
    assert (engine.MODELLED_THROUGH, engine.MODELLED_LIMIT) == ((12, 1), (17, 1))
    assert _fresh(monkeypatch, core).MODELLED_SECTIONS == frozenset(range(18))


def test_a_world_after_an_unpassed_one_does_not_count() -> None:
    assert passed_end(_passing("MEDIEVAL/VILLAGE", "WEST")) == (5, 1)
    with pytest.raises(ValueError):
        passed_end(_passing("HAUNTED"))


def test_modelled_through_is_validated_against_the_limit(monkeypatch) -> None:
    with pytest.raises(ValueError, match=r"6\.0 is outside 5\.1 \.\. 5\.1$"):
        sequence.parse_modelled_through("6.0")
    monkeypatch.setattr(sequence, "MODELLED_LIMIT", (12, 1))
    assert sequence.parse_modelled_through("12.1") == (12, 1)
    with pytest.raises(ValueError, match=r"13\.0 is outside 5\.1 \.\. 12\.1$"):
        sequence.parse_modelled_through("13.0")


@pytest.mark.parametrize(
    "passed, last", [(("MEDIEVAL/VILLAGE",), 5), (("MEDIEVAL/VILLAGE", "HAUNTED"), 12)]
)
def test_map_unlock_stops_at_the_passed_cap(monkeypatch, passed, last) -> None:
    monkeypatch.setattr(sequence, "MODELLED_THROUGH", passed_end(_passing(*passed)))
    monkeypatch.setattr(sequence, "MODELLED_LIMIT", (20, 1))  # normal play ignores the limit
    far = rules.Progress(furthest=20)
    assert rules.unlocked_through(far) == last
    assert rules.unlock_all(rules.Progress()).furthest == last
    assert rules.step_right(last, far) == last
