"""Command line interface for the Lomax research toolkit."""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import itertools
import json
import logging
import os
import re
import sys
import time
from pathlib import Path
from typing import Callable

from . import (
    __version__,
    anim_clip,
    audio,
    cdaudio,
    gif,
    launcher,
    music,
    png,
    replay,
    runlog,
)
from . import art as _art_mod
from . import scaler as _scaler_mod
from . import sdl_window as _sdl_window_mod
from . import wld as _wld_mod
from ._console import ensure_std_streams
from .anim_nmy import format_anim_nmy_report, format_gnmy_report, probe_gnmy
from .anim_nmy import probe_anim_nmy as probe_recovered_framings
from .art import (
    SPRITE_PALETTE_SLOT,
    ArtError,
    check_output_dir,
    export_world,
    head_palette,
    refuse_into_game_folder,
)
from .config import (
    UNSET,
    ConfigError,
    PresentSettings,
    default_config_path,
    load_or_create,
    resolve_settings,
    write_config,
)
from .confirm import CANCEL, CONFIRM, RETURN_TO_MAP, ask
from .doctor import find_world_files, format_report, inventory
from .end_dialog import EndDialogGate, draw_end_dialog, draw_rec_mark
from .engine.backdrop_geom import variant_key
from .engine.bonus import BONUS_LEVELS
from .engine.bonus_end import BonusEnd
from .engine.bonus_play import BONUS_SECTION, play_bonus
from .engine.debug import DebugOptions, title_suffix
from .engine.entities import Input
from .engine.level import MusicCue, disc_track, plane_music_cues
from .engine.lorock import TEXT_BOX_STYLES, resolve_text_box_style
from .engine.mapflow import run_map_flow
from .engine.mapscreen import MAP_WORLD_NAME
from .engine.mapscreen_loop import load_map_assets, run_map
from .engine.progress import CarriedState, top_up_lives
from .engine.recording import ENV_DIR as ENV_RECORDINGS
from .engine.recording import Recorder, recordings_dir, verify_files
from .engine.render import VIEWPORT_HEIGHT, VIEWPORT_WIDTH, camera
from .engine.run import (
    CatchUp,
    default_script,
    parse_input_script,
    parse_input_ticks,
    parse_witness,
    run_slice,
)
from .engine.savesession import SaveSession, SectionResult
from .engine.sections import ResolvedLevel, find_level, resolve_level
from .engine.sequence import MODELLED_LIMIT, LevelCursor, parse_modelled_through
from .engine.titlescene import TitleSceneError, load_title_scene
from .engine.titlescreen import TitleOutcome, load_title_art, run_title
from .exe_tables import ExeLayoutError, SectionTable, read_section_table
from .input import PadWheelClose, SDLK_p, controls_hint, keymap_for
from .input_debug import InputDebugger
from .install import _child, check_install, is_inside_tree, resolve_world
from .logfacts import InputCounter
from .measure import measure_install, summarise, to_json
from .pacing import MAX_EXTRA_TICKS, FramePacer
from .perf import PerfClock, PerfLog, ProfileCapture
from .presenter import (
    PresentationError,
    plan_presentation,
    present_frame,
    write_presentation_png,
    write_presented_png,
)
from .probe_anim_nmy import format_report as format_probe_report
from .probe_anim_nmy import probe_anim_nmy
from .probe_tiles import format_report as format_tiles_report
from .probe_tiles import probe_tiles
from .rumble import DEFAULT_INTENSITY, INTENSITY, PlayRumble
from .runlog import in_game_folder
from .save import SaveError, default_save_path, reset_save
from .scaler import Filter
from .sdl_window import DEFAULT_TITLE, SDL2Error, SDL2MissingError, Window
from .wld import WLDError, parse_file
from .wldscan import format_report as format_wld_report
from .wldscan import scan_file

#: ``slice`` has no presenter settings of its own, so its PNGs are exported
#: through the authentic profile: native 320x240, nearest, no letterboxing --
#: the same pixels its single-frame ``--frame`` export has always had.
SLICE_CAPTURE_SETTINGS = PresentSettings(modern=False).with_profile(False)


# Named, not __name__: under ``python -m lomax_modern.cli`` that is "__main__", outside the
# run log's logger.
log = logging.getLogger("lomax_modern.cli")


def _diag(
    line: str, level: int = logging.ERROR, *, stdout: bool = False, flush: bool = False
) -> None:
    """A diagnostic line: into the run log, and on the console as it always was.

    For errors, warnings and notes.  A command's result stays a plain ``print``; nothing
    that runs every frame may come here (roadmap 61 §2.7).
    """
    log.log(level, "%s", line)
    print(line, file=sys.stdout if stdout else sys.stderr, flush=flush)


def _cmd_export(args: argparse.Namespace) -> int:
    source = Path(args.wld_file)
    if not source.is_file():
        _diag(f"error: not a file: {source}")
        return 2
    try:
        report = export_world(
            source,
            args.out,
            palette_slot=args.palette,
            tile_layout=args.tile_layout,
            cell_columns=args.cell_columns,
            tile_columns=args.tile_columns,
            scale=args.scale,
            map_channel=args.map_field,
        )
    except (ArtError, OSError) as exc:
        _diag(f"error: {exc}")
        return 2
    print(report.format())
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    try:
        entries = inventory(args.game_dir)
    except NotADirectoryError as exc:
        _diag(f"error: {exc}")
        return 2
    print(format_report(entries, find_world_files(args.game_dir)))
    return 0


def _cmd_wldscan(args: argparse.Namespace) -> int:
    path = Path(args.wld_file)
    if not path.is_file():
        _diag(f"error: not a file: {path}")
        return 2
    result = scan_file(path)
    print(format_wld_report(result))
    # Non-zero only on a hard failure, so CI can use this on fixtures.
    return 0 if result.chunks else 1


def _checked_json_path(path: str | None) -> Path | None:
    """Validate a ``--json`` destination the way ``--out``/``--frame`` are.

    ``measure`` and ``probe-anim-nmy`` write a report file, so the rule every
    other writer follows applies to them too: refuse a destination that resolves
    inside a tree holding ``LOMAX.EXE``
    (:func:`lomax_modern.art.refuse_into_game_folder`). Raises :class:`ArtError`
    so both callers print the shared message and exit 2.
    """
    if not path:
        return None
    destination = Path(path)
    refuse_into_game_folder(destination.parent)
    return destination


def _cmd_measure(args: argparse.Namespace) -> int:
    try:
        report = measure_install(args.game_dir)
    except NotADirectoryError as exc:
        _diag(f"error: {exc}")
        return 2
    try:
        json_path = _checked_json_path(args.json)
    except ArtError as exc:
        _diag(f"error: {exc}")
        return 2
    if json_path is not None:
        json_path.write_text(to_json(report), encoding="utf-8")
    print(to_json(report) if args.quiet else summarise(report))
    return 0


def _cmd_probe_anim_nmy(args: argparse.Namespace) -> int:
    if not Path(args.game_dir).is_dir():
        _diag(f"error: not a directory: {args.game_dir}")
        return 2
    report = probe_anim_nmy(args.game_dir)
    try:
        json_path = _checked_json_path(args.json)
    except ArtError as exc:
        _diag(f"error: {exc}")
        return 2
    if json_path is not None:
        json_path.write_text(to_json(report), encoding="utf-8")
    print(to_json(report) if args.quiet else format_probe_report(report))
    return 0


def _cmd_probe_tiles(args: argparse.Namespace) -> int:
    if not Path(args.game_dir).is_dir():
        _diag(f"error: not a directory: {args.game_dir}")
        return 2
    # Same rule as every other writer: a derived report never lands inside an
    # install. Checked before the probe runs, so the refusal does not depend on
    # the install being readable.
    try:
        json_path = _checked_json_path(args.json)
    except ArtError as exc:
        _diag(f"error: {exc}")
        return 2
    report = probe_tiles(args.game_dir)
    if json_path is not None:
        json_path.write_text(to_json(report), encoding="utf-8")
    print(to_json(report) if args.quiet else format_tiles_report(report))
    return 0


def _cmd_wld_roundtrip(args: argparse.Namespace) -> int:
    """Re-parse every world file and compare the re-emit byte-for-byte.

    Read-only: nothing is written anywhere. Each file is parsed, re-serialised
    in memory with :func:`lomax_modern.wld.World.to_bytes`, and the two byte
    strings are compared directly. The verdict prints the file name only --
    never payload bytes and never a file digest.
    """
    if args.wld_file:
        files = [Path(args.wld_file)]
        if not files[0].is_file():
            _diag(f"error: not a file: {files[0]}")
            return 2
    else:
        game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
        if not game_dir:
            _diag(
                "error: pass a WLD file, or set LOMAX_GAME_DIR (or --game-dir) "
                "to a Lomax installation",
            )
            return 2
        files = find_world_files(game_dir)
        if not files:
            _diag(f"error: no *.WLD found under {game_dir}")
            return 2

    any_diff = False
    for path in files:
        try:
            source = path.read_bytes()
            world = parse_file(path)
            rebuilt = world.to_bytes()
        except (OSError, WLDError) as exc:
            _diag(f"{path.name}: ERROR ({exc})")
            any_diff = True
            continue
        ok = rebuilt == source
        any_diff = any_diff or not ok
        verdict = "identical" if ok else "DIFFERENT"
        print(f"{path.name}: {verdict} ({len(world)} chunks, {len(source)} bytes)")

    return 1 if (args.check and any_diff) else 0


def _frame_filename(index: int) -> str:
    """Deterministic per-tick name, 4 digits, so ``ffmpeg -i frame_%04d.png`` fits."""
    return f"frame_{index:04d}.png"


def _frame_sink(
    out_dir: Path, settings: PresentSettings
) -> Callable[[int, object], None]:
    """Build the ``run_slice`` frame sink: one presented PNG per tick.

    ``png.write`` creates the directory on the first frame, so an absent
    ``--out`` needs no separate mkdir (and a bad path fails once, loudly).
    """

    def sink(index: int, frame: object) -> None:
        write_presented_png(out_dir / _frame_filename(index), frame, settings)

    return sink


def _sequence_summary(out_dir: Path, count: int) -> str:
    """One deterministic line describing a written frame sequence."""
    if count:
        span = f"{_frame_filename(0)} .. {_frame_filename(count - 1)}"
    else:
        span = "none (0 ticks)"
    return f"frames: {count} PNGs in {out_dir} ({span})"


def _check_capture_args(args: argparse.Namespace) -> int | None:
    """Validate the ``--frames``/``--out`` pair; return an exit code when invalid."""
    if args.frames is not None and args.out is None:
        _diag("error: --frames N needs --out DIR (where the PNG sequence goes)")
        return 2
    if args.out is not None and args.frames is None:
        _diag("error: --out DIR is only used with --frames N")
        return 2
    return None


_SECTION_EXE_ERROR = (
    "error: LOMAX.EXE does not have the expected section table ({check}); "
    "a different build or language is not supported here — use "
    "--world/--playfield, or the supported install"
)


def _read_exe_table(root: Path) -> SectionTable:
    """Read the section table from ``<root>/LOMAX.EXE`` (case-insensitive name)."""
    exe = _child(root, "LOMAX.EXE")
    if exe is None or not exe.is_file():
        raise FileNotFoundError("LOMAX.EXE not found")
    return read_section_table(exe)


def _exe_reason(exc: Exception) -> str:
    if isinstance(exc, (ExeLayoutError, FileNotFoundError, LookupError)):
        return str(exc.args[0]) if isinstance(exc, LookupError) else str(exc)
    return f"cannot read LOMAX.EXE: {exc.__class__.__name__}"


def _check_selection_args(args: argparse.Namespace) -> int | None:
    """Usage rules for ``--section``/``--sublevel`` (exit 2 on violation)."""
    if args.section is None:
        if args.sublevel is not None:
            _diag("error: --sublevel needs --section")
            return 2
        return None
    if getattr(args, "world_given", False) or getattr(args, "playfield_given", False):
        _diag("error: --section cannot be combined with --world or --playfield")
        return 2
    return None


def _resolve_section_arg(root: Path, args: argparse.Namespace) -> ResolvedLevel | None:
    """Resolve ``--section/--sublevel`` from the exe; print the error and return
    ``None`` on any failure.  Opens no world file."""
    try:
        table = _read_exe_table(root)
        return resolve_level(table, args.section, args.sublevel or 0)
    except IndexError as exc:
        _diag(f"error: {exc}")
    except (ExeLayoutError, OSError) as exc:
        _diag(_SECTION_EXE_ERROR.format(check=_exe_reason(exc)))
    return None


def _section_level_line(resolved: ResolvedLevel) -> str:
    backdrop = " ".join(map(str, resolved.backdrop)) or "none"
    return (
        f"level: section {resolved.section} sub-level {resolved.sublevel} = "
        f"{resolved.world}, playfield plane {resolved.playfield}, "
        f"backdrop planes {backdrop}"
    )


def _world_level_line(root: Path, world: str, playfield: int) -> str:
    """Best-effort ``level:`` line for ``--world``; never raises."""
    try:
        table = _read_exe_table(root)
        section, sublevel = find_level(table, world, playfield)
        resolved = resolve_level(table, section, sublevel)
    except (LookupError, ValueError, OSError) as exc:
        return (
            f"level: world {world}, playfield plane {playfield} "
            f"(section unknown: {_exe_reason(exc)})"
        )
    active = " ".join(map(str, (resolved.playfield, *resolved.backdrop)))
    return (
        f"level: section {resolved.section} sub-level {resolved.sublevel} = "
        f"{resolved.world}, playfield plane {resolved.playfield}, "
        f"active planes {active}"
    )


def _planes_present(world_path: Path, resolved: ResolvedLevel) -> bool:
    """Every plane the resolved level names must exist in the world file.

    An unreadable world is not judged here; the run reports it.
    """
    try:
        count = len(_art_mod.planes(_wld_mod.parse_file(world_path)))
    except (OSError, ValueError):
        return True
    for plane in (resolved.playfield, *resolved.backdrop):
        if plane >= count:
            _diag(
                _SECTION_EXE_ERROR.format(
                    check=f"plane {plane} is missing from {resolved.world_file}"
                ),
            )
            return False
    return True


def _section_world_path(root: Path, resolved: ResolvedLevel) -> Path:
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    return _child(worlds, resolved.world_file) or worlds / resolved.world_file


class _ModelledThroughError(Exception):
    """An invalid ``--modelled-through`` (a usage error, never swallowed as "no cursor")."""


def _cursor_world_path(manifest, resolved: ResolvedLevel) -> Path:
    try:
        return resolve_world(manifest, resolved.world)
    except LookupError as exc:
        raise FileNotFoundError(str(exc)) from exc


