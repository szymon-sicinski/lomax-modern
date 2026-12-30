"""The real launcher window on small screens: the button bar is always reachable.

Needs tkinter and a display (Windows has one; on Linux use ``xvfb-run``).  With
``LOMAX_REQUIRE_TK=1`` a machine without them fails instead of skipping (CI bundle job).
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

from lomax_modern import cli
from tests.unit.test_launcher_core import _install
from tests.unit.test_launcher_recordings import _table
from tests.unit.test_solve import EXIT_ENTRY, START_ENTRY, _level

REQUIRED = os.environ.get("LOMAX_REQUIRE_TK") == "1"

# `tk scaling` of 100, 125, 150, 175 and 200 % screens.
PERCENTS = (100, 125, 150, 175, 200)
SCALINGS = [96 / 72 * percent / 100 for percent in PERCENTS]
SCALING_IDS = tuple(str(percent) for percent in PERCENTS)
# Window sizes left by small work areas: 1366x768 and 1920x1080 at 150 % (logical 1280x680).
SIZES = [(1366, 720), (1280, 680)]
BAR_CONTROLS = (
    "Play",
    "Start over",
    "Copy report",
    "Quit",
    "Open log folder",
    "Copy latest log",
    "Save log bundle...",
    "Debug log",
)


def _new_tk(tk):
    """``tk.Tk()``; hosted Windows runners now and then fail to read init.tcl / tk.tcl."""
    for attempt in range(5):
        try:
            return tk.Tk()
        except tk.TclError as exc:
            if attempt == 4 or "usable" not in str(exc):
                raise
            time.sleep(0.5)


@pytest.fixture
def open_launcher(tmp_path: Path, monkeypatch):
    """``open_launcher(scaling)``: the real window, fonts in points so they really scale."""
    try:
        import tkinter as tk
        from tkinter import font

        from lomax_modern.launcher import gui

        gui.enable_dpi_awareness()
        _new_tk(tk).destroy()
    except Exception as exc:  # ImportError, or TclError without a display
        if REQUIRED:
            raise
        pytest.skip(f"no Tk window: {exc}")
    monkeypatch.delenv("LOMAX_GAME_DIR", raising=False)
    monkeypatch.delenv("LOMAX_CD_IMAGE", raising=False)
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[2] / "src"))
    monkeypatch.setenv("LOMAX_RECORDINGS_DIR", str(tmp_path / "recordings"))
    monkeypatch.setattr(cli, "_read_exe_table", lambda root: _table())
    game = _install(tmp_path / "game")
    apps = []

    def open_(scaling: float):
        root = _new_tk(tk)
        root.tk.call("tk", "scaling", scaling)
        for name in ("TkDefaultFont", "TkTextFont", "TkFixedFont"):
            font.nametofont(name, root=root).configure(size=9)
        app = gui.Launcher(root, tmp_path / "cfg.json", game_dir=str(game))
        apps.append(app)
        root.update()
        return app

    yield open_
    for app in apps:
        app.close()


def _resize(app, width: int, height: int) -> None:
    app.root.geometry(f"{width}x{height}+0+0")
    app.root.update()


def _assert_inside_window(app, widget) -> None:
    root = app.root
    left = widget.winfo_rootx() - root.winfo_rootx()
    top = widget.winfo_rooty() - root.winfo_rooty()
    assert widget.winfo_ismapped()
    assert widget.winfo_width() >= widget.winfo_reqwidth()
    assert widget.winfo_height() >= widget.winfo_reqheight()
    assert left >= 0 and left + widget.winfo_width() <= root.winfo_width()
    assert top >= 0 and top + widget.winfo_height() <= root.winfo_height()


def _descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _descendants(child)


def _bar_controls(app) -> dict:
    """The bottom bar's buttons and checkbox by label, in creation (tab) order."""
    kinds = ("TButton", "TCheckbutton")
    return {w.cget("text"): w for w in _descendants(app.bar) if w.winfo_class() in kinds}


