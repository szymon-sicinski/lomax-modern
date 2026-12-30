# Speeding up the automated tests: measurements and a proposal

Status: **decided; options A, B and I are in (section 8).** Sections 1 to 7 are the
proposal as written before that, measured on `main` at `38ec7fc` (the 0.8.0 tree),
2026-12-29; "now" in them means before the change.

Marks: **[measured]** = a number from a command or the GitHub API shown in
section 7; **[derived]** = computed from measured numbers; **[estimate]** = a
forecast that a trial run must confirm.

## 1. Summary

1. The non-realgame suite is **6,839 tests; 773 s serial** on the agent sandbox
   (6 CPUs) and **688–851 s per Python version** in CI. Both are one pytest process.
   [measured]
2. **`pytest-xdist` is safe here and removes most of the wait.** Same 6,818 passed /
   21 skipped as serial in every mode; `-n 6 --dist worksteal` took **151 s (5.1×
   faster)**, `-n 6` with the default scheduler 238–255 s. [measured]
3. **The time is concentrated.** 151 tests (2 %) take 78 % of the time; 16 tests take
   32 %; five files (`test_solve`, `test_titlescreen`, `test_rumble_play`,
   `test_hotplug`, `test_bonus_flow`) take 56 %. [measured]
4. **CI runs every PR head twice.** `tests.yml` triggers on `push: ["**"]` *and*
   `pull_request`: 195 push runs plus 97 PR runs in 6 days, 2 runs per head, each
   4 Python jobs of about 12 min. That is about 240 runner-hours in 6 days.
   [measured, derived]
5. **The realgame suite is far heavier than the unit suite and only the sandbox can
   run it** (CI has no game files): 16 min with `-n 6`; one file,
   `test_bridge_backdrop_real.py`, is 48 % of it. [measured]
6. **The 10 realgame failures in the sandbox are an environment gap, not bugs**
   (`XDG_RUNTIME_DIR` unset). [measured]
7. **Windows is covered only by the release build.** Its unit-test step took
   701–966 s, the same as Linux. A nightly Windows run costs about 15 runner-min a day.
   [measured]

Recommended first step (section 5): turn on `-n auto --dist worksteal` for agents and
CI, and drop the duplicate push/PR runs. Neither removes a single test or a single
check from the merge gate.

## 2. Measurements

### 2.1 Agent sandbox (6 CPUs; Python 3.14.11, pytest 9.2, xdist installed in a venv)

| Run | Command (after `-q -p no:cacheprovider`) | Result | Wall |
|---|---|---|---|
| Collect only, non-realgame | `--collect-only -m "not realgame"` | 6,839 of 7,660 selected | 10.8 s |
| Collect only, realgame | `--collect-only -m realgame` | 821 selected | 2.2 s |
| Serial, non-realgame | `-m "not realgame"` | 6,818 passed, 21 skipped | **773 s** |
| xdist 3 workers | `-n 3` | 6,818 passed, 21 skipped | 336 s (2.3×) |
| xdist 6 workers, default `load` | `-n 6` | 6,818 passed, 21 skipped | 238–255 s (3.0–3.2×) |
| xdist 6 workers, `worksteal` | `-n 6 --dist worksteal` | 6,818 passed, 21 skipped | **151 s (5.1×)** |
| Serial without the 5 slowest files | `-k "not test_solve and not titlescreen and not rumble_play and not hotplug and not bonus_flow"` | 6,568 passed, 20 skipped | 344 s |
| xdist 6 workers, realgame | `-n 6 -m realgame`, `LOMAX_GAME_DIR` set | 816 passed, 10 failed, 9 skipped | **957 s (16 min)** |
| Serial, realgame | `-m realgame` | stopped at 25 % after 33 min, same `FFFFF FFFFF` at the same place | not finished |

Notes.

- The skips are the Tk/no-display, Windows-only and opt-in virtual-pad tests; they are
  the same in every mode.
- Collection costs about 11 s once; under xdist every worker collects, in parallel, so
  each run pays about 11 s of start-up. For one-file iteration that is the dominant
  cost, so `-n` should not be baked into `addopts` (question 2).
- Serial realgame was stopped because it would have run about an hour. The sum of
  per-test times of the xdist run is 2,831 s (47 min), so a serial run is **about
  47 min [derived]**; treat it as an upper bound, since the per-test times were taken
  under 6-way CPU contention.
