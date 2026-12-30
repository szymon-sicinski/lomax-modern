"""Headless vertical-slice runner.

Loads the first world, drives the 60 Hz tick with scripted input, produces a
frame, and reports ticks/frames and a clean exit — no display, no ``LOMAX.EXE``.
This is the M3 acceptance harness; the interactive presenter (keyboard, window)
lands in the input and presenter cards.
"""

from __future__ import annotations

import collections
import functools
import gc
import itertools
import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Protocol

from ..anim_nmy import object_roles_report, placement_role
from ..art import DEFAULT_PALETTE_SLOT, SPRITE_PALETTE_SLOT
from ..perf import PerfClock
from .attack import attack_report
from .backdrop_geom import variant_key as _scroll_variant_key
from .confetti import death_report
from .contact import contact_report
from .critters import critters_report
from .debug import NO_DEBUG, DebugOptions
from .enemies import enemies_report
from .entities import LEDGE_PROBE_DX, START_FEET_OFFSET_Y, WALK_SPEED, Input
from .entry import entry_report, fast_forward_entry
from .finish import finish_report
from .helmet import helmet_report
from .hits import hits_report
from .hud import hud_report
from .jumppad import jumppads_report
from .level import (
    PLAYER_IDLE_ANIM,
    PLAYER_RUN_ANIM,
    PLAYER_STAND_ANIM,
    PLAYER_WALK_ANIM,
    Level,
    disc_track,
    drawn_clips_line,
    helmet_overlay_line,
    load_level,
)
from .lorock import lorocks_report
from .megaplatform import megas_report
from .moneybag import coin_trail_report, coins_line, moneybags_report
from .pot_hop import pots_report
from .render import Frame, backdrop_report, prepare_scaled_art, render_tiles
from .rope import ropes_report
from .savesession import SaveSession
from ..logfacts import LevelTrace
from .sections import ResolvedLevel
from .blowfish import blowfish_report
from .boot import boot_report
from .magicbox import magic_boxes_report
from .risingbubble import rising_bubbles_report
from .spikes import spikes_report
from .barrel import barrels_report
from .boulders import boulders_report
from .contact import HURT_BY_NAMES
from .flower import flower_report
from .swing import swing_report
from .tonnetje import tonnetje_report
from .kippfelsen import kippfelsen_report
from .seesaw import seesaw_report
from .clock import clock_report
from .tower import tower_report
from .zoomcolors import zoom_colors_report
from .sequence import (
    EXIT_RUN_TICKS,
    LevelCursor,
    begin_walk_in,
    build_next_section_state,
    build_next_state,
)
from .state import (
    POSE_PHASE,
    GameState,
    _feet,
    ledge_floor,
    new_game_state,
    pose_rate_px256,
    rebuild_report,
    select_clip,
)
from .airship import airship_report
from .ballon import ballon_report
from .thief import thief_report
from .trees import trees_report
from .vissekop import vissekop_report
from .water import water_report

if TYPE_CHECKING:
    from .recording import Recorder

#: A script turns the current tick and state into one tick of input.
InputScript = Callable[[int, GameState], Input]

#: A frame sink receives ``(tick_index, frame)`` after each engine tick.
FrameSink = Callable[[int, Frame], None]


@dataclass(frozen=True)
class CatchUp:
    """Ticks run without a draw after a slow frame (UPS-6b; ``play`` at ``--sprite-scale`` 2/4)."""

    take: Callable[[], int]  # extra ticks owed now, already capped; called after each drawn frame
    held_input: Callable[[], Input]  # the Input of one extra tick


class BonusSink(Protocol):
    """A bonus level's session (``engine.bonus_play.BonusSession``)."""

    def enter(self, state: GameState) -> None: ...

    def after_tick(self, state: GameState) -> bool: ...


class SoundSink(Protocol):
    """Plays a tick's ``state.sounds`` (``lomax_modern.audio.SoundMixer``)."""

    def update(self, state: GameState) -> None: ...


class MusicSink(Protocol):
    """The CD-music policy (``lomax_modern.music.MusicDirector``)."""

    def build(self, level: Level) -> None: ...

    def update(self, state: GameState) -> None: ...


WITNESS_MODES = ("skip-entry", "entry")


