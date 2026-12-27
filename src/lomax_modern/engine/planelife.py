"""The planes of a zoom section the hero is not in: their objects live on (§2.69.f).

The original has one object pool for all planes.  Every tick ``0x40EE50`` updates **every** object
in it, with no test of the plane; ``0x412450`` spawns and ``0x40F040`` releases per plane, by that
plane's draw depth (:func:`zoomplane.plane_depth`) and the camera [V], and an emulated run shows
the same [M]:

* depth below 67 or above 216: every object is released (:data:`SHUT`).  At rest that leaves the
  hero's plane, the next one and the one before it;
* depth below 128 (the smaller plane): the wider windows of ``0x464550`` (:data:`FAR`);
* else the windows of ``0x464540`` (:data:`NEAR`).

What needs the hero tests his plane first: touching (``0x414390``), being hit (``0x413E40``),
standing (``0x413510``, ``0x4131C0``), his contact loop (``0x40FF10``), the ``Generator``
(``0x42D17F``), the fuse of a ``Barrel`` (``0x42E150``), the spawner of a ``Ballon``
(``0x42975B``) and the arming of ``Boulders`` (``0x428B79``) [V].  So nothing in another plane
meets him.  A ``Henchlemming``'s rest, a new ``Barrel``'s direction and a balloon under way read
his position without that test, and do so here.

:func:`step_other_planes` puts such a plane's objects in place (``GameState._in_plane``) with an
:class:`AwayHero` and runs the ordinary object steps.  Levels without zoom planes never get here.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, fields
from typing import TYPE_CHECKING

from .contact import AWAY
from .entities import VIEW_H, Input, Player
from .platforms import ObjectSupport, step_object_support
from .zoomplane import DEPTH_STEP, plane_depth

if TYPE_CHECKING:
    from .state import GameState

NEAR, FAR, SHUT = 0, 1, 2
LIVE_MIN, LIVE_MAX = 67, 216  # [V] 0x40F2C0, 0x40F2A4
FAR_BELOW = 128  # [V] 0x4124B7, 0x40F2DB
#: What the windows of ``0x464550`` have more than those of ``0x464540``, by the near x margin.
_WIDER = {80: (30, 30), 160: (30, 30), 340: (60, 30)}


@dataclass
class AwayHero(Player):
    """The hero as another plane's objects see him: where he is, but nothing meets him."""

    away = True
    #: ``select_clip`` of the hero, its tag marked so that ``hero_box`` is out of reach.
    away_clip: tuple[str, int] = (AWAY, 0)

    @property
    def spin_active(self) -> bool:
        return False


def sight_of(state: GameState, plane: int | None) -> int:
    """:data:`NEAR`, :data:`FAR` or :data:`SHUT` for ``plane`` now."""
    planes = getattr(state.level, "zoom_planes", ())
    if plane not in planes:
        return NEAR
    depth = plane_depth(DEPTH_STEP * planes.index(plane), state.zoom_offset)
    if not LIVE_MIN <= depth <= LIVE_MAX:
        return SHUT
    return FAR if depth < FAR_BELOW else NEAR


def window_margin(state: GameState, margin: tuple[int, int]) -> tuple[int, int] | None:
    """The spawn / release margin of the plane being stepped; ``None`` = no window at all."""
    sight = getattr(state, "sight", NEAR)
    if sight == NEAR:
        return margin
    if sight == SHUT:
        return None
    dx, dy = _WIDER[margin[0]]
    return margin[0] + dx, margin[1] + dy


def in_window(state: GameState, x: int, y: int, margin: tuple[int, int]) -> bool:
    """The window test of ``0x412450`` / ``0x40F040`` for the plane being stepped."""
    cam = state.camera
    got = window_margin(state, margin)
    return got is not None and (
        cam.cam_x - got[0] <= x <= cam.cam_x + state.view_w + got[0]
        and cam.cam_y - got[1] <= y <= cam.cam_y + VIEW_H + got[1]
    )


@contextmanager
def _away_from(state: GameState, plane: int) -> Iterator[None]:
    """``plane``'s objects live, the hero (and all that is his) out of their reach."""
    from .state import select_clip

    hero, support, projectile = state.player, state.support, state.projectile
    spin, tumb = state.spin_seen_by_targets, state.tumb_seen_by_targets
    sight = state.sight
    ghost = AwayHero(**{f.name: getattr(hero, f.name) for f in fields(Player)})
    tag, pose = select_clip(hero)
    ghost.away_clip = (AWAY + tag, pose)
    ghost.tumb_active = False
    state.player, state.support, state.projectile = ghost, ObjectSupport(), None
    state.spin_seen_by_targets = state.tumb_seen_by_targets = False
    state.sight = sight_of(state, plane)
    try:
        with state._in_plane(plane):
            yield
    finally:
        state.player, state.support, state.projectile = hero, support, projectile
        state.spin_seen_by_targets, state.tumb_seen_by_targets = spin, tumb
        state.sight = sight


def step_other_planes(state: GameState) -> None:
    """One tick of every other plane that has objects.

    A plane that has just gone out of range is stepped while the crossing that took it there
    lasts: its release passes empty it, and after that there is nothing to step.
    """
    if state.game_over or not getattr(state.level, "zoom_planes", ()):
        return
    for plane in sorted(state.dormant):
        if sight_of(state, plane) != SHUT or state.crossing is not None:
            with _away_from(state, plane):
                _step_objects(state)


def _step_objects(state: GameState) -> None:
    """The object steps of ``GameState.tick``, in its order, less those that are the hero's."""
    from .ballon import step_ballons
    from .barrel import step_barrels
    from .boom import step_booms
    from .boulders import step_boulders
    from .critters import step_critters
    from .enemies import step_enemies
    from .finish import step_finish
    from .hits import step_pots
    from .jumppad import step_jumppads
    from .lemming import step_freed
    from .moneybag import step_moneybags
    from .pot_hop import step_pots_in_play
    from .pot_items import step_pot_items
    from .rock import step_rocks
    from .thief import step_thieves

    step_enemies(state)
    step_rocks(state)
    step_booms(state)
    step_pots(state)
    step_pots_in_play(state)
    step_pot_items(state)
    step_freed(state)
    step_barrels(state)
    step_boulders(state)
    step_moneybags(state)
    step_thieves(state)
    step_ballons(state)
    step_critters(state)
    step_finish(state, Input())
    step_jumppads(state)
    step_object_support(state)