- 16 min under `-n 6` is far from 47/6 = 8 min because one file's nine parametrised
  tests run 102–216 s each (section 2.3).

### 2.2 Where the non-realgame time goes (junit XML of a `-n 6` run, per-test times)

Sum of per-test times 833 s over 6,839 tests. [measured]

| Threshold | Tests | Time | Share |
|---|---|---|---|
| ≥ 10 s | 16 | 270 s | 32 % |
| ≥ 5 s | 38 | 420 s | 50 % |
| ≥ 1 s | 151 | 647 s | 78 % |
| ≥ 0.1 s | 518 | 783 s | 94 % |
| top 50 | 50 | 474 s | 57 % |

| File | Tests | Time | Share |
|---|---|---|---|
| `test_solve` | 37 | 184 s | 22 % |
| `test_titlescreen` | 122 | 86 s | 10 % |
| `test_rumble_play` | 29 | 75 s | 9 % |
| `test_hotplug` | 21 | 57 s | 7 % |
| `test_bonus_flow` | 41 | 54 s | 6 % |
| `test_cli_play_map` | 36 | 38 s | 5 % |
| `test_level_change_prepare` | 7 | 30 s | 4 % |
| `test_unlock_map`, `test_bonus_milestone`, `test_mapscreen_draw`, `test_cli_play_title`, `test_section_palette` | | 23, 23, 18, 18, 17 s | 2–3 % each |

The ten slowest files are 70 % of the time. The 265 files together run 6,839 tests, so
the remaining 255 files are 30 %.

### 2.3 `--durations`, top of the list

Serial run, non-realgame (top of `--durations=50`; section 7 has the command):

| s | Test |
|---|---|
| 29.4 | `test_solve::test_mutation_pads_off_the_pad_level_is_exhausted` |
| 23.0 | `test_solve::test_cli_solve_collect_and_coins_options` |
| 22.9 | `test_solve::test_mutation_ropes_off_the_rope_level_is_exhausted` |
| 21.1 | `test_solve::test_reach_reports_what_was_tried` |
| 20.4 | `test_unlock_map::test_an_unlocked_run_without_a_save_is_a_new_game_and_creates_none` |
| 16.0 | `test_bonus_milestone::test_six_sections_earn_six_bonuses_with_both_saves_and_the_cursor_wraps` |
| 14.2 / 14.0 | `test_bonus_flow::test_esc_then_cancel_leaves_the_bonus_as_it_was_tick_for_tick[esc / no]` |
| 13.2 | `test_rumble_play::test_focus_loss_stops_and_the_question_is_silent` |
| 13.0 | `test_solve::test_a_jumppad_is_the_only_link_solve_finds_it_and_slice_replays` |
| 11.7 | `test_hotplug::test_hot_plug_across_the_screens_of_one_game` |
| 8.4 × 4 | `test_hotplug::test_level_and_bonus_hot_plug[…]`, four near-identical parametrisations |

Realgame, `-n 6` (top):

| s | Test |
|---|---|
| 102–216 (nine runs) | `test_bridge_backdrop_real::test_the_backdrop_is_on_every_frame_of_every_crossing[plane-section]` |
| 73.9 | `test_backdrop_top_real::test_no_row_ends_at_the_original_width` (plus a 27 s *setup*) |
| 57.3 | `test_map_milestone_real::test_every_section_finished_then_a_restart_shows_the_save` |
| 30–43 (ten runs) | `test_bonus_milestone_real::test_an_idle_bonus_level_is_drawn_and_times_out[n-width]` |
| 25–32 | `test_static_bake_real::test_400_baked_frames_equal_the_plain_frames[…]` |

By file: `test_bridge_backdrop_real` 1,352 s (48 % of realgame), `test_bonus_milestone_real`
369 s (13 %), `test_static_bake_real` 254 s (9 %), `test_map_milestone_real` 159 s (6 %).
Those four files are 76 %. [measured]

### 2.4 CI (GitHub Actions, public repository, so runner minutes are not billed)

From the 40 newest `pull_request` runs and the last 292 `tests` runs. [measured]