def _play_cursor(
    manifest, args: argparse.Namespace
) -> tuple[LevelCursor | None, ResolvedLevel | None]:
    """S0-02: the sub-level cursor for ``play`` and, with no level arguments, the start level.

    ``--section``/``--world``+``--playfield`` that the exe table resolves give a cursor; any failure
    gives ``None`` (the old single-level behaviour).  With no selection argument at all the start is
    section 0 sub-level 0 from the table, ``None`` for the level when the table cannot be read
    (a synthetic install) so the old ``VILLAGE`` / plane 0 default stays.
    """

    def world_path(resolved: ResolvedLevel) -> Path:
        return _cursor_world_path(manifest, resolved)

    by_world = getattr(args, "world_given", False) or getattr(args, "playfield_given", False)
    text = getattr(args, "modelled_through", None)
    limit: tuple[int, int] | None = None
    try:
        table = _read_exe_table(manifest.root)
        if text is not None:
            try:
                limit = parse_modelled_through(text, table)
            except ValueError as exc:
                raise _ModelledThroughError(str(exc)) from exc
        if args.section is not None:
            section, sublevel = args.section, args.sublevel or 0
        elif by_world:
            section, sublevel = find_level(table, args.world, args.playfield)
        else:
            section, sublevel = 0, 0
        resolved = resolve_level(table, section, sublevel)
        start = None
        if args.section is None and not by_world:
            if not _planes_present(world_path(resolved), resolved):
                return None, None
            start = resolved
        return LevelCursor(table, section, sublevel, world_path, limit=limit), start
    except (LookupError, ValueError, OSError):
        return None, None


def _level_options(args: argparse.Namespace) -> list[str]:
    """The ``play`` options given that start a level directly, without the map and the save (Q25).

    With ``--unlock-map`` (which never writes the save) the four QA options do not: the map opens
    and they apply in its levels.
    """
    given = [
        ("--world", getattr(args, "world_given", False)),
        ("--playfield", getattr(args, "playfield_given", False)),
        ("--section", args.section is not None),
        ("--sublevel", args.sublevel is not None),
        ("--bonus", getattr(args, "bonus", None) is not None),
        ("--modelled-through", getattr(args, "modelled_through", None) is not None),
        ("--skip-entry", getattr(args, "skip_entry", False)),
        ("--debug-input", getattr(args, "debug_input", False)),
    ]
    names = [name for name, on in given if on]
    qa = _debug_options(args)
    keep_map = getattr(args, "unlock_map", False)
    return names + ([_debug_flag_names(qa)] if qa.any() and not keep_map else [])


def _map_table(root: Path) -> SectionTable | None:
    """The section table when this install can show the level map; else ``None`` and one note."""
    try:
        table = _read_exe_table(root)
        worlds = _child(root, "WORLDS") or root / "WORLDS"
        if _child(worlds, MAP_WORLD_NAME) is None:
            raise FileNotFoundError(f"{MAP_WORLD_NAME} not found")
    except (LookupError, ValueError, OSError) as exc:
        _diag(
            f"note: no level map ({_exe_reason(exc)}); starting at the first level, "
            "the save is not used",
            logging.WARNING,
            stdout=True,
        )
        return None
    return table


class _MapWindow:
    """``play``'s window as :func:`run_map` and the Esc question see it: frames are counted for
    ``--seconds``."""

    def __init__(self, window, ticks_left, presented) -> None:
        self._window = window
        self._ticks_left = ticks_left
        self._presented = presented
        self.close_requested = self.esc_pressed = False
        self.focus_events: list[bool] = []

    def poll_input(self):
        result = self._window.poll_input()
        left = self._ticks_left()
        self.close_requested = getattr(self._window, "close_requested", result[2]) or (
            left is not None and left <= 0
        )
        self.esc_pressed = getattr(self._window, "esc_pressed", False)
        self.focus_events = getattr(self._window, "focus_events", [])
        return result

    def set_source_size(self, size) -> None:
        self._window.set_source_size(size)

    def present(self, frame) -> None:
        self._window.present(frame)
        self._presented()


def _next_level_label(root: Path, resolved: ResolvedLevel) -> str | None:
    """``S.M`` of the level after ``resolved`` by the exe table; ``None`` when there is none or the
    table is unreadable."""
    try:
        table = _read_exe_table(root)
        cursor = LevelCursor(
            table,
            resolved.section,
            resolved.sublevel,
            lambda r: _section_world_path(root, r),
            limit=MODELLED_LIMIT,
        )
        return cursor.next_label()
    except (LookupError, ValueError, OSError):
        return None


def _cmd_slice(args: argparse.Namespace) -> int:
    """Run the headless vertical slice of the first world (read-only)."""
    usage = _check_capture_args(args) or _check_selection_args(args)
    if usage is not None:
        return usage
    game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir:
        _diag("error: pass GAME_DIR or set LOMAX_GAME_DIR to a Lomax installation")
        return 2
    if not Path(game_dir).is_dir():
        _diag(f"error: not a directory: {game_dir}")
        return 2
    if args.frame:
        out = Path(args.frame).resolve()
        root = Path(game_dir).resolve()
        if out == root or root in out.parents:
            _diag("error: --frame must not be written inside the game folder")
            return 2
    script = None
    script_len: int | None = None
    script_mode: str | None = None
    input_file = getattr(args, "input", None)
    debug = _debug_options(args)
    if input_file and debug.any():
        _diag(
            f"error: --input replays a witness of the faithful game and cannot be combined "
            f"with {_debug_flag_names(debug)}",
        )
        return 2
    if input_file:
        try:
            text = Path(input_file).read_text(encoding="utf-8")
            witness_mode, witness_ticks = parse_witness(text)
            script_len = len(witness_ticks)
            script = parse_input_script(text)
            script_mode = "legacy" if witness_mode is None else witness_mode
        except (OSError, ValueError) as exc:
            _diag(f"error: --input {input_file}: {exc}")
            return 2
    # --input replays the whole script unless --ticks/--frames says otherwise.
    max_ticks = args.frames
    if max_ticks is None:
        max_ticks = args.ticks
    from_script = max_ticks is None and script_len is not None
    if max_ticks is None:
        max_ticks = script_len if script_len is not None else 300
    resolved: ResolvedLevel | None = None
    world_name = args.world
    playfield = args.playfield
    world_path: Path | None = None
    backdrop: tuple[int, ...] = ()
    if args.section is not None:
        resolved = _resolve_section_arg(Path(game_dir), args)
        if resolved is None:
            return 2
        world_name = resolved.world
        playfield = resolved.playfield
        backdrop = resolved.backdrop
        world_path = _section_world_path(Path(game_dir), resolved)
    out_dir: Path | None = None
    if args.out is not None:
        out_dir = Path(args.out).expanduser()
        try:
            check_output_dir(
                out_dir,
                world_path or Path(game_dir) / "WORLDS" / f"{world_name}.WLD",
            )
        except ArtError as exc:
            _diag(f"error: {exc}")
            return 2
    if resolved is not None:
        assert world_path is not None
        if not _planes_present(world_path, resolved):
            return 2
        print(_section_level_line(resolved))
    else:
        print(_world_level_line(Path(game_dir), world_name, playfield))
    try:
        report, frame = run_slice(
            game_dir,
            worlds=(world_name,),
            world_path=world_path,
            max_ticks=max_ticks,
            playfield=playfield,
            backdrop_planes=backdrop,
            variant_key=(
                variant_key(resolved.section, resolved.sublevel)
                if resolved is not None
                else None
            ),
            on_frame=(
                _frame_sink(out_dir, SLICE_CAPTURE_SETTINGS)
                if out_dir is not None
                else None
            ),
            start_helmet=bool(getattr(args, "helmet", False)),
            start_spare=bool(getattr(args, "spare", False)),
            script=script,
            stop_on_life_lost=script is not None,
            entry=True,
            skip_entry=bool(getattr(args, "skip_entry", False)),
            script_mode=script_mode,
            max_ticks_from_script=from_script,
            text_box=resolve_text_box_style(None, args.textbox),
            debug=debug,
            walk_in=resolved is not None and resolved.sublevel > 0,  # FIX-Y
        )
    except WLDError as exc:
        _diag(f"error: cannot read {world_name}.WLD: {exc}")
        return 1
    except (OSError, ValueError) as exc:
        _diag(f"error: {exc}")
        return 1
    if resolved is not None:
        report = dataclasses.replace(report, next_level=_next_level_label(Path(game_dir), resolved))
    print(report.format())
    try:
        if args.frame:
            write_presented_png(Path(args.frame), frame, SLICE_CAPTURE_SETTINGS)
            print(f"frame written: {args.frame}")
        if out_dir is not None:
            print(_sequence_summary(out_dir, report.ticks))
    except (OSError, png.PNGError) as exc:
        _diag(f"error: cannot write frame: {exc}")
        return 1
    return 0


