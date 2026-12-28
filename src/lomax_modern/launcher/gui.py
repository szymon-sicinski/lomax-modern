"""Thin tkinter view over :mod:`lomax_modern.launcher.core` (imported lazily)."""

from __future__ import annotations

import os
import platform
import queue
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

TITLE = "Lomax Modern launcher"
DEBOUNCE_MS = 400
POLL_MS = 100
LOG_LINES = 500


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
        self.log_file = None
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
        self._build()
        self.refresh()
        if load_error:
            self.message.set(load_error)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Return>", lambda _event: self.play())
        root.bind("<Escape>", lambda _event: self.close())

    # -- layout ------------------------------------------------------------

    def _build(self) -> None:
        s = self.settings
        self.root.title(TITLE)
        self.root.minsize(680, 640)
        frame = ttk.Frame(self.root, padding=10)
        frame.pack(fill="both", expand=True)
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
        self.message = tk.StringVar()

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
        self.folder_status = ttk.Label(frame, wraplength=640)
        full(self.folder_status)
        path_row("CD image (.cue)", self.cd_image, self.browse_cue)

        self.detection = tk.Text(frame, height=10, wrap="word", takefocus=False)
        full(self.detection)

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
        ttk.Label(box, text=core.KEY_HELP, wraplength=340).pack(side="left", padx=4)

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
            box, from_=0, to=128, variable=self.volume, length=200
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
        examples = ttk.LabelFrame(frame, text="Examples", padding=6)
        full(examples)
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
        ttk.Label(debug_frame, text=core.DEBUG_HELP, wraplength=640).pack(anchor="w", padx=4)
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

        buttons = ttk.Frame(frame)
        full(buttons)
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

        full(ttk.Label(frame, textvariable=self.message, wraplength=640))
        self.log = tk.Text(
            frame, height=7, wrap="word", state="disabled", takefocus=False
        )
        frame.rowconfigure(full(self.log), weight=1)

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
        ):
            variable.trace_add("write", lambda *_args: self.schedule())
        self.level.bind("<<ComboboxSelected>>", lambda _event: self.schedule())
        self.play_button.focus_set()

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

    # -- play --------------------------------------------------------------

    def play(self) -> None:
        """Play: no level option, so the game opens on the title (or the map if skipped)."""
        if self._ready():
            self._launch(core.play_argv(self.settings))

    def start_level(self) -> None:
        """Debug: start at the picked level; the save is not used."""
        if self._ready():
            self._launch(core.play_argv(self.settings, start_at_level=True))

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

    def _launch(self, argv: list[str]) -> None:
        self.tail.clear()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self._open_log()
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
            self._close_log()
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
                self._close_log()
                self._set_launch_buttons("!disabled")
                self.message.set(core.exit_summary(item, self.tail))
                return
            self._append(item)
        self.root.after(POLL_MS, self._poll)

    def _append(self, line: str) -> None:
        self.tail.append(line)
        if self.log_file is not None:
            try:
                self.log_file.write(line)
                self.log_file.flush()
            except OSError:
                self._close_log()
        self.log.configure(state="normal")
        self.log.insert("end", line)
        self.log.delete("1.0", f"end-{LOG_LINES}l")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _open_log(self) -> None:
        path = core.log_path(self.config_path, self.settings.game_dir)
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.log_file = open(path, "w", encoding="utf-8")
        except OSError as exc:
            self.message.set(f"Cannot write {path}: {exc}")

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
        self.root.destroy()


def run(
    config_path: Path, *, game_dir: str | None = None, cd_image: str | None = None
) -> int:
    try:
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