| Item | Value |
|---|---|
| Job time, `test (3.10)` | median 884 s (min 708, max 1,047) |
| Job time, `test (3.11)` / `3.12` / `3.13` | median 723 / 758 / 733 s |
| Unit-test step, 3.10 / 3.11 / 3.12 / 3.13 | median 851 / 688 / 736 / 696 s |
| Everything else in a job (apt SDL2 13 s, install 4 s, compile 1 s, conformance, smoke) | about 20 s |
| Whole run, wall (slowest of 4 jobs) | 748–1,058 s, median about 915 s |
| `native` job | 4–11 s |
| `tests` runs in 6 days (23–29 Dec) | 292: 195 `push`, 97 `pull_request` |
| Branches / distinct heads | 94 / 196, mean 2.09 heads per branch |
| Runs per PR head | 2 (one `push`, one `pull_request`), each 4 jobs |

Derived: 292 runs × 4 jobs × about 12.5 min ≈ **14,600 job-minutes ≈ 243 runner-hours
in 6 days**. About half of it is the duplicate `push` run on a branch that also has a PR.

Release build (`build.yml`, `workflow_dispatch` or a `v*` tag only): Windows job 746–1,006 s
with a **unit-test step of 701–966 s**; Linux job 852–1,420 s with a unit-test step of 761–927 s. Of the
build runs listed by the API on 29 Dec, two (14:06 and 15:57) failed in the Windows
unit-test step while Linux passed, which is the 0.8.0 gap. [measured]

### 2.5 How often the same suite runs per card

Per card, by the rules in `AGENTS.md` and the observed workflow triggers:

| Who | Full non-realgame runs | Source |
|---|---|---|
| Builder | at least 1 before the push, plus repeats after each fix | `AGENTS.md` workflow; the repeat count is **not measured** (agent logs are not mounted) |
| Reviewer | not measured | see below |
| CI | 8 jobs per head (2 triggers × 4 Pythons), and a head is pushed again after each review round | measured: 2.09 heads per branch |

Board data for the last 7 days (read-only copy of the kanban DB) [measured]: 134
`review_requested` events; **builder** runs ending in review average **51 min**; the
**reviewer** completes in an **average of 4.5 min** (136 completions) and sends 11 cards
back. A reviewer who averages 4.5 min cannot be running a 13-minute serial suite on every
card, so full re-runs by reviewers look rare; this is an inference, not a log reading
(question 5).

Realgame has **no CI copy**: whoever runs it (builder or reviewer, in the sandbox) is the
only run, which is why 16 min with xdist (and about 47 min without) matters more than the
unit-test time.

### 2.6 Parallel safety

- **xdist, one machine:** `-n 3`, `-n 6` (both schedulers) gave 6,818 passed / 21 skipped,
  identical to the serial run. Realgame under `-n 6` failed the same 10 tests as the
  serial run did at the same position. [measured]
- **Shared state:** no test wrote to `$HOME` (no `~/.local/state`, no `~/.config` after
  all runs) and `git status` was clean afterwards. `tests/conftest.py` touches
  `tests/__init__.py`, harmless in parallel. [measured]
- **Concurrent cards:** each card has its own worktree and the tests use `tmp_path`, so
  there is no shared file to collide on. What is *not* measured is two or more full
  xdist runs on the same 6 CPUs at once: they would each slow down, and the 5.1× above
  assumes the machine is otherwise idle. [not measured]
- **Windows with xdist** was not measured here (worker start-up is slower with
  `spawn`). It was trialled later: section 9.
- **The 10 realgame failures** (`test_bonus_milestone_real` widescreen ×5,
  `test_bonus_start_real` ×5): `play --bonus` exits 1 with
  `error: XDG_RUNTIME_DIR is invalid or not set in the environment.` With
  `XDG_RUNTIME_DIR=/tmp SDL_VIDEODRIVER=dummy`, `test_bonus_start_real.py` gives
  6 passed in 11.5 s. `test_bonus_milestone_real.py` was not re-run. The cause is the
  sandbox environment; the fix is either two environment variables in the sandbox or
  `conftest.py` defaulting `SDL_VIDEODRIVER=dummy` (a test-only change). [measured]

## 3. Options

Savings are against the 773 s / 12–15 min CI baseline. "Quality" says what is given up.