def _repo_checkout() -> Path | None:
    """The source checkout this package runs from (a parent with ``pyproject.toml`` and
    ``.git``), or ``None`` for an installed copy."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file() and (parent / ".git").exists():
            return parent
    return None


def _cmd_solve(args: argparse.Namespace) -> int:
    """Search for an input witness from Start to Exit (read-only on the game folder)."""
    import json

    from .engine.level import load_level
    from .engine.solve import REFERENCE_TICKS, solve

    usage = _check_selection_args(args)
    if usage is not None:
        return usage
    game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir:
        _diag("error: pass GAME_DIR or set LOMAX_GAME_DIR to a Lomax installation")
        return 2
    root = Path(game_dir)
    if not root.is_dir():
        _diag(f"error: not a directory: {game_dir}")
        return 2
    out = Path(args.out).expanduser()
    if is_inside_tree(out, root):
        _diag("error: --out must not be written inside the game folder")
        return 2
    checkout = _repo_checkout()
    if checkout is not None and is_inside_tree(out, checkout):
        _diag(
            "error: --out must not be written inside the repository checkout "
            f"({checkout}); witnesses are derived from the game and stay outside it",
        )
        return 2
    prefix = None
    if args.prefix:
        try:
            text = Path(args.prefix).read_text(encoding="utf-8")
            parse_input_ticks(text)  # validates the format (ValueError)
            loaded = json.loads(text)
            prefix = loaded["ticks"] if isinstance(loaded, dict) else loaded
        except (OSError, ValueError) as exc:
            _diag(f"error: --prefix {args.prefix}: {exc}")
            return 2
    world_name, playfield, backdrop = args.world, args.playfield, ()
    world_path: Path | None = None
    resolved: ResolvedLevel | None = None
    if args.section is not None:
        resolved = _resolve_section_arg(root, args)
        if resolved is None:
            return 2
        world_name, playfield, backdrop = resolved.world, resolved.playfield, resolved.backdrop
        world_path = _section_world_path(root, resolved)
        if not _planes_present(world_path, resolved):
            return 2
        print(_section_level_line(resolved))
    else:
        world_path = root / "WORLDS" / f"{world_name}.WLD"
        print(_world_level_line(root, world_name, playfield))
    try:
        level = load_level(
            world_path,
            playfield=playfield,
            backdrop_planes=backdrop,
            variant_key=(
                variant_key(resolved.section, resolved.sublevel)
                if resolved is not None
                else None
            ),
        )
    except WLDError as exc:
        _diag(f"error: cannot read {world_name}.WLD: {exc}")
        return 1
    except (OSError, ValueError) as exc:
        _diag(f"error: {exc}")
        return 1
    enemies = args.enemies == "on"
    collect = args.collect
    collect_text = f"on (coins >= {args.coins})" if collect else "off"
    skip_entry = bool(args.skip_entry)
    print(
        f"mode: enemies {'on' if enemies else 'off'}, collect {collect_text}, "
        f"node limit {args.node_limit}, time limit {args.time_limit:g} s"
    )
    if skip_entry:
        print("entry: skipped (witness tick 0 = control; replay with `slice --input`)")
    else:
        print(
            "entry: run in full; the witness is prefixed with the idle entry ticks "
            "(mode entry; replay with `slice --input`)"
        )
    result = solve(
        level,
        enemies=enemies,
        collect=collect,
        coins=args.coins,
        node_limit=args.node_limit,
        time_limit=args.time_limit,
        prefix=prefix,
        entry=True,
        skip_entry=skip_entry,
    )
    if not result.found:
        print(f"no route: {result.cause} (nodes expanded {result.nodes}, {result.seconds:.1f} s)")
        if result.landing_states:
            print(
                f"reachable landing states: {result.landing_states}, "
                f"exhausted: {'yes' if result.exhausted else 'no'}"
            )
        return 1
    print(
        f"route found: {result.ticks} ticks (nodes expanded {result.nodes}, "
        f"{result.seconds:.1f} s)"
    )
    print(f"coins: {result.coins} reached")
    if result.ticks < REFERENCE_TICKS:
        print(
            f"note: the route is shorter than {REFERENCE_TICKS} ticks; it is the engine's "
            "own and is not padded"
        )
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        witness = {"mode": "skip-entry" if skip_entry else "entry", "ticks": result.inputs}
        out.write_text(json.dumps(witness, separators=(",", ":")) + "\n", encoding="utf-8")
    except OSError as exc:
        _diag(f"error: cannot write witness: {exc}")
        return 1
    print(f"witness written: {out}")
    return 0


def _natural_key(name: str) -> tuple[tuple[int, int | str], ...]:
    """Sort key that puts ``frame_0009.png`` before ``frame_0010.png``.

    The ``--frames`` exporter zero-pads to at least four digits, so plain
    lexicographic order already works for its output; this also keeps a mixed
    directory (``frame_9.png`` next to ``frame_10.png``) in playback order
    instead of silently scrambling it.
    """
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part)
        for part in re.split(r"(\d+)", name)
    )


def _frame_paths(frame_dir: Path) -> list[Path]:
    """Every ``*.png`` in ``frame_dir``, in numeric filename order."""
    return sorted(
        (
            path
            for path in frame_dir.iterdir()
            if path.is_file() and path.suffix.lower() == ".png"
        ),
        key=lambda path: _natural_key(path.name),
    )


def _read_frames(paths: list[Path]) -> tuple[int, int, list[bytes]]:
    """Decode the frame sequence, refusing one whose frames differ in size.

    A GIF has a single logical screen, so a mixed-size sequence cannot be
    written faithfully; failing here beats writing a file whose later frames are
    cropped or shifted.
    """
    width = height = 0
    frames: list[bytes] = []
    for path in paths:
        frame_width, frame_height, pixels = png.read(path)
        if not frames:
            width, height = frame_width, frame_height
        elif (frame_width, frame_height) != (width, height):
            raise gif.GIFError(
                f"frames must all be the same size: {paths[0].name} is "
                f"{width}x{height}, {path.name} is {frame_width}x{frame_height}"
            )
        frames.append(pixels)
    return width, height, frames


def _cmd_gif(args: argparse.Namespace) -> int:
    """Encode a directory of frame PNGs as one looping animated GIF89a."""
    frame_dir = Path(args.frame_dir)
    if not frame_dir.is_dir():
        _diag(f"error: not a directory: {frame_dir}")
        return 2
    paths = _frame_paths(frame_dir)
    if not paths:
        _diag(f"error: no *.png frames in {frame_dir}")
        return 2
    out = Path(args.out)
    try:
        refuse_into_game_folder(out.parent)
    except ArtError as exc:
        _diag(f"error: {exc}")
        return 2
    try:
        width, height, frames = _read_frames(paths)
        report = gif.write(
            out,
            width,
            height,
            frames,
            fps=args.fps,
            max_frames=args.max_frames,
        )
    except (gif.GIFError, png.PNGError, OSError) as exc:
        _diag(f"error: {exc}")
        return 2
    sampled = (
        f"{report.frames} of {report.frames_seen} (step {report.step})"
        if report.step > 1
        else f"{report.frames}"
    )
    print(f"frames: {sampled}, {report.width}x{report.height}")
    print(f"timing: {args.fps} fps -> {report.delay_cs} cs per frame, loops forever")
    print(f"palette: {report.palette}")
    print(f"size: {report.size} bytes")
    print(f"written: {out}")
    return 0


def _parse_surface(text: str) -> tuple[int, int]:
    """Parse ``WIDTHxHEIGHT`` (``x``, ``*`` or ``,`` accepted)."""
    cleaned = text.lower().replace(" ", "")
    for separator in ("x", "*", ","):
        if separator in cleaned:
            parts = cleaned.split(separator)
            break
    else:
        raise argparse.ArgumentTypeError(
            f"surface must be WIDTHxHEIGHT, got {text!r}"
        )
    if len(parts) != 2 or not all(parts):
        raise argparse.ArgumentTypeError(
            f"surface must be WIDTHxHEIGHT, got {text!r}"
        )
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"surface must be two ints, got {text!r}"
        ) from None
    if width < 1 or height < 1:
        raise argparse.ArgumentTypeError(
            f"surface must be positive, got {width}x{height}"
        )
    return (width, height)


def _parse_scale(text: str) -> int | str:
    """Parse an integer factor, or ``auto`` for the largest integer fit."""
    if text.casefold() == "auto":
        return "auto"
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"scale must be a positive int or 'auto', got {text!r}"
        ) from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"scale must be >= 1, got {value}")
    return value


def _parse_play_scale(text: str) -> int | str:
    """Parse ``play --scale``: ``auto``, ``fit`` or a positive integer."""
    if text.casefold() in ("auto", "fit"):
        return text.casefold()
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"scale must be a positive int, 'auto' or 'fit', got {text!r}"
        ) from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"scale must be >= 1, got {value}")
    return value


#: ``play --widescreen`` presets (source width at 240 rows) and the free-form range.
_WIDESCREEN_PRESETS = {"16:9": 426, "16:10": 384}
_WIDESCREEN_MIN, _WIDESCREEN_MAX = 320, 512


def parse_widescreen(text: str) -> int:
    """Parse ``play --widescreen``: ``16:9`` (426), ``16:10`` (384) or N (320..512, step 16)."""
    if text in _WIDESCREEN_PRESETS:
        return _WIDESCREEN_PRESETS[text]
    accepted = (
        f"16:9, 16:10 or a width {_WIDESCREEN_MIN}..{_WIDESCREEN_MAX} that is a multiple of 16"
    )
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid widescreen {text!r}: use {accepted}") from None
    if not _WIDESCREEN_MIN <= value <= _WIDESCREEN_MAX or value % 16:
        raise argparse.ArgumentTypeError(f"invalid widescreen {text!r}: use {accepted}")
    return value


class _Given(argparse._StoreAction):
    """Store the value and record that the option was given explicitly."""

    def __call__(self, parser, namespace, values, option_string=None):
        super().__call__(parser, namespace, values, option_string)
        setattr(namespace, f"{self.dest}_given", True)


def _add_section_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--section",
        type=_non_negative_int,
        default=None,
        metavar="N",
        help="select the level by section number from LOMAX.EXE's table "
        "(conflicts with --world/--playfield)",
    )
    parser.add_argument(
        "--sublevel",
        type=_non_negative_int,
        default=None,
        metavar="M",
        help="sub-level within --section (default: 0)",
    )


#: DBG-1: the QA flags, in :class:`DebugOptions` field order.  The launcher's ``play_argv`` names
#: the same flags (``tests/unit/test_launcher_debug.py`` compares them with ``play --help``).
DEBUG_FLAGS = ("--debug-lives", "--debug-helmet", "--debug-spare", "--debug-weapons")


def _add_debug_args(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group(
        "debug (for testing, off by default; never a faithful run)",
        "QA options for hand-testing.  The window title, a stderr line and the report say so; "
        "refused with --authentic (and, on slice, with --input).",
    )
    group.add_argument(
        "--debug-lives",
        action="store_true",
        help="infinite lives: a death still plays and respawns, the count stays",
    )
    group.add_argument(
        "--debug-helmet",
        action="store_true",
        help="start every level load with the helmet worn",
    )
    group.add_argument(
        "--debug-spare",
        action="store_true",
        help="start every level load with a spare helmet (the S key drops it)",
    )
    group.add_argument(
        "--debug-weapons",
        action="store_true",
        help="start every level load with every weapon the engine models, the first selected",
    )


def _debug_options(args: argparse.Namespace) -> DebugOptions:
    return DebugOptions(
        lives=bool(getattr(args, "debug_lives", False)),
        helmet=bool(getattr(args, "debug_helmet", False)),
        spare=bool(getattr(args, "debug_spare", False)),
        weapons=bool(getattr(args, "debug_weapons", False)),
    )


def _debug_flag_names(options: DebugOptions) -> str:
    return " ".join(f"--debug-{name}" for name in options.names())


def _add_textbox_arg(parser: argparse.ArgumentParser, default_help: str) -> None:
    parser.add_argument(
        "--textbox",
        choices=TEXT_BOX_STYLES,
        default=None,
        help=f"wizard text box style (default: {default_help})",
    )


def _non_negative_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an int, got {text!r}") from None
    if value < 0:
        raise argparse.ArgumentTypeError(f"must be >= 0, got {value}")
    return value


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an int, got {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be >= 1, got {value}")
    return value


def _cmd_present(args: argparse.Namespace) -> int:
    """Render the engine's frame through the configured presentation.

    Read-only on the game folder: the only writes are the config file (on first
    run or with ``--save``) and the PNG export (``--frame``, or one PNG per tick
    with ``--frames N --out DIR``), all refused when they would land inside the
    install.
    """
    usage = _check_capture_args(args)
    if usage is not None:
        return usage
    requested = Path(args.game_dir).expanduser()
    manifest = check_install(requested)
    if not manifest.ok:
        _diag(manifest.format(), logging.WARNING)
        _diag(f"error: not an unpacked Lomax game directory: {requested}")
        _diag(
            "hint: present expects the retail layout (WORLDS/ with *.WLD, SFX/, "
            "AMBIENT/, JINGLES/, DEMOS/, LOMAX.EXE). It never reads a disc image.",
            logging.INFO,
        )
        return 2
    print(manifest.format())

    config_path = (
        Path(args.config).expanduser() if args.config else default_config_path()
    )
    if is_inside_tree(config_path, manifest.root):
        _diag(
            f"error: refusing to write the config inside the game folder "
            f"({manifest.root}); pass --config elsewhere",
        )
        return 2

    frame_path: Path | None = None
    if args.frame:
        frame_path = Path(args.frame).expanduser()
        if is_inside_tree(frame_path, manifest.root):
            _diag(
                f"error: --frame must not be written inside the game folder "
                f"({manifest.root}); choose a path outside it",
            )
            return 2

    try:
        stored, created = load_or_create(config_path)
        settings = resolve_settings(
            stored,
            modern=args.modern,
            filter=args.filter,
            surface=args.surface,
            scale=UNSET if args.scale is None else args.scale,
        )
    except ConfigError as exc:
        _diag(f"error: {exc}")
        return 2

    state = "created with modern defaults" if created else "existing"
    print(f"config: {config_path} ({state})")

    try:
        world_path = resolve_world(manifest, args.world)
    except LookupError as exc:
        _diag(f"error: {exc}")
        return 2

    out_dir: Path | None = None
    if args.out is not None:
        out_dir = Path(args.out).expanduser()
        try:
            check_output_dir(out_dir, world_path)
        except ArtError as exc:
            _diag(f"error: {exc}")
            return 2

    try:
        report, frame = run_slice(
            manifest.root,
            worlds=(world_path.stem,),
            world_path=world_path,
            max_ticks=args.frames if args.frames is not None else args.ticks,
            playfield=args.playfield,
            on_frame=(
                _frame_sink(out_dir, settings) if out_dir is not None else None
            ),
            text_box=resolve_text_box_style(settings.modern, args.textbox),
        )
        plan = plan_presentation(settings, frame.width, frame.height)
        presentation = present_frame(frame, plan)
    except PresentationError as exc:
        _diag(f"error: {exc}")
        return 2
    except WLDError as exc:
        _diag(f"error: cannot read {world_path.name}: {exc}")
        return 1
    except (OSError, ValueError) as exc:
        _diag(f"error: {exc}")
        return 1

    print(f"world: {world_path.name}")
    print(
        f"engine: {report.ticks} ticks at 60 Hz (fixed by the engine core), "
        f"{report.frames} frames, exit reached: "
        f"{'yes' if report.complete else 'no'}"
    )
    for line in plan.describe():
        print(line)

    if args.save:
        try:
            write_config(config_path, settings)
        except ConfigError as exc:
            _diag(f"error: {exc}")
            return 2
        print(f"saved: {config_path}")

    if frame_path is not None:
        surface = presentation.surface
        try:
            write_presentation_png(frame_path, presentation)
        except (OSError, png.PNGError) as exc:
            _diag(f"error: cannot write frame: {exc}")
            return 1
        print(f"frame: {frame_path} ({surface.width}x{surface.height})")
    elif out_dir is not None:
        print(_sequence_summary(out_dir, report.ticks))
    else:
        print(
            "frame: none written (pass --frame PATH for a PNG; or use "
            "`lomax-modern window` for a live SDL2 window)"
        )
    return 0


#: The engine's fixed 60 Hz logic tick rate (``engine.entities.TICK_RATE``).
_WINDOW_TICK_SECONDS = 1.0 / 60.0

#: One HUD update per second of wall time (matches the ~1x/s acceptance).
_WINDOW_HUD_INTERVAL = 1.0


class _WindowQuit(Exception):
    """Raised from the frame sink when the window is closed or Esc is pressed."""


def _hud_line(
    fps: float,
    plane: str,
    tiles: int,
    cam_x: int,
    cam_y: int,
    collected: int,
    total: int,
) -> str:
    """The one HUD line: fps, plane name, tile count, camera x/y, collectables.

    ``collected``/``total`` are the ``Moneybag`` counts (``total`` may be 0 —
    a world with no `Moneybag` placement prints ``collect 0/0`` rather than a
    percentage, which would divide by zero).
    """
    return (
        f"fps={fps:.1f} plane={plane} tiles={tiles} camera=({cam_x},{cam_y})"
        f" collect {collected}/{total}"
    )


def _cmd_window_selftest(args: argparse.Namespace) -> int:
    """FIX-S: every SDL call ``play`` makes, on synthetic frames; exit 0 = all fine."""
    try:
        steps = _sdl_window_mod.run_selftest()
    except (SDL2MissingError, SDL2Error) as exc:
        _diag(f"window-selftest: {exc}")
        return 1
    print("window-selftest: ok (" + ", ".join(steps) + ")")
    return 0


def _cmd_window(args: argparse.Namespace) -> int:
    """Drive the engine's 60 Hz slice into a live SDL2 window with a HUD.

    Read-only on the install: nothing is written — no config, no PNG.  The only
    side effects are the window, the window title and stdout.  Scaling is the
    integer fit from :func:`lomax_modern.scaler.fit_scale` used for the
    *geometry* only; the pixels are scaled by SDL2 itself (nearest), never by
    ``scaler.nearest``/``epx_aa``.
    """
    requested = Path(args.game_dir).expanduser()
    manifest = check_install(requested)
    if not manifest.ok:
        _diag(manifest.format(), logging.WARNING)
        _diag(f"error: not an unpacked Lomax game directory: {requested}")
        _diag(
            "hint: window expects the retail layout (WORLDS/ with *.WLD, SFX/, "
            "AMBIENT/, JINGLES/, DEMOS/, LOMAX.EXE). It never reads a disc image.",
            logging.INFO,
        )
        return 2
    print(manifest.format())

    try:
        world_path = resolve_world(manifest, args.world)
    except LookupError as exc:
        _diag(f"error: {exc}")
        return 2

    # The modern/authentic toggle is a profile: surface (1920x1080 / 320x240)
    # and, at 1x, the nearest filter has nothing to do — the window always uses
    # SDL2-native nearest regardless.
    modern = True if args.modern is None else args.modern
    settings = PresentSettings().with_profile(modern)
    source_size = (VIEWPORT_WIDTH, VIEWPORT_HEIGHT)
    surface_size = settings.surface

    # A mutable cell so the recording script (called with the pre-tick state)
    # can share the live state object with the sink (called after ``state.tick``
    # has moved it), without copying the whole game state every frame.
    state_cell: list = [None]
    frame_count = 0
    started: float | None = None
    pacer = FramePacer()
    last_hud: float | None = None

    def recording_script(tick: int, state) -> object:
        """``default_script`` plus a live reference to the state for the HUD.

        ``run_slice`` calls the script with the pre-tick state and then mutates
        that same object in ``state.tick``, so by the time the sink reads
        ``state_cell[0]`` it holds the post-tick position (the one the frame
        shows).  Storing the reference — not a copy — is what makes the camera
        HUD exact rather than one tick stale.
        """
        state_cell[0] = state
        return default_script(tick, state)

    def on_frame(tick_index: int, frame) -> None:
        nonlocal frame_count, started, last_hud
        now = time.monotonic()
        if started is None:
            started = now
            last_hud = now
        window.present(frame)
        if window.poll_quit():
            raise _WindowQuit()
        frame_count += 1
        if last_hud is not None and now - last_hud >= _WINDOW_HUD_INTERVAL:
            state = state_cell[0]
            if state is not None:
                cam_x, cam_y = camera(
                    state.level, state.player, frame.width, frame.height, state.camera
                )
                tiles = (
                    state.level.plane.width_cells
                    * state.level.plane.height_cells
                )
                fps = frame_count / (now - started)
                collected = sum(b.hit_tick >= 0 for b in state.entities.moneybags)
                total = len(state.entities.moneybags)
                line = _hud_line(
                    fps, state.level.name, tiles, cam_x, cam_y, collected, total
                )
                print(line)
                window.set_title(line)
            last_hud = now
        # Pace to the engine's fixed 60 Hz so ``--seconds N`` is N real seconds.
        pacer.wait()

    try:
        window = Window(source_size, surface_size)
    except SDL2MissingError as exc:
        _diag(str(exc), stdout=True)
        return 1
    except SDL2Error as exc:
        _diag(f"error: cannot open the window: {exc}")
        return 1

    try:
        _report, _frame = run_slice(
            manifest.root,
            worlds=(world_path.stem,),
            world_path=world_path,
            max_ticks=args.seconds * 60,
            playfield=args.playfield,
            script=recording_script,
            on_frame=on_frame,
            text_box=resolve_text_box_style(args.modern, args.textbox),
        )
    except _WindowQuit:
        pass
    except WLDError as exc:
        _diag(f"error: cannot read {world_path.name}: {exc}")
        return 1
    except (OSError, ValueError) as exc:
        _diag(f"error: {exc}")
        return 1
    finally:
        window.close()

    if started is not None:
        elapsed = time.monotonic() - started
        mean_fps = frame_count / elapsed if elapsed > 0 else 0.0
    else:
        elapsed = 0.0
        mean_fps = 0.0
    window_layout = window.layout
    print(
        f"window: {frame_count} frames in {elapsed:.2f}s (mean fps {mean_fps:.1f}); "
        f"source {source_size[0]}x{source_size[1]} -> {surface_size[0]}x{surface_size[1]} "
        f"at {window_layout.scale}x (content {window_layout.width}x{window_layout.height} "
        f"at +{window_layout.x}+{window_layout.y})"
    )
    return 0


def _open_play_audio(args: argparse.Namespace, root: Path) -> tuple:
    """``play``'s audio: ``(sound mixer, music director, close function)``.

    FL34 sound and FL54 music share one device when both are on; it is closed once.
    Music is on by default (FL57) and silent without a disc image.
    """
    with_sound = not getattr(args, "no_sound", False)
    with_music = not getattr(args, "no_music", False)
    shared = None
    if with_sound and with_music:
        try:
            shared = audio.new_backend()
        except (audio.AudioError, OSError, AttributeError):
            shared = None  # each opener then prints its own "disabled" line
    sound = None
    if with_sound:
        sound = audio.open_sound(
            root,
            mixed_limit=audio.MIX_LIMIT_4CHANNELS
            if getattr(args, "four_channels", False)
            else audio.MIX_LIMIT_DEFAULT,
            backend=shared,
        )
        if sound is not None:
            sound.preload()  # no first-play file read or resample mid-game
    director = None
    if with_music:
        director = music.open_director(
            root,
            cd_image=args.cd_image,
            forced_track=args.music_track,
            volume=args.music_volume,
            backend=shared,
        )

    def close() -> None:
        for part in (director, sound, shared):  # the shared device last, once
            if part is not None:
                part.close()

    return sound, director, close


def section_music(root: Path) -> list[tuple[ResolvedLevel, MusicCue | None]]:
    """Every sub-level of the section table with its playfield's ``Music`` placement."""
    table = _read_exe_table(root)
    planes: dict[str, tuple[MusicCue | None, ...]] = {}
    rows = []
    for section, entry in enumerate(table.entries):
        for sublevel in range(len(entry.sublevels)):
            level = resolve_level(table, section, sublevel)
            if level.world_file not in planes:
                path = _section_world_path(root, level)
                planes[level.world_file] = plane_music_cues(path)
            rows.append((level, planes[level.world_file][level.playfield]))
    return rows


