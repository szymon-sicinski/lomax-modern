"""Play a place change (``Bridge``, ``Exit``, ``Finish``) through the engine by input.

The hero may be *put* near the object (the approach); the walk onto it, the key press and the walk
away are inputs.  Every function returns a list of faults (empty = good), so a sweep can report all
the broken objects of a level at once.  Used by the synthetic test in CI and by the opt-in sweep over
the real levels.
"""

from __future__ import annotations

from lomax_modern.engine import Input, render_tiles
from lomax_modern.engine.bridge import CROSSING_TICKS
from lomax_modern.engine.finish import LAUNCH_DEPTH
from lomax_modern.engine.state import EXIT_ZONE_PX, CameraRig

IDLE, UP, DOWN = Input(), Input(up=True), Input(down=True)
LEFT, RIGHT = Input(left=True), Input(right=True)
#: Where the hero is put beside the object, nearest useful distance first.
APPROACHES = (-40, 40, -24, 24, -14, 14)
MIN_WALK = 8  # px the hero must be able to walk after a crossing
SETTLE_TICKS = 40
STOPPING = 4.0  # px per (px/tick)^2: the hero slows by 1/8 px/tick each tick


def quiet(state) -> None:
    """Take the moving hazards out: this is a test of the place change, not of the fight."""
    for entities in (state.entities, *(d.entities for d in state.dormant.values())):
        for name in ("enemies", "barrels", "boulders", "ballons"):
            if isinstance(getattr(entities, name, None), list):
                setattr(entities, name, [])


def feet(state) -> tuple[float, float]:
    p = state.player
    return p.x + p.width / 2, p.y + p.height


def put(state, x: float, y: float) -> None:
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = x - p.width / 2, y - p.height, 0.0, 0.0, True
    state.hurt_timer = state.death_timer = 0
    state.camera = CameraRig.snap(state.level, p, state.view_w)


def alive(state) -> bool:
    return state.death_timer == 0 and not state.game_over


def walk_to(state, x: float, limit: int = 240) -> bool:
    """Walk until the feet stand still within 6 px of ``x``, letting go early enough to stop there."""
    for _ in range(limit):
        dx, vx = x - feet(state)[0], state.player.vx
        if vx == 0 and abs(dx) <= 6 and state.player.on_ground:
            return alive(state)
        if not alive(state):
            return False
        braking = vx * vx * STOPPING if vx * dx > 0 else 0.0
        state.tick(IDLE if braking >= abs(dx) - 2 else RIGHT if dx > 0 else LEFT)
    return False


def approach(state, x: int, y: int) -> bool:
    """Put the hero beside ``(x, y)`` and walk him onto it."""
    for dx in APPROACHES:
        floor = state.level.floor_at(x + dx, y - 24, 48)
        if floor is None:
            continue
        put(state, x + dx, floor[0])
        for _ in range(5):
            state.tick(IDLE)
        if walk_to(state, x) and abs(feet(state)[1] - y) < 10:
            return True
    return False


def can_walk(state) -> bool:
    """The hero, free again, walks at least :data:`MIN_WALK` px to a side; he is put back after."""
    x, y = feet(state)
    for key in (RIGHT, LEFT):
        for _ in range(30):
            state.tick(key)
        moved = abs(feet(state)[0] - x) >= MIN_WALK and alive(state)
        put(state, x, y)
        state.tick(IDLE)
        if moved:
            return True
    return False


def drawn_pixels(state) -> int:
    """How many pixels of the picture the 3-D footbridges own: the frame with and without them."""
    with_it = list(render_tiles(state.level, state).pixels)
    holders = [state.entities, *(d.entities for d in state.dormant.values())]
    saved = [h.bridges for h in holders]
    try:
        for h in holders:
            h.bridges = []
        without = list(render_tiles(state.level, state).pixels)
    finally:
        for h, bridges in zip(holders, saved):
            h.bridges = bridges
    return sum(a != b for a, b in zip(with_it, without))


