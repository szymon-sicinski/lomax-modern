"""The side hook between two posts over a hazard, by input (opt-in, ``LOMAX_GAME_DIR``).

Every level with ``p1`` = 5 pots: the post pairs are found in the placements (same height,
spikes or no floor between them), the hero starts beside one post, presses the weapon key
towards the other and must arrive without being hurt.  Read-only; integers only.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.hook import draw_hook, new_poles
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import CameraRig, _feet
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: A pair further apart than this cannot latch from beside the source post.
MAX_SPAN = 240


def _state(world: int, level: int):
    resolved = resolve_level(
        read_section_table(Path(GAME_DIR) / "LOMAX.EXE"), world, level
    )
    lvl = load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    return new_game_state(lvl)


def _hazard_between(state, a, b) -> bool:
    lo, hi = sorted((a.x, b.x))
    spikes = any(lo < s.x < hi and abs(s.y - a.y) < 80 for s in state.entities.spikes)
    gap = any(state.level.floor_at(x, a.y) is None for x in range(lo + 16, hi - 15, 16))
    return spikes or gap


def _pairs(state):
    """``(source, target)`` in both directions for the neighbouring posts over a hazard."""
    poles = new_poles(state.level)
    out = []
    for a in poles:
        for b in poles:
            if a.y == b.y and 0 < abs(a.x - b.x) <= MAX_SPAN and _hazard_between(state, a, b):
                out.append((a, b))
    return out


def _shoot(
    world: int, level: int, x: int, y: int, facing: int, target, stop_at: int = 150
):
    """Stand at feet (x, y), press the weapon key; ``None`` if the chain misses ``target``."""
    state = _state(world, level)
    state.death_timer = state.hurt_timer = 0
    state.entry = None
    p = state.player
    p.x, p.y, p.vx, p.vy = x - p.width / 2, y - p.height, 0.0, 0.0
    p.on_ground, p.facing = True, facing
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    for _ in range(30):
        state.tick(Input())
    if state.hurt_timer or not p.on_ground or _feet(p) != (x, y):
        return None
    p.facing = facing  # the ledge teeter may have turned him
    state.helmet, state.weapon_select = True, 0
    state.weapon_counts[0] = 5
    state.contacts.clear()
    latched, heads = False, []
    for tick in range(stop_at):
        state.tick(Input(weapon=tick == 0))
        hook = p.hook
        if hook is not None and hook.spd == 0:
            if (hook.target.x, hook.target.y) != (target.x, target.y):
                return None
            latched = True
            heads.append((hook.x, hook.y))
        if state.hurt_timer or state.death_timer:
            break
    if not latched:
        return None
    return state, heads


@pytest.mark.parametrize(
    ("world", "level", "directed_pairs", "crossable"), [(3, 0, 4, 4), (3, 1, 6, 5), (4, 0, 0, 0)]
)
def test_every_post_pair_over_a_hazard_is_crossed_unharmed(
    world: int, level: int, directed_pairs: int, crossable: int
) -> None:
    probe = _state(world, level)
    pairs = _pairs(probe)
    assert len(pairs) == directed_pairs
    crossed = 0
    for source, target in pairs:
        facing = 1 if target.x > source.x else -1
        shots = 0
        for offset in range(-32, 97, 8):
            x = source.x + facing * offset
            floor = probe.level.floor_at(x, source.y)
            if floor is None or abs(floor[0] - source.y) > 2:
                continue
            shot = _shoot(world, level, x, floor[0], facing, target)
            if shot is None:
                continue
            state, heads = shot
            shots += 1
            where = (source.x, source.y, target.x, x)
            assert not (state.hurt_timer or state.death_timer), (where, state.contacts)
            # The latched head stays at the post; facing left the original's quirk
            # (§2.60.f) leaves it up to 2 x 10 px short.
            slack = 0 if facing > 0 else 20
            assert all(abs(hx - target.x) <= slack for hx, _ in heads), (where, heads)
            assert all(-22 <= hy - target.y <= -14 for _, hy in heads), (where, heads)
            assert (_feet(state.player)[0] - source.x) * facing > 0, where
        crossed += shots > 0
    # 636 -> 411 in 3.1 is out of the 160 px chain's reach from every floor beside 636
    assert crossed == crossable


def test_the_rope_meets_the_head_by_input() -> None:
    """The maintainer's spot: every chain link drawn lies on the head stem's rows."""
    probe = _state(3, 1)
    target = next(p for p in new_poles(probe.level) if (p.x, p.y) == (460, 464))
    shot = _shoot(3, 1, 312, 464, 1, target, stop_at=20)
    assert shot is not None
    state = shot[0]
    hook = state.player.hook
    head = state.level.clip_pose("HEL3", 0)
    assert hook is not None and head is not None
    blits = []
    fb = SimpleNamespace(
        blit_sprite=lambda idx, w, h, pal, x, y: blits.append((idx, w, h, x, y))
    )
    draw_hook(fb, state.level, state, lambda slot: None, None, 0, 0)

    def rows(indices, width: int, height: int, column: int, top: int) -> set[int]:
        return {top + y for y in range(height) if indices[y * width + column]}

    *links, (idx, w, h, _x, y) = blits
    assert links
    stem = rows(idx, w, h, 0, y)
    for idx, w, h, _x, y in links:
        link = rows(idx, w, h, 0, y)
        assert link and link <= stem, (link, stem)