def _cmd_cdinfo_levels(args: argparse.Namespace) -> int:
    """The section -> cue -> disc track table, decoded from the user's WLDs (§2.34)."""
    game_dir = args.game_dir_option or args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir:
        _diag("cdinfo: --levels needs --game-dir or LOMAX_GAME_DIR")
        return 2
    try:
        rows = section_music(Path(game_dir).expanduser())
    except (OSError, ValueError, LookupError) as exc:
        _diag(f"cdinfo: {exc}")
        return 1
    print("world section sublevel -> plane p1 track [fade]")
    for level, cue in rows:
        head = (
            f"{level.world} {level.section} {level.sublevel} -> plane {level.playfield}"
        )
        if cue is None or cue.p1 <= 0:
            print(f"{head} no cue")
        else:
            fade = " fade" if cue.fade_on_exit else ""
            print(f"{head} p1 {cue.p1} track {disc_track(cue.p1)}{fade}")
    return 0


def _cmd_cdinfo(args: argparse.Namespace) -> int:
    """Print the track table of the user's disc image (cue text and file size only)."""
    if args.levels:
        return _cmd_cdinfo_levels(args)
    cue = cdaudio.find_cd_image(args.game_dir, args.cd_image)
    if cue is None:
        _diag("cdinfo: no CD image found (pass --cd-image PATH or set LOMAX_CD_IMAGE)")
        return 1
    try:
        disc = cdaudio.load_disc(cue)
        ranges = [
            cdaudio.track_range(disc.tracks, t.number, disc.file_size)
            for t in disc.tracks
        ]
    except cdaudio.CdAudioError as exc:
        _diag(f"cdinfo: {exc}")
        return 1
    print("track  type        start(sector)  start(mm:ss:ff)  length(mm:ss)")
    for track, (start, end) in zip(disc.tracks, ranges):
        print(
            f"{track.number:02d}     {track.mode:<10}  {start:>13}  "
            f"{cdaudio.format_msff(start):>15}  {cdaudio.format_msf(end - start):>13}"
        )
    sectors = -(-disc.file_size // cdaudio.SECTOR)
    unaccounted = sectors - sum(end - start for start, end in ranges)
    at_end = ranges[-1][1] * cdaudio.SECTOR == disc.file_size
    print(
        f"total: {len(disc.tracks)} tracks, {sum(t.is_audio for t in disc.tracks)} "
        f"audio, {disc.file_size} bytes; ends at file end: "
        f"{'yes' if at_end else 'no'} ({unaccounted} sectors unaccounted)"
    )
    return 0


def _mixer_volume(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = -1
    if not 0 <= value <= 128:
        raise argparse.ArgumentTypeError(f"expected 0..128, got {text!r}")
    return value


def _pacer_for(sprite_scale: int) -> FramePacer:
    """UPS-6b: ``play``'s pacer; the old one (no extra-tick allowance) at ``--sprite-scale 1``."""
    return FramePacer(extra_ticks=MAX_EXTRA_TICKS if sprite_scale > 1 else 0)


def _catch_up_for(sprite_scale: int, pacer: FramePacer, keymap, poll_cell: dict, counter: list):
    """UPS-6b: the ``run_slice`` catch-up wiring of ``play``; ``None`` at ``--sprite-scale 1``.

    An extra tick repeats the HELD keys of the last poll; a one-tick press (a key in ``pressed``
    that is no longer held) is not repeated.  ``counter[0]`` counts the extra ticks run.
    """
    if sprite_scale <= 1:
        return None

    def held_input() -> Input:
        counter[0] += 1
        return keymap.update(poll_cell["held"], ())

    return CatchUp(take=lambda: pacer.take_extra_ticks(MAX_EXTRA_TICKS), held_input=held_input)


def _cmd_play(args: argparse.Namespace) -> int:
    """Play live: the keyboard drives the engine's 60 Hz tick (P4).

    With no level option the title screen comes first (TTL-T4; not with ``--no-title`` or
    ``--unlock-map``), then the level map alternates with the chosen section
    (:func:`lomax_modern.engine.mapflow.run_map_flow`), with one automatic save.  A level option
    (:func:`_level_options`), or an install without a map, starts a level directly as before and
    never touches the save.

    Mirrors ``_cmd_window``'s setup (install gate, world resolve, SDL2 window,
    HUD and 60 Hz pacing), but the ``run_slice`` input script is a
    :class:`lomax_modern.input.Keymap` over ``Window.poll_input`` instead of
    ``default_script``: once per tick it polls the keyboard (held keys plus the
    press edge) and folds them into one ``Input`` fed to the tick, so a human
    moves and jumps live.  The run is uncapped: it ends only on Esc, window-close or
    Ctrl-C (exit 0), and keeps the window open past game over / level complete
    (one ``press Esc to quit`` line each).  ``--seconds N`` is an optional cap so
    ``SDL_VIDEODRIVER=dummy`` exits cleanly headless.

    The HUD ``fps`` covers the last HUD interval only; the final ``play:`` line has the
    mean of the whole run.  ``--perf`` / ``--perf-out`` add timings on stderr.
    """
    bonus = getattr(args, "bonus", None)
    if bonus is not None:
        others = [
            name
            for name, on in (
                ("--section", args.section is not None),
                ("--sublevel", args.sublevel is not None),
                ("--world", getattr(args, "world_given", False)),
                ("--playfield", getattr(args, "playfield_given", False)),
            )
            if on
        ]
        if others:
            _diag(f"error: --bonus cannot be combined with {' '.join(others)}")
            return 2
    usage = _check_selection_args(args)
    if usage is not None:
        return usage
    if args.modern is False and getattr(args, "filter", None) == "sharp":
        _diag("error: --authentic cannot be combined with --filter sharp")
        return 2
    # ``--authentic`` keeps its whole-number picture in fullscreen too.
    integer_scale = args.modern is False or getattr(args, "integer_scale", False)
    if getattr(args, "integer_scale", False) and getattr(args, "filter", None) == "sharp":
        _diag("error: --integer-scale cannot be combined with --filter sharp")
        return 2
    if args.modern is False and getattr(args, "scanlines", False):
        _diag("error: --authentic cannot be combined with --scanlines")
        return 2
    sprite_choice = getattr(args, "sprite_scale", "none")
    if args.modern is False and sprite_choice != "none":
        _diag("error: --authentic cannot be combined with --sprite-scale")
        return 2
    sprite_scale = 1 if sprite_choice == "none" else int(sprite_choice)
    widescreen = getattr(args, "widescreen", None)
    if args.modern is False and widescreen is not None:
        _diag("error: --authentic cannot be combined with --widescreen")
        return 2
    vibration = getattr(args, "rumble", None)
    if args.modern is False and vibration not in (None, "off"):
        _diag("error: --authentic cannot be combined with --rumble")
        return 2
    if vibration is None:
        vibration = "off" if args.modern is False else DEFAULT_INTENSITY
    qa = _debug_options(args)
    if args.modern is False and qa.any():
        _diag(
            f"error: --authentic cannot be combined with {_debug_flag_names(qa)} "
            "(debug options are never a faithful run)",
        )
        return 2
    unlock_map = getattr(args, "unlock_map", False)
    if args.modern is False and unlock_map:
        _diag(
            "error: --authentic cannot be combined with --unlock-map "
            "(debug options are never a faithful run)",
        )
        return 2
    level_options = _level_options(args)
    new_game = getattr(args, "new_game", False)
    if new_game and unlock_map:
        _diag(
            "error: --new-game cannot be combined with --unlock-map "
            "(an unlocked run never writes the save)",
        )
        return 2
    if unlock_map and level_options:
        _diag(
            f"error: --unlock-map cannot be combined with {' '.join(level_options)} "
            "(a direct level start has no map)",
        )
        return 2
    suffix = title_suffix(qa, ("unlock-map",) if unlock_map else ())
    if new_game and level_options:
        _diag(
            f"error: --new-game cannot be combined with {' '.join(level_options)} "
            "(a direct level start never touches the save)",
        )
        return 2
    requested = Path(args.game_dir).expanduser()
    manifest = check_install(requested)
    if not manifest.ok:
        _diag(manifest.format(), logging.WARNING)
        _diag(f"error: not an unpacked Lomax game directory: {requested}")
        _diag(
            "hint: play expects the retail layout (WORLDS/ with *.WLD, SFX/, "
            "AMBIENT/, JINGLES/, DEMOS/, LOMAX.EXE). A disc image is not an install "
            "(play reads one only for the music).",
            logging.INFO,
        )
        return 2
    print(manifest.format())
    if qa.any():
        _diag(
            f"debug: {' '.join(qa.names())} (QA options, not a faithful run)",
            logging.INFO,
            flush=True,
        )
    if unlock_map:
        _diag(
            "debug: unlock-map (every modelled section is open; the save is not written)",
            logging.INFO,
            flush=True,
        )

    perf_out = getattr(args, "perf_out", None)
    if perf_out is not None:
        perf_out = Path(perf_out).expanduser()
        targets = (perf_out, Path(f"{perf_out}.txt"))
        if any(is_inside_tree(target, manifest.root) for target in targets):
            _diag(
                f"error: --perf-out must not be written inside the game folder "
                f"({manifest.root}); choose a path outside it",
            )
            return 2
        if not perf_out.parent.is_dir() or perf_out.is_dir():
            _diag(f"error: --perf-out cannot write {perf_out}")
            return 2

    playfield = args.playfield
    backdrop: tuple[int, ...] = ()
    modelled_through = getattr(args, "modelled_through", None)
    if modelled_through is not None:
        try:
            parse_modelled_through(modelled_through)
        except ValueError as exc:
            _diag(f"error: --modelled-through {exc}")
            return 2
    table = None if level_options else _map_table(manifest.root)
    if new_game and table is None:
        _diag("error: --new-game needs the level map; the save was not reset")
        return 1
    if unlock_map and table is None:
        _diag("note: --unlock-map ignored (no level map); the save is not used", logging.WARNING)
    world_path = cursor = bonus_table = None
    if bonus is not None:  # BON-B6: a debug start; no map, no cursor, no save
        if modelled_through is not None:
            _diag(
                "note: --modelled-through ignored (a bonus level has no next level)",
                logging.WARNING,
            )
        try:
            bonus_table = _read_exe_table(manifest.root)
            resolved = resolve_level(bonus_table, BONUS_SECTION, bonus - 1)
            world_path = resolve_world(manifest, resolved.world)
        except (ExeLayoutError, OSError) as exc:
            _diag(_SECTION_EXE_ERROR.format(check=_exe_reason(exc)))
            return 2
        except LookupError as exc:  # no section 21 in the table, or no such world
            _diag(f"error: {exc}")
            return 2
        if not _planes_present(world_path, resolved):
            return 2
        print(_section_level_line(resolved))
    elif table is None:
        try:
            cursor, default_start = _play_cursor(manifest, args)
        except _ModelledThroughError as exc:
            _diag(f"error: --modelled-through {exc}")
            return 2
        if modelled_through is not None and cursor is None:
            _diag(
                "note: --modelled-through ignored (no readable section table for this install)",
                logging.WARNING,
            )
        if args.section is not None:
            resolved = _resolve_section_arg(manifest.root, args)
            if resolved is None:
                return 2
            playfield = resolved.playfield
            backdrop = resolved.backdrop
            try:
                world_path = resolve_world(manifest, resolved.world)
            except LookupError as exc:
                _diag(f"error: {exc}")
                return 2
            if not _planes_present(world_path, resolved):
                return 2
            print(_section_level_line(resolved))
        elif default_start is not None:  # S0-02: no level arguments = section 0 sub-level 0
            playfield = default_start.playfield
            backdrop = default_start.backdrop
            world_path = resolve_world(manifest, default_start.world)
            print(_section_level_line(default_start))
        else:
            try:
                world_path = resolve_world(manifest, args.world)
            except LookupError as exc:
                _diag(f"error: {exc}")
                return 2
            print(_world_level_line(manifest.root, world_path.stem, playfield))

    modern = True if args.modern is None else args.modern
    settings = PresentSettings().with_profile(modern)
    view_w = widescreen if widescreen is not None else VIEWPORT_WIDTH
    source_size = (view_w * sprite_scale, VIEWPORT_HEIGHT * sprite_scale)
    surface_size = settings.surface

    if sprite_scale > 1:
        print(f"sprite scale: {sprite_scale} (EPX)")
    if sprite_scale == 4:  # measured gate not met in the sandbox (UPS-3): say so, never silently
        _diag("sprite scale 4 may not reach 60 fps on this machine", logging.WARNING)
    textbox_style = resolve_text_box_style(args.modern, args.textbox)
    log.info(
        "settings: profile=%s scale=%s filter=%s scanlines=%s integer_scale=%s fullscreen=%s "
        "view_w=%d sprite_scale=%d rumble=%s keys=%s textbox=%s skip_entry=%s end_dialog=%s "
        "title=%s unlock_map=%s seconds=%s debug_options=%s",
        "modern" if modern else "authentic",
        getattr(args, "scale", "auto"),
        getattr(args, "filter", None) or "nearest",
        bool(getattr(args, "scanlines", False)),
        integer_scale,
        bool(getattr(args, "fullscreen", False)),
        view_w,
        sprite_scale,
        vibration,
        args.keys,
        textbox_style,
        bool(getattr(args, "skip_entry", False)),
        not getattr(args, "no_end_dialog", False),
        not getattr(args, "no_title", False),
        unlock_map,
        args.seconds,
        " ".join(qa.names()) or "none",
    )
    if log.isEnabledFor(logging.DEBUG):
        log.debug(
            "settings, every argument: %s",
            " ".join(f"{k}={v}" for k, v in sorted(vars(args).items()) if k != "func"),
        )
    print(controls_hint(args.keys))
    if table is not None:
        print("Esc asks before leaving a level or the game; closing the window does not")
    keymap = keymap_for(args.keys)
    wheel_close = PadWheelClose()
    # The per-tick poll result and live state reference, shared between the
    # pre-tick script and the post-tick sink without copying the window's key
    # state or the whole game state every frame.
    poll_cell: dict = {"quit": False, "pressed": frozenset(), "held": frozenset()}
    state_cell: list = [None]
    end_gate = None if getattr(args, "no_end_dialog", False) else EndDialogGate()
    end_cell: list = [None]  # the cached dialog frame (frozen backdrop)
    leave_cell: list = [None]  # MAP-10: what Esc / close do in a level entered from the map
    session_cell: list = [None]  # the map flow's save session
    frame_count = 0
    started: float | None = None
    pacer = _pacer_for(sprite_scale)
    extra_counter = [0]  # UPS-6b: undrawn ticks run (sprite scale 2/4 only)
    catch_up = _catch_up_for(sprite_scale, pacer, keymap, poll_cell, extra_counter)
    last_hud: float | None = None
    hud_frames = 0  # frames already counted by the last HUD interval
    announced: set[str] = set()
    profile = None
    if perf_out is not None:
        profile = ProfileCapture(perf_out, getattr(args, "perf_seconds", 20))
    perf_stats = PerfLog() if log.isEnabledFor(logging.INFO) else None
    perf = None
    show_perf = profile is not None or getattr(args, "perf", False)
    if show_perf or perf_stats is not None:
        emit = (lambda line: print(line, file=sys.stderr, flush=True)) if show_perf else None
        perf = PerfClock(emit, stats=perf_stats)
    debug: InputDebugger | None = None
    inputs = InputCounter() if log.isEnabledFor(logging.DEBUG) else None
    dismissed: list = [False]  # the End-of-demo dialog was answered: that ends the run

    recorder: Recorder | None = None
    if getattr(args, "record_tape", False):
        folder = recordings_dir(game_dirs=(str(manifest.root),))
        if folder is None:
            _diag(
                "error: --record-tape cannot write inside the game folder; set "
                f"{ENV_RECORDINGS} to a folder outside it"
            )
            return 2
        recorder = Recorder(
            folder,
            view_w=view_w,
            sprite_scale=sprite_scale,
            profile="modern" if modern else "authentic",
        )
        print("record-tape: on (one file per level attempt, in the recordings folder)")

    director = None
    rumble: PlayRumble | None = None  # stays None with --rumble off: no vibration call at all

    def keyboard_script(tick: int, state) -> Input:
        held, pressed, quit_ = window.poll_input()
        if inputs is not None:
            inputs.poll(
                getattr(window, "last_key_events", ()), len(getattr(window, "pad_events", ()))
            )
        if director is not None:  # music only: the simulation is not paused
            for focused in getattr(window, "focus_events", ()):
                director.set_focus(focused)
            if SDLK_p in pressed:
                director.toggle_pause()
        if rumble is not None:
            rumble.polled()
        poll_cell["quit"] = quit_
        poll_cell["close"] = getattr(window, "close_requested", False)
        poll_cell["esc"] = getattr(window, "esc_pressed", False)
        poll_cell["pressed"] = pressed
        poll_cell["held"] = held
        state_cell[0] = state
        # Pad A / B close an open wheel.  The dialogs keep the raw ``pressed``; a catch-up
        # tick repeats the filtered ``held``.
        held, pressed = wheel_close.filter(keymap, state, held, pressed)
        poll_cell["held"] = held
        inp = keymap.update(held, pressed)
        if debug is not None:
            debug.before_tick(window.last_key_events, inp, state)
        return inp

    def on_frame(tick_index: int, frame) -> None:
        nonlocal frame_count, started, last_hud, hud_frames
        if debug is not None:
            debug.after_tick(state_cell[0])
        now = time.monotonic()
        if started is None:
            started = now
        if last_hud is None:
            last_hud = now
            hud_frames = frame_count + 1  # the interval starts at this frame
        if perf is not None:
            perf.lap("other")
        # BON-B5a: neither a bonus level nor a Finish that took one says "level complete".
        bonus_step = (state_cell[0] is not None and state_cell[0].in_bonus) or (
            session_cell[0] is not None and session_cell[0].bonus is not None
        )
        if end_gate is not None and state_cell[0] is not None and not bonus_step:
            verdict = end_gate.step(
                state_cell[0].level_over,  # S0-02: the last level; S0-10: or a Finish
                poll_cell["pressed"],
                poll_cell["quit"],
                tick_index,
            )
            if "demo end" not in announced and end_gate.start_tick is not None:
                announced.add("demo end")
                print(f"demo end: level complete at tick {end_gate.start_tick}")
            if verdict == "dismiss":
                dismissed[0] = True
                raise _WindowQuit()
            if verdict == "show":
                if rumble is not None:
                    rumble.set_dialog(True)
                if end_cell[0] is None:
                    end_cell[0] = draw_end_dialog(frame)
                frame = end_cell[0]
        if recorder is not None and recorder.active:
            draw_rec_mark(frame)  # after the tick was recorded: the picture only
        if frame.width != window.source_size[0]:
            window.set_source_size((frame.width, frame.height))
        window.present(frame)
        if poll_cell["quit"]:
            if leave_cell[0] is None:  # a direct level start: Esc and close quit at once
                raise _WindowQuit()
            leave_cell[0](frame)  # the map flow: returns if the level goes on
        frame_count += 1
        live = state_cell[0]
        if live is not None:
            if live.game_over and "game over" not in announced:
                announced.add("game over")
                print(
                    "game over: press Esc to quit" if table is None else "game over: to the map"
                )
            if (
                end_gate is None
                and not bonus_step
                and live.level_over
                and "level complete" not in announced
            ):
                announced.add("level complete")
                print(
                    "level complete: press Esc "
                    + ("to quit" if table is None else "for the map")
                )
        if last_hud is not None and now - last_hud >= _WINDOW_HUD_INTERVAL:
            state = state_cell[0]
            if state is not None:
                frame_k = getattr(frame, "scale", 1)  # the camera works in LOGICAL pixels
                cam_x, cam_y = camera(
                    state.level,
                    state.player,
                    frame.width // frame_k,
                    frame.height // frame_k,
                    state.camera,
                )
                tiles = (
                    state.level.plane.width_cells
                    * state.level.plane.height_cells
                )
                fps = (frame_count - hud_frames) / (now - last_hud)
                collected = sum(b.hit_tick >= 0 for b in state.entities.moneybags)
                total = len(state.entities.moneybags)
                line = _hud_line(
                    fps, state.level.name, tiles, cam_x, cam_y, collected, total
                )
                print(line)
                window.set_title(line + suffix)
            last_hud = now
            hud_frames = frame_count
        # Pace to the engine's fixed 60 Hz so ``--seconds N`` is N real seconds.
        if perf is not None:
            perf.lap("other")
        pacer.wait()
        if perf is not None:
            perf.lap("pace")
            perf.dropped(pacer.take_dropped())
            perf.end_frame()
            if profile is not None:
                profile.poll()
                perf.lap("profile")  # writing the .prof is not a frame cost

    scale_mode = getattr(args, "scale", "auto")
    open_size = surface_size
    if isinstance(scale_mode, int):
        open_size = (source_size[0] * scale_mode, source_size[1] * scale_mode)
    elif scale_mode == "fit":
        try:
            fitted = _scaler_mod.fit_scale(*source_size, *surface_size)
            open_size = (fitted.content_width, fitted.content_height)
        except ValueError:
            pass
    try:
        window = Window(
            source_size,
            open_size,
            resizable=True,
            scale_mode=scale_mode,
            fullscreen=bool(getattr(args, "fullscreen", False)),
            filter_mode=getattr(args, "filter", None) or "nearest",
            scanlines=bool(getattr(args, "scanlines", False)),
            **({"integer_scale": True} if integer_scale else {}),
            **({"title": DEFAULT_TITLE + suffix} if suffix else {}),
        )
    except SDL2MissingError as exc:
        log.error("play exit: reason=SDL2 is missing")
        print(str(exc))
        return 1
    except SDL2Error as exc:
        log.error("play exit: reason=cannot open the window: %s", exc)
        print(f"error: cannot open the window: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "debug_input", False):
        debug = InputDebugger(window.key_name)
        _diag("debug-input: on (stderr)", logging.INFO, flush=True)

    sound, director, close_audio = _open_play_audio(args, manifest.root)
    if getattr(args, "no_music", False):
        music_mode = "off (--no-music)"
    elif director is None:
        music_mode = "off (unavailable)"
    else:
        forced = args.music_track
        music_mode = "disc image" if forced is None else f"disc image, track {forced} forced"
    log.info(
        "audio: sound=%s four_channels=%s music=%s music_volume=%s",
        "off" if sound is None else "on",
        bool(getattr(args, "four_channels", False)),
        music_mode,
        getattr(args, "music_volume", None),
    )
    if vibration != "off":
        rumble = PlayRumble(
            window, vibration, sound=sound, music=director, depth_of=audio._plane_depth
        )
    budget = None if args.seconds is None else args.seconds * 60
    map_frames = 0

    def ticks_left() -> int | None:
        return None if budget is None else budget - map_frames - frame_count - extra_counter[0]

    @contextlib.contextmanager
    def vibrating():
        """Around a level or bonus level: nothing keeps vibrating after it, however it ends."""
        if rumble is None:
            yield sound
            return
        rumble.resume()
        try:
            yield rumble  # the engine's sound sink: rumble first, then the mixer
        finally:
            rumble.stop()

    @contextlib.contextmanager
    def recording():
        """However a level ends (Esc, close, Ctrl-C, an error), its attempt is written."""
        try:
            yield
        finally:
            if recorder is not None:
                recorder.close()

    def run_level(path: Path, plane: int, backdrops: tuple[int, ...], level_cursor, **kwargs):
        window.perf = perf
        with vibrating() as sink, recording():
            return run_slice(
                manifest.root,
                recorder=recorder,
                worlds=(path.stem,),
                world_path=path,
                max_ticks=ticks_left(),
                stop_on_end=False,
                playfield=plane,
                backdrop_planes=backdrops,
                script=keyboard_script,
                on_frame=on_frame,
                entry=True,
                skip_entry=bool(getattr(args, "skip_entry", False)),
                sound=sink,
                music=director,
                perf=perf,
                warm_up=True,
                text_box=resolve_text_box_style(args.modern, args.textbox),
                view_w=view_w,
                debug=qa,
                cursor=level_cursor,
                sprite_scale=sprite_scale,
                catch_up=catch_up,
                **kwargs,
            )

    def run_bonus(sections: SectionTable, sublevel: int, carried, world_of):
        window.perf = perf
        with vibrating() as sink, recording():
            return play_bonus(
                manifest.root,
                sections,
                sublevel,
                carried,
                world_of,
                max_ticks=ticks_left(),
                stop_on_end=False,
                script=keyboard_script,
                on_frame=on_frame,
                skip_entry=bool(getattr(args, "skip_entry", False)),
                sound=sink,
                music=director,
                perf=perf,
                warm_up=True,
                text_box=resolve_text_box_style(args.modern, args.textbox),
                view_w=view_w,
                debug=qa,
                sprite_scale=sprite_scale,
                catch_up=catch_up,
                recorder=recorder,
            )

    def pause_music_keys(pressed: frozenset[int]) -> None:
        if director is not None:  # as in a level: focus and P act on the music only
            for focused in getattr(window, "focus_events", ()):
                director.set_focus(focused)
            if SDLK_p in pressed:
                director.toggle_pause()

    def run_map_and_sections() -> int:
        save_path = default_save_path()
        try:
            assets = load_map_assets(manifest.root, view_w)
            if new_game:
                notice = reset_save(save_path, manifest.root)
                if notice:
                    _diag(f"save: {notice}", logging.WARNING)
                print("new game: the save was reset")
        except SaveError as exc:
            _diag(f"error: {exc}")
            return 1
        session, notice = SaveSession.load(save_path, manifest.root, unlock_map=unlock_map)
        session_cell[0] = session
        if notice:
            _diag(f"save: {notice}", logging.WARNING)

        def map_presented() -> None:
            nonlocal map_frames, started
            if started is None:
                started = time.monotonic()
            map_frames += 1

        # TTL-T4: the title is loaded once; ``hide_continue`` is for the one after --new-game.
        title: dict = {"art": None, "missing": False, "hide_continue": new_game}

        def show_title() -> bool:
            """The title screen; ``False`` leaves the game.  An install without one: the map."""
            if title["missing"]:
                return True
            if title["art"] is None:
                try:
                    scene = load_title_scene(manifest.root)
                    title["art"] = (scene, load_title_art(scene))
                except TitleSceneError as exc:
                    title["missing"] = True
                    _diag(
                        f"note: no title screen ({exc}); opening the map",
                        logging.WARNING,
                        stdout=True,
                    )
                    return True
            scene, art = title["art"]
            window.perf = None
            window.set_title(DEFAULT_TITLE + suffix)
            save_exists = session.data is not None and not title["hide_continue"]
            title["hide_continue"] = False
            print("title: open")
            outcome = run_title(
                _MapWindow(window, ticks_left, map_presented),
                scene,
                save_exists,
                art=art,
                view_w=view_w,
                sprite_scale=sprite_scale,
                pacer=_pacer_for(sprite_scale),
                music=director,
                sound=sound,
            )
            # Without a save there is nothing to erase, and "New game" writes nothing.
            if outcome is TitleOutcome.NEW_GAME and session.data is not None:
                notice = session.new_game()
                if notice:
                    _diag(f"save: {notice}", logging.WARNING)
                print("new game: the save was reset")
            return outcome is not TitleOutcome.QUIT

        def show_map(progress, event) -> int | None:
            window.perf = None
            window.set_title(DEFAULT_TITLE + suffix)
            print(f"map: open, sections 0..{progress.furthest} unlocked")
            result = run_map(
                _MapWindow(window, ticks_left, map_presented),
                assets,
                progress,
                event,
                keys=args.keys,
                sprite_scale=sprite_scale,
                music=director,
            )
            # "esc" is already confirmed (MAP-10): everything but a start leaves the game.
            return result.section if result.kind == "start" else None

        def fresh_run() -> None:
            """Nothing of the last level or of the map's time crosses into the next run."""
            nonlocal end_gate, pacer, catch_up, keymap, last_hud
            end_gate = None
            end_cell[0] = state_cell[0] = last_hud = None
            announced.clear()
            poll_cell.update(quit=False, close=False, pressed=frozenset(), held=frozenset())
            keymap = keymap_for(args.keys)
            pacer = _pacer_for(sprite_scale)
            catch_up = _catch_up_for(sprite_scale, pacer, keymap, poll_cell, extra_counter)

        def ask_to_leave(frame) -> bool:
            """MAP-10's question over ``frame``: ``True`` = leave for the map, ``False`` = play on.

            The close button in it leaves the game (``_WindowQuit``).  No tick runs until it is
            answered: that is the pause.
            """
            nonlocal last_hud
            window.perf = None
            if rumble is not None:
                rumble.stop()
            log.info("pause: leave-the-level question")
            reply = ask(
                _MapWindow(window, ticks_left, map_presented),
                frame,
                RETURN_TO_MAP,
                assets.art,
                pacer,
                on_poll=pause_music_keys,
            )
            if rumble is not None:
                rumble.resume()
            window.perf = perf
            if perf is not None:
                perf.start()  # the pause is not part of a frame
            last_hud = None  # nor of the HUD's fps
            if reply not in (CANCEL, CONFIRM):
                poll_cell["close"] = True
                raise _WindowQuit()
            log.info("resume: %s", "leaving for the map" if reply == CONFIRM else "play on")
            return reply == CONFIRM

        def play_section(section: int) -> SectionResult:
            nonlocal world_path, end_gate
            resolved = resolve_level(table, section, 0)
            world_path = _cursor_world_path(manifest, resolved)
            if not _planes_present(world_path, resolved):
                raise ValueError(f"section {section} cannot be loaded")
            print(_section_level_line(resolved))
            fresh_run()
            end_gate = None if getattr(args, "no_end_dialog", False) else EndDialogGate()
            level_cursor = LevelCursor(
                table, section, 0, lambda r: _cursor_world_path(manifest, r)
            )

            def esc_or_close(frame) -> None:
                """Return to let the level go on; ``_WindowQuit`` leaves it."""
                if poll_cell["close"] or session.result is not SectionResult.QUIT:
                    raise _WindowQuit()  # close, or the section has ended already
                if not poll_cell["esc"]:
                    return  # the repeat of a held Esc
                if ask_to_leave(frame):
                    session.result = SectionResult.LEFT_TO_MAP
                    raise _WindowQuit()

            leave_cell[0] = esc_or_close
            try:
                run_level(
                    world_path,
                    resolved.playfield,
                    resolved.backdrop,
                    level_cursor,
                    save_session=session,
                )
            except _WindowQuit:
                if poll_cell["close"]:  # the close button always leaves the game
                    return SectionResult.QUIT
                # Confirmed Esc, or Esc / the dialog's key after the section ended: the map.
            finally:
                if session.error:
                    _diag(f"save: {session.error}", logging.WARNING)
                if sound is not None:
                    sound.stop_loops()
            return session.result

        bonus_frame: list = [None]  # the last bonus level's final frame, behind the end dialog

        def play_bonus_level(sublevel: int, carried):
            def esc_or_close(frame) -> None:
                """As in a section (Q11): return to play on; ``_WindowQuit`` leaves the bonus."""
                if poll_cell["close"]:
                    raise _WindowQuit()
                live = state_cell[0]
                if not poll_cell["esc"] or live.bonus_end:
                    return  # no new Esc, or the bonus has ended: the run stops by itself
                if live.game_over or ask_to_leave(frame):  # a lost game asks nothing
                    raise _WindowQuit()

            def bonus_world(resolved: ResolvedLevel) -> Path:
                nonlocal world_path
                world_path = _cursor_world_path(manifest, resolved)
                if not _planes_present(world_path, resolved):
                    raise ValueError(f"bonus level {resolved.sublevel} cannot be loaded")
                print(_section_level_line(resolved))
                return world_path

            fresh_run()
            leave_cell[0] = esc_or_close
            try:
                result = run_bonus(table, sublevel, carried, bonus_world)
            except _WindowQuit:
                if poll_cell["close"]:
                    return None
                if state_cell[0].game_over:  # Esc skipped its hold; the game over stands (Q26)
                    return top_up_lives(carried)
                return SectionResult.LEFT_TO_MAP
            finally:
                if sound is not None:
                    sound.stop_loops()
            if result.end is BonusEnd.QUIT:  # --seconds ran out inside
                return None
            bonus_frame[0] = result.frame
            return result.carried

        def show_end() -> bool:
            """The End-of-demo dialog after a bonus at the last section; ``False`` = close."""
            if getattr(args, "no_end_dialog", False):
                return True
            window.perf = None
            screen = _MapWindow(window, ticks_left, map_presented)
            gate = EndDialogGate()
            behind = bonus_frame[0]
            dialog = draw_end_dialog(behind)
            clock = _pacer_for(sprite_scale)
            screen.set_source_size((behind.width, behind.height))
            for tick in itertools.count():
                _held, pressed, quit_ = screen.poll_input()
                if screen.close_requested:  # the close button, or --seconds ran out
                    return False
                pause_music_keys(pressed)
                verdict = gate.step(True, pressed, quit_, tick)
                if verdict == "dismiss":
                    break
                screen.present(dialog if verdict == "show" else behind)
                clock.wait()
            return True

        no_title = unlock_map or getattr(args, "no_title", False)
        try:
            run_map_flow(
                session,
                show_map,
                play_section,
                play_bonus=play_bonus_level,
                show_end=show_end,
                save_failed=lambda error: _diag(f"save: {error}", logging.WARNING),
                show_title=None if no_title else show_title,
            )
        except SaveError as exc:  # "New game" could not reset the save: nothing is overwritten
            _diag(f"error: {exc}")
            return 1
        return 0

    interrupted = False
    try:
        if bonus_table is not None:  # ends with the bonus; what comes out of it is dropped
            run_bonus(bonus_table, bonus - 1, CarriedState(), lambda _resolved: world_path)
        elif table is None:
            run_level(world_path, playfield, backdrop, cursor)
        else:
            code = run_map_and_sections()
            if code:
                log.error("play exit: reason=error: the save could not be used")
                return code
    except _WindowQuit:
        pass
    except KeyboardInterrupt:
        interrupted = True
    except WLDError as exc:
        name = "a world file" if world_path is None else world_path.name
        log.error("play exit: reason=error: cannot read %s: %s", name, exc)
        print(f"error: cannot read {name}: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        log.error("play exit: reason=error: %s", exc)
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        if inputs is not None:
            inputs.flush()
        if profile is not None:
            profile.finish()
        if perf is not None:
            perf.flush()
        if perf_stats is not None:
            perf_stats.finish()
        close_audio()
        window.close()

    left = ticks_left()
    if interrupted:
        reason = "keyboard interrupt"
    elif left is not None and left <= 0:
        reason = "time limit (--seconds)"
    elif dismissed[0]:
        reason = "end-of-demo dialog answered"
    elif poll_cell.get("close") or getattr(window, "close_requested", False):
        reason = "window closed"
    elif table is not None and bonus is None:
        reason = "quit chosen on the title or map"
    elif poll_cell.get("esc") or getattr(window, "esc_pressed", False):
        reason = "Esc"
    elif poll_cell["quit"]:
        reason = "quit requested"
    else:
        reason = "the level ended"
    last = state_cell[0]
    log.info("play exit: reason=%s game_over=%s", reason, bool(last and last.game_over))

    frames = frame_count + map_frames
    if started is not None:
        elapsed = time.monotonic() - started
        mean_fps = frames / elapsed if elapsed > 0 else 0.0
    else:
        elapsed = 0.0
        mean_fps = 0.0
    window_layout = window.layout
    ticks_note = f"; {frames + extra_counter[0]} ticks" if sprite_scale > 1 else ""
    print(
        f"play: {frames} frames in {elapsed:.2f}s (mean fps {mean_fps:.1f}){ticks_note}; "
        f"keyboard input -> source {source_size[0]}x{source_size[1]} -> "
        f"{surface_size[0]}x{surface_size[1]} at {window_layout.scale}x"
    )
    return 0


def _cmd_anim_nmy(args: argparse.Namespace) -> int:
    """Decode the recovered ANIM/NMY framings and report per-world counts."""
    game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir:
        _diag("error: pass a game dir, or set LOMAX_GAME_DIR")
        return 2
    files = find_world_files(game_dir)
    if not files:
        _diag(f"error: no *.WLD found under {game_dir}")
        return 2
    try:
        report = probe_recovered_framings(files)
    except WLDError as exc:
        # Mirror ``slice``/``present`` (84d41b0): a file that is not a world
        # container is a refused input -- one diagnostic line, no traceback.
        # The parse error carries no path, so name the folder, as ``no *.WLD``
        # above does.
        _diag(f"error: cannot read a .WLD under {game_dir}: {exc}")
        return 1
    except (OSError, ValueError) as exc:
        _diag(f"error: {exc}")
        return 1
    print(format_anim_nmy_report(report))
    return 0


def _cmd_gnmy(args: argparse.Namespace) -> int:
    """Decode every ``GNMY`` entry and report the placement correlation."""
    game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir:
        _diag("error: pass a game dir, or set LOMAX_GAME_DIR")
        return 2
    files = find_world_files(game_dir)
    if not files:
        _diag(f"error: no *.WLD found under {game_dir}")
        return 2
    try:
        report = probe_gnmy(files)
    except WLDError as exc:
        _diag(f"error: cannot read a .WLD under {game_dir}: {exc}")
        return 1
    except (OSError, ValueError) as exc:
        _diag(f"error: {exc}")
        return 1
    print(format_gnmy_report(report))
    return 0


def _cmd_anim_clip(args: argparse.Namespace) -> int:
    """Render one ``NMY`` animation clip to PNGs, a strip and a GIF.

    Read-only on the install: the only writes are the frame PNGs, the preview
    strip and the GIF, all into ``--out``, refused when it would land inside the
    game folder (:func:`lomax_modern.art.refuse_into_game_folder`).

    Each output frame is a *composited stride pose* — every sprite layer of one
    ``step`` painted at its recorded ``(dx, dy)`` offset (y down) — not a single
    keyframe layer, so the strip/GIF show a whole character walking.
    """
    game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir:
        _diag("error: pass a game dir, or set LOMAX_GAME_DIR")
        return 2
    world_path: Path | None = None
    for candidate in find_world_files(game_dir):
        if candidate.stem.casefold() == args.world.casefold():
            world_path = candidate
            break
    if world_path is None:
        _diag(f"error: no {args.world}.WLD under {game_dir}")
        return 2
    out_dir = Path(args.out).expanduser()
    try:
        refuse_into_game_folder(out_dir)
    except ArtError as exc:
        _diag(f"error: {exc}")
        return 2
    try:
        world = parse_file(world_path)
    except WLDError as exc:
        _diag(f"error: cannot read {world_path.name}: {exc}")
        return 1
    anim = anim_clip.find_animation(
        world, record_name=args.record, clip_tag=args.name
    )
    if anim is None:
        _diag(f"error: no animation {args.record}.{args.name} in {world_path.name}")
        return 1
    keyframes = anim_clip.resolve_clip(
        world, record_name=args.record, clip_tag=args.name
    )
    poses = anim_clip.resolve_poses(
        world, record_name=args.record, clip_tag=args.name
    )
    if not poses:
        _diag(f"error: {args.record}.{args.name} has no compositable poses")
        return 1
    head = next((c for c in world.chunks if c.tag == "HEAD"), None)
    if head is None:
        _diag(f"error: {world_path.name} has no HEAD chunk (no palette)")
        return 1
    palette = head_palette(head, SPRITE_PALETTE_SLOT)
    try:
        width, height, rgba_frames = anim_clip.pose_rgba_frames(poses, palette)
        strip = anim_clip.pose_strip(poses, palette)
    except ArtError as exc:
        _diag(f"error: {exc}")
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{args.record}_{args.name}".lower()
    for n, rgba in enumerate(rgba_frames):
        png.write(out_dir / f"frame_{n:04d}.png", width, height, rgba)
    strip.write(out_dir / f"{stem}_strip.png")
    try:
        gif.write(
            out_dir / f"{stem}.gif", width, height, rgba_frames, fps=args.fps
        )
    except (gif.GIFError, OSError) as exc:
        _diag(f"error: cannot write GIF: {exc}")
        return 1

    unresolved = sorted({f.sprite_index for f in keyframes if not f.resolved})
    body = anim_clip.body_anchor(
        anim_clip.resolve_body_poses(
            world, record_name=args.record, clip_tag=args.name
        )
    )
    if body is None:
        anchor_line = "anchor: none (clip has no whole-body pose)"
    else:
        anchor_line = (
            f"anchor: body top row dy {body.top_min}..{body.top_max} "
            f"(offset-placed spread {body.offset_spread} px); bottom-pinned top "
            f"spread {body.bottom_pinned_spread} px; body bottom row "
            f"{body.bottom_min}..{body.bottom_max} -- placement [V] "
            f"docs/file-formats.md 2.6.2 c"
        )
    lines = [
        f"world: {world_path.name}",
        f"clip: {args.record}.{args.name} ({len(keyframes)} keyframes -> "
        f"{len(poses)} composited poses)",
        anchor_line,
        f"poses: {len(poses)} frames, each a base sprite (the whole character) "
        f"and its smaller overlay at (dx, dy), y down, painted last keyframe first",
    ]
    if unresolved:
        lines.append(
            f"unresolved sprites (not in this world's ANIM bank): {unresolved} "
            f"-- the contact pose; those keyframes are dropped, not half-drawn"
        )
    lines.append(
        f"frames: {len(rgba_frames)} PNGs in {out_dir} (frame_0000.png .. "
        f"frame_{len(rgba_frames) - 1:04d}.png, {width}x{height})"
    )
    lines.append(f"strip: {stem}_strip.png")
    lines.append(f"gif: {stem}.gif ({args.fps} fps)")
    lines.append(
        "alignment: top-left = origin + (dx, dy), y down, mirrored about the "
        "origin column for facing -x; each pose composites its layers there "
        "-- docs/file-formats.md 2.6.2 c [V]"
    )
    print("\n".join(lines))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lomax-modern",
        description=(
            "Research toolkit for The Adventures of Lomax (Psygnosis, 1996/97 PC). "
            "Read-only: it never modifies game files."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="inventory a game folder (read-only)")
    p_doc.add_argument("game_dir", help="folder containing LOMAX.EXE")
    p_doc.set_defaults(func=_cmd_doctor)

    p_scan = sub.add_parser("wldscan", help="list chunk tags and offsets of a .WLD file")
    p_scan.add_argument("wld_file", help="path to a WORLDS/*.WLD file")
    p_scan.set_defaults(func=_cmd_wldscan)

    p_meas = sub.add_parser(
        "measure",
        help="measure an install: chunk sequence, plane widths, audio formats (read-only)",
    )
    p_meas.add_argument("game_dir", help="folder containing LOMAX.EXE")
    p_meas.add_argument(
        "--json",
        metavar="PATH",
        help="also write the raw report here (outside the game folder)",
    )
    p_meas.add_argument("--quiet", action="store_true", help="print JSON instead of the digest")
    p_meas.set_defaults(func=_cmd_measure)

    p_exp = sub.add_parser(
        "export",
        help="decode CELL/TTAB/MAP of one .WLD into PNG sheets (read-only on the source)",
    )
    p_exp.add_argument("wld_file", help="path to a WORLDS/*.WLD file")
    p_exp.add_argument("--out", required=True, help="directory for the PNG sheets")
    p_exp.add_argument(
        "--palette",
        type=int,
        default=1,
        metavar="SLOT",
        help="HEAD palette slot 0-9 (default 1; which slot the art uses is Q8)",
    )
    p_exp.add_argument(
        "--tile-layout",
        choices=("strip", "2x2"),
        default="strip",
        help="tile sheet: four cells in stored order (default) or 2x2 (column-major, verified)",
    )
    p_exp.add_argument("--cell-columns", type=int, default=32, help="cells per sheet row")
    p_exp.add_argument("--tile-columns", type=int, default=16, help="records per sheet row")
    p_exp.add_argument("--scale", type=int, default=2, help="integer upscale factor")
    p_exp.add_argument(
        "--map-field",
        choices=("collision", "word-hi", "word-lo"),
        default="collision",
        help="which raw MAP byte the map sheet shows as greyscale",
    )
    p_exp.set_defaults(func=_cmd_export)

    p_wld = sub.add_parser("wld", help="read and re-emit .WLD world containers (read-only)")
    wld_sub = p_wld.add_subparsers(dest="wld_command", required=True)

    p_rt = wld_sub.add_parser(
        "roundtrip",
        help="parse and re-serialise world files, reporting byte-identical round trips",
    )
    p_rt.add_argument(
        "wld_file",
        nargs="?",
        default=None,
        help="single .WLD file (default: every WORLDS/*.WLD under LOMAX_GAME_DIR)",
    )
    p_rt.add_argument(
        "--game-dir",
        default=None,
        help="folder containing WORLDS/*.WLD (default: $LOMAX_GAME_DIR)",
    )
    p_rt.add_argument(
        "--check",
        action="store_true",
        help="exit 1 if any file does not round-trip byte-exactly",
    )
    p_rt.set_defaults(func=_cmd_wld_roundtrip)

    p_slice = sub.add_parser(
        "slice",
        help="run the headless vertical slice of the first world (read-only)",
    )
    p_slice.add_argument(
        "game_dir",
        nargs="?",
        default=None,
        help="folder containing WORLDS/*.WLD (default: $LOMAX_GAME_DIR)",
    )
    p_slice.add_argument(
        "--world",
        action=_Given,
        default="VILLAGE",
        help="world file stem to play (default: VILLAGE)",
    )
    _add_section_args(p_slice)
    p_slice.add_argument(
        "--ticks",
        type=int,
        default=None,
        help="maximum ticks to run (default: 300 = 5 s at 60 Hz, or the length of "
        "--input; --frames wins)",
    )
    p_slice.add_argument(
        "--input",
        metavar="FILE",
        default=None,
        help=(
            "replay an input script (as written by `solve --out`): a JSON list, element "
            "i = the list of key names held on tick i (left, right, jump, down, throw, up, run, spare, select, weapon); "
            "after the list ends no input is held.  Runs until the script ends or the "
            "level completes, and stops with `result: life lost at tick N: henchlemming "
            "i` when a Henchlemming costs a life (default: the built-in walk-and-jump)"
        ),
    )
    p_slice.add_argument(
        "--playfield",
        action=_Given,
        type=int,
        default=0,
        help="plane index used as the playable grid (default: 0)",
    )
    slice_capture = p_slice.add_mutually_exclusive_group()
    slice_capture.add_argument(
        "--frame",
        metavar="PATH",
        help="also write the final frame as PNG here (outside the game folder)",
    )
    slice_capture.add_argument(
        "--frames",
        type=_positive_int,
        metavar="N",
        default=None,
        help="write one PNG per 60 Hz tick for N ticks (needs --out)",
    )
    p_slice.add_argument(
        "--out",
        metavar="DIR",
        default=None,
        help="directory for the --frames sequence (frame_0000.png ...; "
        "created if absent, refused inside the game folder)",
    )
    p_slice.add_argument(
        "--helmet",
        action="store_true",
        help="give the hero the helmet at the start (QA hook until FL15d's Pots)",
    )
    p_slice.add_argument(
        "--spare",
        action="store_true",
        help="give the hero a spare helmet at the start (QA hook for the `spare` key, FL79)",
    )
    _add_debug_args(p_slice)
    p_slice.add_argument(
        "--skip-entry",
        action="store_true",
        help="start at the first controlled tick instead of running the level entry "
        "(trapdoor hold + drop, ~260 ticks, file-formats §2.20); a witness replays unchanged",
    )
    _add_textbox_arg(p_slice, "shadow")
    p_slice.set_defaults(func=_cmd_slice)

    p_solve = sub.add_parser(
        "solve",
        help="search the engine for an input witness from Start to Exit (read-only)",
    )
    p_solve.add_argument(
        "game_dir",
        nargs="?",
        default=None,
        help="folder containing WORLDS/*.WLD (default: $LOMAX_GAME_DIR)",
    )
    p_solve.add_argument(
        "--world", action=_Given, default="VILLAGE", help="world file stem (default: VILLAGE)"
    )
    _add_section_args(p_solve)
    p_solve.add_argument(
        "--playfield",
        action=_Given,
        type=int,
        default=0,
        help="plane index used as the playable grid (default: 0)",
    )
    p_solve.add_argument(
        "--out",
        metavar="FILE",
        required=True,
        help="where to write the witness ({\"mode\": ..., \"ticks\": a JSON list of key-name "
        "lists, one per tick}, read by `slice --input`); refused inside the game folder or "
        "the repository",
    )
    p_solve.add_argument(
        "--skip-entry",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="search from the first controlled tick (default); --no-skip-entry runs the "
        "level entry and prefixes the witness with its idle ticks",
    )
    p_solve.add_argument(
        "--enemies",
        choices=("on", "off"),
        default="on",
        help="search with the Henchlemmings (on, default) or without them (off: a "
        "fallback route that a replay with enemies may fail on)",
    )
    p_solve.add_argument(
        "--node-limit",
        type=_positive_int,
        default=200_000,
        metavar="N",
        help="maximum search nodes expanded (default: 200000)",
    )
    p_solve.add_argument(
        "--time-limit",
        type=float,
        default=300.0,
        metavar="SECONDS",
        help="wall-clock limit of the search (default: 300)",
    )
    p_solve.add_argument(
        "--collect",
        action="store_true",
        help="require the engine's coin counter to reach --coins before the Exit counts "
        "(default: off, Start -> Exit)",
    )
    p_solve.add_argument(
        "--coins",
        type=_positive_int,
        default=5,
        metavar="N",
        help="coin goal of --collect: counter + 100 per life gained (default: 5, the Pots at "
        "(1238, 464)); accepted always, ignored unless --collect",
    )
    p_solve.add_argument(
        "--prefix",
        metavar="FILE",
        default=None,
        help="a scripted input segment (same format) played first; the search starts after "
        "it and the witness includes it",
    )
    p_solve.set_defaults(func=_cmd_solve)

    p_gif = sub.add_parser(
        "gif",
        help="encode a directory of frame PNGs as one looping animated GIF89a",
    )
    p_gif.add_argument(
        "frame_dir",
        help="directory of *.png frames, as written by slice/present --frames",
    )
    p_gif.add_argument(
        "--out",
        required=True,
        metavar="PATH",
        help="GIF file to write (outside the game folder)",
    )
    p_gif.add_argument(
        "--fps",
        type=_positive_int,
        default=gif.DEFAULT_FPS,
        metavar="N",
        help=(
            "playback rate in frames per second (default: "
            f"{gif.DEFAULT_FPS}); the delay is written in centiseconds, minimum 1"
        ),
    )
    p_gif.add_argument(
        "--max-frames",
        type=_non_negative_int,
        default=0,
        metavar="N",
        help=(
            "keep at most N frames, sampled evenly (default: 0 = every frame); "
            "sampling by k and playing at 60/k fps keeps the capture's real speed"
        ),
    )
    p_gif.set_defaults(func=_cmd_gif)

    p_probe = sub.add_parser(
        "probe-anim-nmy",
        help=(
            "structural probe for ANIM/NMY/GNMY chunks: offsets, token streams "
            "and record hypotheses scored by coverage (report, not parse)"
        ),
    )
    p_probe.add_argument("game_dir", help="folder containing LOMAX.EXE")
    p_probe.add_argument(
        "--json",
        metavar="PATH",
        help="also write the raw report here (outside the game folder)",
    )
    p_probe.add_argument("--quiet", action="store_true", help="print JSON instead of the digest")
    p_probe.set_defaults(func=_cmd_probe_anim_nmy)

    p_tiles = sub.add_parser(
        "probe-tiles",
        help=(
            "validate the recovered MAP/TTAB/CELL tile pipeline and report counts "
            "(read-only; closes Q20/Q21/Q22, leaves Q33 open)"
        ),
    )
    p_tiles.add_argument("game_dir", help="folder containing LOMAX.EXE")
    p_tiles.add_argument("--json", metavar="PATH", help="also write the raw report here")
    p_tiles.add_argument("--quiet", action="store_true", help="print JSON instead of the digest")
    p_tiles.set_defaults(func=_cmd_probe_tiles)

    p_pres = sub.add_parser(
        "present",
        help="present the engine frame at an integer scale (modern defaults, config file)",
    )
    p_pres.add_argument(
        "game_dir", help="unpacked game folder in the retail layout (no ISO)"
    )
    p_pres.add_argument(
        "--config",
        metavar="PATH",
        default=None,
        help="config file (default: platform config dir; written on first run)",
    )
    p_pres.add_argument(
        "--world",
        metavar="NAME",
        default=None,
        help="world stem to play (default: the first *.WLD in WORLDS/)",
    )
    p_pres.add_argument(
        "--ticks",
        type=_non_negative_int,
        default=300,
        help="maximum engine ticks to run (default: 300 = 5 s at 60 Hz; "
        "--frames wins)",
    )
    p_pres.add_argument(
        "--playfield",
        type=_non_negative_int,
        default=0,
        help="plane index used as the playable grid (default: 0)",
    )
    profile = p_pres.add_mutually_exclusive_group()
    profile.add_argument(
        "--modern",
        dest="modern",
        action="store_const",
        const=True,
        help="modern profile: widescreen surface + epx-aa filter (the default)",
    )
    profile.add_argument(
        "--authentic",
        dest="modern",
        action="store_const",
        const=False,
        help="authentic profile: native 320x240 + nearest filter",
    )
    p_pres.add_argument(
        "--filter",
        choices=tuple(item.value for item in Filter),
        default=None,
        help="filter override for this run (runtime switch)",
    )
    p_pres.add_argument(
        "--surface",
        type=_parse_surface,
        default=None,
        metavar="WxH",
        help="presentation surface override (default: from the config)",
    )
    p_pres.add_argument(
        "--scale",
        type=_parse_scale,
        default=None,
        metavar="N|auto",
        help="integer scale override, or 'auto' for the largest fit",
    )
    p_pres.add_argument(
        "--save",
        action="store_true",
        help="persist the effective settings to the config file",
    )
    present_capture = p_pres.add_mutually_exclusive_group()
    present_capture.add_argument(
        "--frame",
        metavar="PATH",
        help="also write the presented surface as PNG (outside the game folder)",
    )
    present_capture.add_argument(
        "--frames",
        type=_positive_int,
        metavar="N",
        default=None,
        help="write one presented PNG per 60 Hz tick for N ticks (needs --out)",
    )
    p_pres.add_argument(
        "--out",
        metavar="DIR",
        default=None,
        help="directory for the --frames sequence (frame_0000.png ...; "
        "created if absent, refused inside the game folder)",
    )
    _add_textbox_arg(p_pres, "shadow; original when authentic")
    p_pres.set_defaults(func=_cmd_present)

    p_win = sub.add_parser(
        "window",
        help="run the engine slice in a live SDL2 window (letterboxed, HUD; read-only)",
    )
    p_win.add_argument(
        "game_dir", help="unpacked game folder in the retail layout (no ISO)"
    )
    p_win.add_argument(
        "--world",
        metavar="NAME",
        default="VILLAGE",
        help="world stem to play (default: VILLAGE)",
    )
    p_win.add_argument(
        "--seconds",
        type=_positive_int,
        default=60,
        metavar="N",
        help="wall-clock seconds to run (default: 60 = 3600 ticks at 60 Hz)",
    )
    p_win.add_argument(
        "--playfield",
        type=_non_negative_int,
        default=0,
        help="plane index used as the playable grid (default: 0)",
    )
    win_profile = p_win.add_mutually_exclusive_group()
    win_profile.add_argument(
        "--modern",
        dest="modern",
        action="store_const",
        const=True,
        help="modern profile: 1920x1080 surface, integer 4x scale (default)",
    )
    win_profile.add_argument(
        "--authentic",
        dest="modern",
        action="store_const",
        const=False,
        help="authentic profile: native 320x240 at 1x",
    )
    _add_textbox_arg(p_win, "shadow; original when authentic")
    p_win.set_defaults(func=_cmd_window)

    p_self = sub.add_parser(
        "window-selftest",
        help="open SDL2 windows and present synthetic frames (no game data; for CI)",
    )
    p_self.set_defaults(func=_cmd_window_selftest)

    p_play = sub.add_parser(
        "play",
        help="play the game: the title, the level map, then the chosen section (SDL2 window)",
        description=(
            "A title screen comes first (Continue, New game, Quit; --no-title skips it). "
            "Opens the level map: LEFT/RIGHT choose a section, Enter or Space starts it, Esc "
            "quits after a confirmation (in a level it returns to the map after one; closing the "
            "window quits at once).  A finished section is saved automatically in your per-user "
            "data folder (never in the game folder) and leads back to the map.  "
            "Debug override: --bonus, --section, --sublevel, --modelled-through, --skip-entry, "
            "--world, --playfield or any --debug-* option starts a level directly, without "
            "the title or the map; such a run never reads or writes the save.  --unlock-map "
            "(debug) skips the title, keeps "
            "the map with every modelled section open and never writes the save; the --debug-* "
            "options then apply inside its levels."
        ),
    )
    p_play.add_argument(
        "--record-tape",
        action="store_true",
        help=(
            "record each level attempt (the keys held per tick, never game data) into the "
            f"per-user recordings folder, or {ENV_RECORDINGS}; see docs/recordings.md"
        ),
    )
    p_play.add_argument(
        "game_dir", help="unpacked game folder in the retail layout (no ISO)"
    )
    p_play.add_argument(
        "--world",
        metavar="NAME",
        action=_Given,
        default="VILLAGE",
        help="world stem to play (default: VILLAGE)",
    )
    p_play.add_argument(
        "--seconds",
        type=_positive_int,
        default=None,
        metavar="N",
        help=(
            "optional cap: stop after N wall-clock seconds (N*60 ticks at 60 Hz); "
            "default: run until the window is closed or Esc is pressed "
            "(the cap is for headless/fps measurement)"
        ),
    )
    p_play.add_argument(
        "--playfield",
        type=_non_negative_int,
        action=_Given,
        default=0,
        help="plane index used as the playable grid (default: 0)",
    )
    _add_section_args(p_play)
    p_play.add_argument(
        "--bonus",
        type=int,
        choices=range(1, BONUS_LEVELS + 1),
        default=None,
        metavar="N",
        help=(
            f"debug: play bonus level N (1-{BONUS_LEVELS}) alone with a new game's equipment; "
            "the run ends with it (not with --section, --sublevel, --world or --playfield)"
        ),
    )
    p_play.add_argument(
        "--new-game",
        action="store_true",
        help=(
            "reset the save to a new game before the title opens, without Continue (no "
            "confirmation; not with the debug override)"
        ),
    )
    p_play.add_argument(
        "--no-title",
        action="store_true",
        help="skip the title screen and open the level map at once",
    )
    p_play.add_argument(
        "--unlock-map",
        action="store_true",
        help=(
            "debug: every modelled section is selectable on the map; the save is read for the "
            "carried equipment (none: a new game's) but never written, so no progress is kept "
            "(not with --authentic, --new-game or a direct level start)"
        ),
    )
    p_play.add_argument(
        "--modelled-through",
        metavar="S.M",
        default=None,
        help=(
            "the last level the session carries through before the End-of-demo dialog: since "
            "LV-32 the default is 5.1 (the Airship's defeat ends it) and the only value accepted"
        ),
    )
    play_profile = p_play.add_mutually_exclusive_group()
    play_profile.add_argument(
        "--modern",
        dest="modern",
        action="store_const",
        const=True,
        help="modern profile: 1920x1080 surface, integer 4x scale (default)",
    )
    play_profile.add_argument(
        "--authentic",
        dest="modern",
        action="store_const",
        const=False,
        help="authentic profile: native 320x240 at 1x",
    )
    p_play.add_argument(
        "--scale",
        type=_parse_play_scale,
        default="auto",
        metavar="auto|N|fit",
        help=(
            "window size / integer scale: auto (profile surface, re-fit on resize), "
            "N (open at N x source; a cap when resizing), fit (open at the integer-fit "
            "content size, no bars). The window is resizable (default: auto)"
        ),
    )
    p_play.add_argument(
        "--fullscreen",
        action="store_true",
        help=(
            "start in desktop fullscreen, the picture as large as the screen allows; "
            "F11 toggles"
        ),
    )
    p_play.add_argument(
        "--integer-scale",
        action="store_true",
        help=(
            "in fullscreen, keep the largest whole-number scale (black border) instead "
            "of filling the screen; not with --filter sharp"
        ),
    )
    p_play.add_argument(
        "--filter",
        choices=("nearest", "sharp"),
        default=None,
        help=(
            "window scaling filter: nearest (default) or sharp (sharp-bilinear: smooths "
            "non-integer window fits and keeps the dither; not with --authentic). "
            "epx-aa stays present-only"
        ),
    )
    p_play.add_argument(
        "--sprite-scale",
        choices=("none", "2", "4"),
        default="none",
        metavar="{none,2,4}",
        help=(
            "compose the frame at 2x or 4x the resolution, art smoothed with EPX; "
            "4 applies EPX twice (1280x960 for a 320x240 view); "
            "not with --authentic (default: none)"
        ),
    )
    p_play.add_argument(
        "--scanlines",
        action="store_true",
        help=(
            "darken one output row per source row; integer window scale of 3x or more "
            "only (refused with a note otherwise); off by default; not with --authentic"
        ),
    )
    p_play.add_argument(
        "--widescreen",
        nargs="?",
        const=parse_widescreen("16:9"),
        default=None,
        type=parse_widescreen,
        metavar="16:9|16:10|N",
        help=(
            "widen the view: 16:9 (426 px, default when bare), 16:10 (384) or a width "
            "320..512 in steps of 16. A wider window pillarboxes, it never shows more "
            "world; off by default; not with --authentic"
        ),
    )
    p_play.add_argument(
        "--rumble",
        choices=tuple(INTENSITY),
        default=None,
        help=(
            "controller vibration strength (default: medium); a controller that reports no "
            "vibration plays without it; --authentic has it off"
        ),
    )
    p_play.add_argument(
        "--keys",
        choices=("default", "original"),
        default="default",
        help=(
            "key layout: default (arrows/AD, Space jump) or original (arrows, W jump). "
            "E throws in both; the throw needs a worn helmet (from a Pots pot)"
        ),
    )
    p_play.add_argument(
        "--perf",
        action="store_true",
        help=(
            "once per second print mean ms per frame to stderr: tick, draw, present "
            "(convert, upload, flip; SDL scales inside flip, so scale reads 'sdl'), "
            "audio, other, frame (their sum), pace (the sleep, not in frame), p99, max"
        ),
    )
    p_play.add_argument(
        "--perf-out",
        metavar="FILE",
        help=(
            "also write a cProfile .prof to FILE and its top 40 to FILE.txt (implies "
            "--perf; refused inside the game folder)"
        ),
    )
    p_play.add_argument(
        "--perf-seconds",
        type=_positive_int,
        default=20,
        metavar="N",
        help="seconds profiled by --perf-out after the first frame (default: 20)",
    )
    p_play.add_argument(
        "--debug-input",
        action="store_true",
        help="print key events, input changes and throw results to stderr",
    )
    p_play.add_argument(
        "--skip-entry",
        action="store_true",
        help="QA: skip the level entry (trapdoor hold + drop, fade, banner) and start in control",
    )
    p_play.add_argument(
        "--no-sound",
        action="store_true",
        help=(
            "play silently (default: sound effects from the install's SFX/*.WAV through "
            "SDL2_mixer, read-only; missing library or device = one line, then silent)"
        ),
    )
    p_play.add_argument(
        "--no-end-dialog",
        action="store_true",
        help=(
            "do not show the end-of-demo dialog when the level is complete "
            "(keep running until Esc)"
        ),
    )
    p_play.add_argument(
        "--4channels",
        dest="four_channels",
        action="store_true",
        help=(
            "mix at most 4 voices instead of 8 (the original's 4Channels option). "
            "[H]: voices beyond the limit play muted; the pan law (linear) and the "
            "volume curve (linear 0..255 -> 0..128)"
        ),
    )
    play_music = p_play.add_mutually_exclusive_group()
    play_music.add_argument(
        "--music-track",
        type=_positive_int,
        metavar="N",
        help=(
            "loop CD-audio track N from your own disc image (cue/bin, read-only); "
            "default: each level's own track (its Music placement) when a disc image "
            "is found"
        ),
    )
    play_music.add_argument(
        "--no-music", action="store_true", help="no music and no disc-image lookup"
    )
    p_play.add_argument(
        "--cd-image",
        metavar="PATH",
        help=(
            "the disc image's .cue (default: $LOMAX_CD_IMAGE, then "
            "*.cue in the game folder, its parent or a sibling 'Game files')"
        ),
    )
    p_play.add_argument(
        "--music-volume",
        type=_mixer_volume,
        default=128,
        metavar="0..128",
        help="music volume (default: 128)",
    )
    _add_textbox_arg(p_play, "shadow; original when authentic")
    _add_debug_args(p_play)
    p_play.set_defaults(func=_cmd_play)

    p_cd = sub.add_parser(
        "cdinfo",
        help="list the tracks of your own cue/bin disc image (reads no audio; read-only)",
    )
    p_cd.add_argument(
        "game_dir",
        nargs="?",
        default=None,
        help="game folder to search for a .cue (also its parent and sibling 'Game files')",
    )
    p_cd.add_argument(
        "--cd-image",
        metavar="PATH",
        help="the .cue file (default: $LOMAX_CD_IMAGE, then a search from game_dir)",
    )
    p_cd.add_argument(
        "--levels",
        action="store_true",
        help="print each sub-level's music track from the game's WLDs (no disc needed)",
    )
    p_cd.add_argument(
        "--game-dir",
        dest="game_dir_option",
        metavar="PATH",
        help="game folder for --levels (default: game_dir, then $LOMAX_GAME_DIR)",
    )
    p_cd.set_defaults(func=_cmd_cdinfo)

    p_anm = sub.add_parser(
        "anim-nmy",
        help="decode the recovered ANIM/NMY framings and report counts (read-only)",
    )
    p_anm.add_argument(
        "game_dir",
        nargs="?",
        default=None,
        help="folder containing WORLDS/*.WLD (default: $LOMAX_GAME_DIR)",
    )
    p_anm.set_defaults(func=_cmd_anim_nmy)

    p_gnmy = sub.add_parser(
        "gnmy",
        help="decode the recovered GNMY entry layout and report the placement "
        "correlation (read-only)",
    )
    p_gnmy.add_argument(
        "game_dir",
        nargs="?",
        default=None,
        help="folder containing WORLDS/*.WLD (default: $LOMAX_GAME_DIR)",
    )
    p_gnmy.set_defaults(func=_cmd_gnmy)

    p_clip = sub.add_parser(
        "anim-clip",
        help="render one NMY animation clip (e.g. Hero.WALK) to PNGs + strip + GIF",
    )
    p_clip.add_argument(
        "game_dir",
        nargs="?",
        default=None,
        help="folder containing WORLDS/*.WLD (default: $LOMAX_GAME_DIR)",
    )
    p_clip.add_argument(
        "--world",
        default="MAIN",
        metavar="NAME",
        help="world file stem that holds the animation (default: MAIN)",
    )
    p_clip.add_argument(
        "--record",
        default="Hero",
        metavar="NAME",
        help="NMY record name (default: Hero, the player)",
    )
    p_clip.add_argument(
        "--name",
        default="WALK",
        metavar="TAG",
        help="animation tag, forward ASCII (default: WALK)",
    )
    p_clip.add_argument(
        "--out",
        required=True,
        metavar="DIR",
        help="directory for the frames, strip and GIF (outside the game folder)",
    )
    p_clip.add_argument(
        "--fps",
        type=_positive_int,
        default=gif.DEFAULT_FPS,
        metavar="N",
        help="GIF playback rate in frames per second (default: %(default)s)",
    )
    p_clip.set_defaults(func=_cmd_anim_clip)

    p_replay = sub.add_parser(
        "replay", help="play a DEMOS recording through the engine and print integers (read-only)"
    )
    replay.add_arguments(p_replay)
    p_replay.set_defaults(func=replay.run)

    # hotspot: cli.py — launcher subcommand and no-arg dispatch
    p_launch = sub.add_parser(
        "launcher", help="open the GUI launcher, or print its report (--report)"
    )
    launcher.add_arguments(p_launch)
    p_launch.set_defaults(func=launcher.run)

    p_verify = sub.add_parser(
        "verify-recordings",
        help="replay recordings headless and report pass or the first differing tick",
    )
    p_verify.add_argument("paths", nargs="*", metavar="FILE", help="recording files")
    p_verify.add_argument("--game-dir", required=True, metavar="DIR", help="Lomax folder")
    p_verify.add_argument("--list", metavar="FILE", help="also the files named in FILE, one a line")
    p_verify.add_argument("--out", metavar="FILE", help="also write the result lines to FILE")
    p_verify.set_defaults(func=_cmd_verify_recordings)

    _add_log_args(sub)
    return parser


def _cmd_verify_recordings(args: argparse.Namespace) -> int:
    """E2E-2: replay recordings headless; one JSON line per file.  Exit 0 all pass, 1 not."""
    paths = list(args.paths)
    if args.list:
        paths += Path(args.list).read_text(encoding="utf-8").splitlines()
    out = None if args.out is None else Path(args.out)
    if out is not None and in_game_folder(out, (args.game_dir,)):
        _diag("error: --out must not be written inside the game folder")
        return 2
    code = 0
    stream = None if out is None else out.open("w", encoding="utf-8")
    try:
        for result in verify_files(paths, args.game_dir):
            line = json.dumps(result)
            print(line, flush=True)
            if stream is not None:  # a windowed exe may have no stdout
                stream.write(line + "\n")
                stream.flush()
            code = code if result["passed"] else 1
    finally:
        if stream is not None:
            stream.close()
    return code


def _add_log_args(sub: argparse._SubParsersAction) -> None:
    """``--log-level`` / ``--no-log`` on every subcommand, nested ones included."""
    for parser in sub.choices.values():
        # SUPPRESS: a nested subcommand's default must not undo its parent's value
        parser.add_argument(
            "--log-level",
            choices=sorted(runlog.LEVELS),
            default=argparse.SUPPRESS,
            help="detail of the run log (default: LOMAX_LOG_LEVEL, else info)",
        )
        parser.add_argument(
            "--no-log",
            action="store_true",
            default=argparse.SUPPRESS,
            help="do not write a run log",
        )
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                _add_log_args(action)


def main(argv: list[str] | None = None) -> int:
    ensure_std_streams()
    argv = sys.argv[1:] if argv is None else list(argv)
    # hotspot: cli.py — launcher subcommand and no-arg dispatch
    if not argv and (getattr(sys, "frozen", False) or launcher.gui_available()):
        return runlog.run(lambda: launcher.main([]), argv, config_path=default_config_path())
    parser = build_parser()
    args = parser.parse_args(argv)
    return runlog.run(
        lambda: int(args.func(args)),
        argv,
        level=getattr(args, "log_level", None),
        enabled=not getattr(args, "no_log", False),
        config_path=getattr(args, "config", None) or default_config_path(),
        game_dirs=(getattr(args, "game_dir", None), getattr(args, "game_dir_option", None)),
    )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
