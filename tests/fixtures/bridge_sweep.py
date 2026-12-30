"""Cross every ``Bridge`` of a level inside :func:`run_slice` and look at the backdrop of every frame.

The hero is *put* on a bridge; Up, the way over, Down and the way back are inputs of the play loop.
:class:`BackdropSweep` is both the loop's input script and its frame sink.  Used by the synthetic
test in CI and by the opt-in sweep over the real levels.
"""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import compress
from types import SimpleNamespace

from lomax_modern.engine import Input, render_tiles
from lomax_modern.engine.bridge import CROSSING_TICKS
from tests.fixtures.crossings import put, quiet

# ``lomax_modern.engine.render`` is also the name of a function there
render_mod = importlib.import_module("lomax_modern.engine.render")

IDLE, UP, DOWN = Input(), Input(up=True), Input(down=True)
BEFORE, AFTER = 3, 8  # frames looked at on each side of a crossing
FRAMES = BEFORE + CROSSING_TICKS + AFTER  # per crossing; a bridge is crossed twice


@contextmanager
def _no_backdrop():
    real = render_mod.backdrop_cache
    render_mod.backdrop_cache = lambda _level: SimpleNamespace(draw=lambda *_a, **_k: None)
    try:
        yield
    finally:
        render_mod.backdrop_cache = real


# A sweep looks at some hundred million pixels, so these helpers leave the loops to C
# (slices, ``map``, ``compress``, ``count``): no Python step per pixel.


def _samples(frame, scale: int):
    """One physical pixel of every logical one (same sequence type as ``frame.pixels``)."""
    pw, ph, pixels = frame.width, frame.height, frame.pixels
    out = pixels[:0]
    for y in range(0, ph, scale):
        out += pixels[y * pw : (y + 1) * pw : scale]
    return out


def open_pixels(state, scale: int) -> list[int]:
    """The logical pixels of the picture with nothing in front of the backdrop."""
    with _no_backdrop():
        bare = _samples(render_tiles(state.level, state, sprite_scale=scale), scale)
    return list(compress(range(len(bare)), map(render_mod.COLOUR_SKY.__eq__, bare)))


class BackdropSweep:
    """Per crossing (``(plane, bridge x, "Up" | "Down")``) the backdrop coverage of its frames.

    The coverage of a frame is the share of its open pixels (:func:`open_pixels`) that show a
    colour: not the framebuffer's fill and not black.
    """

    def __init__(self, scale: int) -> None:
        self.scale = scale
        self.coverage: dict[tuple, list[float]] = {}
        self.open: dict[tuple, int] = {}  # the fewest open pixels of a frame
        self.faults: list[str] = []
        self.where: tuple | None = None
        self.state = None
        self._steps: Iterator[Input] | None = None

    # -- the input script ----

    def script(self, _tick: int, state) -> Input:
        self.state = state
        if self._steps is None:
            quiet(state)
            self._steps = self._play(state)
        return next(self._steps, IDLE)

    def _play(self, state) -> Iterator[Input]:
        for plane in state.level.hero_planes:
            for i in range(len(state.plane_state(plane).entities.bridges)):
                if state.player.plane != plane:
                    state.enter_plane(plane)
                bridge = state.entities.bridges[i]
                for name, key, target in (("Up", UP, plane + 1), ("Down", DOWN, plane)):
                    put(state, bridge.x, bridge.y + 4)
                    self.where = (plane, bridge.x, name)
                    for _ in range(BEFORE):
                        yield IDLE
                    put(state, bridge.x, bridge.y + 4)
                    yield key
                    if state.crossing is None:
                        self.faults.append(f"{self.where}: starts nothing")
                    for _ in range(CROSSING_TICKS - 1):
                        yield IDLE
                    if state.crossing is not None or state.player.plane != target:
                        self.faults.append(f"{self.where}: ends in plane {state.player.plane}")
                    for _ in range(AFTER):
                        yield IDLE
        self.where = None

    # -- the frame sink ----

    def on_frame(self, _tick: int, frame) -> None:
        if self.where is None:
            return
        at = open_pixels(self.state, self.scale)
        pixels, nothing = _samples(frame, self.scale), {0, render_mod.COLOUR_SKY}
        behind = list(map(pixels.__getitem__, at))
        shown = len(behind) - sum(map(behind.count, nothing))
        self.coverage.setdefault(self.where, []).append(shown / len(at) if at else 1.0)
        self.open[self.where] = min(len(at), self.open.get(self.where, len(pixels)))

    def bare(self, least: float) -> list[str]:
        """One line per crossing with frames whose coverage is below ``least``."""
        out = []
        for where, shares in self.coverage.items():
            if bad := sum(share < least for share in shares):
                out.append(f"{where}: {bad} of {len(shares)} frames, least {min(shares):.2f}")
        return out
