"""LV-21: the stretching hook's updates, target search and release (``docs/file-formats.md``
§2.60.e-g, §2.60.j).  Synthetic anchors only; the hero stands at (1000, 500), count 5."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine import hook as H
from lomax_modern.engine.entities import Player


def _hero(facing: int = 1, up: bool = False):
    p = Player(x=994.0, y=486.0, on_ground=True, facing=facing)  # feet (1000, 500)
    H.start(p, up)
    p.hook_tag, p.hook_pos = (H.HEL5, 0) if p.hook_a else (H.HEL0, 0x200)
    return p


def _anchor(x, y, box, mask, *, plane_ok=True, vx16=0, vy16=0):
    return SimpleNamespace(
        x=x, y=y, box=box, hook_mask=mask, plane_ok=plane_ok, vx16=vx16, vy16=vy16
    )


def _pole(x, y, **kw):
    return _anchor(x, y, H.POLE_BOX, H.MASK_B, **kw)


def _plat(x, y, **kw):
    return _anchor(x, y, (-24, -4, 23, 11), H.MASK_A, **kw)


class Run:
    """Make the hook, then drive updates 1..n (update + draw write-back) like the tick does."""

    def __init__(self, player, anchors):
        self.p, self.anchors, self.counts = player, anchors, [5, 0, 0, 0, 0, 0]
        self.sounds: list[int] = []
        self.emit = lambda s, w: self.sounds.append(s)
        self.hook = H.make(player, self.emit)
        self.sounds.clear()  # 0x2D at the creation is asserted separately
        self.k = 0
        self.log: list[tuple] = []

    def step(self):
        self.k += 1
        h = self.p.hook
        H.update(h, self.p, self.anchors, self.counts, self.emit)
        if self.p.hook is not None:
            H.draw_update(h, self.p)
        self.log.append(
            (self.k, h.len, h.spd, h.x, h.y, int(self.p.x + 6), int(self.p.y + 14))
        )
        return h

    def until_done(self, limit=40):
        while self.p.hook is not None and self.k < limit:
            self.step()


def test_creation_origin_and_sound():
    for facing, up, want in (
        (1, False, (1026, 480)),
        (-1, False, (974, 480)),
        (1, True, (1001, 447)),
    ):
        p = _hero(facing, up)
        sounds = []
        h = H.make(p, lambda s, w, out=sounds: out.append(s))
        assert (h.ox, h.oy) == want and sounds == [H.SND_STRETCH1]
        assert h.variant == ("A" if up else "B") and h.mirror == (facing < 0)


@pytest.mark.parametrize("up", [False, True])
def test_miss_table_and_free_count(up):
    r = Run(_hero(1, up), [])
    r.until_done()
    lens = [row[1] for row in r.log]
    assert lens == [16 * k for k in range(1, 11)] + [144 - 16 * j for j in range(10)]
    assert lens[-1] == 0 and r.p.hook is None and r.counts[0] == 5
    assert r.log[8][2] == 16 and r.log[9][2] == -16  # the turn at update 10
    assert r.sounds == [H.SND_STRETCH2]
    heads = [(row[3], row[4]) for row in r.log]
    if up:
        assert (
            heads[0] == (1001, 435)
            and heads[1] == (1001, 419)
            and heads[9] == (1001, 291)
        )
        assert heads[10] == (1001, 307) and heads[18] == (1001, 435)
        assert not r.p.hook_active and r.p.hook_a  # 0x8000 cleared, 0x10000 left stale
    else:
        assert (
            heads[0] == (1042, 482)
            and heads[1] == (1058, 482)
            and heads[9] == (1186, 482)
        )
        assert heads[10] == (1170, 482) and heads[18] == (1042, 482)
        assert (
            r.p.hook_tag == H.HEL4 and r.p.hook_flag is False
        )  # B ends with HEL4, flag 0


def test_b_latch_right_pulls_and_releases():
    r = Run(_hero(), [_pole(1106, 500)])
    r.until_done()
    assert r.sounds == [H.SND_STRETCH2, H.SND_GRAB1] and r.counts[0] == 4
    assert [row[5] for row in r.log if row[0] >= 6] == [1006 + 6 * i for i in range(11)]
    assert [row[1] for row in r.log if row[0] >= 6] == [74 - 6 * i for i in range(11)]
    assert r.log[5][1] == 74 and r.log[4][1] == 80
    assert r.p.vx * 65536 == 163840 and r.p.vy * 65536 == -327680
    assert r.k == 16 and r.p.hook_pos == 0x300 and r.p.hook_flag is True
    assert not r.p.on_ground and not r.p.jump_straight


def test_b_latch_left_mirrored():
    r = Run(_hero(-1), [_pole(894, 500)])
    r.until_done()
    assert [row[5] for row in r.log if row[0] >= 6] == [994 - 6 * i for i in range(11)]
    assert r.p.vx * 65536 == -163840 and r.counts[0] == 4


def test_b_vy_held_during_pull():
    r = Run(_hero(), [_pole(1106, 500)])
    for _ in range(8):
        r.step()
    assert r.p.vy * 65536 == -8192 and r.p.vx == 0


@pytest.mark.parametrize(
    ("py", "ok"), [(490, True), (505, True), (489, False), (506, False)]
)
def test_pole_y_edges(py, ok):
    r = Run(_hero(), [_pole(1106, py)])
    r.until_done()
    assert (r.counts[0] == 4) is ok
    if ok:
        assert r.log[5][1] == 74  # latched at update 6


@pytest.mark.parametrize(("px", "update"), [(1116, 6), (1117, 7)])
def test_pole_x_edges(px, update):
    r = Run(_hero(), [_pole(px, 500)])
    for _ in range(update - 1):
        r.step()
    assert r.counts[0] == 5
    r.step()
    assert r.counts[0] == 4


@pytest.mark.parametrize("anchor", [_plat(1106, 500), _pole(1106, 500, plane_ok=False)])
def test_wrong_mask_or_plane_never_latches(anchor):
    r = Run(_hero(), [anchor])
    r.until_done()
    assert r.counts[0] == 5 and r.k == 20


def test_a_latch_with_a_still_platform():
    r = Run(_hero(1, True), [_plat(1001, 385)])
    r.until_done()
    assert r.sounds == [H.SND_GRAB1, H.SND_STRETCH2] and r.counts[0] == 4
    assert (
        r.log[3][1] == 52 and r.log[3][6] == 494
    )  # update 4: delta 10, len 48 + 10 - 6
    assert [row[6] for row in r.log if 4 <= row[0] <= 13] == [
        494 - 6 * i for i in range(10)
    ]
    assert [row[1] for row in r.log if 4 <= row[0] <= 13] == [
        52 - 6 * i for i in range(10)
    ]
    assert r.k == 13 and r.p.vy * 65536 == -524288 and r.p.vx == 0
    assert r.p.jump_straight and not r.p.on_ground


@pytest.mark.parametrize(
    ("px", "ok"), [(974, True), (1028, True), (973, False), (1029, False)]
)
def test_platform_x_edges(px, ok):
    r = Run(_hero(1, True), [_plat(px, 385)])
    r.until_done()
    assert (r.counts[0] == 4) is ok


@pytest.mark.parametrize(("py", "update"), [(392, 4), (413, 3), (414, 2)])
def test_platform_y_rows(py, update):
    r = Run(_hero(1, True), [_plat(1001, py)])
    for _ in range(update - 1):
        r.step()
    assert r.counts[0] == 5
    r.step()
    assert r.counts[0] == 4


def test_a_latch_moving_platform_carries_and_launches():
    r = Run(_hero(1, True), [_plat(1001, 385, vx16=0x8000, vy16=-0x4000)])
    r.until_done()
    assert [row[5] for row in r.log if 4 <= row[0] <= 13] == [
        1000,
        1001,
        1001,
        1002,
        1002,
        1003,
        1003,
        1004,
        1004,
        1005,
    ]
    assert [row[6] for row in r.log if 4 <= row[0] <= 13] == [
        493,
        487,
        481,
        475,
        468,
        462,
        456,
        450,
        443,
        437,
    ]
    assert r.p.vx * 65536 == 0x4000 and r.p.vy * 65536 == -532480


def test_left_facing_delta_quirk():
    r = Run(_hero(-1), [_pole(889, 500)])
    for _ in range(6):
        r.step()
    assert r.log[5][1] == 69 and r.log[5][3] == 905
    r = Run(_hero(-1), [_pole(899, 500)])
    for _ in range(6):
        r.step()
    assert r.log[5][1] == 79 and r.log[5][3] == 895


def test_count_falls_only_at_a_latch():
    counts = [5, 0, 0, 0, 0, 0]
    for _ in range(3):
        r = Run(_hero(), [])
        r.counts = counts
        r.until_done()
    assert counts[0] == 5
    r = Run(_hero(), [_pole(1106, 500)])
    r.counts = counts
    r.until_done()
    assert counts[0] == 4


def test_search_slot_order_first_wins():
    a, b = _pole(1106, 500), _pole(1110, 500)
    h = H.Hook("B", False, 1026, 480, 1106, 482)
    assert H.search(h, [a, b], H.MASK_B) is a
    assert H.search(h, [b, a], H.MASK_B) is b


def test_harm_releases_the_hook():
    p = _hero()
    r = Run(p, [])
    r.step()
    assert H.update(p.hook, p, [], r.counts, r.emit, harmed=True) is False
    assert p.hook is None and not p.hook_active