def parse_witness(text: str) -> tuple[str | None, list[Input]]:
    """Parse a witness file into ``(mode, ticks)``.

    Two forms: the legacy bare JSON list (``mode`` is ``None``: recorded with the entry
    skipped), and ``{"mode": "skip-entry" | "entry", "ticks": [...]}`` (FL30, §2.20.g.8).
    Element ``i`` of the tick list is the list of :class:`Input` field names held on tick
    ``i`` (``left``, ``right``, ``jump``, ``down``, ``throw``, ``up``).  Raises
    :class:`ValueError` on anything else.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"input script is not valid JSON: {exc}") from exc
    mode: str | None = None
    if isinstance(data, dict):
        mode = data.get("mode")
        if mode not in WITNESS_MODES:
            raise ValueError(f"input script mode must be one of {list(WITNESS_MODES)}, got {mode!r}")
        data = data.get("ticks")
    if not isinstance(data, list):
        raise ValueError(  # noqa: TRY004 - the documented error type is ValueError
            "input script must be a JSON list (one list of held keys per tick) "
            'or {"mode": ..., "ticks": [...]}'
        )
    allowed = {f.name for f in fields(Input)}
    ticks: list[Input] = []
    for i, held in enumerate(data):
        if not isinstance(held, list) or not all(isinstance(n, str) for n in held):
            raise ValueError(f"input script tick {i}: expected a list of key names")
        unknown = sorted(set(held) - allowed)
        if unknown:
            raise ValueError(
                f"input script tick {i}: unknown key(s) {unknown}; allowed {sorted(allowed)}"
            )
        ticks.append(Input(**dict.fromkeys(held, True)))
    return mode, ticks


def parse_input_ticks(text: str) -> list[Input]:
    """The ticks of :func:`parse_witness` (either form)."""
    return parse_witness(text)[1]


def parse_input_script(text: str) -> InputScript:
    """The script of :func:`parse_input_ticks`; after the list ends no input is held."""
    ticks = parse_input_ticks(text)

    def script(tick: int, _state: GameState) -> Input:
        return ticks[tick] if tick < len(ticks) else Input()

    return script


def default_script(tick: int, state: GameState) -> Input:
    """Walk right, jump periodically — enough to exercise move + collide."""
    return Input(right=True, jump=(tick % 45 == 20))


def _collision_histogram(level: Level) -> dict[int, int]:
    counts: dict[int, int] = collections.Counter(
        level.plane.at(x, y).collision
        for y in range(level.plane.height_cells)
        for x in range(level.plane.width_cells)
    )
    return dict(sorted(counts.items()))


def checkpoint_report(state) -> str:
    """The ``checkpoint:`` lines of the slice report ("" without a Revive placement)."""
    placed = len(state.level.revives)
    if not placed:
        return ""
    if not state.checkpoint_log:
        return f"checkpoint: none touched ({placed} Revive placed)"
    return "\n".join(f"checkpoint: {line}" for line in state.checkpoint_log)


@dataclass(frozen=True)
class SliceReport:
    """What one vertical-slice run did; ``format()`` renders a text digest."""

    world: str
    planes: int
    playfield: int
    playfield_size: tuple[int, int]
    collision_histogram: dict[int, int]
    collision_model: str
    spawn: tuple[float, float]
    #: The spawn placement's ``NMY`` name (``"Start"``), or ``None`` when the
    #: level has no ``Start`` placement and the spawn fell back to the first
    #: passable cell.
    spawn_name: str | None
    ticks: int
    frames: int
    complete: bool
    final_position: tuple[float, float]
    clean_exit: bool
    gnmy_entries: int
    #: Placement count per ``NMY`` role: ``start``/``exit``/``moneybag`` are
    #: Q32 **[V]**; ``other`` is every unmapped name (one bucket, no glyph).
    gnmy_roles: dict[str, int]
    #: Pixel ``(x, y)`` of every ``Exit`` placement, in file order.
    exits: tuple[tuple[int, int], ...]
    #: One line stating how the player is drawn: the standing clip when idle,
    #: the moving clip's pose count and hold when moving, and the sprite palette
    #: slot.  Empty when the caller did not describe it (old constructions).
    player_anim: str = ""
    #: Ticks drawn per clip tag, in the level's clip-table order: each engine tick
    #: is booked to the clip :func:`lomax_modern.engine.state.select_clip` chose
    #: and the table could resolve, so ``sum`` is the number of ticks drawn as a
    #: clip.  Empty when there is no clip table (a world without ``MAIN.WLD`` draws
    #: the marker, and nothing is named).
    clip_ticks: tuple[tuple[str, int], ...] = ()
    next_level: str | None = None
    #: The ``objects:`` block (:func:`lomax_modern.anim_nmy.object_roles_report`).
    objects: str = ""
    #: The ``backdrop:`` block (:func:`lomax_modern.engine.render.backdrop_report`);
    #: empty when the level has no backdrop planes.
    backdrop: str = ""
    #: The ``sprites:`` block (:meth:`PlacementSpriteReport.format`); empty when
    #: the level's placements were not resolved.
    sprites: str = ""
    #: The ``drawn clips:`` line (:func:`lomax_modern.engine.level.drawn_clips_line`).
    drawn_clips: str = ""
    #: DBG-1: ``debug: lives helmet ...`` when a QA option was on, else empty (no line).
    debug: str = ""
    #: Rule events (lives lost, game over) in tick order.
    events: tuple[str, ...] = ()
    lives: int = 3
    game_over: bool = False
    coins: int = 0
    #: The ``hud:`` block (:func:`lomax_modern.engine.hud.hud_report`).
    hud: str = ""
    #: The ``enemies:`` block (:func:`lomax_modern.engine.enemies.enemies_report`).
    enemies: str = ""
    #: The ``contacts:`` block (:func:`lomax_modern.engine.contact.contact_report`).
    contacts: str = ""
    #: FL35: the ``death: burst at tick N, 96 particles`` / ``death: hero hidden at tick N``
    #: lines (:func:`lomax_modern.engine.confetti.death_report`); empty without a burst.
    death: str = ""
    #: FL49: the ``respawn: rebuild`` lines (:func:`lomax_modern.engine.state.rebuild_report`).
    rebuild: str = ""
    #: The ``attacks:`` block (:func:`lomax_modern.engine.attack.attack_report`).
    attacks: str = ""
    #: FL41 (§2.26): the ``slope:`` lines (peak ``|vx|`` per slope class seen) and the
    #: ``tumb:`` roll spans; empty when the run had neither.
    slope: str = ""
    #: FL56: one ``edge:`` line per ledge-teeter start; empty when there was none.
    edge: str = ""
    #: The ``helmet:`` block (:func:`lomax_modern.engine.helmet.helmet_report`).
    helmet: str = ""
    #: The ``helmet overlay:`` line (:func:`lomax_modern.engine.level.helmet_overlay_line`).
    helmet_overlay: str = ""
    #: The ``hits:`` block (:func:`lomax_modern.engine.hits.hits_report`, FL15d).
    hits: str = ""
    #: FL38: the ``pots:`` and ``lid:`` lines (:func:`lomax_modern.engine.pot_hop.pots_report`).
    pots: str = ""
    #: The ``ropes:`` block (:func:`lomax_modern.engine.rope.ropes_report`, FL17).
    ropes: str = ""
    #: The ``jumppads:`` block (:func:`lomax_modern.engine.jumppad.jumppads_report`, FL18).
    jumppads: str = ""
    #: The ``megas:`` block (:func:`lomax_modern.engine.megaplatform.megas_report`, S0-05).
    megas: str = ""
    #: The ``vissekop:`` block (:func:`lomax_modern.engine.vissekop.vissekop_report`, S0-11).
    vissekop: str = ""
    #: The ``ballon:`` block (:func:`lomax_modern.engine.ballon.ballon_report`, S0-13).
    ballon: str = ""
    #: LV-31: the ``airship:`` block (:func:`lomax_modern.engine.airship.airship_report`, §2.63).
    airship: str = ""
    #: The ``trees:`` block (:func:`lomax_modern.engine.trees.trees_report`, S0-07).
    trees: str = ""
    #: The ``seesaws:`` block (:func:`lomax_modern.engine.seesaw.seesaw_report`, S0-08).
    seesaws: str = ""
    #: The ``kippfelsen:`` and ``tower:`` blocks (LV-04).
    kippfelsen: str = ""
    tower: str = ""
    #: LV-16: the ``clock:`` block and the ``zoom colors:`` line.
    clock: str = ""
    zoom_colors: str = ""
    #: The ``blowfish:`` and ``boot:`` blocks (LV-06).
    blowfish: str = ""
    boot: str = ""
    tonnetje: str = ""
    #: LV-23: the ``magic boxes:`` block (:func:`lomax_modern.engine.magicbox.magic_boxes_report`).
    magic_boxes: str = ""
    #: LV-24: the ``bubbles:`` block (:func:`lomax_modern.engine.risingbubble.rising_bubbles_report`).
    bubbles: str = ""
    #: The ``swing:`` and ``spikes:`` blocks (LV-08).
    swing: str = ""
    spikes: str = ""
    flower: str = ""  # LV-09
    barrels: str = ""  # LV-14a
    boulders: str = ""  # LV-14b
    #: The ``finish:`` block (:func:`lomax_modern.engine.finish.finish_report`, S0-10).
    finish: str = ""
    #: The ``water:`` block (:func:`lomax_modern.engine.water.water_report`, S0-10b).
    water: str = ""
    #: FL29: the ``critters:`` line and its rules line (:mod:`lomax_modern.engine.critters`).
    critters: str = ""
    #: FL28: the ``lorock:`` lines (:func:`lomax_modern.engine.lorock.lorocks_report`).
    lorock: str = ""
    #: FL30: the ``entry:``/``respawn:`` lines (:func:`lomax_modern.engine.entry.entry_report`)
    #: and the ``witness:`` note of a replayed ``--input`` file; empty without the entry.
    entry: str = ""
    witness_note: str = ""
    #: FL19: the ``coins: N (from bags A, pots B, enemies C)`` line and the ``moneybags:`` block
    #: (:mod:`lomax_modern.engine.moneybag`).
    coins_report: str = ""
    coin_trail: str = ""
    moneybags_report: str = ""
    #: FL50: the ``thief:`` lines (:func:`lomax_modern.engine.thief.thief_report`).
    thief: str = ""
    #: FL81: the ``checkpoint:`` lines (:func:`checkpoint_report`).
    checkpoint: str = ""
    #: ``(tick, enemy index)`` of a life lost to a Henchlemming when ``stop_on_life_lost``
    #: ended the run there, else ``None``.
    life_lost: tuple[int, int] | None = None
    #: FL31 (§2.21.g.6): one ``sound: tick N id 0xNN FILE`` line per logged request, in tick
    #: order; no audio device is opened.
    sounds: tuple[str, ...] = ()
    #: FL57 (§2.34): the ``music: track N (p1 P) at tick T`` line of the run's cue request
    #: (one level, so rebuilds repeat the cue); empty without a request.
    music: str = ""

    def format(self) -> str:
        if self.spawn_name is not None:
            spawn_line = (
                f"spawn: {self.spawn_name} "
                f"({self.spawn[0]:.0f}, {self.spawn[1]:.0f}) px"
            )
        else:
            spawn_line = (
                f"spawn: ({self.spawn[0]:.1f}, {self.spawn[1]:.1f}) px "
                "(no Start placement; fell back to the first passable cell)"
            )
        if self.exits:
            first = self.exits[0]
            exit_line = f"exit: Exit ({first[0]}, {first[1]}) px"
            if len(self.exits) > 1:
                exit_line += f" (+{len(self.exits) - 1} more Exit placement(s))"
        else:
            exit_line = "exit: none (no Exit placement)"
        if self.spawn_name is not None and self.entry:
            fx, fy = int(self.spawn[0]), int(self.spawn[1]) - START_FEET_OFFSET_Y
            start_line = (
                f"start: feet ({fx}, {fy}) = Start ({fx}, {fy + START_FEET_OFFSET_Y}) "
                f"- {START_FEET_OFFSET_Y} [V]; facing +x [V]; jump kind straight "
                "(state bit 0x2) [V]; box 12x14 centred on the feet [H]; entry hold "
                "240 ticks + vy +4.0 drop modelled (§2.20, FL30) [V]"
            )
        elif self.spawn_name is not None:
            fx, fy = int(self.spawn[0]), int(self.spawn[1]) - START_FEET_OFFSET_Y
            start_line = (
                f"start: feet ({fx}, {fy}) = Start ({fx}, {fy + START_FEET_OFFSET_Y}) "
                f"- {START_FEET_OFFSET_Y} [V]; facing +x [V]; jump kind straight "
                "(state bit 0x2) [V]; box 12x14 centred on the feet [H]; entry "
                "sequence not run (legacy start, no hold or drop)"
            )
        else:
            start_line = "start: no Start placement; fallback cell, jump kind straight [H]"
        if self.complete:
            result_line = f"result: level complete at tick {self.ticks}"
        elif self.life_lost is not None:
            tick, cause = self.life_lost
            who = HURT_BY_NAMES.get(cause, f"henchlemming {cause}")
            result_line = f"result: life lost at tick {tick}: {who}"
        elif self.game_over:
            result_line = f"result: game over at tick {self.ticks}"
        else:
            result_line = f"result: did not reach exit after {self.ticks} ticks"
        lines = [
            *([self.debug] if self.debug else []),
            f"world: {self.world} ({self.planes} planes, playfield plane {self.playfield})",
            f"playfield: {self.playfield_size[0]}x{self.playfield_size[1]} cells "
            f"({self.playfield_size[0] * 16}x{self.playfield_size[1] * 16} px)",
            self.collision_model,
            "collision-byte histogram (value: count): "
            + ", ".join(
                f"{value:#04x}:{count}" for value, count in self.collision_histogram.items()
            ),
            spawn_line,
            start_line,
            *([self.entry] if self.entry else []),
            *([self.witness_note] if self.witness_note else []),
            self.coins_report or f"coins: {self.coins} (from bags 0, pots 0, enemies 0)",
            self.coin_trail or "coin trail: 4 particles per coin, 0 spawned",
            *self.events,
            (
                "camera: x = feet-160 clamped [0,W-320]; y eased 1/16 toward "
                "feet-160, cap 0.25 px/tick^2 (0.75 reversing), clamp [16,H-240]; "
                "bias, shake, ForceScrolling not applied [V rule, H: provisional "
                "start y, pad bias unbound]"
            ),
            (
                "rules: lives 3 start [V]; fail rule = box bottom reaches plane bottom [H]; "
                "Exit = last 50 px of the plane at the Exit's height, grounded [V]; "
                "a Moneybag is hit-started and bursts 3 coins per landing (FL19) [V]; "
                "100 coins = +1 life [V]"
            ),
            f"lives: {self.lives}, coins: {self.coins}",
            result_line,
            f"frames: {self.frames} (fixed 60 Hz: one frame per tick)",
            f"final position: ({self.final_position[0]:.1f}, {self.final_position[1]:.1f}) px",
            f"next level: {self.next_level or 'none (end of sequence or exit not reached)'}",
            exit_line,
            f"run exit: {'clean' if self.clean_exit else 'ERROR'}",
            "tile art: composed -- map cell -> tile record resolved (Q20), each "
            "record blitted as four CELLs in 2x2 column-major order (V, G1) "
            "with the HEAD palette (slot 1) and index-0 transparency; flip "
            "pairing [V] (Q33); the geometric collision grid stays on render() "
            "as a debug path",
            f"GNMY markers: {self.gnmy_entries} placements drawn by NMY name "
            f"-- start {self.gnmy_roles.get('start', 0)}, "
            f"exit {self.gnmy_roles.get('exit', 0)}, "
            f"moneybag {self.gnmy_roles.get('moneybag', 0)}, "
            f"other {self.gnmy_roles.get('other', 0)} "
            "(Start/Exit/Moneybag [V]; the other names' handlers are unmapped)",
        ]
        if self.objects:
            lines.append(self.objects)
        if self.backdrop:
            lines.append(self.backdrop)
        if self.sprites:
            lines.append(self.sprites)
        if self.drawn_clips:
            lines.append(self.drawn_clips)
        if self.hud:
            lines.append(self.hud)
        if self.enemies:
            lines.append(self.enemies)
        if self.contacts:
            lines.append(self.contacts)
        if self.death:
            lines.append(self.death)
        if self.rebuild:
            lines.append(self.rebuild)
        if self.attacks:
            lines.append(self.attacks)
        if self.slope:
            lines.append(self.slope)
        if self.edge:
            lines.append(self.edge)
        if self.helmet:
            lines.append(self.helmet)
        if self.helmet_overlay:
            lines.append(self.helmet_overlay)
        if self.hits:
            lines.append(self.hits)
        if self.pots:
            lines.append(self.pots)
        if self.ropes:
            lines.append(self.ropes)
        if self.jumppads:
            lines.append(self.jumppads)
        if self.megas:
            lines.append(self.megas)
        if self.vissekop:
            lines.append(self.vissekop)
        if self.ballon:
            lines.append(self.ballon)
        if self.airship:
            lines.append(self.airship)
        if self.trees:
            lines.append(self.trees)
        if self.seesaws:
            lines.append(self.seesaws)
        if self.kippfelsen:
            lines.append(self.kippfelsen)
        if self.tower:
            lines.append(self.tower)
        if self.clock:
            lines.append(self.clock)
        if self.zoom_colors:
            lines.append(self.zoom_colors)
        if self.blowfish:
            lines.append(self.blowfish)
        if self.boot:
            lines.append(self.boot)
        if self.tonnetje:
            lines.append(self.tonnetje)
        if self.magic_boxes:
            lines.append(self.magic_boxes)
        if self.bubbles:
            lines.append(self.bubbles)
        if self.swing:
            lines.append(self.swing)
        if self.spikes:
            lines.append(self.spikes)
        if self.flower:
            lines.append(self.flower)
        if self.barrels:
            lines.append(self.barrels)
        if self.boulders:
            lines.append(self.boulders)
        if self.finish:
            lines.append(self.finish)
        if self.water:
            lines.append(self.water)
        if self.moneybags_report:
            lines.append(self.moneybags_report)
        if self.thief:
            lines.append(self.thief)
        if self.checkpoint:
            lines.append(self.checkpoint)
        if self.critters:
            lines.append(self.critters)
        if self.lorock:
            lines.append(self.lorock)
        if self.player_anim:
            lines.append(self.player_anim)
        drawn = [f"{tag} {count}" for tag, count in self.clip_ticks if count]
        if drawn:
            lines.append("clips: " + ", ".join(drawn))
        if self.music:
            lines.append(self.music)
        lines.extend(self.sounds)
        return "\n".join(lines)


LEGACY_ENTRY_PREFIX_TICKS = 233  # §2.20.g.8: 260 (entry) - 27 (the old witness's own fall)
RESPAWN_NOTE = "each life lost adds 60 locked ticks (§2.20.e)"


def _prefix_script(
    level: Level,
    script: InputScript,
    max_ticks: int,
    mode: str,
    extend: bool,
) -> tuple[InputScript, int, str]:
    """Delay a witness by the idle entry ticks it was recorded without (see ``run_slice``)."""
    if mode == "entry":
        return script, max_ticks, "witness: mode entry; no prefix"
    if mode == "legacy":
        prefix = LEGACY_ENTRY_PREFIX_TICKS
        note = (
            "witness: no mode field (legacy, skip-entry); prefixing "
            f"{prefix} idle entry ticks (§2.20.g.8); {RESPAWN_NOTE}"
        )
    elif mode == "skip-entry":
        probe = new_game_state(level, entry=True)
        prefix = fast_forward_entry(probe)
        note = (
            f"witness: mode skip-entry; prefixing {prefix} idle entry ticks "
            f"(the control tick rounded up to the 12-tick schedule, tick-exact); {RESPAWN_NOTE}"
        )
    else:
        raise ValueError(f"unknown witness mode {mode!r}")

    def delayed(tick: int, state: GameState) -> Input:
        return Input() if tick < prefix else script(tick - prefix, state)

    return delayed, max_ticks + prefix if extend else max_ticks, note


def _note_slope(
    player, tick: int, peaks: dict[str, float], spans: list[list[int]]
) -> None:
    """Book this tick's grounded ``|vx|`` to its slope class and extend the roll spans (FL41)."""
    if player.on_ground and player.vx != 0.0 and player.floor_kind in (1, 2):
        if player.floor_kind == 2:
            name = "steep slide"
        else:  # a mirrored cell rises to the right: moving right is uphill
            name = "uphill" if (player.vx > 0) == player.floor_mirror else "downhill"
        peaks[name] = max(peaks.get(name, 0.0), abs(player.vx))
    if player.tumb_active:
        if spans and spans[-1][1] == tick - 1:
            spans[-1][1] = tick
        else:
            spans.append([tick, tick])


