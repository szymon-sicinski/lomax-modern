"""The "Recordings" part of the launcher's debug options (tkinter; logic in ``recordings``)."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, font, ttk

from ..engine import recording as rec
from ..exe_tables import ExeLayoutError
from . import core, recordings

POLL_MS = 100
COLUMNS = (  # id, heading, width in 100 % pixels
    ("level", "Level", 170),
    ("date", "Date", 75),
    ("length", "Length", 45),
    ("outcome", "Outcome", 70),
    ("build", "Build", 60),
    ("replays", "Replays", 90),
)
STYLE = "Recordings.Treeview"


class RecordingsPanel:
    """Built into ``parent``; folded away until asked for.

    ``app`` is the launcher: its settings, ``message``, ``launch_recording`` and ``_confirm``.
    """

    def __init__(self, parent: ttk.Frame, app) -> None:
        self.app = app
        self.root = app.root
        px = app._px
        self.job: recordings.VerifyJob | None = None
        self.queue: dict[str, recordings.Entry] = {}
        self.entries: list[recordings.Entry] = []
        self.shipped: list[recordings.Entry] = []
        self.levels: list[recordings.Level] = []
        self.rows: list[recordings.Row] = []
        self.record_buttons: dict[str, ttk.Button] = {}
        self.verdicts = recordings.Verdicts(None, None)
        self.folder = None
        self._game: str | None = None
        self._running = False
        self._before: set[str] | None = None
        self._target: str | None = None
        self._awaiting: str | None = None
        self._poll_pending: str | None = None

        ttk.Checkbutton(parent, text="Record my play", variable=app.record_play).pack(
            anchor="w", padx=4, pady=(6, 0)
        )
        ttk.Label(parent, text=recordings.SAVE_NOTE, wraplength=px(600)).pack(
            anchor="w", padx=4
        )
        self.button = ttk.Button(parent, text="Show recordings", command=self.toggle)
        self.button.pack(anchor="w", padx=4, pady=2)
        body = self.body = ttk.Frame(parent)

        self.summary = tk.StringVar()
        ttk.Label(body, textvariable=self.summary, wraplength=px(600)).pack(anchor="w", padx=4)
        self.only_missing = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            body,
            text="Only levels still missing",
            variable=self.only_missing,
            command=self._show_coverage,
        ).pack(anchor="w", padx=4)
        ttk.Label(body, text=recordings.RECORD_NOTE, wraplength=px(600)).pack(
            anchor="w", padx=4
        )
        self.grid = ttk.Frame(body)
        self.grid.pack(fill="x", padx=4, pady=4)

        linespace = font.nametofont("TkDefaultFont", root=self.root).metrics("linespace")
        ttk.Style(self.root).configure(STYLE, rowheight=linespace + px(6))
        table = ttk.Frame(body)
        table.pack(fill="x", padx=4)
        self.tree = ttk.Treeview(
            table,
            style=STYLE,
            columns=[name for name, _, _ in COLUMNS],
            show="headings",
            height=6,
            selectmode="extended",
        )
        for name, heading, width in COLUMNS:
            self.tree.heading(name, text=heading, anchor="w")
            self.tree.column(name, width=px(width), minwidth=px(40), anchor="w")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="x", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._show_detail())

        actions = ttk.Frame(body)
        actions.pack(fill="x", padx=4, pady=2)
        self.actions = {}
        for text, command in (
            ("Verify", self.verify_selected),
            ("Delete...", self.delete_selected),
            ("Export as zip...", self.export_selected),
            ("Select all", self.select_all),
            ("Open folder", self.open_folder),
        ):
            button = ttk.Button(actions, text=text, command=command)
            button.pack(side="left", padx=(0, px(4)))
            self.actions[text] = button
        self.detail = tk.StringVar()
        ttk.Label(body, textvariable=self.detail, wraplength=px(600)).pack(anchor="w", padx=4)

    # -- showing -------------------------------------------------------------

    @property
    def shown(self) -> bool:
        return bool(self.body.winfo_manager())

    def toggle(self) -> None:
        if self.shown:
            self.body.pack_forget()
            self.button.configure(text="Show recordings")
        else:
            self.body.pack(fill="x")
            self.button.configure(text="Hide recordings")
            self.reload()

    def game_changed(self) -> None:
        """The game folder setting may differ: reload an open panel."""
        if self.shown and self.app.settings.game_dir != self._game:
            self._stop_job(requeue=False)
            self.reload()

    def _load(self) -> None:
        """Read the folders, the level table and the kept verify results."""
        self._game = self.app.settings.game_dir
        status = core.validate_install(self._game)
        root = status.root
        self.folder = rec.recordings_dir(game_dirs=(None if root is None else str(root),))
        self.levels = []
        if root is not None:
            try:
                from .. import cli  # lazy: cli imports this package

                self.levels = recordings.levels(cli._read_exe_table(root))
            except (ExeLayoutError, OSError, ValueError, LookupError):
                pass
        self.entries = recordings.scan(self.folder)
        self.shipped = recordings.scan(rec.committed_dir(), committed=True)
        self.verdicts = recordings.Verdicts(self.folder, self._game)

    def reload(self) -> None:
        self._load()
        self._verify_unchecked()
        self.redraw()

    def redraw(self) -> None:
        self._show_coverage()
        self._show_list()

    def _names(self) -> dict[str, str]:
        return {level.level_id: level.name for level in self.levels}

    def _show_coverage(self) -> None:
        everything = [*self.entries, *self.shipped]
        self.rows = recordings.coverage(self.levels, everything, self.verdicts.of(everything))
        if not self.levels:
            self.summary.set("Choose a usable game folder to list its levels.")
        else:
            text = recordings.summary(self.rows)
            waiting = len(self.queue) + (0 if self.job is None else len(self.job.pending))
            if waiting:
                text += f"\nChecking {waiting} recording(s)..."
            self.summary.set(text)
        focused = next(
            (k for k, b in self.record_buttons.items() if b is self.root.focus_get()), None
        )
        for child in self.grid.winfo_children():
            child.destroy()
        self.record_buttons = {}
        shown = [r for r in self.rows if not (self.only_missing.get() and r.covered)]
        for at, row in enumerate(shown):
            ttk.Label(self.grid, text=row.level.name).grid(row=at, column=0, sticky="w")
            ttk.Label(
                self.grid,
                text=recordings.STATUS_TEXT[row.status],
                foreground="green" if row.covered else "red",
            ).grid(row=at, column=1, sticky="w", padx=self.app._px(8))
            if not row.covered:
                button = ttk.Button(
                    self.grid, text="Record", command=lambda r=row: self.record(r.level)
                )
                button.grid(row=at, column=2, sticky="w", pady=1)
                if self._running:
                    button.state(["disabled"])
                self.record_buttons[row.level.level_id] = button
        if focused in self.record_buttons:
            self.record_buttons[focused].focus_set()

    def _show_list(self) -> None:
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        names, current = self._names(), rec.commit_id()
        for entry in self.entries:
            verdict = self.verdicts.get(entry)
            if entry.key in self.queue or (self.job and entry in self.job.pending):
                replays = "checking..."
            else:
                replays = "not checked" if verdict is None else verdict.text
            outcome = entry.outcome + (" (debug)" if entry.debug else "")
            build = entry.commit[:9] + (" *" if entry.commit == current != "unknown" else "")
            self.tree.insert(
                "",
                "end",
                iid=entry.key,
                values=(
                    names.get(entry.level_id, entry.level_id),
                    entry.date[5:],  # the year is in the detail line
                    entry.length,
                    outcome,
                    build,
                    replays,
                ),
            )
        self.tree.selection_set([k for k in selected if self.tree.exists(k)])
        self._show_detail()

    def selected(self) -> list[recordings.Entry]:
        keys = set(self.tree.selection())
        return [e for e in self.entries if e.key in keys]

    def _show_detail(self) -> None:
        chosen = self.selected()
        if not self.entries:
            text = "No recordings yet."
        elif len(chosen) != 1:
            text = f"{len(chosen)} selected. Build with * = this build."
        else:
            entry, verdict = chosen[0], self.verdicts.get(chosen[0])
            text = f"{entry.date}: {entry.path.name}"
            if entry.debug:
                text += f"\nDebug options: {', '.join(entry.debug)}"
            if verdict is not None and verdict.reason:
                text += f"\n{verdict.reason}"
        self.detail.set(text)

    # -- actions -------------------------------------------------------------

    def record(self, level: recordings.Level) -> None:
        self.app.launch_recording(level.level.section, level.level.sublevel)

    def select_all(self) -> None:
        self.tree.selection_set(self.tree.get_children())

    def verify_selected(self) -> None:
        chosen = self.selected()
        if not chosen:
            self.detail.set("Select recordings to verify.")
            return
        self.queue.update({e.key: e for e in chosen})
        self._start_job()
        self.redraw()

    def delete_selected(self) -> None:
        chosen = self.selected()
        if not chosen:
            self.detail.set("Select recordings to delete.")
            return
        what = chosen[0].path.name if len(chosen) == 1 else f"{len(chosen)} recordings"
        if not self.app._confirm("Delete recordings", f"Delete {what}? This cannot be undone."):
            return
        self._stop_job(requeue=True)
        for entry in chosen:
            self.queue.pop(entry.key, None)
        failed = recordings.delete(chosen, self.verdicts)
        self.reload()
        if failed:
            self.detail.set(f"Could not delete: {', '.join(failed)}")

    def export_selected(self) -> None:
        chosen = self.selected()
        if not chosen:
            self.detail.set("Select recordings to export.")
            return
        folder = filedialog.askdirectory(
            title="Folder for the zip", mustexist=True, parent=self.root
        )
        if not folder:
            return
        try:
            path, count = recordings.export_zip(chosen, folder, self._game)
        except (OSError, ValueError) as exc:
            self.detail.set(f"Cannot export: {exc}")
            return
        self.detail.set(f"{count} recording(s) exported to {path}")

    def open_folder(self) -> None:
        self._load_folder_if_needed()
        if self.folder is None:
            self.detail.set("The recordings folder is inside a game folder: not used.")
            return
        try:
            core.open_folder(self.folder)
        except OSError as exc:
            self.detail.set(f"Cannot open {self.folder}: {exc}")

    def _load_folder_if_needed(self) -> None:
        if self.folder is None:
            self._load()

    # -- verifying -----------------------------------------------------------

    def _verify_unchecked(self) -> None:
        """Queue the completed recordings that have no result for this build."""
        for entry in [*self.entries, *self.shipped]:
            busy = self.job is not None and entry in self.job.pending
            if entry.completed and not busy and self.verdicts.get(entry) is None:
                self.queue[entry.key] = entry
        self._start_job()

    def _start_job(self) -> None:
        if self.job is not None or self._running or not self.queue or not self.levels:
            return
        entries = list(self.queue.values())
        self.queue.clear()
        try:
            self.job = recordings.VerifyJob(self._game, entries)
        except OSError as exc:
            self.detail.set(f"Cannot start the check: {exc}")
            return
        self._poll_pending = self.root.after(POLL_MS, self._poll)

    def _poll(self) -> None:
        self._poll_pending = None
        if self.job is None:
            return
        results, over = self.job.poll()
        for entry, verdict in results:
            self.verdicts.put(entry, verdict)
            self._tell_if_awaited(entry, verdict)
        if over:
            self.job = None
            self._start_job()
        else:
            self._poll_pending = self.root.after(POLL_MS, self._poll)
        if results:
            self.redraw()

    def _tell_if_awaited(self, entry: recordings.Entry, verdict: recordings.Verdict) -> None:
        if entry.key != self._awaiting:
            return
        self._awaiting = None
        name = self._names().get(entry.level_id, entry.level_id)
        if verdict.passed:
            text = f"{name}: it counted, the recording completes the level and replays."
        else:
            text = f"{name}: completed, but did NOT count: {verdict.text}. {verdict.reason}"
        self.app.message.set(text)

    def _stop_job(self, *, requeue: bool) -> None:
        if self._poll_pending is not None:
            self.root.after_cancel(self._poll_pending)
            self._poll_pending = None
        if self.job is not None:
            if requeue:
                self.queue.update({e.key: e for e in self.job.pending})
            self.job.stop()
            self.job = None
        if not requeue:
            self.queue.clear()

    # -- the game run ----------------------------------------------------------

    def game_started(self, *, recording: bool, target: str | None) -> None:
        """Checks wait while the game runs (it needs the processor)."""
        self._running = True
        self._awaiting = None
        self._stop_job(requeue=True)
        self._before = None
        self._target = target
        if recording:
            self._load()
            self._before = {e.key for e in self.entries}
        if self.shown:
            self.redraw()

    def game_finished(self) -> str | None:
        """What the run recorded, or ``None`` if it was not a recording run."""
        self._running = False
        before, self._before = self._before, None
        if before is None:
            if self.shown:
                self.reload()
            return None
        self._load()
        new = [e for e in self.entries if e.key not in before]
        done = [e for e in new if e.level_id == self._target and e.completed]
        self._awaiting = done[-1].key if done else None
        text = recordings.run_report(new, self._names(), self._target)
        self.queue.update({e.key: e for e in new if e.completed})
        if self.shown:
            self._verify_unchecked()
            self.redraw()
        else:
            self._start_job()
        return text

    def close(self) -> None:
        self._stop_job(requeue=False)
