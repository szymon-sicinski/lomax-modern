"""UPS-8 against the user's install: a real sub-level swap, art prepared vs. built in play.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install.  The swap 0.0 -> 0.1 is injected (the
``Exit`` hand-over is made due at tick 20), then 60 ticks of the new level are drawn, once with
the warm-up draw at the swap and once without.  Every frame is hashed in memory and the two
runs are compared; the test prints counts only and stores no pixel or digest.
"""

from __future__ import annotations

import hashlib
import os
from argparse import Namespace
from pathlib import Path

import pytest

from lomax_modern.cli import _play_cursor
from lomax_modern.engine import run as run_mod
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sequence import resolve_level
from lomax_modern.engine.state import Input
from lomax_modern.install import check_install, resolve_world

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

INJECT = 20
AFTER = 60


def _run(k: int, view_w: int, warm: bool) -> tuple[list[bytes], list[str], list[int]]:
    root = Path(GAME_DIR or "")
    manifest = check_install(root)
    args = Namespace(
        section=0, sublevel=0, world=None, playfield=None, modelled_through=None,
        world_given=False, playfield_given=False,
    )  # fmt: skip
    cursor, _start = _play_cursor(manifest, args)
    assert cursor is not None
    res = resolve_level(cursor.table, 0, 0)
    world_path = resolve_world(manifest, res.world)
    digests: list[bytes] = []
    names: list[str] = []
    live: list = []
    swapped_at: list[int] = []

    def script(tick, state):
        live.append(state)
        if tick == INJECT:
            state.advance_due = True  # the real Exit hand-over, made due now
        return Input()

    def on_frame(tick, frame) -> None:
        state = live[-1]
        names.append(str(state.level.plane.width_cells))  # 0.0 and 0.1 differ in width
        digests.append(hashlib.blake2b(frame.to_bytes(), digest_size=8).digest())
        if len(names) > 1 and names[-1] != names[-2] and not swapped_at:
            swapped_at.append(len(names) - 1)

    run_slice(
        root,
        worlds=(world_path.stem,),
        world_path=world_path,
        max_ticks=INJECT + 1 + AFTER,
        playfield=res.playfield,
        backdrop_planes=res.backdrop,
        variant_key=variant_key(res.section, res.sublevel),
        script=script,
        on_frame=on_frame,
        entry=True,
        skip_entry=True,
        stop_on_end=False,
        warm_up=warm,
        sprite_scale=k,
        view_w=view_w,
        cursor=cursor,
    )
    return digests, names, swapped_at


@pytest.mark.parametrize(("k", "view_w"), [(2, 320), (4, 426)])
def test_a_real_swap_draws_the_same_frames_with_the_art_prepared(
    k: int, view_w: int, capsys, monkeypatch
) -> None:
    prepared: list[int] = []
    real = run_mod.prepare_scaled_art

    def spy(level, kk, warm=None):
        prepared.append(1 if warm is not None else 0)
        return real(level, kk, warm)

    monkeypatch.setattr(run_mod, "prepare_scaled_art", spy)
    cold, names_cold, swap_cold = _run(k, view_w, False)
    warm, names_warm, swap_warm = _run(k, view_w, True)
    capsys.readouterr()
    assert swap_cold and swap_cold == swap_warm, "the swap happened, at the same frame"
    assert names_cold == names_warm
    assert cold == warm
    # first level (x2 runs) + the swap (x2 runs); only the swap of the warm run draws ahead
    assert prepared == [0, 0, 0, 1]
    with capsys.disabled():
        print(
            f"\nUPS-8 real swap k={k}: {len(cold)} frames, swap at frame {swap_cold[0]}, "
            f"{sum(a == b for a, b in zip(cold, warm, strict=True))} equal"
        )