def cross_bridge(
    state, plane: int, bridge, *, min_near: int, min_far: int
) -> list[str]:
    """Walk onto ``bridge``, press Up, arrive in ``plane + 1``, walk, come back with Down, walk.

    ``min_near`` / ``min_far``: the visible pixels of the footbridge with the hero on this side (he
    stands in front of it) and on the far side.
    """
    where = f"plane {plane} bridge ({bridge.x}, {bridge.y + 4})"
    faults: list[str] = []
    if state.player.plane != plane:
        state.enter_plane(plane)
    if not approach(state, bridge.x, bridge.y + 4):
        return [f"{where}: not reached by walking"]
    if (n := drawn_pixels(state)) < min_near:
        faults.append(f"{where}: {n} px of the footbridge drawn before the crossing")
    for key, target in ((UP, plane + 1), (DOWN, plane)):
        name = "Up" if key is UP else "Down"
        x, y = feet(state)
        state.tick(key)
        if state.crossing is None:
            return [*faults, f"{where}: {name} starts nothing"]
        for _ in range(CROSSING_TICKS - 1):
            state.tick(IDLE)
        if state.crossing is not None or state.player.plane != target:
            return [*faults, f"{where}: {name} ends in plane {state.player.plane}, not {target}"]
        if feet(state) != (x, y):
            faults.append(f"{where}: {name} moves the hero {(x, y)} -> {feet(state)}")
        slid = bridge.tween
        if slid and state.hero_plane_zoom() != 1000:
            faults.append(f"{where}: after {name} his plane is at {state.hero_plane_zoom()} / 1000")
        if (n := drawn_pixels(state)) < (min_far if key is UP else min_near):
            faults.append(f"{where}: {n} px of the footbridge drawn after {name}")
        for _ in range(SETTLE_TICKS):
            state.tick(IDLE)
        if not alive(state) or not state.player.on_ground or abs(feet(state)[1] - y) > 32:
            return [*faults, f"{where}: after {name} the hero does not stand"]
        if not can_walk(state):
            faults.append(f"{where}: after {name} the hero cannot walk on")
        if key is UP and not walk_to(state, bridge.x):
            return [*faults, f"{where}: the way back is not reached by walking"]
    return faults


def take_exit(state) -> list[str]:
    """Walk right into the ``Exit`` zone: the level change must start."""
    state = _with_next(state)
    end = state.level.width_px - EXIT_ZONE_PX
    y = state.entities.exits[0].y_px
    for dx in (60, 40, 20, 8):
        floor = state.level.floor_at(end - dx, y - 24, 48)
        if floor is None:
            continue
        put(state, end - dx, floor[0])
        for _ in range(180):
            state.tick(RIGHT)
            if state.exit_run is not None or state.complete:
                return []
            if not alive(state):
                break
    return [f"Exit y {y}: walking right does not start the level change"]


def _with_next(state):
    state.has_next = True
    return state


def take_lift(state, plane: int, index: int) -> list[str]:
    """Walk under the ``Finish`` lift, hold Up: it must carry the hero to the end of the section."""
    if state.player.plane != plane:
        state.enter_plane(plane)
    lift = state.entities.finishes[index]
    where = f"plane {plane} Finish ({lift.x}, {lift.y})"
    for dx in APPROACHES:
        floor = state.level.floor_at(lift.x + dx, lift.y + 8, 130)
        if floor is None or not lift.y < floor[0] < lift.y + LAUNCH_DEPTH:
            continue
        put(state, lift.x + dx, floor[0])
        if walk_to(state, lift.x):
            break
    else:
        return [f"{where}: not reached by walking"]
    for _ in range(600):
        state.tick(UP)
        if state.section_end:
            return []
    return [f"{where}: Up does not end the section"]


__all__ = [
    "approach",
    "can_walk",
    "cross_bridge",
    "drawn_pixels",
    "put",
    "quiet",
    "take_exit",
    "take_lift",
    "walk_to",
]