| # | Option | Expected saving | Risk | Effort | Quality given up |
|---|---|---|---|---|---|
| A | **xdist with `--dist worksteal` for agent runs** (`pytest-xdist` in the `dev` extra, documented command) | 773 → 151 s in the sandbox (5.1×) [measured]. In CI, runners have fewer CPUs (typically 4 [estimate]): about 12 min → 4–5 min [estimate] | Low: 3 modes all identical; concurrent cards compete for 6 CPUs; Windows untested | S | None: same tests, same assertions |
| B | **Remove the duplicate trigger**: `push` only on `main` and tags, `pull_request` for the rest | About 50 % of all CI minutes (292 → about 100 runs per 6 days) [derived]; no change to the time of one run | Low: a branch without a PR gets no CI; `pull_request` tests the merge ref, not the head | S | None for a PR; the merge gate still has all checks on the head |
| C | **PR matrix on the oldest and newest Python (3.10, 3.13)**; the full 4 on `main` and nightly | 50 % of PR job minutes; wall time unchanged | Medium: a 3.11-only or 3.12-only bug is found after the merge, on `main` | S | Some coverage moves from "before merge" to "after merge"; a maintainer decision, not a free win |
| D | **Slow marker and a fast tier for iteration**: mark the 151 tests of 1 s or more `slow`; `-m "not slow"` while working, full run before the PR | Fast tier is about 186 s of 833 s [derived], under 1 min with A; builder iteration loop only | Low if the full run stays mandatory; medium if people stop running it | M (marker policy plus 151 marks, or an automatic rule in `conftest.py`) | None **if** the full run before the PR stays a rule |
| E | **Select tests by changed files** for iteration (a path map or `pytest-testmon`) | Not measured: depends on the change; the engine is shared by most tests, so a core change selects almost all of them | Medium: a missed dependency passes a broken change locally | M–L | Real, hidden unless the full run before the PR is kept |
| F | **Speed up the slow tests themselves** (profile `test_solve`, build the level once per module/session, share the loaded `Level` between the 4 `hotplug` and 5 `bonus_milestone` parametrisations; for realgame, render each crossing once instead of 9 times) | Up to 22 % of unit time sits in one file; up to 48 % of realgame in one file [measured]; how much is recoverable is **not** measured | Medium: shared state between tests is the classic source of order-dependent failures; needs a profile first | M–L | None if assertions are unchanged; check by mutation (the solver tests are mutation tests) |
| G | **Reviewer skips the full non-realgame run when CI on that head is green**; runs only the changed tests, the realgame tests that touch the change, and the diff review | Whatever a reviewer spends re-running; 4.5 min average suggests it is already small [derived] | Medium: the reviewer's run is also the *only* realgame run | S (rule) | A review run is an independent check; green CI on the head is the same suite, so for non-realgame it is a duplicate, not a second opinion |
| H | **Windows job**: nightly (and `workflow_dispatch`) running `-m "not realgame"` on `windows-latest`; a fixed 15-min cost a day. Per merge to `main` is up to about 16 runs a day [derived from 94 branches in 6 days], about 4 runner-hours a day | Not a saving: it **adds** about 15 runner-min a day (nightly) and moves the 0.8.0-type failure from release day to the next morning | Low; costs nothing in billing (public repo); a red nightly needs an owner | S | None; it adds coverage |
| I | **Sandbox environment**: `XDG_RUNTIME_DIR` and `SDL_VIDEODRIVER=dummy` set, so the realgame suite is green in the sandbox | Removes 10 false failures per run, and the re-runs they cause | Low | S | None |

What does **not** appear above on purpose: deleting or skipping tests, lowering the
frame counts of the 400-frame equality tests, a looser merge gate. None of those is
speed; each is less checking.

## 4. Combined estimate

| Where | Now | With A | With A + B (then + C) |
|---|---|---|---|
| Sandbox, non-realgame | 773 s | 151 s | n/a |
| Sandbox, realgame | about 47 min serial [derived]; 16 min with `-n 6` | 16 min; bounded by the 216 s bridge test until F | n/a |
| CI, one run (wall) | about 15 min | about 4–5 min [estimate] | same as A |
| CI, 6-day total | about 243 runner-hours | about 90 [estimate] | about 45 with B; about 22 with B + C [estimate] |

## 5. Recommendation

1. **A and I first** (one small card each, builder): add `pytest-xdist` to `dev`, document
   `python -m pytest tests -m "not realgame" -q -n auto --dist worksteal` in
   `docs/development.md` and `AGENTS.md`, and use it in `tests.yml` and `build.yml`. Make the
   realgame tests work in the sandbox. Run the first CI trial on one PR and compare with the
   numbers above before merging.
