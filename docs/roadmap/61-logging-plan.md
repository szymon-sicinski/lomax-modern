# 61 — Log files, log sharing from the launcher, richer debug logging

Status: **implemented** (cards L1-L7; decisions of 2026-12-29 in §7). Not part of 0.8.
How to use it: [runbook, "Sending a log"](../runbook.md#9-sending-a-log); rules for code:
[development.md](../development.md#logging-rules). The text below is the plan as decided; the
"As built" notes say where the code differs.
Maintainer request (2026-12-29): *"I want easier way of sending logs from the
launcher, lets save all logs into the files so i can easily copy and send them.
Consider expanding logging to make easier debugging."*

## 1. What exists today (measured on `main` 38ec7fc)

This table is the starting point, before L1-L5. L5 replaced `launcher.log` and `core.log_path`
with the session log of §2.2 and added the log buttons.

| Fact | Where |
|---|---|
| The launcher writes **one** `launcher.log` beside the config file, opened with mode `"w"`, so **every launch overwrites the last** one. It holds only what the child `play` process prints. | `launcher/core.py::log_path`, `launcher/gui.py::_open_log` |
| The path is refused inside the game folder (`is_inside_tree`). Keep this rule. | `launcher/core.py::log_path` |
| The GUI shows the last 500 lines (`LOG_LINES`) and has a **Copy report** button (settings/detection report), but no button for the log. | `launcher/gui.py` |
| A windowed frozen exe gets `launcher.log` in `user_data_dir()` for its own stdout/stderr (appends, no cap). | `_console.py` |
| The game and tools talk through ~199 `print()` calls in `cli.py`; there is **no** `logging` use anywhere in `src/`. No levels, no timestamps, no file written by `play` itself (a direct `lomax-modern play` from a shell leaves nothing behind). | `cli.py` |
| A frame-timing aid exists: `PerfClock`, `format_line`, `summarise` (percentiles). Reuse it for the perf summary. | `perf.py` |
| Debug flags (`DebugOptions`) are already mirrored by the launcher's `play_argv`. | `cli.py` ~1011 |

Consequence: the three asks (file per run, share button, richer content) are
mostly **new plumbing around `print`**, not a rewrite of the game.

## 2. Design

### 2.1 Where logs live (outside the game folder)

`_console.user_data_dir() / "logs"` (Windows `%LOCALAPPDATA%\lomax-modern\logs`,
else `$XDG_STATE_HOME/lomax-modern/logs`, default `~/.local/state/lomax-modern/logs`).
One new function, `log_dir()`, honours an env override `LOMAX_LOG_DIR` for tests.
It refuses a path inside the game folder, the same rule as `log_path` today.
Files: `lomax-YYYYMMDD-HHMMSS-<pid>.log`; the newest is also reachable as
`latest.log` (a copy-free pointer: a text file, not a symlink, because Windows).

### 2.2 Who writes it

Both processes write, to **different files**, so nothing interleaves:

- `play` (and every other subcommand) writes its own run log from a new module
  `lomax_modern/runlog.py`, set up first thing in `cli.main`. A run started from
  a shell and one started by the launcher behave the same.
- The launcher keeps appending the child's stdout/stderr to its own session log
  (`launcher-…log`), so a crash of the child that never reached the logger
  (import error, segfault) is still captured. The launcher log replaces the
  overwrite-on-launch `launcher.log`.

The standard-library `logging` module is used, with a `QueueHandler` →
`QueueListener` thread writing the file, so the game thread only enqueues a
record (no file I/O, no formatting on the frame thread). Console output stays
as it is (the existing `print`s are converted gradually, user-facing ones stay).

As built (L5): the session log is one `launcher-YYYYMMDD-HHMMSS-<pid>.log` per launcher
window, redacted line by line, capped and swept like the run logs. "Newest run log" leaves
out the launcher's own run logs (`flags: (none)` or `launcher`). The crash warning is the
`PREVIOUS RUN` rule applied by the launcher to the finished runs of other processes; it is
re-checked when the game exits. Closing the launcher while the game runs ends the game, so
that run is flagged too, at the next launcher start.

### 2.3 Rotation and size cap

- Keep the newest **10** run logs **and** at most **20 MiB** in total; delete
  oldest first at start-up (a start-up sweep, never during play).
- One run log is capped at **5 MiB**, in one file: when the cap bites, a line
  that says `log truncated` is written and later lines are not. The last 128 KiB
  are held back for `RUN END` / `RUN CRASH`, so a long run is not mistaken for a
  crash. (L1 chose this over a `RotatingFileHandler` backup, which would have
  doubled the per-run size or lost the header.)
- A per-line cap of 2 000 characters (long reprs are cut with `…`).

### 2.4 Content (what a log contains)

Header block (once, `INFO`): lomax-modern version and git commit (`git rev-parse
--short HEAD` when run from a checkout, else the frozen build's embedded id);
OS and release; Python and architecture; SDL / pygame-sdl2 library versions;
video: chosen driver, window and surface size, scale mode, vsync, refresh rate;
audio: device, sample rate, music mode; controllers: name, GUID prefix, button
count (no serials); the effective settings; the CLI flags; the config file path.

During play (`INFO`): level and section transitions (id, entry reason); save
events (autosave written, load, slot, success or refusal — never the save's
bytes); music change; pause/resume; map screen entry; the game-over and exit
reason.

As built (L3): the port uses SDL2 through ctypes, so the video line says
`pygame-sdl2=not-used`. The audio device is the system default
(`output=system-default`; SDL_mixer is not asked for a name). The controller GUID
prefix is its first six bytes (bus, name CRC, vendor). There is one save, so the
"slot" is the save file's name. DEBUG input counts cover level play only, one line
per 60 ticks. Spawn and despawn counts cover objects with a `spawned` flag plus
coins, lids, pot items, rising bubbles and freed lemmings.

As built (L4): frame cost is every `PerfClock` phase except the pacing sleep. A slow
frame costs more than one 60 Hz budget; the warning needs more than three. A dropped
frame is a 60 Hz slot with no picture (the pacer re-based, or an undrawn catch-up
tick). Level builds, the leave question, the title and the map are not frames. The
interval is counted in frame time, so it pauses with them. Phase `draw` is the level's
render; window conversion, upload and flip are `convert`, `upload` and `flip`.
The §2.7 benchmark is in `tests/unit/test_perf_log.py`. It is run by hand
(`LOMAX_BENCH=1`, see [development.md](../development.md)), because a shared CI
runner's noise is larger than 2 %. CI instead counts the work logging adds to a frame.

Performance (`INFO`, one line every **10 s** and one at exit, not per frame):
frames, mean/p50/p95/p99/max frame cost, dropped frames, the worst phase (from
`PerfClock`), and the count of slow frames over the budget. A slow frame over
**3× budget** logs one `WARNING` line, rate limited to 1 per second.

Problems: every `warnings.warn` and `WARNING`; every uncaught exception with the
**full traceback** (`sys.excepthook`, `threading.excepthook`, and `faulthandler`
for native crashes, through the side file described below).

Crash marker: the first line of a run is `RUN START <id>`; a clean exit writes
`RUN END ok exit=0 duration=…`. A log that has `RUN START` and no `RUN END` was
a crash or a kill; the **next** start writes `PREVIOUS RUN <file> ended without
RUN END (crash or kill)` and the launcher shows a warning mark on that file.
The crash case also writes `RUN CRASH` and the traceback before exit where Python still can.

`faulthandler` writes from C and cannot pass through the filter of §2.6, so L2
points it at `lomax-….fault` beside the log. `runlog.recover_faults()` redacts
that file into the log and deletes it: at the next start, or when a run closes.
Whatever reads a log for sharing (L5) calls it first.

### 2.5 Debug level toggle

Levels `INFO` (default) and `DEBUG`. Switches, in priority order: `--log-level
{info,debug}` on every subcommand, env `LOMAX_LOG_LEVEL`, a launcher checkbox
**Debug log** saved in the `launcher` block of the config (additive key, old
files stay valid, same pattern as FL61). `DEBUG` adds: input events summary per
second (counts, not keys), entity spawn/despawn counts per section, audio
queue state, config resolution, every save-file read decision. It still never
logs per-frame lines; the debug cap on a run is the same 5 MiB.

### 2.6 Privacy

A `redact()` filter runs on the worker thread (not the frame thread), on every
record, before it reaches the file:

- the home directory is replaced with `~` (and `%USERPROFILE%`, `%LOCALAPPDATA%`
  forms on Windows, case-insensitively); the user name is replaced elsewhere;
- anything that looks like a token (`ghp_…`, `github_pat_…`, `Bearer …`,
  `x-access-token:…@`, long base64/hex runs of ≥32 chars) becomes `<redacted>`;
- environment variables are **never dumped**; only an allowlist (`DISPLAY`,
  `XDG_SESSION_TYPE`, `SDL_VIDEODRIVER`, `LOMAX_*`) is logged;
- no game bytes and no game text: file **names** and sizes of game files only
  as already printed by `doctor` (no hashes of copyrighted binaries, per
  AGENTS.md rule 1), never contents, never extracted strings or dialogue;
- the game folder is logged as `<game>/…` relative paths, not the full path.

As built (L2, `redact.py`): a user or machine name of one or two characters is
replaced only as a whole word. A run of 32 or more base64 characters is redacted
when one unbroken piece is that long, or when it switches between letters and
digits or cases as often as a random string does, so long paths and test names
stay readable. That is a heuristic: a secret made of short, word-like pieces
would pass.

### 2.7 No frame-time cost

- Records are created with lazy `%`-args; `isEnabledFor(DEBUG)` guards every
  hot-path call; no logging inside the per-tick update or per-pixel draw.
- Formatting, redaction and file writes happen on the `QueueListener` thread.
- The queue is bounded (10 000); when full, **records are dropped and counted**
  (`dropped N log lines` is written later) rather than blocking the frame.
- Acceptance is measured, not asserted: a benchmark test runs the existing
  frame loop headless with logging on and off and requires the difference in
  mean frame cost to be < 2 % (and the p99 not above the budget).

### 2.8 Launcher UI

New buttons beside **Copy report** (label, then behaviour):

| Button | Behaviour |
|---|---|
| **Open log folder** | opens `log_dir()` with `os.startfile` / `xdg-open` / `open`; creates it first |
| **Copy latest log** | copies the newest run log text to the clipboard (header, last 2 000 lines if larger, with a `[... N earlier lines omitted]` line); message "Copied N lines" |
| **Save log bundle…** (optional, Q5) | writes one `lomax-log-bundle.txt`: report + the newest run log + the launcher log, redacted again at export; for sending in an issue |
| **Debug log** checkbox | the toggle of §2.5 |

The status line says where the log is, and flags a previous crash.
Tests drive the toolkit-free `launcher/core.py` (functions `latest_log`,
`log_tail_text`, `bundle_text`) and a fake clipboard; no Tk needed.

## 3. Build cards (decisions in §7 apply; the cards run one at a time, see §7)

| # | Card | Owner | Size | Depends on |
|---|---|---|---|---|
| L1 | `runlog.py`: queue logger, `log_dir()`, naming, rotation/size cap, start-up sweep, header block, `RUN START/END` and crash markers, excepthooks, faulthandler; wire `--log-level` and `LOMAX_LOG_LEVEL` in `cli.main` | builder | M | — |
| L2 | `redact()` filter + tests with synthetic home paths, tokens, Windows forms | builder | S | L1 |
| L3 | Content: transitions, save events, music, exit reason, controller/video/audio header facts | builder | M | L1, L2 |
| L4 | Perf summary every 10 s and at exit from `PerfClock`; slow-frame warning rate limit; the 2 % cost benchmark | builder | S | L1 |
| L5 | Launcher: session log replaces overwrite-on-launch, **Open log folder**, **Copy latest log**, debug checkbox, crash flag; core functions + tests | builder | M | L1 |
| L6 | Docs: `docs/runbook.md` "Sending a log", `docs/development.md` logging rules ("no `print` in hot paths, use `log`"), changelog fragments | builder | S | L1–L5 |
| L7 | Convert user-visible `print`s that carry diagnostics to `log.*` (mechanical, in slices by module to avoid `cli.py` collisions) | builder | M | L1 |

`hotspot: cli.py` — L1 and L7 both touch it; L7 is sliced per command and
goes after L1 merges. No card needs `specialist`.

## 4. Verification

- Unit: rotation (count and bytes), naming, redaction table, crash-marker
  detection, `latest_log`, `log_tail_text` truncation, bundle contents, queue-full drop count.
- Integration (headless, synthetic fixture only): a `play` smoke run produces a
  log whose header has every §2.4 field and ends in `RUN END ok`; a run that
  raises produces a traceback and **no** `RUN END`.
- Privacy test: run with `HOME`/`USERPROFILE` set to a unique marker and a fake
  token in env and args; grep the log for both and require zero hits.
- Frame cost: §2.7 benchmark.
- Standard gate: `python -m compileall -q src tests`, `python -m pytest tests -m "not realgame" -q`.

## 5. Risks

| Risk | Mitigation |
|---|---|
| Logging slows the 60 fps loop | queue + listener thread, bounded queue, benchmark gate |
| A log leaks a path, name or token | redaction on the writer, allowlisted env, privacy test, redact again at bundle export |
| Disk fills | 5 MiB per run, 10 files / 20 MiB total, sweep at start |
| `cli.py` merge collisions | L7 sliced per module, after L1 |
| Windowed exe has no stdout | file logging does not depend on stdout; `_console` stays as the fallback |
| Two processes, two logs confuse users | one button copies the newest of the run logs; the bundle includes both |

## 6. Questions for the maintainer (recommended answer first)

1. **Log location.** `…/lomax-modern/logs` in the per-user state folder
   (`%LOCALAPPDATA%` / `~/.local/state`)? *Recommended: yes.* Alternative: next to the config file.
2. **Retention.** Keep the last 10 runs, 20 MiB total, 5 MiB per run?
   *Recommended: yes.* The alternative is fewer files and a smaller cap.
3. **Default level.** INFO by default, DEBUG on a checkbox/flag?
   *Recommended: yes*, with the checkbox saved in the config.
4. **Copy latest log** copies the newest **run** log, cut to the last 2 000 lines
   with a header always kept? *Recommended: yes.* Alternative: copy the whole file whatever its size.
5. **Save log bundle…** (report + run log + launcher log in one file) in
   addition to the two requested buttons? *Recommended: yes*, because one attachment
   is easier to send than three.
6. **Privacy.** Replace home path with `~`, redact tokens, never dump the
   environment, show the game folder as `<game>/…`? Anything else you want
   hidden (for example the machine name)? *Recommended: also hide the machine
   name and user name everywhere.*
7. **Direct `play` from a shell also writes a log?** *Recommended: yes*, same
   code path; `--no-log` switches it off for tests and scripts.
8. **Start now with L1** (the base) while the other cards wait for answers 4–6?
   *Recommended: yes*, L1 does not depend on them.

## 7. Decisions (maintainer, 2026-12-29)

The maintainer answered **"Do as recommended"** to all eight questions of §6.
Binding consequences:

| Q | Decision | Effect on the plan |
|---|---|---|
| 1 | Logs in the per-user state folder, `<user_data_dir>/logs` | §2.1 as written |
| 2 | 10 runs, 20 MiB total, 5 MiB per run | §2.3 as written |
| 3 | INFO by default; DEBUG by flag, env or launcher checkbox saved in the config | §2.5 as written |
| 4 | **Copy latest log** copies the newest run log: header kept, last 2 000 lines | §2.8 as written |
| 5 | **Save log bundle...** is **in scope** (no longer optional) | belongs to L5 |
| 6 | Redact paths and tokens **and hide the machine name and the user name everywhere** | §2.6 gains the machine name (hostname, `COMPUTERNAME`, `socket.gethostname()`) and the OS user name; they become `<host>` and `<user>` in every record, the header, tracebacks and the bundle. Acceptance item of **L2** |
| 7 | A `play` run from a shell also writes a log; `--no-log` switches it off | §2.2; `--no-log` is part of L1 |
| 8 | Start with L1 | L1 first |

Extra requirements added with the decisions:

- **Launcher fit.** The launcher was rebuilt for small screens (PR #389). The new
  buttons (**Open log folder**, **Copy latest log**, **Save log bundle...**) and the
  **Debug log** checkbox must fit its bottom bar at 125-200 % display scaling, and
  the existing Windows layout test must cover them and pass.
- **Frozen builds.** The git commit shown in the log header must also work in a
  frozen (PyInstaller) build, where there is no `.git`: the build embeds the id and
  the header reads it; a test covers the checkout path and the frozen path
  (simulated with `sys.frozen`).
- **No name leak in tests.** The privacy test of §4 also sets a unique machine-name
  and user-name marker and requires zero hits.

### Card order (one at a time, because `cli.py` is a hotspot)

`L1 -> L2 -> L3 -> L4 -> L5 -> L7 -> L6`. Each card starts after its parent's PR is
merged. Every card: the worker writes the code itself, opens a PR against `main`,
ends with a review request to `reviewer`, uses signed commits and a merge commit,
and does not bump the version, tag or release.
