"""S0-13: drawing the ``Ballon`` (§2.42.d depth rule, B4).  Synthetic art only."""

from __future__ import annotations

from lomax_modern.engine.ballon import (
    BEHIND,
    BELOW,
    FRONT,
    Balloon,
    Bomb,
    Explosion,
    balloon_bucket,
    draw_ballons,
    scaled_layer,
)
from tests.fixtures.ballon import ballon_art, mini_state, spawner


class Rec:
    """A framebuffer that records every blit: (x, y, w, h, palette, indices)."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def blit_sprite(self, indices, width, height, palette, x0, y0, **_k) -> None:
        self.calls.append((x0, y0, width, height, palette, tuple(indices)))


def pal(slot: int):
    return ("slot", slot)


def _draw(state, bucket, cam=(0, 0)) -> list[tuple]:
    fb = Rec()
    draw_ballons(fb, state, pal, cam[0], cam[1], bucket)
    return fb.calls


def _state_with(balloon=None, bomb=None, explosion=None):
    b = spawner()
    if balloon:
        b.balloons.append(balloon)
    if bomb:
        b.bombs.append(bomb)
    if explosion:
        b.explosions.append(explosion)
    return mini_state([b]), b


def test_every_layer_of_the_pose_lands_with_its_own_slot_at_full_size() -> None:
    state, _ = _state_with(Balloon(100 << 16, 200 << 16, s=1_000_000, depth=0))
    calls = _draw(state, BEHIND)
    assert [(c[0], c[1], c[2], c[3], c[4]) for c in calls] == [
        (117, 197, 2, 2, ("slot", 1)),  # the small part
        (81, 156, 4, 6, ("slot", 1)),  # the envelope
        (122, 203, 2, 4, ("slot", 6)),  # the bomb in the basket
    ]
    assert calls[1][5] == tuple(range(1, 25))


def test_scale_500_and_2000_scale_sizes_and_offsets_about_the_origin() -> None:
    art = ballon_art()
    layers = art.ball.poses[0]
    env = layers[1]  # (-19, -44) 4 x 6
    _, w, h, dx, dy = scaled_layer(env, 500)
    assert (w, h, dx, dy) == (2, 3, -10, -22)
    px, w, h, dx, dy = scaled_layer(env, 2000)
    assert (w, h, dx, dy) == (8, 12, -38, -88)
    # nearest neighbour: every source pixel becomes a 2 x 2 block
    assert px[0:2] == (1, 1) and px[2:4] == (2, 2) and px[8:10] == (1, 1)
    state, _ = _state_with(Balloon(100 << 16, 200 << 16, s=500_000, depth=8))
    calls = _draw(state, BELOW)
    assert (calls[1][0], calls[1][1], calls[1][2], calls[1][3]) == (90, 178, 2, 3)
    assert calls[1][4] == ("slot", 1) and calls[2][4] == ("slot", 6)
    state, _ = _state_with(Balloon(100 << 16, 200 << 16, s=2_012_430, depth=3))
    calls = _draw(state, FRONT)
    assert (calls[1][0], calls[1][1], calls[1][2], calls[1][3]) == (61, 111, 8, 12)  # 2012 per mille, floor division


def test_scaled_layer_at_1000_is_the_layer_itself() -> None:
    layer = ballon_art().ball.poses[0][1]
    assert scaled_layer(layer, 1000) == (layer.indices, 4, 6, -19, -44)


def test_depth_index_to_bucket() -> None:
    assert balloon_bucket(8) == BELOW  # plane depth 144 - 8 = 136, behind the tiles
    assert [balloon_bucket(i) for i in (7, 0, 1)] == [BEHIND] * 3  # 146, 147, 148
    assert [balloon_bucket(i) for i in (2, 3)] == [FRONT] * 2  # 152, 154


def test_each_balloon_is_drawn_in_exactly_the_bucket_of_its_depth_index() -> None:
    for depth, bucket in ((8, BELOW), (7, BEHIND), (0, BEHIND), (1, BEHIND), (2, FRONT), (3, FRONT)):
        state, _ = _state_with(Balloon(100 << 16, 200 << 16, s=1_000_000, depth=depth))
        counts = {k: len(_draw(state, k)) for k in (BELOW, BEHIND, FRONT)}
        assert counts == {k: (3 if k == bucket else 0) for k in counts}, depth


def test_order_inside_the_behind_bucket_is_146_147_148_and_the_bomb_at_148() -> None:
    b = spawner()
    for depth, x in ((1, 3), (7, 1), (0, 2)):
        b.balloons.append(Balloon(x * 100 << 16, 0, s=1_000_000, depth=depth))
    b.bombs.append(Bomb(500 << 16, 0, 0))
    state = mini_state([b])
    xs = [c[0] for c in _draw(state, BEHIND) if c[2] == 2 and c[3] == 2 and c[4] == ("slot", 1)]
    assert xs == [117, 217, 317]  # depth 7 (x=100), 0 (x=200), 1 (x=300)
    last = _draw(state, BEHIND)[-1]
    assert last[4] == ("slot", 6) and last[0] == 500 - 6  # the BOMB layer, drawn last


def test_explosion_and_debris_are_drawn_in_front_of_the_hero() -> None:
    state, b = _state_with(explosion=Explosion(300, 160, pos=3 << 8))
    from lomax_modern.engine.ballon import Debris

    b.debris.append(Debris(0, 310 << 16, 150 << 16, 0, 0))
    calls = _draw(state, FRONT)
    zwei = calls[0]
    assert (zwei[0], zwei[1], zwei[4], zwei[5]) == (297, 156, ("slot", 5), (4,) * 4)  # pose 3
    assert len(calls) == 2 and calls[1][:2] == (310, 150)
    assert _draw(state, BEHIND) == [] and _draw(state, BELOW) == []


def test_no_art_or_no_spawner_draws_nothing() -> None:
    state = mini_state([])
    assert _draw(state, FRONT) == []


def test_held_bomb_layer_is_drawn_before_the_drop_and_skipped_after() -> None:
    """§2.52.b: BALL keyframe 3 (flags 0x81, ``& 7`` == 1) is skipped once ``+0x70`` has bit 2."""
    held = Balloon(100 << 16, 200 << 16, s=1_000_000, depth=0)
    state, _ = _state_with(held)
    before = _draw(state, BEHIND)
    assert (122, 203, 2, 4, ("slot", 6)) in [c[:5] for c in before]
    held.dropped = True  # the tick the bomb child is born (update runs before draw)
    after = _draw(state, BEHIND)
    assert [c[:5] for c in after] == [
        (117, 197, 2, 2, ("slot", 1)),  # the hand stays
        (81, 156, 4, 6, ("slot", 1)),  # the envelope stays
    ]


def test_bomb_child_is_three_px_right_and_four_up_of_the_held_layer() -> None:
    held = Balloon(100 << 16, 200 << 16, s=1_000_000, depth=0)
    state, b = _state_with(held)
    (held_call,) = [c for c in _draw(state, BEHIND) if c[4] == ("slot", 6)]
    held.dropped = True
    b.bombs.append(Bomb((100 + 31) << 16, (200 + 11) << 16, 0))
    (bomb_call,) = [c for c in _draw(state, BEHIND) if c[4] == ("slot", 6)]
    assert (bomb_call[0] - held_call[0], bomb_call[1] - held_call[1]) == (3, -4)


def test_a_layer_without_flags_is_never_skipped_after_the_drop() -> None:
    held = Balloon(100 << 16, 200 << 16, s=1_000_000, depth=0, dropped=True)
    state, _ = _state_with(held)
    assert len(_draw(state, BEHIND)) == 2  # hand + envelope (flags 0)