2. **B** in the same workflow edit. It halves CI load without touching what a PR must pass.
3. **H** as a nightly job plus `workflow_dispatch`, with xdist only after one trial on
   Windows shows it is safe there.
4. **F as a profiling card first** (specialist only if the builder cannot explain a
   profile), starting with `test_solve` and `test_bridge_backdrop_real`.
5. **D** only after A has been measured; if 151 s is acceptable the fast tier may not be
   worth its upkeep.
6. **C, E and G are maintainer decisions** (section 6), because each trades coverage or
   an independent check for time.

The merge gate stays as written: every CI check on the current head green, a reviewer
verdict naming that head. Nothing above removes a check from the head; C changes which
checks exist on a PR and so needs an explicit yes.

## 6. Questions for the maintainer

1. Is 151 s (sandbox) and about 4–5 min (CI) with xdist enough, or is a fast tier
   (D) still wanted on top?
2. May `-n auto --dist worksteal` be the documented default, without adding it to
   `addopts`? (In `addopts` it adds about 11 s of start-up to a one-file run.)
3. May `tests.yml` run `push` only on `main`/tags and `pull_request` for everything else
   (B)? Branches without a PR would get no CI.
4. For PRs, is a Python matrix of 3.10 + 3.13 acceptable (C), with 3.11/3.12 on `main` and
   nightly? Or do all four stay before merge?
5. Do reviewers run the full non-realgame suite today? If yes, may they rely on a green
   CI run on that head instead (G), keeping the realgame run and the diff review?
6. Realgame: must every engine card run the whole suite (16 min with xdist), or may the
   builder run the files that touch the change plus the whole suite once before the PR?
7. Windows (H): nightly, on every merge to `main`, or only before a release as now? Who
   owns a red nightly?
8. Is the sandbox allowed to set `XDG_RUNTIME_DIR` and `SDL_VIDEODRIVER=dummy`, or
   should `conftest.py` set the latter for every test?
9. How many cards may run their suites at the same time on the 6-CPU sandbox? With 5.1×
   per run, two parallel runs would each be slower; a cap or `-n 3` may be better.
10. May a profiling card on `test_solve` and `test_bridge_backdrop_real` (F) be created
    once A is in?

## 7. How these numbers were produced

Tree: `38ec7fc`; `python3 -m venv`, `pip install -e . pytest pytest-xdist`; no game bytes
written anywhere. Realgame used the retail install through `LOMAX_GAME_DIR`.

```bash
python -m pytest tests -m "not realgame" -q -p no:cacheprovider --durations=50      # serial
python -m pytest tests -m "not realgame" -q -p no:cacheprovider -n 6 --dist worksteal
python -m pytest tests -m "not realgame" -q -p no:cacheprovider -n 6 --junitxml=out.xml
LOMAX_GAME_DIR=... python -m pytest tests -m realgame -q -p no:cacheprovider -n 6 \
    --durations=50 --junitxml=real.xml
```

CI numbers come from the Actions REST API (`/actions/runs`, `/actions/runs/{id}/jobs`:
`started_at` and `completed_at` per job and step); the per-test tables from the junit
XML. Board numbers come from the `task_runs` and `task_events` tables of the kanban DB
over the 7 days to 2026-12-29. Timings are single runs on one machine, not averages, apart
from the CI rows, which are medians over 14 runs.

## 8. Decisions (maintainer, 2026-12-29) and the first trial

"Do recommended. Make test speed up as top prio."

| Q | Decision | State |
|---|---|---|
| 1 | xdist is enough; no fast tier (D) | done |
| 2 | `-n auto --dist worksteal` is the documented default, not in `addopts` | done |
| 3 | `tests.yml`: `push` only on `main` and `v*` tags, `pull_request` otherwise (B) | done |
| 4 | All four Pythons stay on PRs (no C) | unchanged |
| 5 | A reviewer may rely on green CI for the non-realgame suite on that head; still runs the realgame tests the change touches and reviews the diff (G) | written in `AGENTS.md` |
| 6 | Realgame: affected files while working, the whole suite once before the PR | written in `AGENTS.md` |
| 7 | Windows nightly (H) | done: `nightly-windows.yml`, trial in section 9 |
| 8 | Yes: `tests/conftest.py` fills in `SDL_VIDEODRIVER=dummy` (only with no display) and `XDG_RUNTIME_DIR` when unset (I) | done |
| 9 | Agents use `-n 3` on the shared 6-CPU sandbox | written in `AGENTS.md` |
| 10 | Profiling card for the slow tests (F) | done (section 10) |

