"""Synthetic fixtures for the ``Ballon`` tests (docs/file-formats.md §2.42).  No game bytes."""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine.ballon import Ballon
from lomax_modern.engine.entities import Player
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import BallonArt, SpriteClip

CAM = (3800, 100)
HERO_FEET = (3900, 300)  # 3900 & 31 == 28
ZWEI_BOX = (-31, -44, 30, 2)


def hero_at(feet_x: int, feet_y: int, *, vx: float = 0.0) -> Player:
    """A standing hero (clip STA1, box (-9, -41, 9, -1)) whose feet origin is ``(x, y)``."""
    p = Player(x=feet_x - Player.width // 2, y=float(feet_y - Player.height))
    p.on_ground, p.vx = True, vx
    return p


def _pose(*layers):
    return tuple(
        HudSprite(dx, dy, w, h, px, slot, False, *fl) for dx, dy, w, h, slot, px, *fl in layers
    )


def ballon_art() -> BallonArt:
    """BALL: one pose, three layers of different size, offset and slot (envelope, small part,
    bomb in the basket, as §2.42.b); BOMB: one layer slot 6; ZWEI: 16 one-layer poses."""
    ball = SpriteClip(
        64,
        (
            _pose(
                (17, -3, 2, 2, 1, (1, 2, 3, 4)),
                (-19, -44, 4, 6, 1, tuple(range(1, 25))),
                (22, 3, 2, 4, 6, (5, 6, 7, 8, 9, 10, 11, 12), 0x0681),
            ),
        ),
        1,
    )
    bomb = SpriteClip(64, (_pose((-6, -12, 2, 2, 6, (7, 7, 7, 7))),), 6)
    zwei = SpriteClip(
        98, tuple(_pose((-3, -4, 2, 2, 5, (i + 1,) * 4)) for i in range(16)), 5
    )
    deb = SpriteClip(47, tuple(_pose((0, 0, 1, 1, 5, (i + 1,))) for i in range(4)), 5)
    return BallonArt(ball, bomb, zwei, ZWEI_BOX, (deb, deb), (None, None))


def spawner(**kw) -> Ballon:
    base = dict(place_x=3880, place_y=255, flags=0x200, window=2, p0=140)
    base.update(kw)
    return Ballon(**base)


class Rand:
    """A scripted ``rand()`` (the random seam): returns the values in turn, then the last."""

    def __init__(self, *values: int) -> None:
        self.values = list(values) or [0]
        self.draws = 0

    def __call__(self) -> int:
        v = self.values[min(self.draws, len(self.values) - 1)]
        self.draws += 1
        return v


def floor_below(f: int, reach: int = 48):
    """A floor probe that finds the floor ``f`` from ``f - reach`` down, as the 4-row scan."""
    return lambda x, y, rows=4: (f, 0) if y >= f - reach else None


def mini_state(
    spawners=(), *, feet=HERO_FEET, cam=CAM, floor=None, rand=None, tick=0, art=None
) -> SimpleNamespace:
    """The few fields the ballon pass reads (a real :class:`GameState` is used elsewhere)."""
    sounds: list = []
    state = SimpleNamespace(
        player=hero_at(*feet),
        camera=SimpleNamespace(cam_x=cam[0], cam_y=cam[1]),
        view_w=320,
        tick_count=tick,
        shake=0,
        helmet_marked=False,
        ballon_rand=rand or Rand(0),
        ballon_debris_rand=Rand(5, 9, 3, 12, 20, 1, 2, 30),
        level=SimpleNamespace(
            ballon_art=art if art is not None else ballon_art(),
            floor_at=floor or (lambda x, y, rows=4: None),
        ),
        entities=SimpleNamespace(
            ballons=list(spawners), enemies=[], barrels=[], pots=[], moneybags=[]
        ),
        sounds=sounds,
    )
    state.emit_sound = lambda sid, entity=0, *a, **k: sounds.append((sid, entity)) or True
    return state
