"""LV-31 against a real install (opt-in): level 5.1's Airship, part 1 (docs/file-formats.md §2.63).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts numbers only (ticks, positions,
counts: no frames, no game bytes, no digests).  The hero walks right until ``ForceScrolling`` wakes
(it cannot wake while the camera stands at 0), then stands still.  A standing hero is held by the
scroll at the left edge and is crushed against the first wall; the long run therefore re-places him
on the floor each tick and gives him a hurt window, so that the Airship's own numbers can be read to
the end of its second form's descent.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import variant_key

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

CENSUS = Path(__file__).resolve().parents[2] / "docs" / "research" / "data" / "first-world-census.csv"
FLOOR = 224


@pytest.fixture(scope="module")
def level():
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        row = next(r for r in csv.DictReader(handle) if r["level"] == "5.1")
    return load_level(
        Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD",
        playfield=int(row["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in row["backdrop_planes"].split()),
        variant_key=variant_key(int(row["section"]), int(row["sublevel"])),
    )


def test_the_art_resolves_with_the_boxes_and_pose_counts_of_the_section(level) -> None:
    art = level.airship_art
    assert art is not None
    assert (len(art.boss.poses), len(art.bomb.poses), len(art.big.poses), len(art.tail.poses)) == (
        1,
        1,
        1,
        8,
    )
    assert art.bomb_box == (-10, -23, 10, 5)
    assert art.obstacle is not None and art.obstacle_box == (-15, -57, 15, 0)
    assert art.spikes is not None and art.spikes_box == (-19, -19, 17, -1)
    assert art.eins is not None and art.eins_box == (-38, -41, 39, 34)
    assert art.tail.rate == 88  # the smoke's clip rate
    assert len(art.boss.poses[0]) == 4  # the four sprite layers (the three events are not layers)
    for clip in (art.boss, art.big, art.bomb, art.tail):
        assert all(layer.width > 0 and layer.height > 0 for pose in clip.poses for layer in pose)


def _until_the_scroll_wakes(state) -> None:
    for _ in range(120):
        state.tick(Input(right=True))
        if state.entities.finale.scrolling:
            return
    raise AssertionError("ForceScrolling did not wake")


@pytest.mark.parametrize("view_w", [320, 480])
def test_600_ticks_with_the_hero_standing_the_airship_flies_in_and_bombs(level, view_w: int) -> None:
    state = new_game_state(level, view_w=view_w)
    air = state.entities.airship
    assert air is not None and not air.spawned
    _until_the_scroll_wakes(state)
    born = None
    rows: dict[int, tuple[int, int]] = {}
    bomb_ticks: list[int] = []
    made = 0
    for n in range(1, 601):
        state.tick(Input())
        air = state.entities.airship
        if state.death_timer or (born is not None and not air.spawned):
            break  # the scroll crushed the standing hero against the first wall: the level rebuilds
        if air.spawned and born is None:
            born = n
            assert 137 <= state.camera.cam_x <= 176  # the window of §2.63.b
        if born is not None:
            t = n - born
            rows[t] = (air.x - state.camera.cam_x, air.y)
            if air.bombs_made != made:
                made = air.bombs_made
                bomb_ticks.append(t)
    assert born is not None
    far = view_w - 320  # a wide view moves the BOSS's start and centre (the offsets are [H])
    assert rows[1] == (448 + far, -100)
    assert rows[100][1] == 29 and rows[200][1] == 85 and rows[300][1] == 97  # y does not move
    if view_w == 320:
        assert (rows[10], rows[100], rows[200]) == ((436, -97), (242, 29), (175, 85))
        assert bomb_ticks[:3] == [248, 312, 376][: len(bomb_ticks[:3])]


def test_the_phase_boundaries_of_the_first_two_forms(level) -> None:
    """The hero is re-placed on the floor each tick with a hurt window (the crush and the bombs do
    not touch him): the numbers are the Airship's alone.  t counts the updates after its creation."""
    state = new_game_state(level)
    _until_the_scroll_wakes(state)
    air = state.entities.airship
    born = None
    seen: dict[int, tuple] = {}
    obstacles: list[int] = []
    bombs: list[int] = []
    spikes: list[int] = []
    pots: list[int] = []
    counts = [0, 0, 0, 0]
    for n in range(1, 1500):
        p = state.player
        p.x, p.y, p.vx, p.vy, p.on_ground = (
            state.camera.cam_x + 100 - p.width / 2, FLOOR - p.height, 0.0, 0.0, True,
        )  # fmt: skip
        state.hurt_timer = 5
        state.tick(Input())
        assert state.death_timer == 0
        if not air.spawned:
            continue
        if born is None:
            c0 = state.camera.cam_x
            born = n
        t = n - born  # the creation tick is t = 0, the first update t = 1
        seen[t] = (air.form, air.state, air.timer, air.x - state.camera.cam_x, air.y)
        for i, (name, lst) in enumerate(
            (("obstacles_made", obstacles), ("bombs_made", bombs), ("spikes_made", spikes), ("pots_made", pots))
        ):
            if getattr(air, name) != counts[i]:
                counts[i] = getattr(air, name)
                lst.append(t)
    assert seen[1][3:] == (448, -100) and seen[100][3:] == (242, 29)
    assert bombs[:5] == [248, 312, 376, 440, 504]
    assert obstacles[:4] == [240 - c0, 350 - c0, 610 - c0, 850 - c0]  # X = cam.x + 350 in 590, 700, 960, 1200
    assert pots[:1] == [560 - c0]  # X = 910: the first helmet pot (the hero has none)
    assert seen[779][:3] == (0, 0, 1) and seen[779][3:] == (157, 100)  # the hover's last tick
    assert seen[780][:3] == (0, 1, 179) and seen[780][3:] == (158, 99)  # leaves on the tick of the switch
    assert seen[958][:3] == (0, 1, 1) and seen[958][3:] == (-130, -83)
    assert seen[959][:3] == (1, 0, 120) and seen[959][4] == -60  # the hull: the form lasted 959 ticks
    assert seen[1078][:3] == (1, 0, 1) and seen[1078][4] == -60
    assert seen[1079][1] == 1 and seen[1079][4] == -59  # S0 lasted 120, the descent runs on its last tick
    assert seen[1197][1] == 1 and seen[1197][4] == 59
    assert seen[1198][1] == 2 and seen[1198][4] == 60  # S2: the hold
    assert air.forms >= 2 and air.hit_pending == bool(air.hits_flagged)  # a flag: nothing reads it
    assert air.crushes == 0


def test_the_airship_without_the_hit_cannot_be_beaten(level) -> None:
    """Nothing reads the hit flag: the counter, the defeat and the end are §2.64 (LV-32)."""
    state = new_game_state(level)
    air = state.entities.airship
    assert not hasattr(air, "hit_counter") and not hasattr(air, "defeated")
    assert air.hit_countdown == 0
    state2 = new_game_state(level, view_w=320)
    assert state2.entities.airship is not state.entities.airship