Trial in the sandbox, non-realgame suite (Python 3.14.11, other cards running on the
same machine, so the times are noisy). [measured]

| Run | Result | Wall |
|---|---|---|
| `main` at `b517ebb`, serial | 6,889 passed, 21 skipped | 811 s |
| with the change, `-n 6 --dist worksteal`, three runs | 6,897 passed, 21 skipped each | 169, 222, 188 s |
| with the change, `-n 3 --dist worksteal` | 6,897 passed, 21 skipped | 264 s |

The junit reports agree test by test: no outcome changed and none disappeared; the 8
extra tests are the new `tests/unit/test_headless_env.py`.

Realgame suite in the sandbox with no `SDL_*`, `XDG_*` or `DISPLAY` variable set, both
sides with `-n 3 --dist worksteal`. [measured]

| Run | Result | pytest time |
|---|---|---|
| `main` at `b517ebb` | 816 passed, 10 failed, 9 skipped (no video device) | 954 s |
| with the change | 835 passed, none skipped | 1,064 s |

The same 835 tests ran on both sides and none went from passing to anything else. The
after run does more work: the 19 tests that failed or skipped before now run.

## 9. Windows with xdist: the trial (2026-12-30)

One workflow run on `windows-latest`, Python 3.12, SDL2 and SDL2_mixer installed,
`-m "not realgame"`, at `becddd6`
([run 52703072577](https://github.com/szymon-sicinski/lomax-modern/actions/runs/52703072577)).
The four jobs ran side by side, each on its own runner. [measured]

| Job | Result | pytest time |
|---|---|---|
| serial | 6,927 passed, 3 skipped | 933 s |
| `-n auto --dist worksteal`, three jobs | 6,927 passed, 3 skipped each | 217, 219, 347 s |

Three of three xdist runs were clean, so the nightly workflow uses xdist.

## 10. The two slowest test files (option F)

Sandbox, Python 3.14, on `main` at `1a59959` before and with the change after. [measured]

**Profile.** `test_solve`: the time is the searches themselves (`GameState.tick` and
`step_player`); building a synthetic level costs next to nothing. The bridge sweep: at sprite
scale 1 about 60 % of the time was the test's frame check (a second render without the backdrop
and per-pixel Python loops in `tests/fixtures/bridge_sweep.py`); loading the level is under 1 s
per run.

**Changes (tests only; no assertion changed).**

- The route test and the mutation test's positive control of the rope level, and of the pad
  level, asked for the same search: it now runs once per test process (`_solve_small`).
- Three tests whose subject is not the plan set use `SMALL_PLANS` on the sealed level:
  `test_cli_solve_collect_and_coins_options`, `test_the_cause_names_a_rope_placement`,
  `test_exhaustion_with_enemies_on_skips_the_enemy_search`. This is a smaller search than
  before. The default set stays on the sealed level in
  `test_a_sealed_level_exhausts_with_a_furthest_x` and `test_cli_solve_no_route_exits_one`.
- The sweep's per-pixel loops moved into C (`compress`, `map`, `count`, slices).

| Run | Before | After |
|---|---|---|
| `test_solve`, serial | 167 s, 172 s | 110 s |
| `test_solve`, `-n 3 --dist worksteal` | 70 s, 69 s | 54, 55, 56 s |
| `test_bridge_backdrop_real`, serial | 1,121 s | 716 s |
| its case `2.0-1`, run back to back | 77 s | 41 s |
| its case `2.0-4`, run back to back | 155 s | 96 s |

Under xdist the shared search saves time only when both tests land on the same worker.

**Not done.** The nine sweep cases are nine different pictures (3 levels x 3 sprite scales), so
none can stand in for another. What is left in the sweep is mostly rendering, which is product
code.

**Checks.** The old and the new sweep, fed the same frames, gave equal coverage, open-pixel
counts and frame counts for all nine cases. Deliberately broken copies of the source still fail
the tests: ropes or pads ignored when switched off, no rope plans, no usable pad, the CLI
collect flag dropped or forced, the rope listing missing from the cause, the enemy search not
skipped, rope statistics not counted, and no backdrop during a crossing or on odd ticks.
