"""Every backdrop ``Parallax`` draws the record it names (O7a, ``docs/file-formats.md`` §2.68.g).

Synthetic worlds only: several ``NMY`` records share the name ``Parallax``, each with its own
one-pixel sprite, and the placements name them by index.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state, render_tiles
from lomax_modern.engine.render import COLOUR_SKY
from lomax_modern.engine.state import CameraRig
from lomax_modern.renderer import rgb15_to_rgb565
from tests.fixtures.synth import anim_payload, backdrop_palettes, backdrop_world

# ``lomax_modern.engine`` re-exports functions that shadow these module names.
level_mod = importlib.import_module("lomax_modern.engine.level")

K7 = 7 << 4  # W_A: seven placement params
SPRITE_SLOT = 4
#: Where each placement lands on screen (no period, no scroll: screen = placement).
SPOTS = ((8, 8), (40, 8), (72, 8))


def colour(index: int) -> int:
    return rgb15_to_rgb565(backdrop_palettes()[SPRITE_SLOT][index])


def record(sprite: int | None):
    """A ``Parallax`` record drawing ``ANIM`` sprite ``sprite`` (1-based); ``None``: no clip."""
    clips = [] if sprite is None else [("PARA", [(sprite, 1, 0, 0, 0)])]
    return ("Parallax", K7, clips)


def make_level(tmp_path: Path, records, placed: tuple[int, ...]):
    """Backdrop plane 1 holds one placement per ``placed`` record index, at ``SPOTS``."""
    path = tmp_path / "W.WLD"
    gnmy = [(t, x, y, 0, (0,) * 7, None) for t, (x, y) in zip(placed, SPOTS, strict=False)]
    path.write_bytes(
        backdrop_world(
            [{"w": 40, "h": 20}, {"w": 4, "h": 4, "gnmy": gnmy}],
            records=records,
            # sprite n is one pixel of palette index n
            sprites=[anim_payload(1, width=1, height=1, type_index=n - 1, flags=SPRITE_SLOT, pixels=bytes([n]))
                     for n in (1, 2, 3)],
        )
    )
    return load_level(path, playfield=0, backdrop_planes=(1,))


def drawn(level) -> list[int]:
    state = new_game_state(level)
    state.player.x, state.player.y = 160.0, 120.0
    state.camera = CameraRig.snap(level, state.player)
    frame = render_tiles(level, state)
    return [frame.pixel(x, y) for x, y in SPOTS]


THREE = [record(1), record(2), record(3)]


def first_by_name(records, entry):
    """The lookup before O7a: the first record of that name, whatever the index says."""
    return next((r for r in records if r.name == entry.name), None)


def test_each_placement_resolves_to_its_own_record(tmp_path: Path) -> None:
    level = make_level(tmp_path, THREE, (2, 0, 1))
    sprites = level.backdrops[0].parallax
    assert [(p.entry.type_index, p.pixels.indices[0]) for p in sprites] == [(2, 3), (0, 1), (1, 2)]
    assert drawn(level) == [colour(3), colour(1), colour(2)]


def test_a_record_without_para_is_left_out_not_borrowed(tmp_path: Path) -> None:
    level = make_level(tmp_path, [record(1), record(None), record(3)], (0, 1, 2))
    assert [p.entry.type_index for p in level.backdrops[0].parallax] == [0, 2]
    assert drawn(level) == [colour(1), COLOUR_SKY, colour(3)]


@pytest.mark.parametrize(
    ("records", "placed"),
    [
        pytest.param([record(2)], (0, 0, 0), id="one-record"),
        pytest.param([("Other", 0, []), record(2)], (), id="no-parallax"),
    ],
)
def test_world_without_a_choice_of_records_is_unchanged(
    tmp_path: Path, monkeypatch, records, placed
) -> None:
    after = make_level(tmp_path, records, placed)
    with monkeypatch.context() as patch:
        patch.setattr(level_mod, "_record_of", first_by_name)
        before = make_level(tmp_path, records, placed)
    assert after.backdrops[0].parallax == before.backdrops[0].parallax
    state_a, state_b = new_game_state(after), new_game_state(before)
    assert render_tiles(after, state_a).pixels == render_tiles(before, state_b).pixels