def _assert_in_view(app, widget) -> None:
    canvas = app.canvas
    top = widget.winfo_rooty() - canvas.winfo_rooty()
    assert top >= 0 and top + widget.winfo_height() <= canvas.winfo_height(), widget


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
@pytest.mark.parametrize("scaling", SCALINGS, ids=SCALING_IDS)
def test_button_bar_is_inside_a_small_window(open_launcher, monkeypatch, scaling, size) -> None:
    from lomax_modern.launcher import gui

    # the minimum width is clamped to the work area: not the test host's screen
    monkeypatch.setattr(gui, "work_area", lambda root: (0, 0, *size))
    app = open_launcher(scaling)
    app.toggle_examples()  # the worst case: everything open, a long exit message
    app.recordings.toggle()
    app.message.set("\n".join(["Game exited with code 1."] + ["a traceback line"] * 5))
    _resize(app, *size)
    assert app.root.winfo_height() <= size[1]
    bar = _bar_controls(app)
    assert tuple(bar) == BAR_CONTROLS
    assert bar["Play"] is app.play_button
    for control in bar.values():
        _assert_inside_window(app, control)
    # and at the narrowest size the window can be dragged to
    _resize(app, app.root.minsize()[0], size[1])
    for control in bar.values():
        _assert_inside_window(app, control)


@pytest.mark.parametrize("scaling", SCALINGS, ids=SCALING_IDS)
def test_the_window_opens_inside_the_work_area(open_launcher, monkeypatch, scaling) -> None:
    from lomax_modern.launcher import gui

    monkeypatch.setattr(gui, "work_area", lambda root: (0, 0, 1280, 680))
    app = open_launcher(scaling)
    assert app.root.winfo_width() <= 1280
    assert app.root.winfo_height() <= 680
    for control in _bar_controls(app).values():
        _assert_inside_window(app, control)


def test_keyboard_focus_scrolls_every_setting_into_view(open_launcher) -> None:
    app = open_launcher(SCALINGS[-1])
    app.toggle_examples()
    app.recordings.toggle()
    _resize(app, 1280, 680)
    assert app.canvas.yview()[1] < 1  # the settings really are taller than the window
    controls = [
        w
        for w in _descendants(app.content)
        if w.winfo_class() in ("TButton", "TCheckbutton", "TRadiobutton", "TCombobox", "TEntry")
    ]
    assert app.start_button in controls
    assert app.recordings.record_buttons["21.4"] in controls
    for widget in [*controls, controls[0]]:  # down the window, then back to the top
        widget.event_generate("<FocusIn>")
        app.root.update()
        _assert_in_view(app, widget)


def test_the_mouse_wheel_scrolls_and_leaves_comboboxes_alone(open_launcher) -> None:
    app = open_launcher(SCALINGS[-1])
    _resize(app, 1280, 680)
    system = app.root.tk.call("tk", "windowingsystem")
    old_x11 = system == "x11" and app.root.tk.call("info", "patchlevel").startswith("8.")

    def wheel_down(widget) -> None:
        if old_x11:
            widget.event_generate("<Button-5>")
        else:
            widget.event_generate("<MouseWheel>", delta=-120)
        app.root.update()

    boxes = [w for w in _descendants(app.content) if w.winfo_class() == "TCombobox"]
    assert any(len(box.cget("values")) > 1 for box in boxes)  # a list the wheel could step
    chosen = [box.get() for box in boxes]
    for box in boxes:
        app.canvas.yview_moveto(0)
        wheel_down(box)
        assert app.canvas.yview()[0] > 0
    assert [box.get() for box in boxes] == chosen


def test_examples_are_collapsed_until_asked_for(open_launcher) -> None:
    app = open_launcher(SCALINGS[0])
    assert not app.examples.winfo_ismapped()
    app.examples_button.invoke()
    app.root.update()
    assert app.examples.winfo_ismapped()
    app.examples_button.invoke()
    app.root.update()
    assert not app.examples.winfo_ismapped()


def _pump(app, done, seconds: float = 120) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "timed out"
        app.root.update()
        time.sleep(0.02)


@pytest.mark.parametrize("scaling", SCALINGS, ids=SCALING_IDS)
def test_the_recordings_table_rows_scale_with_the_screen(open_launcher, scaling) -> None:
    from tkinter import font, ttk

    from lomax_modern.launcher import recordings_view

    app = open_launcher(scaling)
    app.recordings.toggle()
    app.root.update()
    linespace = font.nametofont("TkDefaultFont", root=app.root).metrics("linespace")
    style = ttk.Style(app.root)
    assert int(style.lookup(recordings_view.STYLE, "rowheight")) > linespace
    assert app.recordings.tree.winfo_ismapped()


@pytest.mark.parametrize("scaling", SCALINGS, ids=SCALING_IDS)
def test_the_recordings_part_does_not_widen_a_small_window(
    open_launcher, monkeypatch, scaling
) -> None:
    from lomax_modern.launcher import gui

    monkeypatch.setattr(gui, "work_area", lambda root: (0, 0, 1280, 680))
    app = open_launcher(scaling)
    _resize(app, 1280, 680)
    before = app.content.winfo_reqwidth()
    app.recordings.toggle()
    app.root.update()
    # it may only need more when the other settings leave less than the window has
    assert app.content.winfo_reqwidth() <= max(before, app.canvas.winfo_width())


