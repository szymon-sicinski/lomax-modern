"""Thin tkinter view over :mod:`lomax_modern.launcher.core` (imported lazily)."""

from __future__ import annotations

import os
import platform
import queue
import shlex
import subprocess
import sys
import threading
import tkinter as tk
from collections import deque
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import __version__
from . import core
from .recordings_view import RecordingsPanel

TITLE = "Lomax Modern launcher"
DEBOUNCE_MS = 400
POLL_MS = 100
LOG_LINES = 500
BASE_SCALING = 96 / 72  # `tk scaling` (pixels per point) of a 100 % screen
WHEEL_EVENTS = ("<MouseWheel>", "<Button-4>", "<Button-5>")  # Windows/Tk 9, old X11
SPI_GETWORKAREA = 0x0030


def enable_dpi_awareness() -> None:
    """Windows: draw at the real DPI (not a blurry, enlarged bitmap). Call before ``tk.Tk``."""
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # system aware
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # before Windows 8.1
        except (AttributeError, OSError):
            pass


def work_area(root: tk.Tk) -> tuple[int, int, int, int]:
    """``(x, y, width, height)`` of the screen without the taskbar (whole screen elsewhere)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETWORKAREA, 0, ctypes.byref(rect), 0
        ):
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


class Launcher:
    def __init__(
        self,
        root: tk.Tk,
        config_path: Path,
        *,
        game_dir: str | None = None,
        cd_image: str | None = None,
    ) -> None:
        self.root = root
        self.config_path = config_path
        self.process: subprocess.Popen | None = None
        self.log_file: core.SessionLog | None = None
        self._session_name: str | None = None
        self.output: queue.Queue = queue.Queue()
        self.tail: deque[str] = deque(maxlen=20)
        self.report: core.Report | None = None
        self._pending: str | None = None

        load_error = None
        try:
            settings = core.load_launcher(config_path)
        except core.ConfigError as exc:
            settings, load_error = core.LauncherSettings(), str(exc)
        self.settings, self._startup_via = core.startup_detection(
            settings, game_dir=game_dir, cd_image=cd_image
        )
        self._startup_path = self.settings.game_dir
        self.scale = max(1.0, float(root.tk.call("tk", "scaling")) / BASE_SCALING)
        self.crashed = core.crashed_run(core.launcher_log_dir(self.settings.game_dir))
        self._build()
        self.refresh()
        if load_error:
            self.message.set(load_error)
        self._fit_window()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Return>", lambda _event: self.play())
        root.bind("<KP_Enter>", lambda _event: self.play())
        root.bind("<Escape>", lambda _event: self.close())

    # -- layout ------------------------------------------------------------

    def _build(self) -> None:
        s = self.settings
        self.root.title(TITLE)
        px = self._px

        # Creation order is the tab order (settings, then the buttons); packing order
        # is the priority for space: the button bar first, so nothing can push it out.
        body = ttk.Frame(self.root)
        self.message = tk.StringVar()
        status = ttk.Label(self.root, textvariable=self.message, padding=(px(10), 0))
        self.bar = ttk.Frame(self.root, padding=(px(10), px(6)))
        self.bar.pack(side="bottom", fill="x")
        status.pack(side="bottom", fill="x")
        self.log_status = tk.StringVar()
        log_line = ttk.Label(self.root, textvariable=self.log_status, padding=(px(10), 0))
        log_line.pack(side="bottom", fill="x")
        body.pack(side="top", fill="both", expand=True)
        for label in (status, log_line):
            label.bind(
                "<Configure>",
                lambda event: event.widget.configure(wraplength=max(event.width - px(20), 1)),
            )
        frame = self._scroll_area(body)
        frame.columnconfigure(1, weight=1)

        self.game_dir = tk.StringVar(value=s.game_dir or "")
        self.cd_image = tk.StringVar(value=s.cd_image or "")
        self.modern = tk.BooleanVar(value=s.modern)
        self.keys = tk.StringVar(value=s.keys)
        self.sound = tk.BooleanVar(value=s.sound)
        self.four_channels = tk.BooleanVar(value=s.four_channels)
        self.music = tk.BooleanVar(value=s.music)
        self.volume = tk.DoubleVar(value=s.music_volume)
        self.textbox = tk.StringVar(value=core.TEXTBOX_LABELS[s.textbox])
        self.widescreen = tk.StringVar(value=s.widescreen)
        self.fullscreen = tk.BooleanVar(value=s.fullscreen)
        self.filter = tk.StringVar(value=s.filter)
        self.sprite_scale = tk.StringVar(value=s.sprite_scale)
        self.debug_vars = {
            key: tk.BooleanVar(value=getattr(s, key))
            for key, _label, _flag in core.DEBUG_OPTIONS
        }
        self.unlock_map = tk.BooleanVar(value=s.unlock_map)
        self.skip_title = tk.BooleanVar(value=s.skip_title)
        self.rumble = tk.StringVar(value=s.rumble)
        self.debug_log = tk.BooleanVar(value=s.debug_log)
        self.record_play = tk.BooleanVar(value=s.record_play)

        # Widgets are created top to bottom, which is also the tab order.
        rows = iter(range(30))

        def full(widget: tk.Widget) -> int:
            at = next(rows)
            widget.grid(row=at, column=0, columnspan=3, sticky="ew", pady=2)
            return at

        def labelled(text: str) -> tuple[int, ttk.Frame]:
            at = next(rows)
            ttk.Label(frame, text=text).grid(row=at, column=0, sticky="nw", pady=2)
            box = ttk.Frame(frame)
            box.grid(row=at, column=1, sticky="ew", padx=4, pady=2)
            return at, box

        def path_row(text: str, variable: tk.StringVar, browse) -> None:
            at, box = labelled(text)
            ttk.Entry(box, textvariable=variable).pack(fill="x")
            ttk.Button(frame, text="Browse...", command=browse).grid(row=at, column=2)

        full(
            ttk.Label(
                frame, text="Fan recreation, demo. You need your own copy of the game."
            )
        )
        full(ttk.Label(frame, text=f"Version {__version__}"))

        path_row("Game folder", self.game_dir, self.browse_game)
        self.folder_status = ttk.Label(frame, wraplength=px(640))
        full(self.folder_status)
        path_row("CD image (.cue)", self.cd_image, self.browse_cue)

        report = ttk.Frame(frame)
        full(report)
        self.detection = tk.Text(report, height=6, wrap="word", takefocus=False)
        scroll = ttk.Scrollbar(report, orient="vertical", command=self.detection.yview)
        self.detection.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.detection.pack(side="left", fill="x", expand=True)

        _, box = labelled("Profile")
        for text, value in (("Modern", True), ("Authentic", False)):
            ttk.Radiobutton(box, text=text, variable=self.modern, value=value).pack(
                side="left", padx=4
            )

        _, box = labelled("Keys")
        for value in core.KEY_LAYOUTS:
            ttk.Radiobutton(box, text=value, variable=self.keys, value=value).pack(
                side="left", padx=4
            )
        ttk.Label(box, text=core.KEY_HELP, wraplength=px(340)).pack(side="left", padx=4)

        _, box = labelled("Sound")
        ttk.Checkbutton(box, text="Sound effects", variable=self.sound).pack(
            side="left", padx=4
        )
        self.four_check = ttk.Checkbutton(
            box, text="4 channels", variable=self.four_channels
        )
        self.four_check.pack(side="left", padx=4)

        _, box = labelled("Music")
        ttk.Checkbutton(box, text="Music", variable=self.music).pack(
            side="left", padx=4
        )
        self.volume_scale = ttk.Scale(
            box, from_=0, to=128, variable=self.volume, length=px(200)
        )
        self.volume_scale.pack(side="left", padx=4)
        self.volume_text = ttk.Label(box)
        self.volume_text.pack(side="left")

        # CTL-C4: modern profile only (`play --authentic` has vibration off).
        _, box = labelled("Vibration")
        self.rumble_widgets = []
        for value in core.RUMBLE_LEVELS:
            radio = ttk.Radiobutton(box, text=value, value=value, variable=self.rumble)
            radio.pack(side="left", padx=4)
            self.rumble_widgets.append(radio)
        self.rumble_button = ttk.Button(
            box, text="Test vibration", command=self.test_vibration
        )
        self.rumble_button.pack(side="left", padx=4)
        self.rumble_widgets.append(self.rumble_button)

        _, box = labelled("Text box style")
        ttk.Combobox(
            box,
            textvariable=self.textbox,
            values=[core.TEXTBOX_LABELS[name] for name in core.TEXTBOX_STYLES],
            state="readonly",
            width=30,
        ).pack(side="left", padx=4)
        ttk.Label(box, text="modern profile only").pack(side="left")

        _, box = labelled("Widescreen")
        ttk.Combobox(
            box,
            textvariable=self.widescreen,
            values=list(core.WIDESCREEN_MODES),
            state="readonly",
        ).pack(side="left", padx=4)
        ttk.Checkbutton(box, text="Fullscreen", variable=self.fullscreen).pack(
            side="left", padx=4
        )

        _, box = labelled("Filter")
        ttk.Combobox(
            box,
            textvariable=self.filter,
            values=list(core.FILTERS),
            state="readonly",
        ).pack(side="left", padx=4)
        ttk.Label(box, text="Modern profile only").pack(side="left")

        # UPS-4: three radio buttons; disabled with a visible reason in the authentic profile.
        _, box = labelled("Sprite scaling")
        self.sprite_radios = []
        for value, text in (("none", "None"), ("2", "x2"), ("4", "x4")):
            radio = ttk.Radiobutton(
                box, text=text, value=value, variable=self.sprite_scale
            )
            radio.pack(side="left", padx=4)
            self.sprite_radios.append(radio)
        self.sprite_reason = ttk.Label(box, text="")
        self.sprite_reason.pack(side="left", padx=4)
        full(
            ttk.Label(
                frame,
                text="Smooths sprite edges, no new colours; "
                "x4 may not reach 60 fps on slower machines.",
            )
        )

        # UPS-5: the same scene at the chosen scaling (shipped screenshots).
        # Collapsed by default: the picture is taller than a small screen can spare.
        self.examples_button = ttk.Button(
            frame, text="Show examples", command=self.toggle_examples
        )
        self.examples_button.grid(row=next(rows), column=0, columnspan=3, sticky="w", pady=2)
        examples = self.examples = ttk.LabelFrame(frame, text="Examples", padding=6)
        full(examples)
        examples.grid_remove()
        self.example_photo = None  # keep a reference or Tk drops the image
        self.example_label = ttk.Label(examples)
        self.example_label.pack()
        ttk.Label(
            examples,
            text="Level 0.0, same scene at None / x2 / x4. "
            "x4 can be slow on weaker machines.",
        ).pack()
        self.update_example()
        self.sprite_scale.trace_add("write", lambda *_args: self.update_example())

        # TTL-T5: both profiles; Play and Start over only (a level start has no title).
        _, box = labelled("Advanced")
        ttk.Checkbutton(box, text="Skip the title", variable=self.skip_title).pack(
            side="left", padx=4
        )

        # DBG-1: developer options, set apart in their own frame; off by default.
        debug_frame = ttk.LabelFrame(frame, text="Debug (for testing)", padding=6)
        full(debug_frame)
        checks = ttk.Frame(debug_frame)
        checks.pack(fill="x")
        self.debug_checks = []
        for key, label, _flag in core.DEBUG_OPTIONS:
            check = ttk.Checkbutton(checks, text=label, variable=self.debug_vars[key])
            check.pack(side="left", padx=4)
            self.debug_checks.append(check)
        unlock = ttk.Checkbutton(debug_frame, text=core.UNLOCK_MAP_LABEL, variable=self.unlock_map)
        unlock.pack(anchor="w", padx=4)
        self.debug_checks.append(unlock)
        ttk.Label(debug_frame, text=core.DEBUG_HELP, wraplength=px(640)).pack(
            anchor="w", padx=4
        )
        start = ttk.Frame(debug_frame)
        start.pack(fill="x", pady=(6, 0))
        ttk.Label(start, text="Debug: start at a level").pack(side="left", padx=4)
        self.level = ttk.Combobox(start, state="readonly", width=34)
        self.level.pack(side="left", padx=4)
        self._levels_for: str | None = None
        self._start_rows: tuple[core.StartLevel, ...] = ()
        self.fill_levels(s.level)
        self.start_button = ttk.Button(
            start, text="Start level", command=self.start_level
        )
        self.start_button.pack(side="left", padx=4)
        ttk.Label(
            debug_frame, text="A level started here never reads or writes the save."
        ).pack(anchor="w", padx=4)
        # E2E-2: record a play session, and the recordings and level coverage.
        self.recordings = RecordingsPanel(debug_frame, self)

        # Two rows: one is wider than a small screen at 150 % scaling and up.
        buttons = ttk.Frame(self.bar)
        buttons.pack(fill="x")
        self.play_button = ttk.Button(buttons, text="Play", command=self.play)
        self.play_button.pack(side="left")
        self.over_button = ttk.Button(
            buttons, text="Start over", command=self.start_over
        )
        self.over_button.pack(side="left", padx=4)
        ttk.Button(buttons, text="Copy report", command=self.copy_report).pack(
            side="left", padx=4
        )
        ttk.Button(buttons, text="Quit", command=self.close).pack(side="right")
        logs = ttk.Frame(self.bar)
        logs.pack(fill="x", pady=(px(4), 0))
        for text, command in (
            ("Open log folder", self.open_log_folder),
            ("Copy latest log", self.copy_latest_log),
            ("Save log bundle...", self.save_log_bundle),
        ):
            ttk.Button(logs, text=text, command=command).pack(side="left", padx=(0, px(4)))
        ttk.Checkbutton(logs, text="Debug log", variable=self.debug_log).pack(side="left")

        self.log = tk.Text(
            frame, height=5, wrap="word", state="disabled", takefocus=False
        )
        full(self.log)

        for variable in (
            self.game_dir,
            self.cd_image,
            self.modern,
            self.keys,
            self.sound,
            self.four_channels,
            self.music,
            self.volume,
            self.textbox,
            self.widescreen,
            self.fullscreen,
            self.filter,
            self.sprite_scale,
            *self.debug_vars.values(),
            self.unlock_map,
            self.skip_title,
            self.rumble,
            self.debug_log,
            self.record_play,
        ):
            variable.trace_add("write", lambda *_args: self.schedule())
        self.level.bind("<<ComboboxSelected>>", lambda _event: self.schedule())
        self.play_button.focus_set()

    def _px(self, pixels: int) -> int:
        """A 100 % pixel size at this screen's scaling (fonts scale by themselves)."""
        return round(pixels * self.scale)

    def toggle_examples(self) -> None:
        if self.examples.winfo_manager():
            self.examples.grid_remove()
            self.examples_button.configure(text="Show examples")
        else:
            self.examples.grid()
            self.examples_button.configure(text="Hide examples")

    # -- scrolling ---------------------------------------------------------

    def _scroll_area(self, body: ttk.Frame) -> ttk.Frame:
        """A frame inside a scrolling canvas; the horizontal bar shows only when needed."""
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        background = ttk.Style(self.root).lookup("TFrame", "background")
        canvas = self.canvas = tk.Canvas(
            body,
            highlightthickness=0,
            borderwidth=0,
            takefocus=False,
        )
        if background:
            canvas.configure(background=background)
        vertical = ttk.Scrollbar(body, orient="vertical", command=canvas.yview)
        self.hbar = ttk.Scrollbar(body, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=vertical.set, xscrollcommand=self.hbar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        self.content = ttk.Frame(canvas, padding=self._px(10))
        self._content_item = canvas.create_window(0, 0, anchor="nw", window=self.content)
        canvas.bind("<Configure>", lambda _event: self._resize_content())
        self.content.bind("<Configure>", lambda _event: self._resize_content())
        for sequence in WHEEL_EVENTS:
            # ttk changes a closed combobox's value on the wheel: scroll the window instead.
            self.root.unbind_class("TCombobox", sequence)
            self.root.bind_all(sequence, self._on_wheel)
        self.root.bind_all("<FocusIn>", self._on_focus)
        return self.content

    def _resize_content(self) -> None:
        """Fill the canvas width (never narrower than needed) and set what can scroll."""
        view, needed = self.canvas.winfo_width(), self.content.winfo_reqwidth()
        width = max(view, needed)
        self.canvas.itemconfigure(self._content_item, width=width)
        self.canvas.configure(
            scrollregion=(0, 0, width, self.content.winfo_reqheight())
        )
        if needed > view > 1:
            self.hbar.grid(row=1, column=0, sticky="ew")
        else:
            self.hbar.grid_remove()

    def _on_wheel(self, event: tk.Event) -> None:
        widget = event.widget
        if not isinstance(widget, tk.Misc) or widget.winfo_toplevel() is not self.root:
            return  # a combobox's drop-down list or a dialog
        if isinstance(widget, (tk.Text, ttk.Treeview)) and widget.yview() != (0.0, 1.0):
            return  # it scrolls its own text
        if self.canvas.yview() == (0.0, 1.0):
            return
        up = event.num == 4 or (event.num != 5 and event.delta > 0)
        self.canvas.yview_scroll(-1 if up else 1, "units")  # a tenth of the view

    def _on_focus(self, event: tk.Event) -> None:
        """Scroll a focused setting into view (Tab must never go to an unseen control)."""
        widget = event.widget
        if not str(widget).startswith(f"{self.content}."):
            return
        self.root.update_idletasks()
        for axis, move, view, total in (
            ("x", self.canvas.xview_moveto, self.canvas.winfo_width(), self.content.winfo_width()),
            ("y", self.canvas.yview_moveto, self.canvas.winfo_height(), self.content.winfo_height()),
        ):
            start = getattr(widget, f"winfo_root{axis}")() - getattr(
                self.content, f"winfo_root{axis}"
            )()
            size = widget.winfo_width() if axis == "x" else widget.winfo_height()
            current = getattr(self.canvas, f"canvas{axis}")(0)
            if start < current:
                move(start / total)
            elif start + size > current + view:
                move(min(start, start + size - view) / total)

    def _fit_window(self) -> None:
        """Size the window to its content, but never beyond the screen's work area."""
        self.root.update_idletasks()
        x, y, width, height = work_area(self.root)
        # Room for the title bar and borders; elsewhere also for panels, which are unknown.
        width -= self._px(16)
        height -= self._px(48 if sys.platform == "win32" else 72)
        bars = [w for w in self.root.pack_slaves() if w.pack_info()["side"] == "bottom"]
        scrollbar = self.canvas.master.grid_slaves(row=0, column=1)[0]
        wanted_w = max(
            self.content.winfo_reqwidth() + scrollbar.winfo_reqwidth(),
            self.bar.winfo_reqwidth(),
        )
        wanted_h = self.content.winfo_reqheight() + sum(w.winfo_reqheight() for w in bars)
        w, h = min(wanted_w, width), min(wanted_h, height)
        narrowest = max(self._px(480), self.bar.winfo_reqwidth())  # no clipped button
        self.root.minsize(min(narrowest, width), min(self._px(320), height))
        self.root.geometry(f"{w}x{h}+{x + (width - w) // 2}+{y}")

    # -- state -------------------------------------------------------------

    def read_widgets(self) -> core.LauncherSettings:
        row = self._start_rows[max(self.level.current(), 0)]
        section, sublevel = row.section, row.sublevel
        return replace(
            self.settings,
            game_dir=self.game_dir.get().strip() or None,
            cd_image=self.cd_image.get().strip() or None,
            modern=self.modern.get(),
            keys=self.keys.get(),
            sound=self.sound.get(),
            four_channels=self.four_channels.get(),
            music=self.music.get(),
            music_volume=round(self.volume.get()),
            level=(section, sublevel),
            textbox=_textbox_from_label(self.textbox.get()),
            widescreen=self.widescreen.get(),
            fullscreen=self.fullscreen.get(),
            filter=self.filter.get(),
            sprite_scale=self.sprite_scale.get(),
            **{key: var.get() for key, var in self.debug_vars.items()},
            unlock_map=self.unlock_map.get(),
            skip_title=self.skip_title.get(),
            rumble=self.rumble.get(),
            debug_log=self.debug_log.get(),
            record_play=self.record_play.get(),
        )

    def schedule(self) -> None:
        """Debounce: refresh and save once typing or dragging pauses."""
        self.volume_text.configure(text=str(round(self.volume.get())))
        if self._pending is not None:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(DEBOUNCE_MS, self.changed)

    def changed(self) -> None:
        self._pending = None
        self.message.set("")
        self.refresh()
        self.save()

    def fill_levels(self, wanted: tuple[int, int]) -> None:
        """Offer the levels of the chosen install's LOMAX.EXE; keep ``wanted`` if it is there."""
        folder = self.game_dir.get().strip() or None
        self._levels_for = folder
        rows = core.read_start_levels(folder)
        keys = [(row.section, row.sublevel) for row in rows]
        if wanted not in keys and not folder:  # keep a saved choice while no folder is set
            rows += (core.StartLevel(f"{wanted[0]}.{wanted[1]}", *wanted, False),)
            keys.append(wanted)
        self._start_rows = rows
        self.level.configure(values=[row.label for row in rows])
        self.level.current(keys.index(wanted) if wanted in keys else 0)

    def refresh(self) -> None:
        if (self.game_dir.get().strip() or None) != self._levels_for:
            row = self._start_rows[max(self.level.current(), 0)]
            self.fill_levels((row.section, row.sublevel))
        self.settings = self.read_widgets()
        if self.settings.game_dir == self._startup_path:
            via = self._startup_via
        elif not self.settings.game_dir and self._startup_via == core.VIA_NONE:
            via = core.VIA_NONE
        else:
            via = core.VIA_CHOSEN
        self.report = core.build_report(self.settings, os.environ, found_via=via)
        status = self.report.install
        text = status.summary()
        if core.describe_via(via):
            text += f" — {core.describe_via(via)}"
        self.folder_status.configure(
            text=text, foreground="green" if status.ok else "red"
        )
        self.detection.configure(state="normal")
        self.detection.delete("1.0", "end")
        self.detection.insert("1.0", self.report.format())
        self.detection.configure(state="disabled")
        self.volume_text.configure(text=str(self.settings.music_volume))
        self._show_log_status()
        self.four_check.state(["!disabled" if self.settings.sound else "disabled"])
        self.volume_scale.state(["!disabled" if self.settings.music else "disabled"])
        # Authentic means untouched art: the sprite scaling control is off, with the reason shown.
        for radio in self.sprite_radios:
            radio.state(["!disabled" if self.settings.modern else "disabled"])
        self.sprite_reason.configure(
            text="" if self.settings.modern else "off: the authentic profile keeps the art untouched"
        )
        for check in self.debug_checks:  # the authentic profile drops them all
            check.state(["!disabled" if self.settings.modern else "disabled"])
        for widget in self.rumble_widgets:
            widget.state(["!disabled" if self.settings.modern else "disabled"])
        if self.process is not None:  # the game has the controller
            self.rumble_button.state(["disabled"])
        self.recordings.game_changed()

    def update_example(self) -> None:
        """Show the example image for the chosen sprite scaling; never raises."""
        photo = None
        path = core.example_image(self.sprite_scale.get())
        if path is not None:
            try:
                photo = tk.PhotoImage(file=str(path)).subsample(2, 2)
            except (tk.TclError, OSError):
                photo = None
        self.example_photo = photo
        if photo is None:
            self.example_label.configure(image="", text="No example image available.")
        else:
            self.example_label.configure(image=photo, text="")

    def save(self) -> None:
        self.settings = self.read_widgets()
        try:
            core.save_launcher(self.config_path, self.settings)
        except core.ConfigError as exc:
            self.message.set(str(exc))

    def browse_game(self) -> None:
        chosen = filedialog.askdirectory(title="Game folder", mustexist=True)
        if chosen:
            self.game_dir.set(chosen)

    def browse_cue(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Disc image cue sheet",
            filetypes=[("Cue sheet", "*.cue *.CUE"), ("All files", "*")],
        )
        if chosen:
            self.cd_image.set(chosen)

    def test_vibration(self) -> None:
        """Blocks for the pattern's 0.4 s; SDL is used from the main thread only."""
        self.message.set(core.test_vibration(self.rumble.get()))

    def copy_report(self) -> None:
        self.refresh()
        self.root.clipboard_clear()
        self.root.clipboard_append(
            core.copy_text(self.report, __version__, platform.platform())
        )
        self.message.set("Report copied.")

    # -- logs --------------------------------------------------------------

    def _log_folder(self) -> Path | None:
        return core.launcher_log_dir(self.settings.game_dir)

    def _show_log_status(self) -> None:
        self.log_status.set(core.log_status(self._log_folder(), self.crashed))

    def open_log_folder(self) -> None:
        folder = self._log_folder()
        if folder is None:
            self.message.set(core.log_status(None, None))
            return
        try:
            core.open_folder(folder)
        except OSError as exc:
            self.message.set(f"Cannot open {folder}: {exc}")

    def copy_latest_log(self) -> None:
        self.message.set(core.copy_latest_log(self._log_folder(), self.root))

    def save_log_bundle(self) -> None:
        self.refresh()
        chosen = filedialog.asksaveasfilename(
            title="Save log bundle",
            initialfile=core.BUNDLE_NAME,
            defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("All files", "*")],
            parent=self.root,
        )
        if not chosen:
            return
        text = core.bundle_text(
            core.copy_text(self.report, __version__, platform.platform()),
            self._log_folder(),
            game_dir=self.settings.game_dir,
        )
        try:
            core.save_bundle(chosen, text, self.settings.game_dir)
        except (OSError, core.ConfigError) as exc:
            self.message.set(f"Cannot save the log bundle: {exc}")
            return
        self.message.set(f"Log bundle saved: {chosen}")

    # -- play --------------------------------------------------------------

    def play(self) -> None:
        """Play: no level option, so the game opens on the title (or the map if skipped)."""
        if self._ready():
            self._launch(core.play_argv(self.settings))

    def start_level(self) -> None:
        """Debug: start at the picked level; the save is not used."""
        if self._ready():
            self._launch(core.play_argv(self.settings, start_at_level=True))

    def launch_recording(self, section: int, sublevel: int) -> None:
        """A missing level's Record button: a debug start with recording on; no save."""
        if self._ready():
            settings = replace(self.settings, level=(section, sublevel), record_play=True)
            self._launch(
                core.play_argv(settings, start_at_level=True), target=f"{section}.{sublevel}"
            )

    def start_over(self) -> None:
        """Ask first; then `play --new-game` resets the save and opens the title."""
        if not self._ready():
            return
        argv = core.start_over_argv(self.settings, self._confirm)
        if argv is not None and self.process is None:
            self._launch(argv)

    def _confirm(self, title: str, question: str) -> bool:
        return bool(
            messagebox.askyesno(
                title, question, default="no", icon="warning", parent=self.root
            )
        )

    def _ready(self) -> bool:
        """Read and save the settings; ``False`` while running or without a usable folder."""
        if self.process is not None:
            return False
        self.message.set("")
        self.refresh()
        self.save()  # a failed save is shown but does not stop the game
        blocker = core.play_blocker(self.settings)
        if blocker:
            self.message.set(blocker)
            return False
        return True

    def _launch(self, argv: list[str], *, target: str | None = None) -> None:
        self.tail.clear()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self._open_log()
        self._log_line(f"--- starting: {shlex.join(argv)}")
        self.recordings.game_started(recording="--record-tape" in argv, target=target)
        try:
            self.process = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env={
                    **os.environ,
                    "PYTHONUNBUFFERED": "1",
                    "PYTHONIOENCODING": "utf-8",  # Windows pipes default to cp1252
                },
            )
        except OSError as exc:
            self._log_line(f"--- cannot start the game: {exc}")
            self._close_log()
            self.recordings.game_finished()
            self.message.set(f"Cannot start the game: {exc}")
            return
        self._set_launch_buttons("disabled")
        threading.Thread(target=self._read, args=(self.process,), daemon=True).start()
        self.root.after(POLL_MS, self._poll)

    def _set_launch_buttons(self, state: str) -> None:
        for button in (self.play_button, self.start_button, self.over_button):
            button.state([state])
        self.rumble_button.state([state if self.settings.modern else "disabled"])

    def _read(self, process: subprocess.Popen) -> None:
        """Worker thread: no tkinter calls here, only the queue."""
        for line in process.stdout:
            self.output.put(line)
        self.output.put(process.wait())

    def _poll(self) -> None:
        while True:
            try:
                item = self.output.get_nowait()
            except queue.Empty:
                break
            if isinstance(item, int):
                self.process = None
                self._log_line(f"--- exit code {item}")
                self._close_log()
                self.crashed = core.crashed_run(self._log_folder())
                self._show_log_status()
                self._set_launch_buttons("!disabled")
                recorded = self.recordings.game_finished()
                status = core.exit_summary(item, self.tail)
                self.message.set("\n".join(filter(None, (status, recorded))))
                return
            self._append(item)
        self.root.after(POLL_MS, self._poll)

    def _append(self, line: str) -> None:
        self.tail.append(line)
        self._log_line(line)
        self.log.configure(state="normal")
        self.log.insert("end", line)
        self.log.delete("1.0", f"end-{LOG_LINES}l")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _open_log(self) -> None:
        """This session's launcher log, appended to by every launch."""
        folder = self._log_folder()
        if folder is None:
            return
        try:
            self.log_file = core.open_session_log(
                folder, self.settings.game_dir, self._session_name
            )
        except OSError as exc:
            self.message.set(f"Cannot write a log in {folder}: {exc}")
            return
        self._session_name = self.log_file.path.name

    def _log_line(self, line: str) -> None:
        if self.log_file is not None:
            try:
                self.log_file.write(line)
            except OSError:
                self._close_log()

    def _close_log(self) -> None:
        if self.log_file is not None:
            try:
                self.log_file.close()
            except OSError:
                pass
            self.log_file = None

    def close(self) -> None:
        if self._pending is not None:
            self.root.after_cancel(self._pending)
            self._pending = None
        self.save()
        # The game writes into our pipe, so it must not outlive the launcher.
        if self.process is not None:
            self.process.terminate()
        self._close_log()
        self.recordings.close()
        self.root.destroy()


def run(
    config_path: Path, *, game_dir: str | None = None, cd_image: str | None = None
) -> int:
    try:
        enable_dpi_awareness()
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"launcher: cannot open a window ({exc})", file=sys.stderr)
        return 2
    Launcher(root, config_path, game_dir=game_dir, cd_image=cd_image)
    root.mainloop()
    return 0


def _textbox_from_label(label: str) -> str:
    """The setting name for a combobox label (a label not in the list is kept)."""
    for name, text in core.TEXTBOX_LABELS.items():
        if text == label:
            return name
    return label
