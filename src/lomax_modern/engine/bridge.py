"""``Bridge`` (§2.57.d, LV-13; update ``0x432D30``-``0x4330E1``): a portal between plane P and P + 1.

Standing on it (|Δx| < 8, |Δy| < 10 of the placement point, whose y the init lowers by 4), grounded
and with no input lock, the hero presses **Up** (in plane P) or **Down** (in plane P + 1) and the
crossing starts.  The crossing is a counter ``c`` (1000 → 750 going up, 750 → 1000 coming back,
2 per update: **125 updates**) during which the hero is frozen, invulnerable (the contact loop
skips while the freeze word ``0x52C568`` ≠ 0) and plays his ``IN`` / ``OUT`` clip.  The hero's
plane changes on the first update (:meth:`GameState.enter_plane`), he keeps his x and y, and the
opposite key *held* reverses the counter at once (Down first).  At 750 or 1000 the freeze clears
and the hero is free in the same update.  The portal is no platform, hurts nothing and makes no
sound.

The crossing is a property of the game, not of the bridge entity: the object that started it
lives in the plane the hero just left, which is frozen, so its counter is kept on
:attr:`GameState.crossing`.

The view (§2.69): the crossing slides the viewer among the zoom planes (:attr:`Crossing.cam_offset`
-> ``GameState.zoom_offset``) and the hero is drawn at his own distance between the two planes; both
are drawn by :mod:`zoomrender`, with the 3-D footbridge (:func:`bridge_nodes`) and the two marker
pairs.  A bridge whose placement flag bit 0 is set does not slide the view: the hero then walks off
into the distance and is played there at 75 %.  Tags as elsewhere: [V] an instruction, [M] measured,
[H] a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from . import quad
from .entities import Input
from .zoomplane import DEPTH_STEP, ZOOM_1

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

#: [V] ``+0x40 -= 4`` at the init: the object stands 4 px above its placement point.
INIT_DY = -4
HALF_W = 8  # [V] |hero_x - x| < 8
HALF_H = 10  # [V] |hero_y - y| < 10
START_UP = 1000  # [V] c after an IN; also the end of an OUT
START_DOWN = 750  # [V] c after an OUT; also the end of an IN
STEP = 2  # [V] counter step per update: (1000 - 750) / 2 = 125 updates
CROSSING_TICKS = (START_UP - START_DOWN) // STEP
TWEEN_FROM, TWEEN_TO = 808, 942  # [V] counter window of the camera-offset interpolation
TWEEN_SPAN = 335  # [V] 67 * 5: the offset reached at 808; OUT starts at base + 335
HERO_CLIP_RATE = 64  # §2.6.2 row 36: rate 64, i.e. 1/256 pose per unit
CLIP_IN, CLIP_OUT = "IN", "OUT"

RULES_LINE = (
    "bridge rules [V §2.57.d, M]: a portal between plane P and P + 1: the grounded hero within "
    "|dx| < 8, |dy| < 10 of the placement (y - 4) presses Up in plane P (or Down in P + 1); at "
    "once his plane changes, x and y stay, he is frozen and invulnerable for 125 updates "
    "(counter 1000 <-> 750, 2 a tick); the opposite held key reverses it (Down first); at the end "
    "he is free in the same update; "
    "the view slides by 335 (one plane) unless the placement's flag bit 0 is set [M §2.69]; "
    "[H, Q110]: the input lock 0x52C52C (here: the entry hold, a walk-in, the exit run), the "
    "IN / OUT clip's poses (looped)"
)


@dataclass
class Bridge:
    """One ``Bridge`` placement: static; the crossing it starts lives on the game state."""

    index: int
    gnmy_index: int
    plane: int
    x: int
    y: int  # the object's y: the placement's - 4
    #: ``+0xF4`` = not (flags & 1): the camera-offset tween on the way in.
    tween: bool = True
    #: ``p0`` -> ``+0x88``: the 3-D model's vertical offset.
    model_dy: int = 0


@dataclass
class Crossing:
    """The running crossing: ``c`` = ``+0x80``, ``d`` = ``+0x84``, the bridge's plane ``P``."""

    plane: int
    c: int
    d: int
    tween: bool
    base: int = 0  # ``+0xF8``: the camera offset the interpolation starts from
    cam_offset: int = 0  # ``0x52C5C4``, copied to ``GameState.zoom_offset`` on every update
    phase: int = 0  # the hero's IN / OUT clip position, 1/256 poses
    seen: int = 0  # ``0x52C568``: the counter the draw of this update reads (before the step)

    @property
    def clip(self) -> str:
        return CLIP_IN if self.d < 0 else CLIP_OUT

    @property
    def freeze(self) -> int:
        """``0x52C568``: the hero's freeze / invulnerability word (the counter of this update)."""
        return self.c


