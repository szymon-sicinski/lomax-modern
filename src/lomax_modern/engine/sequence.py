"""S0-02: the ``Exit`` advances 0.0 -> 0.1 -> 0.2 (``docs/file-formats.md`` §2.38).

* :class:`LevelCursor` - which sub-level of the section table comes next.
* the **exit run** (§2.38.b): from the tick ``F`` the ``Exit`` fires the hero runs right on its own
  (no keys, no collision, no ground probe, no left clamp), the dissolve counter is set to -64 at
  ``F + 30`` and the swap is due at the end of ``F + 93``;
* :func:`begin_walk_in` (§2.38.c): the next sub-level's entry, a run in from x = -100 instead of the
  trapdoor drop;
* :func:`carry_across_exit` (§2.38.f): the one table of what crosses an ``Exit``.

Nothing here is a guess unless commented ``[H]``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from ..exe_tables import SectionTable
from .contact import DEATH_DISSOLVE_AT
from .entities import Player, approach, select_move_row
from .entry import (
    FADE_TICKS,
    HERO_FLOOR_PROBE_ROWS,
    PHASE_DONE,
    _start_entry,
)
from .sections import ResolvedLevel, resolve_level

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState

EXIT_RUN_LOCK_TICKS = 30  # [V] +0x84 counts 30 -> 0, then the -64 starts (0x4276D2)
EXIT_RUN_TICKS = 94  # F .. F + 93
TRANSITION_TICKS = 64  # [V] counter -64 .. -1
WALK_IN_START_X = -100  # [V] 0x42AA04-0x42AA15
WALK_IN_FLOOR_PROBE_ROWS = 100  # [V] 0x42A98D: row count of the walk-in floor probe
WALK_IN_BANNER_TICK = 10  # [V] +0x90 := 10 (0x42AA88-0x42AA9F)


class LevelCursor:
    """The session's ``(section, sub-level)`` over the exe's :class:`SectionTable`.

    ``world_path`` turns a resolved level into its ``.WLD`` path.  The original has no bound check
    on the sub-level count (§2.38.h item 1); the engine needs data, so no next = ``has_next()`` False.
    """

    def __init__(
        self,
        table: SectionTable,
        section: int,
        sublevel: int,
        world_path: Callable[[ResolvedLevel], Path],
    ) -> None:
        self.table = table
        self.section = section
        self.sublevel = sublevel
        self.world_path = world_path

    def current(self) -> ResolvedLevel:
        return resolve_level(self.table, self.section, self.sublevel)

    def has_next(self) -> bool:
        return self.sublevel + 1 < len(self.table.entries[self.section].sublevels)

    def advance(self) -> ResolvedLevel:
        """Move to the next sub-level and return it (``IndexError`` when there is none)."""
        nxt = resolve_level(self.table, self.section, self.sublevel + 1)
        self.sublevel += 1
        return nxt


# --- exit run -------------------------------------------------------------------------------


@dataclass
class ExitRun:
    """``ticks`` = ticks since ``F`` (0 in the tick the ``Exit`` fires)."""

    ticks: int = 0


def start_exit_run(state: GameState) -> None:
    """The ``Exit`` update (§2.38.b, tick ``F``): ``complete`` stays the engine's "level over"."""
    state.complete = True
    state.exit_run = ExitRun()


def forced_run_step(player: Player) -> None:
    """The hero's tick with the Right branch forced and no collision (§2.38.b, ``0x4103EE``).

    vx follows the engine's own flat-row Right branch (accel, maximum, over-speed decay from
    :func:`select_move_row`), x += vx, y and ``on_ground`` stay, the walk pose advances.  The floor
    kind stays what the last probe stored (``0x410C31`` is skipped).
    """
    from .state import advance_pose, pose_rate_px256

    row = select_move_row(False, player.floor_kind, player.floor_mirror, False)
    if player.vx > row.max_right:
        player.vx = approach(player.vx, row.rest, row.over_speed_decay)
    else:
        player.vx = min(player.vx + row.accel, row.max_right)
    player.x += player.vx
    player.facing = 1
    advance_pose(player, pose_rate_px256(player.vx))


def step_exit_run(state: GameState) -> None:
    """End of tick (``0x40F530``): the counter is set to -64 in tick ``F + 30``, evaluated before it
    is incremented, and the swap is due when it reaches 0 (tick ``F + 93``)."""
    state.fade_eval = 0
    run = state.exit_run
    if run is None:
        _step_pit_dissolve(state)
        return
    if state.advance_due:
        return
    if run.ticks == EXIT_RUN_LOCK_TICKS and state.transition == 0:
        state.transition = -TRANSITION_TICKS
    if state.transition < 0:
        state.fade_eval = state.transition
        state.transition += 1
        if state.transition == 0:
            state.advance_due = True
    run.ticks += 1


