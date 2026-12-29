"""The state snapshot drops object addresses as Linux and as Windows print them."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.fixtures.state_snapshot import snapshot


class _Addressed:
    def __init__(self, text: str) -> None:
        self.text = text

    def __repr__(self) -> str:
        return self.text


def _state(address: str, lives: int = 3) -> SimpleNamespace:
    return SimpleNamespace(
        level=object(),
        rand=_Addressed(f"<function bits.<locals>.<lambda> at {address}>"),
        rng=_Addressed(f"<lomax_modern.engine.critters.CritterRng object at {address}>"),
        lives=lives,
    )


@pytest.mark.parametrize(
    "first, second",
    [
        ("0x7f3a1c2b9e40", "0x7f3a1c2ba310"),  # Linux
        ("0x000001AB3AEB12E0", "0x000001AB3B247940"),  # Windows
    ],
)
def test_only_the_address_is_dropped(first: str, second: str) -> None:
    assert snapshot(_state(first)) == snapshot(_state(second))
    assert snapshot(_state(first)) == (
        "{'rand': <function bits.<locals>.<lambda>>, "
        "'rng': <lomax_modern.engine.critters.CritterRng object>, 'lives': 3}"
    )
    assert snapshot(_state(first)) != snapshot(_state(second, lives=2))


def test_an_address_in_a_string_is_kept() -> None:
    assert "at 0x411F79" in snapshot(SimpleNamespace(note="the cmp at 0x411F79"))
