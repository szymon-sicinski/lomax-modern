"""The stamp blitter against the per-pixel one it replaced (synthetic data only).

``ReferenceFramebuffer`` is the previous implementation of the blit methods,
kept as the oracle: the fast path must leave the same ``pixels`` behind.
"""

from __future__ import annotations

import gc
import random
import weakref

import pytest

from lomax_modern import renderer
from lomax_modern.anim_clip import mirrored
from lomax_modern.anim_nmy import AnimPixels
from lomax_modern.art import FLIP_H, FLIP_V, ArtError, Cell, TileRecord, TileSlot
from lomax_modern.renderer import Framebuffer, Palette565, StampCache

FLIPS = (0, FLIP_H, FLIP_V, FLIP_H | FLIP_V)
WIDTH, HEIGHT = 48, 36
OTHER_KEY = 7


class ReferenceFramebuffer(Framebuffer):
    def fill_rect(self, x0, y0, w, h, value):
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                self.set(x, y, value)

    def blit_cell(self, cell, palette, x0, y0, *, flip=0, transparent_index=0):
        for dy in range(8):
            for dx in range(8):
                sx = (7 - dx) if flip & FLIP_H else dx
                sy = (7 - dy) if flip & FLIP_V else dy
                index = cell.pixels[sy * 8 + sx]
                if index == transparent_index:
                    continue
                self.set(x0 + dx, y0 + dy, palette.word(index))

    def blit_tile(
        self, record, cells, palette, x0, y0, *, layout="strip", transparent_index=0
    ):
        for slot, cell_slot in enumerate(record.slots):
            if not 0 <= cell_slot.index < len(cells):
                continue
            if layout == "strip":
                dx, dy = slot * 8, 0
            else:
                dx, dy = (slot // 2) * 8, (slot % 2) * 8
            self.blit_cell(
                cells[cell_slot.index],
                palette,
                x0 + dx,
                y0 + dy,
                flip=cell_slot.flip,
                transparent_index=transparent_index,
            )

    def blit_sprite(
        self, indices, width, height, palette, x0, y0, *, transparent_index=0
    ):
        for y in range(height):
            base = y * width
            for x in range(width):
                index = indices[base + x]
                if index == transparent_index:
                    continue
                self.set(x0 + x, y0 + y, palette.word(index))


def _indices(rng: random.Random, count: int) -> bytes:
    """Mostly opaque, with runs of both transparent keys inside rows."""
    out: list[int] = []
    while len(out) < count:
        value = rng.choice((0, OTHER_KEY, None, None, None))
        for _ in range(rng.randint(1, 5)):
            out.append(rng.randrange(256) if value is None else value)
    return bytes(out[:count])


def _slot(rng: random.Random, bank: int) -> TileSlot:
    index = rng.choice((rng.randrange(bank), rng.randrange(bank), bank + 3))
    return TileSlot(index, rng.choice(FLIPS))


def _scene(seed: int):
    rng = random.Random(seed)
    palettes = [
        Palette565(slot, tuple(rng.randrange(0x10000) for _ in range(256)))
        for slot in (0, 1)
    ]
    banks = [_indices(rng, 64) for _ in range(12)] + [bytes(64), bytes([200]) * 64]
    cells = tuple(Cell(n, pixels) for n, pixels in enumerate(banks))
    records = [
        TileRecord(n, tuple(_slot(rng, len(cells)) for _ in range(4)))
        for n in range(20)
    ]
    sizes = [(1, 9), (11, 1), (0, 5), (5, 0), (0, 0), (-3, 4), (WIDTH + 9, 3)]
    sizes += [(rng.randint(1, 30), rng.randint(1, 30)) for _ in range(20)]
    sprites = [(_indices(rng, max(w, 0) * max(h, 0)), w, h) for w, h in sizes]
    sprites += [(tuple(i), w, h) for i, w, h in sprites[-3:]]
    sprites += [(list(i), w, h) for i, w, h in sprites[:2]]
    return rng, palettes, cells, records, sprites


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_stamps_match_the_per_pixel_blitter(seed: int) -> None:
    rng, palettes, cells, records, sprites = _scene(seed)
    fast = Framebuffer(WIDTH, HEIGHT, fill=0x1234)
    oracle = ReferenceFramebuffer(WIDTH, HEIGHT, fill=0x1234)
    for n in range(2500):
        kind = rng.choice(("cell", "tile", "tile", "sprite", "sprite", "rect"))
        x = rng.randint(-40, WIDTH + 40)
        y = rng.randint(-40, HEIGHT + 40)
        if rng.random() < 0.5:  # straddle an edge or sit fully inside
            x = rng.randint(-9, WIDTH + 1)
            y = rng.randint(-9, HEIGHT + 1)
        palette = rng.choice(palettes)
        key = rng.choice((0, OTHER_KEY))
        if kind == "cell":
            args = (rng.choice(cells), palette, x, y)
            kwargs = {"flip": rng.choice(FLIPS), "transparent_index": key}
        elif kind == "tile":
            bank = cells if rng.random() < 0.9 else list(cells)
            args = (rng.choice(records), bank, palette, x, y)
            kwargs = {
                "layout": rng.choice(("strip", "2x2")),
                "transparent_index": key,
            }
        elif kind == "sprite":
            indices, w, h = rng.choice(sprites)
            args = (indices, w, h, palette, x, y)
            kwargs = {"transparent_index": key}
        else:
            args = (x, y, rng.randint(-3, 60), rng.randint(-3, 50), rng.randrange(99))
            kwargs = {}
        name = "fill_rect" if kind == "rect" else f"blit_{kind}"
        getattr(fast, name)(*args, **kwargs)
        getattr(oracle, name)(*args, **kwargs)
        assert fast.pixels == oracle.pixels, (n, name, x, y, kwargs)
    assert len(fast.pixels) == WIDTH * HEIGHT


def test_a_mutated_list_is_not_served_from_the_cache() -> None:
    palette = Palette565(0, tuple(range(256)))
    indices = [1, 2]
    fb = Framebuffer(2, 1)
    fb.blit_sprite(indices, 2, 1, palette, 0, 0)
    indices[0] = 9
    fb.blit_sprite(indices, 2, 1, palette, 0, 0)
    assert fb.pixels == [9, 2]


def test_bad_layout_and_bad_palette_index_still_raise() -> None:
    _, palettes, cells, records, _ = _scene(4)
    palette = palettes[0]
    fb = Framebuffer(WIDTH, HEIGHT)
    with pytest.raises(ArtError, match="layout must be"):
        fb.blit_tile(records[0], cells, palette, 0, 0, layout="grid")
    for _ in range(2):  # a failed build must not leave a stamp behind
        for x in (0, -500):  # off-screen pixels are looked up too
            with pytest.raises(ArtError, match="palette index 300 outside 0-255"):
                fb.blit_sprite((1, 300), 2, 1, palette, x, 0)
            with pytest.raises(ArtError, match="palette index -1 outside 0-255"):
                fb.blit_sprite((-1,), 1, 1, palette, x, 0)


def test_cache_is_bounded_and_keeps_its_key_objects_alive() -> None:
    cache = StampCache(limit=3)
    first = Cell(0, bytes(64))
    alive = weakref.ref(first)
    cache.get(("k", id(first)), (first,), lambda: "stamp")
    del first
    gc.collect()
    assert alive() is not None  # so its id() cannot be reused
    for n in range(10):
        cache.get(n, (), lambda: "other")
    gc.collect()
    assert len(cache.entries) == 3
    assert alive() is None


def test_mirrored_is_built_once_per_source_frame() -> None:
    pixels = AnimPixels(3, 2, (1, 2, 3, 4, 5, 6))
    first = mirrored(pixels)
    assert first.indices == (3, 2, 1, 6, 5, 4)
    assert mirrored(pixels) is first
    assert renderer.DERIVED.hits > 0