def _step_pit_dissolve(state: GameState) -> None:
    """FIX-T2 (§2.22.b): a pit death's black-out, the same counter and fade as the Exit's.

    ``0x52C5F4`` := -64 at timer 150 (100 ticks after the burst, unless it is not 0 or the last
    life ends in the game-over banner), evaluated -64 ... -1 (the first on that tick), and the
    rebuild is due when it reaches 0 (``0x40F646``, 163 ticks after the burst).  Contact deaths
    keep the engine's earlier respawn (``DEATH_RESPAWN_AT``) and no dissolve [H].
    """
    start = state.death_timer == DEATH_DISSOLVE_AT and state.hurt_by < 0 and state.lives > 0
    if start and state.transition == 0:
        state.transition = -TRANSITION_TICKS
    if state.drowned and state.transition < 0:
        # FL107 (§2.50.a): the drowning's black-out runs on the counter alone, the hero live
        state.fade_eval = state.transition
        state.transition += 1
        if state.transition == 0:
            state.respawn()
        return
    if state.transition < 0 and state.hurt_by < 0 and state.death_timer > 0:
        state.fade_eval = state.transition
        state.transition += 1
        if state.transition == 0:
            state.respawn()


# --- the next sub-level ---------------------------------------------------------------------


def begin_walk_in(state: GameState) -> None:
    """§2.38.c: the fresh state of 0.1 / 0.2 enters by running in from x = -100.

    No 240-tick hold, no puff, no drop sounds, trapdoor hidden for the level; the hero stands on the
    floor under the ``Start`` (state 0, ``jump_straight`` False), keys locked and hurts ignored
    until his integer x reaches the ``Start``'s x; the fade-in counter starts at 64; the ``LET'S GO!``
    sound and banner come at walk-in tick 10 (the banner is not drawn while the lock is set).
    """
    from .state import CameraRig

    entry = _start_entry(state)
    state.entry = entry
    if entry is None:
        return
    # The walk-in's probe 0x413B90(plane, x, y, 100) scans 100 cell rows (the fresh entry keeps 7).
    sx, sy = state.level.spawn
    found = state.level.floor_at(sx, sy, WALK_IN_FLOOR_PROBE_ROWS)
    entry.respawn_point = (
        sx,
        found[0] if found is not None else sy - 40,
    )  # [H] fallback
    entry.timer = PHASE_DONE
    entry.lock = WALK_IN_BANNER_TICK
    entry.box_visible = False
    entry.box_hidden = True
    entry.hero_clip_top = None
    entry.fade = FADE_TICKS
    entry.walk_in = True
    entry.banner_ttl = 0
    player = state.player
    ry = entry.respawn_point[1]
    player.x = WALK_IN_START_X - player.width / 2
    player.y = float(ry - player.height)
    player.vx = player.vy = 0.0
    player.on_ground = True
    player.jump_straight = False
    # §2.38.c: camera top-left = respawn - 160.  [H] Q91 (a): the engine's existing camera clamp
    # keeps the left edge at 0; the camera rule is not changed here.
    cam = CameraRig.snap(state.level, player, state.view_w)
    cam.cam_y_fp = (ry - 160) << 16
    cam._clamp_y(state.level, 240)
    state.camera = cam


def build_next_state(
    old: GameState,
    cursor: LevelCursor,
    load: Callable[[Path, ResolvedLevel], Level],
) -> tuple[Level, GameState, ResolvedLevel]:
    """The swap at the end of tick ``F + 93`` (§2.38.b, ``0x40F670``): the next sub-level's level and
    fresh state, entered by the walk-in, carrying what §2.38.f says.  ``tick_count`` restarts at 0."""
    from .state import new_game_state

    resolved = cursor.advance()
    level = load(cursor.world_path(resolved), resolved)
    new = new_game_state(
        level, view_w=old.requested_view_w
    )  # fresh streams [H], see carry
    new.has_next = cursor.has_next()
    new.debug = old.debug  # DBG-1: a session setting, not part of the carry table
    begin_walk_in(new)
    carry_across_exit(old, new)
    new.apply_debug_start()  # DBG-1: a sub-level entry is a level start
    return level, new, resolved


def carry_across_exit(old: GameState, new: GameState) -> None:
    """§2.38.f, the one carry table.  ``new`` is a fresh state of the next sub-level.

    Carried: lives, coins, freed lemmings, bonus flag, worn and spare helmet, the weapon selection
    and the six counts, the HUD flash timer.  A helmet in flight returns to the head
    (``0x40F741``).  Everything else stays fresh: placement-derived objects, ``Revive`` state, the
    respawn point (= the new ``Start``'s), death/hurt timers, ``tick_count``, entry, projectile,
    freed lemmings, particles, camera.  [H] the random streams are the fresh state's (the
    original's rand is global and never reseeded).  The pending 100-coin life is not modelled
    (the engine grants it at the 100th coin).  The glide loop is never started by the engine yet,
    so only the helmet loop's stop is emitted.
    """
    new.lives = old.lives
    new.coins = old.coins
    new.freed_lemmings = old.freed_lemmings
    new.bonus_flag = old.bonus_flag
    new.helmet = old.helmet
    new.helmet_flying = old.helmet_flying
    new.spare_helmet = old.spare_helmet
    new.weapon_select = old.weapon_select
    new.weapon_counts = list(old.weapon_counts)
    new.flash_timer = old.flash_timer
    new._return_helmet()  # also stops the helmet hum (LOOP_HELMET)


def swap_floor_x(state: GameState) -> int:  # pragma: no cover - tiny helper for reports
    return math.floor(state.player.x + state.player.width / 2)


__all__ = [
    "EXIT_RUN_TICKS",
    "HERO_FLOOR_PROBE_ROWS",
    "ExitRun",
    "LevelCursor",
    "begin_walk_in",
    "build_next_state",
    "carry_across_exit",
    "forced_run_step",
    "start_exit_run",
    "step_exit_run",
]