def _slope_report(peaks: dict[str, float], spans: list[list[int]]) -> str:
    """The ``slope: ...`` and ``tumb: ...`` lines; empty when the run had none."""
    lines = [
        f"slope: {name} speed {peaks[name]}"
        for name in ("uphill", "downhill", "steep slide")
        if name in peaks
    ]
    lines += [f"tumb: roll from tick {first} to {last}" for first, last in spans]
    return "\n".join(lines)


def _note_edge(level, player, tick: int, lines: list[str]) -> None:
    """One ``edge: ...`` line on the tick the ledge teeter starts (FL56)."""
    if not player.edge_started:
        return
    feet_x, feet_y = _feet(player)
    found = ledge_floor(level, feet_x + LEDGE_PROBE_DX * player.facing, feet_y)
    drop = "void" if found is None else found[0] - feet_y
    lines.append(f"edge: EDGE started at tick {tick} (feet x {feet_x}, drop {drop})")


def _load_resolved(path: Path, resolved: ResolvedLevel) -> Level:
    """Load a sub-level of the section table (a seam: tests replace it)."""
    return load_level(
        path,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        variant_key=_scroll_variant_key(resolved.section, resolved.sublevel),
    )


def _collect_now() -> None:
    """Run the cyclic garbage collector once and keep it off until the next load.

    A loaded level is some hundred thousand objects that live as long as it does, and the
    collector walked them all every few hundred frames: a pause of up to 90 ms in the picture.
    Play makes next to no cyclic garbage (32 objects in 5000 frames, measured), so there is
    nothing to win between two loads.  :func:`_collector_restored` turns it on again.
    """
    gc.collect()
    gc.disable()