def new_bridges(level: Level) -> list[Bridge]:
    """One bridge per ``Bridge`` placement of the plane ``level`` is a view of."""
    out: list[Bridge] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "bridge":
            continue
        params = getattr(entry, "params", ()) or ()
        out.append(
            Bridge(
                len(out),
                gnmy_index,
                level.playfield,
                entry.x,
                entry.y + INIT_DY,
                tween=not (entry.flags & 1),
                model_dy=(int(params[0]) ^ 0x8000) - 0x8000
                if params
                else 0,  # signed word
            )
        )
    return out


def blit_shift(c: int) -> int:
    """``0x4777C4``: 0 … 24, read by the transition blit (§2.57.d): ``trunc(3 * g(c) / 2)``."""
    if c >= 920:
        g = (1000 - c) // 5
    elif c > 830:
        g = 16
    else:
        g = (c - 750) // 5
    return (3 * g) // 2


#: [V] ``0x4332AB`` / ``0x43323C``: y of the marker in the bridge's own plane and in the next one,
#: relative to the placement.
MARKER_DY_HERE, MARKER_DY_NEXT = -2, 2
MODEL_PITCH = 0x2C  # [V] 0x432CD6: the model's one turn, 44 / 4096


def bridge_nodes(
    b: Bridge, art, n: int, cam: tuple[int, int], w: int, sine, view_w: int
) -> list[quad.Node]:
    """The footbridge's queued quads (draw ``0x4330F0``): three lists, each with its own bucket.

    ``n`` is the bridge plane's place among the zoom planes, ``cam`` the camera, ``w`` the zoom
    offset.  The base is ``(x - cam x - 160, p0 + y - cam y - 120, 180 n)`` with the y left by the
    marker draw of the frame before (``+0x40`` = init y + 2, ``0x433266``).
    """
    base = (
        b.x - cam[0] - view_w // 2,
        b.model_dy + b.y + 2 - cam[1] - 120,
        DEPTH_STEP * n,
    )
    nodes: list[quad.Node] = []
    for quads in art.lists:
        nodes += quad.queue_list(quads, (MODEL_PITCH, 0, 0), base, w, sine, centre_x=view_w // 2)
    return nodes


def camera_offset(c: int, base: int) -> int:
    """``0x52C5C4`` while the tween runs (808 ≤ c ≤ 942): ``trunc((c - 942) / 2) * 5 + base``."""
    return int((c - TWEEN_TO) / 2) * 5 + base


def freeze_word(state: GameState) -> int:
    """``0x52C568``: non-zero while the hero is crossing (``Barrel`` / ``Boulders`` read it)."""
    return state.crossing.freeze if state.crossing is not None else 0


def input_locked(state: GameState) -> bool:
    """[H, Q110] ``0x52C52C``: the engine's own input locks that do not zero the hero's input."""
    entry = state.entry
    if entry is not None and (entry.holding or entry.walk_in or entry.lock > 0):
        return True
    return state.exit_run is not None or state.forced_run


def _near(state: GameState, b: Bridge) -> bool:
    from .state import _feet

    fx, fy = _feet(state.player)
    return abs(fx - b.x) < HALF_W and abs(fy - b.y) < HALF_H


def _cancel_spin(state: GameState) -> None:
    """``0x59F164 := 0``, ``0x498F70 := 0``: the crossing ends a SPIN."""
    p = state.player
    p.spin_air, p.spin_ground = False, 0
    p.spin_phase = 0


def _start(state: GameState, b: Bridge, going_up: bool) -> None:
    here = state.player.plane
    base = state.zoom_offset
    if going_up:
        tween = b.tween
        target, c, d, offset_base = b.plane + 1, START_UP, -STEP, base
    else:
        tween = state.hero_plane_zoom() == ZOOM_1  # [V] 0x432E67
        target, c, d, offset_base = b.plane, START_DOWN, STEP, base + TWEEN_SPAN
    state.crossing = Crossing(b.plane, c, d, tween, offset_base, base)
    if target != here:
        state.enter_plane(target, keep_zoom=True)
    state.player.vx = 0.0
    _cancel_spin(state)


def _candidates(state: GameState, going_up: bool) -> list[Bridge]:
    if going_up:
        return list(state.entities.bridges)
    plane = state.player.plane - 1
    if plane in state.dormant:
        return list(state.dormant[plane].entities.bridges)
    return []


def _try_start(state: GameState, up_new: bool, down_new: bool) -> None:
    p = state.player
    if p.plane is None or state.death_timer > 0 or state.game_over or not p.on_ground:
        return
    if input_locked(state):
        return
    for going_up, new in ((True, up_new), (False, down_new)):
        if not new:
            continue
        if going_up and p.plane + 1 not in state.dormant:
            continue
        for b in _candidates(state, going_up):
            if _near(state, b):
                _start(state, b, going_up)
                return


def step_bridges(state: GameState, inp: Input, up_new: bool, down_new: bool) -> Input:
    """One update of the bridge layer (an entity update, before the hero's).

    ``up_new`` / ``down_new`` are the fresh presses (``0x464439``), ``inp`` the held keys
    (``0x464435``).  Returns the input the hero sees: empty while he is frozen.
    """
    if state.crossing is None:
        _try_start(state, up_new, down_new)
    cr = state.crossing
    if cr is None:
        return inp
    c = cr.c
    cr.cam_offset = (
        camera_offset(c, cr.base)
        if cr.tween and TWEEN_FROM <= c <= TWEEN_TO
        else cr.cam_offset
    )
    state.zoom_offset = cr.cam_offset
    cr.seen = c
    cr.c = c + cr.d
    cr.phase = (cr.phase + HERO_CLIP_RATE) & 0xFFFFFF
    if cr.c in (START_DOWN, START_UP):
        state.crossing = (
            None  # freeze word := 0, state & ~0x10, clip STAY, free this update
        )
        state.player.door_clip = ""
        return inp
    if input_locked(state):
        return Input()
    if inp.down:  # reverse an IN (a no-op while going out)
        if state.player.plane != cr.plane:
            state.enter_plane(cr.plane, keep_zoom=True)
        cr.d = STEP
    elif inp.up:  # reverse an OUT
        if state.player.plane != cr.plane + 1:
            state.enter_plane(cr.plane + 1, keep_zoom=True)
        cr.d = -STEP
    state.player.door_clip = cr.clip
    state.player.door_phase = cr.phase
    return Input()


def step_hero_crossing(state: GameState) -> None:
    """The hero's tick while crossing: state ``0x10``, no input of his own, no motion."""
    p = state.player
    p.vx = p.vy = 0.0
    p.knockback_vx = 0.0
    p.duck_shown = p.tumb_active = p.lnd1_shown = False
    p.edge_shown = p.edge_spent = False


def capture_crossing(state: GameState) -> dict[str, tuple[int, ...]]:
    """The snapshot fields of the running crossing (``()`` = none)."""
    cr = state.crossing
    if cr is None:
        return {"crossing": ()}
    return {
        "crossing": (
            cr.plane,
            cr.c,
            cr.d,
            int(cr.tween),
            cr.base,
            cr.cam_offset,
            cr.phase,
            cr.seen,
        )
    }


def restore_crossing(state: GameState, snapshot: Snapshot) -> None:
    data = tuple(snapshot.crossing)
    if not data:
        state.crossing = None
        state.player.door_clip = ""
        return
    plane, c, d, tween, base, cam_offset, phase = data[:7]
    seen = data[7] if len(data) > 7 else c - d  # an older save has no eighth word
    state.crossing = Crossing(plane, c, d, bool(tween), base, cam_offset, phase, seen)
    state.player.door_clip = state.crossing.clip
    state.player.door_phase = phase