def test_a_missing_level_has_a_record_button_that_starts_it_recording(
    open_launcher, monkeypatch
) -> None:
    app = open_launcher(SCALINGS[0])
    launched = []
    monkeypatch.setattr(app, "_launch", lambda argv, target=None: launched.append((argv, target)))
    assert not app.recordings.shown and app.record_play.get() is False
    app.recordings.button.invoke()
    app.root.update()
    panel = app.recordings
    assert panel.summary.get().startswith("0 of 17 levels covered, missing: LEVEL 1, part 1")
    panel.record_buttons["0.1"].invoke()
    panel.record_buttons["21.2"].invoke()
    (first, target), (bonus, bonus_target) = launched
    assert first[first.index("--section") :][:4] == ["--section", "0", "--sublevel", "1"]
    assert "--record-tape" in first and target == "0.1"
    assert bonus[bonus.index("--bonus") + 1] == "3" and "--record-tape" in bonus
    assert bonus_target == "21.2"
    assert app.record_play.get() is False  # the checkbox is not touched
    app.play_button.invoke()
    assert "--record-tape" not in launched[-1][0]
    app.record_play.set(True)
    app.play_button.invoke()
    assert "--record-tape" in launched[-1][0]


def test_a_recorded_run_is_verified_off_the_ui_thread_and_counted(
    open_launcher, tmp_path: Path, monkeypatch
) -> None:
    from lomax_modern.engine import Input, run_slice
    from lomax_modern.engine import recording as rec

    app = open_launcher(SCALINGS[0])
    _, source = _level(tmp_path / "level", [START_ENTRY, EXIT_ENTRY])
    world = tmp_path / "game" / "WORLDS" / source.name
    world.write_bytes(source.read_bytes())
    panel = app.recordings
    panel.toggle()
    panel.game_started(recording=True, target="0.0")
    assert all(button.instate(["disabled"]) for button in panel.record_buttons.values())
    recorder = rec.Recorder(tmp_path / "recordings")
    run_slice(
        tmp_path / "game", world_path=world, max_ticks=900, recorder=recorder, entry=True,
        skip_entry=True, script=lambda *_: Input(right=True),
    )  # fmt: skip
    (saved,) = recorder.saved
    saved.write_text(
        saved.read_text(encoding="utf-8").replace('"level":"TEST:0"', '"level":"0.0"'),
        encoding="utf-8",
    )
    text = panel.game_finished()
    assert text.startswith("LEVEL 1, part 1") and "completed. Checking" in text
    assert panel.job is not None  # it returned at once: the replay is another process
    assert panel.tree.set(saved.name, "replays") == "checking..."
    _pump(app, lambda: panel.job is None)
    assert "it counted" in app.message.get()
    assert panel.tree.set(saved.name, "replays") == "pass"
    assert panel.summary.get().startswith("1 of 17 levels covered")
    assert "0.0" not in panel.record_buttons
    panel.only_missing.set(True)
    panel._show_coverage()
    assert len(panel.grid.grid_slaves(column=0)) == 16

    # delete asks first
    panel.tree.selection_set(saved.name)
    monkeypatch.setattr(app, "_confirm", lambda *_: False)
    panel.actions["Delete..."].invoke()
    assert saved.exists()
    monkeypatch.setattr(app, "_confirm", lambda *_: True)
    panel.actions["Delete..."].invoke()
    assert not saved.exists() and panel.tree.get_children() == ()
    assert panel.summary.get().startswith("0 of 17")


@pytest.mark.parametrize(
    "key",
    [
        "<Return>",
        pytest.param(
            "<KP_Enter>",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Tk on Windows reports keypad Enter as Return"
            ),
        ),
    ],
)
def test_enter_starts_play(open_launcher, monkeypatch, key) -> None:
    app = open_launcher(SCALINGS[0])
    launched = []
    monkeypatch.setattr(app, "_launch", launched.append)
    app.root.focus_force()
    app.play_button.focus_force()
    app.root.update()
    app.play_button.event_generate(key)
    app.root.update()
    assert len(launched) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPI awareness")
def test_the_process_is_dpi_aware_on_windows() -> None:
    import ctypes

    from lomax_modern.launcher import gui

    gui.enable_dpi_awareness()
    assert ctypes.windll.user32.IsProcessDPIAware()