def _collector_restored(run):
    """Leave the garbage collector as it was when ``run`` ends."""

    @functools.wraps(run)
    def wrapped(*args, **kwargs):
        was_on = gc.isenabled()
        try:
            return run(*args, **kwargs)
        finally:
            if was_on:
                gc.enable()

    return wrapped


@_collector_restored
def run_slice(
    game_dir: str | Path,
    *,
    worlds: tuple[str, ...] = ("VILLAGE",),
    world_path: str | Path | None = None,
    max_ticks: int | None = 300,
    playfield: int = 0,
    backdrop_planes: tuple[int, ...] = (),
    script: InputScript | None = None,
    on_frame: FrameSink | None = None,
    start_helmet: bool = False,
    start_spare: bool = False,
    stop_on_life_lost: bool = False,
    entry: bool = False,
    skip_entry: bool = False,
    script_mode: str | None = None,
    max_ticks_from_script: bool = False,
    stop_on_end: bool = True,
    sound: SoundSink | None = None,
    music: MusicSink | None = None,
    perf: PerfClock | None = None,
    warm_up: bool = False,
    text_box: str = "original",
    view_w: int = 320,
    debug: DebugOptions = NO_DEBUG,
    cursor: LevelCursor | None = None,
    walk_in: bool | None = None,
    sprite_scale: int = 1,
    catch_up: CatchUp | None = None,
    variant_key: int | None = None,
    save_session: SaveSession | None = None,
    bonus: BonusSink | None = None,
    recorder: Recorder | None = None,
    level_id: str | None = None,
) -> tuple[SliceReport, Frame]:
    """Run one level (the first in ``worlds``) headless and return its report.

    Returns ``(report, final_frame)``.  Only the first world is played here: a
    vertical slice is one level end to end before any second world, and the
    next-level transition is exercised by the unit tests on synthetic data.

    ``on_frame`` is called with ``(tick_index, frame)`` after every tick, before
    the exit check, so a caller that wants one image per 60 Hz tick (the
    ``--frames`` capture) never has to hold the whole run in memory.  The sink
    is the only thing that writes; the engine itself stays read-only.

    ``world_path`` overrides the ``<game_dir>/WORLDS/<world>.WLD`` lookup.  The
    presenter passes the path the install check resolved, so a lower-case
    ``worlds/`` folder (or an install found one level down) runs without
    renaming the user's files.

    ``stop_on_life_lost`` ends the run on the tick the hero loses a life to a
    Henchlemming (the engine's ``life lost at tick N`` event) and reports
    ``result: life lost at tick N: henchlemming i`` (the ``--input`` replay); the default
    keeps playing on, as the FL15 callers expect.

    ``entry`` runs the FL30 level entry (§2.20): the hero is held in the trapdoor and drops after
    ``240`` ticks, ``skip_entry`` fast-forwards it so tick 0 is the first controlled tick.
    ``script_mode`` says how ``script`` was recorded (``"entry"``, ``"skip-entry"`` or
    ``"legacy"`` = a bare list, skip-entry): without ``skip_entry`` a skip-entry witness is
    prefixed with idle ticks (``233`` for legacy, §2.20.g.8; the measured control tick for
    ``skip-entry``); ``max_ticks_from_script`` adds that prefix to ``max_ticks``.

    ``max_ticks=None`` runs unbounded (live play).  ``stop_on_end=False`` keeps ticking after the
    level completes or the game is over instead of breaking (``play`` runs until the user quits).

    ``sound`` (``play``'s :class:`lomax_modern.audio.SoundMixer`) gets ``update(state)`` once per
    tick, after the ``sound:`` lines are taken and before ``state.sounds`` is cleared;
    ``None`` (the default) keeps the engine silent.  ``music`` gets ``build(level)`` once,
    before the entry sequence (§2.34.e), and ``update(state)`` every tick before ``sound``.

    ``perf`` (``play --perf``) gets the ``tick``/``audio``/``draw`` laps; the sink ends each
    frame.  ``warm_up`` renders one throwaway frame before the loop, so first-use caches
    (palettes, backdrops) are built before the first ``on_frame``.

    ``sprite_scale`` k (UPS-1) composes every rendered frame at k x resolution (``play`` only).
    ``catch_up`` (UPS-6b) lets a slow frame be followed by up to ``catch_up.take()`` ticks that are
    not drawn (input: ``held_input()``); ``max_ticks`` counts them, ``frames`` is the draws.
    ``text_box`` (FL58) is the Lorock box style of every rendered frame and of the report.

    ``view_w`` (FL68) is the logic view's width, 320 as in the original; the frames are that wide too.

    ``start_helmet`` gives the hero the helmet at the start (QA hook: L1 holds no free
    ``HELM``, the first comes from a ``Pots``, FL15d); ``start_spare`` likewise gives the spare
    helmet (FL79: exercises the ``S`` drop without a second pot).

    ``debug`` (DBG-1) are the QA options of the session (``engine/debug.py``): applied at this level
    start and again at every rebuild; their ``helmet`` / ``spare`` reuse ``start_helmet`` /
    ``start_spare``'s mechanism and are reported there.
    ``cursor`` (S0-02, §2.38) is the session's :class:`LevelCursor` positioned on the level being
    played: an ``Exit`` with a next sub-level runs the 94-tick exit run and then swaps in the next
    sub-level (walk-in, carry-over, music) instead of ending the run.  The report describes the
    last level; each transition adds one line to ``events``.  ``None`` = a single level.
    ``walk_in`` (FIX-Y) starts the level as the arrival by an ``Exit`` (§2.38.c: the walk-in from
    x = -100, the 100-row floor probe) instead of the trapdoor entry: the original has no direct
    start, a sub-level that is not the first is only ever arrived at.  ``None`` = when the
    ``cursor`` is past sub-level 0.  The walk-in has no trapdoor hold, so ``skip_entry`` and a
    witness's entry prefix do not apply to it.

    ``save_session`` (MAP-05) is a section entered from the map: the state starts with the saved
    carried state, the ``Finish`` writes the save and ends the run instead of handing over, and a
    game over ends it too; ``save_session.result`` says which.  It needs a ``cursor`` and refuses
    the debug options (``ValueError``, Q25) unless it is an ``unlock_map`` session, which writes nothing.  ``None`` (the default) never touches a save.

    ``bonus`` (BON-B4) makes the level a bonus level: it gives the fresh state the carried state
    and says when the run is over.  It takes no ``cursor`` and no ``save_session``.

    ``recorder`` (``play --record-tape``) is given every level's start and every tick's input; it
    only reads.  ``level_id`` names a level started without a ``cursor`` in the recording.
    """
    if save_session is not None:
        if cursor is None:
            raise ValueError("a save session needs a level cursor")
        writes = not save_session.unlock_map  # that one writes nothing, so it may carry QA options
        options = start_helmet or start_spare or skip_entry or cursor.limit is not None
        if (debug.any() and writes) or options:
            raise ValueError("a debug run never reads or writes the save")
    if bonus is not None and (cursor is not None or save_session is not None):
        raise ValueError("a bonus level takes no level cursor and no save session")
    script = script or default_script
    root = Path(game_dir)
    world_name = worlds[0]
    if world_path is not None:
        resolved = Path(world_path)
        world_name = resolved.stem
    else:
        resolved = root / "WORLDS" / f"{world_name}.WLD"
    if not resolved.is_file():
        raise FileNotFoundError(f"no world file at {resolved}")

    if variant_key is None and cursor is not None:
        variant_key = _scroll_variant_key(cursor.section, cursor.sublevel)
    level = load_level(
        resolved,
        playfield=playfield,
        backdrop_planes=backdrop_planes,
        variant_key=variant_key,
    )
    prepare_scaled_art(level, sprite_scale)  # one stderr line at k > 1; nothing at k == 1
    if music is not None:
        music.build(level)
    if walk_in is None:
        walk_in = cursor is not None and cursor.sublevel > 0
    walk_in = walk_in and entry
    state = new_game_state(level, entry=entry and not walk_in, view_w=view_w)
    if walk_in:
        begin_walk_in(state)  # the arrival by Exit, whatever the way in (FIX-Y)
    witness_note = ""
    if walk_in:
        pass
    elif state.entry is not None and skip_entry:
        if script_mode == "entry":
            raise ValueError(
                "the witness was recorded with the entry (mode entry); replay it without "
                "--skip-entry"
            )
        fast_forward_entry(state)
    elif (
        state.entry is not None
        and script is not None
        and script_mode is not None
        and max_ticks is not None
    ):
        script, max_ticks, witness_note = _prefix_script(
            level, script, max_ticks, script_mode, max_ticks_from_script
        )
    state.debug = debug
    state.helmet = start_helmet
    state.spare_helmet = start_spare
    if bonus is not None:
        bonus.enter(state)
    state.apply_debug_start()
    if save_session is not None:
        save_session.enter(state)
        state.apply_debug_start()  # the restored equipment must not undo the QA options
    start_helmet = start_helmet or debug.helmet
    start_spare = start_spare or debug.spare
    state.has_next = cursor is not None and cursor.has_next()
    state.has_next_section = cursor is not None and cursor.has_next_section()
    transition_events: list[str] = []
    spawn_pos = (
        (float(level.spawn[0]), float(level.spawn[1]))
        if level.spawn is not None
        else (state.player.x, state.player.y)
    )
    spawn_name = "Start" if level.spawn is not None else None

    ticks = 0
    life_lost: tuple[int, int] | None = None
    lives_at_start = state.lives
    captured: Frame | None = None
    # One counter per clip in the table, in table order, so the ``clips:`` line is
    # stable across runs and diffs read as data ("which clip, how many ticks").
    clip_ticks = {tag: 0 for tag in level.clips}
    sound_lines: list[str] = []
    slope_peaks: dict[str, float] = {}  # FL41: class -> peak |vx| seen on the ground
    tumb_spans: list[list[int]] = []  # FL41: [first tick, last tick] of each roll
    edge_lines: list[str] = []  # FL56

    def prepare_level_art(new_level, new_state) -> None:
        """UPS-8: a level change prepares its art like the first level, before its first frame.

        At k > 1 this is the one 'preparing art' line, the scaled backdrops, and (with
        ``warm_up``) a discarded draw of the new level's first frame.  Nothing at k == 1.
        """
        warm = None
        if warm_up:

            def warm() -> None:  # a read of the state; discarded
                render_tiles(new_level, new_state, text_box=text_box, sprite_scale=sprite_scale)

        prepare_scaled_art(new_level, sprite_scale, warm)
        if warm_up:
            _collect_now()

    if warm_up:
        render_tiles(state.level, state, text_box=text_box, sprite_scale=sprite_scale)  # a read of the state; discarded
        _collect_now()
    if bonus is not None:
        reason = "bonus"
    elif save_session is not None:
        reason = "map"
    else:
        reason = "direct start (walk-in)" if walk_in else "direct start"
    trace = LevelTrace()
    trace.start(
        state, reason, world_name, playfield,
        None if cursor is None else cursor.section,
        None if cursor is None else cursor.sublevel,
    )  # fmt: skip
    if recorder is not None:
        # Here, not at the top: ``recording`` imports ``tape``, which is also run as a command.
        from .recording import LevelStart

        if level_id is None:
            level_id = (
                f"{world_name}:{playfield}"
                if cursor is None
                else f"{cursor.section}.{cursor.sublevel}"
            )
        kind = "walk-in" if walk_in else ("plain" if state.entry is None else "entry")
        recorder.begin(
            state,
            LevelStart(
                level_id, world_name, playfield, tuple(backdrop_planes), variant_key, kind,
                skip_entry and kind == "entry",
            ),
        )  # fmt: skip

    def record_next(resolved: ResolvedLevel, kind: str) -> None:
        recorder.begin(
            state,
            LevelStart(
                f"{resolved.section}.{resolved.sublevel}",
                cursor.world_path(resolved).stem,
                resolved.playfield,
                tuple(resolved.backdrop),
                _scroll_variant_key(resolved.section, resolved.sublevel),
                kind,
                skip_entry and kind == "finish",
            ),
        )

    if perf is not None:
        perf.start()
    pending = 0  # undrawn catch-up ticks still to run
    batch = 0  # undrawn ticks since the last draw
    drawn = 0
    for tick in range(max_ticks) if max_ticks is not None else itertools.count():
        undrawn = pending > 0
        if undrawn:
            assert catch_up is not None
            inp = catch_up.held_input()
            pending -= 1
            batch += 1
        else:
            inp = script(tick, state)
        state.tick(inp)
        if perf is not None:
            perf.lap("tick")
        if recorder is not None:
            recorder.tick(inp, state)
        ticks += 1
        trace.tick(state)
        leave = save_session is not None and save_session.after_tick(state, cursor.section)
        leave = leave or (bonus is not None and bonus.after_tick(state))
        sound_lines.extend(event.line() for event in state.sounds)
        if music is not None:
            music.update(state)  # before the mixer, which consumes state.sounds
        if sound is not None:
            sound.update(state)
        state.sounds.clear()
        if perf is not None:
            perf.lap("audio")
        _note_slope(state.player, tick, slope_peaks, tumb_spans)
        _note_edge(state.level, state.player, tick, edge_lines)
        tag, _pose_index = select_clip(state.player)
        if tag in clip_ticks and not state.player.hidden:  # FL35: a hidden hero draws no clip
            clip_ticks[tag] += 1
        if on_frame is not None and not undrawn:
            if perf is not None:
                perf.lap("other")
            captured = render_tiles(state.level, state, text_box=text_box, sprite_scale=sprite_scale)
            if perf is not None:
                perf.lap("draw")
                if catch_up is not None:
                    perf.ticks(1 + batch)
            drawn += 1
            batch = 0
            try:
                on_frame(ticks - 1, captured)
            except BaseException:  # the caller leaves the level by raising
                trace.leave()
                raise
            if catch_up is not None:
                pending = catch_up.take()
        if state.advance_due and cursor is not None:
            old = state
            exit_tick = old.tick_count - EXIT_RUN_TICKS  # F; the counter is already F + 94
            level, state, resolved = build_next_state(old, cursor, _load_resolved)
            transition_events.extend(old.events)
            transition_events.append(
                f"exit at tick {exit_tick}: section {resolved.section} sub-level "
                f"{resolved.sublevel - 1} -> {resolved.sublevel}"
            )
            playfield, world_name = resolved.playfield, resolved.world
            trace.start(state, "exit", world_name, playfield, resolved.section, resolved.sublevel)
            if recorder is not None:
                record_next(resolved, "walk-in")
            if level.spawn is not None:
                spawn_pos = (float(level.spawn[0]), float(level.spawn[1]))
            prepare_level_art(level, state)  # UPS-8: before the first frame of the new level
            if music is not None:
                music.build(level)  # a sub-level advance: no stop (§2.38.g)
            if on_frame is not None:  # the next frame is the new level's
                captured = None
            if perf is not None:
                perf.loaded()
        hand_over = cursor is not None and save_session is None  # MAP-05: else back to the map
        if hand_over and state.section_end and state.has_next_section:
            # LV-02 (§2.53.d/e): the Finish lift's hand-over to sub-level 0 of the next section.
            # The old Level is simply dropped: every per-level cache is keyed by Level identity
            # (render ``_CACHES`` weakref), so the plane list, banks, palettes and NMY records
            # are rebuilt from the new world file; HUD and hero art come from MAIN.WLD through
            # the new level's load, as at start-up.
            old = state
            level, state, resolved = build_next_section_state(
                old, cursor, _load_resolved, skip_entry=skip_entry
            )
            transition_events.extend(old.events)
            transition_events.append(
                f"finish at tick {old.tick_count}: section {resolved.section - 1} -> "
                f"{resolved.section} (world {resolved.world_file})"
            )
            playfield, world_name = resolved.playfield, resolved.world
            trace.start(state, "finish", world_name, playfield, resolved.section, resolved.sublevel)
            if recorder is not None:
                record_next(resolved, "finish")
            if level.spawn is not None:
                spawn_pos = (float(level.spawn[0]), float(level.spawn[1]))
            prepare_level_art(level, state)  # UPS-8: before the first frame of the new level
            if music is not None:
                load_section = getattr(music, "load_section", None)
                if load_section is not None:
                    load_section(level)
                else:
                    music.build(level)
            if on_frame is not None:
                captured = None
            if perf is not None:
                perf.loaded()
        # with a save session a game over ends the run after its hold, not at once
        held = save_session is not None or bonus is not None
        over = state.level_over or (state.game_over and not held)
        if leave or (stop_on_end and over):
            break
        if stop_on_life_lost and state.lives < lives_at_start and state.hurt_by >= 0:
            life_lost = (tick, state.hurt_by)
            break

    trace.leave()
    if recorder is not None:
        recorder.close()
    final_frame = captured
    if final_frame is None:
        final_frame = render_tiles(state.level, state, text_box=text_box, sprite_scale=sprite_scale)
    next_level = worlds[1] if state.complete and len(worlds) > 1 else None
    if cursor is not None and (label := cursor.next_label()) is not None:
        next_level = label
    gnmy_roles = collections.Counter(
        role if (role := placement_role(e.name)) in ("start", "exit", "moneybag") else "other"
        for e in level.gnmy
    )
    walk_poses = level.clips.get(PLAYER_WALK_ANIM, ())
    if walk_poses:
        rate = pose_rate_px256(WALK_SPEED)
        run_note = (
            f"{PLAYER_RUN_ANIM} ({len(level.clips[PLAYER_RUN_ANIM])} poses, "
            f"|vx|>>11) is the clip above 2.0, loaded but not drawn at "
            f"{WALK_SPEED:g}"
            if PLAYER_RUN_ANIM in level.clips
            else f"{PLAYER_RUN_ANIM} not resolved"
        )
        player_anim = (
            f"player: idle = {PLAYER_STAND_ANIM} held on pose 0, then "
            f"{PLAYER_STAND_ANIM} or {PLAYER_IDLE_ANIM} played once (100 idle ticks at level "
            f"start, 30-93 after); moving = "
            f"{PLAYER_WALK_ANIM} {len(walk_poses)} whole-body poses at "
            f"{rate}/{POSE_PHASE} pose per tick at {WALK_SPEED:g} px/tick "
            f"(|vx|/0x700; {POSE_PHASE / rate:.1f} ticks per pose) [V]; "
            f"{run_note}; airborne: JMP1/JMP2 by jump kind (a launch at the "
            f"resolved vx = 0 is straight), FLO1/FLO2 at vy >= 2.5, LND1 for 10 "
            f"ticks after a straight landing, cut to 1 while left/right is held; "
            f"facing = single sprite mirrored; ANIM "
            f"sprites through HEAD palette slot {SPRITE_PALETTE_SLOT}, tiles "
            f"through slot {DEFAULT_PALETTE_SLOT}"
        )
    else:
        player_anim = (
            f"player: no {PLAYER_WALK_ANIM} clip resolved (no sibling MAIN.WLD) "
            "-- the standing sprite is reused while moving"
        )
    cue = level.music_cue.requested if level.music_cue is not None else None
    histogram = _collision_histogram(level)
    report = SliceReport(
        world=world_name,
        planes=len(level.sections),
        playfield=playfield,
        playfield_size=(level.plane.width_cells, level.plane.height_cells),
        collision_histogram=histogram,
        collision_model=level.collision.report(extra_values=histogram),
        spawn=spawn_pos,
        spawn_name=spawn_name,
        ticks=ticks,
        frames=drawn if catch_up is not None and on_frame is not None else ticks,
        complete=state.complete,
        final_position=(state.player.x, state.player.y),
        coins_report=coins_line(state),
        coin_trail=coin_trail_report(state),
        moneybags_report=moneybags_report(state),
        thief=thief_report(state),
        checkpoint=checkpoint_report(state),
        clean_exit=True,
        gnmy_entries=len(level.gnmy),
        gnmy_roles=dict(gnmy_roles),
        objects=object_roles_report(level.gnmy).format(),
        backdrop=backdrop_report(level),
        sprites=level.placement_report.format() if level.placement_report else "",
        drawn_clips=drawn_clips_line(level),
        exits=level.exits,
        player_anim=player_anim,
        clip_ticks=tuple(clip_ticks.items()),
        next_level=next_level,
        debug=f"debug: {' '.join(debug.names())}" if debug.any() else "",
        events=(
            *transition_events,
            *state.events,
            *([f"save: {save_session.error}"] if save_session and save_session.error else ()),
        ),
        lives=state.lives,
        game_over=state.game_over,
        coins=state.coins,
        hud=hud_report(level.hud, state),
        enemies=enemies_report(state),
        contacts=contact_report(state),
        death=death_report(state),
        rebuild=rebuild_report(state),
        attacks=attack_report(state),
        slope=_slope_report(slope_peaks, tumb_spans),
        edge="\n".join(edge_lines),
        helmet=helmet_report(state, start_helmet=start_helmet, start_spare=start_spare),
        helmet_overlay=helmet_overlay_line(level),
        hits=hits_report(state),
        pots=pots_report(state),
        ropes=ropes_report(state),
        jumppads=jumppads_report(state),
        megas=megas_report(state),
        vissekop=vissekop_report(state),
        ballon=ballon_report(state),
        airship=airship_report(state),
        trees=trees_report(state),
        seesaws=seesaw_report(state),
        kippfelsen=kippfelsen_report(state),
        tower=tower_report(state),
        clock=clock_report(state),
        zoom_colors=zoom_colors_report(state.level),
        blowfish=blowfish_report(state),
        boot=boot_report(state),
        tonnetje=tonnetje_report(state),
        magic_boxes=magic_boxes_report(state),
        bubbles=rising_bubbles_report(state),
        swing=swing_report(state),
        spikes=spikes_report(state),
        flower=flower_report(state),
        barrels=barrels_report(state),
        boulders=boulders_report(state),
        finish=finish_report(state),
        water=water_report(state),
        critters=critters_report(state),
        lorock=lorocks_report(state, text_box),
        entry=entry_report(state),
        witness_note=witness_note,
        life_lost=life_lost,
        sounds=tuple(sound_lines),
        music=""
        if cue is None
        else f"music: track {disc_track(cue)} (p1 {cue}) at tick 0",
    )
    return report, final_frame
