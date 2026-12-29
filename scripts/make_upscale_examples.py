"""Make the example screenshots (maintainer tool, read-only on the game).

Default: the three sprite-scaling examples.  Runs level 0.0 idle (no input, level entry kept) at sprite scale None / x2 / x4,
takes the frame of tick CAPTURE_TICK, crops the same source-pixel window from each
and enlarges it by a whole number to 640 x 480.  The PNGs go only to the package
folder ``src/lomax_modern/assets/upscale-examples/``; nothing is written in the game
folder.  Game folder: positional argument or ``$LOMAX_GAME_DIR``.

``--readme``: the README's full-screen pictures, to ``docs/screenshots/`` only: level
0.0 at tick CAPTURE_TICK 320 and 426 pixels wide, the title menu (426 wide) and the
level map for a made-up save.  Each is a whole frame, enlarged twice.

``--launcher``: ``docs/screenshots/launcher.png``, the whole launcher window with default
settings.  It needs tkinter, ``ffmpeg`` and an X display (``Xvfb`` will do); fonts and
theme are the machine's, so this one picture is not byte-for-byte the same everywhere.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

#: 0-based tick whose frame is kept: the trapdoor entry holds the hero 240 ticks,
#: then he drops and stands on the floor.  A rule, not a hand-picked frame.
CAPTURE_TICK = 420
#: Crop window in SOURCE pixels.  The camera keeps the hero's feet at 2/3 of the
#: 240-px view (x = feet - vw/2), so this window frames him.
CROP_X0, CROP_Y0, CROP_W, CROP_H = 20, 48, 160, 120
OUT_W, OUT_H = 640, 480
SCALES = (("none.png", 1), ("x2.png", 2), ("x4.png", 4))
#: ``--readme``: whole frames, 240 rows, enlarged by README_FACTOR.
WIDE_W = 426  # ``play --widescreen`` (16:9)
README_FACTOR = 2
VIEWS = (("original-view.png", 320), ("widescreen.png", WIDE_W))
#: The map picture's made-up save: three levels reached, the miniature on the second.
MAP_FURTHEST, MAP_SELECTED = 2, 1
MAP_LIVES, MAP_LEMMINGS, MAP_COINS = 3, 27, 45
#: A map tick after the 64-tick fade-in.
MAP_TICK = 120
README_OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
DEFAULT_OUT = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "lomax_modern"
    / "assets"
    / "upscale-examples"
)


def check_out_dir(
    out: Path, game_root: Path | None, allowed: Path = DEFAULT_OUT
) -> str | None:
    """Return a refusal reason, or None when ``out`` may be written."""
    from lomax_modern.install import is_inside_tree

    out = Path(out).expanduser().resolve()
    if game_root is not None and is_inside_tree(out, game_root):
        return "the output folder must not be inside the game folder"
    if out != Path(allowed).resolve():
        return f"the output folder must be exactly {allowed}"
    return None


def crop_rgba(
    rgba: bytes, width: int, height: int, x0: int, y0: int, w: int, h: int
) -> bytes:
    """Return the ``w`` x ``h`` window at (x0, y0) of an RGBA buffer."""
    if len(rgba) != width * height * 4:
        raise ValueError("buffer size does not match width x height")
    if x0 < 0 or y0 < 0 or w <= 0 or h <= 0 or x0 + w > width or y0 + h > height:
        raise ValueError("crop window outside the image")
    return b"".join(
        rgba[((y0 + y) * width + x0) * 4 : ((y0 + y) * width + x0 + w) * 4]
        for y in range(h)
    )


def enlarge_nearest(rgba: bytes, width: int, height: int, factor: int) -> bytes:
    """Repeat every pixel ``factor`` x ``factor`` times (integer nearest neighbour)."""
    if factor < 1:
        raise ValueError("factor must be at least 1")
    if len(rgba) != width * height * 4:
        raise ValueError("buffer size does not match width x height")
    rows = []
    for y in range(height):
        row = rgba[y * width * 4 : (y + 1) * width * 4]
        wide = b"".join(row[i : i + 4] * factor for i in range(0, len(row), 4))
        rows.append(wide * factor)
    return b"".join(rows)


def encode_png(width: int, height: int, rgba: bytes) -> bytes:
    from lomax_modern import png

    return png.encode(width, height, rgba, compression_level=9)


def capture(manifest, world_path, resolved, k: int, view_w: int = 320):
    """Run level 0.0 idle at scale ``k``; return the frame of CAPTURE_TICK."""
    from lomax_modern.engine.entities import Input
    from lomax_modern.engine.run import run_slice

    kept = []

    def on_frame(tick: int, frame) -> None:
        if tick == CAPTURE_TICK:
            kept.append(frame)

    run_slice(
        manifest.root,
        worlds=(world_path.stem,),
        world_path=world_path,
        max_ticks=CAPTURE_TICK + 1,
        stop_on_end=False,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        script=lambda _t, _s: Input(),
        on_frame=on_frame,
        entry=True,
        sprite_scale=k,
        view_w=view_w,
    )
    if not kept:
        raise RuntimeError(f"no frame at tick {CAPTURE_TICK}")
    return kept[0]


def render_example(frame, k: int) -> bytes:
    from lomax_modern.engine.render import frame_to_rgba

    crop = crop_rgba(
        frame_to_rgba(frame),
        frame.width,
        frame.height,
        CROP_X0 * k,
        CROP_Y0 * k,
        CROP_W * k,
        CROP_H * k,
    )
    return enlarge_nearest(crop, CROP_W * k, CROP_H * k, OUT_W // (CROP_W * k))


def full_frame(frame) -> tuple[int, int, bytes]:
    """The whole frame, enlarged README_FACTOR times: (width, height, RGBA)."""
    from lomax_modern.engine.render import frame_to_rgba

    rgba = enlarge_nearest(frame_to_rgba(frame), frame.width, frame.height, README_FACTOR)
    return frame.width * README_FACTOR, frame.height * README_FACTOR, rgba


def title_menu_frame(root: Path):
    """The title's final picture with the menu open, as with a save on disk."""
    from lomax_modern.engine.titlescene import load_title_scene
    from lomax_modern.engine.titlescreen import (
        MENU,
        TitleRenderer,
        TitleState,
        draw_title,
        load_title_art,
    )

    scene = load_title_scene(root)
    renderer = TitleRenderer(scene, load_title_art(scene), view_w=WIDE_W)
    renderer.skip_to_end()
    return draw_title(renderer, TitleState(save_exists=True, mode=MENU))


def level_map_frame(root: Path):
    """The level map for the made-up save above."""
    from lomax_modern.engine import progress as rules
    from lomax_modern.engine.mapscreen import draw_map
    from lomax_modern.engine.mapscreen_loop import VIEW_H, MapState, load_map_assets
    from lomax_modern.renderer import new_framebuffer

    assets = load_map_assets(root, 320)
    carried = rules.CarriedState(lives=MAP_LIVES, coins=MAP_COINS, freed_lemmings=MAP_LEMMINGS)
    state = MapState.open(
        assets.data.nodes,
        rules.Progress(furthest=MAP_FURTHEST, carried=carried),
        rules.MapEvent(rules.Outcome.LEFT, MAP_SELECTED),
    )
    fb = new_framebuffer(assets.data.view_w, VIEW_H)
    draw_map(fb, assets.data, assets.art, state.view(MAP_TICK))
    return fb


def grab_launcher(root: Path, out: Path) -> None:
    """Open the launcher on ``root`` in a throwaway folder and grab its window.

    The game folder is shown as ``Lomax`` (a link in the temporary folder), so no path of
    this machine is in the picture.  The user's settings are neither read nor written.
    """
    import tkinter as tk

    from lomax_modern.launcher import core, gui

    old_cwd, old_env = os.getcwd(), dict(os.environ)
    with tempfile.TemporaryDirectory() as temp:
        try:
            os.chdir(temp)
            os.environ["HOME"] = temp
            os.environ.pop("LOMAX_GAME_DIR", None)
            os.environ.pop("LOMAX_CD_IMAGE", None)
            Path("Lomax").symlink_to(root.resolve(), target_is_directory=True)
            config = Path(temp) / "config.json"
            core.save_launcher(config, core.LauncherSettings(game_dir="Lomax"))
            window = tk.Tk()
            gui.Launcher(window, config_path=config)
            window.geometry("+0+0")
            failed: list[Exception] = []

            def grab() -> None:
                size = f"{window.winfo_width()}x{window.winfo_height()}"
                try:
                    subprocess.run(
                        ["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab"]
                        + ["-draw_mouse", "0", "-video_size", size]
                        + ["-i", os.environ["DISPLAY"], "-frames:v", "1", str(out)],
                        check=True,
                    )
                except (OSError, KeyError, subprocess.CalledProcessError) as exc:
                    failed.append(exc)
                window.destroy()

            window.after(2000, grab)
            window.mainloop()
            if failed:
                raise RuntimeError(f"cannot grab the window: {failed[0]}")
        finally:
            os.chdir(old_cwd)
            os.environ.clear()
            os.environ.update(old_env)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game_dir", nargs="?", default=os.environ.get("LOMAX_GAME_DIR"))
    parser.add_argument("--readme", action="store_true", help="the README pictures")
    parser.add_argument("--launcher", action="store_true", help="the launcher window")
    parser.add_argument("--out", metavar="DIR")
    args = parser.parse_args(argv)

    from lomax_modern.cli import _planes_present, _resolve_section_arg
    from lomax_modern.install import check_install, resolve_world

    root = Path(args.game_dir).expanduser() if args.game_dir else None
    manifest = check_install(root) if root is not None and root.is_dir() else None
    if manifest is None or not manifest.ok:
        print(
            "make_upscale_examples: no game folder (pass game_dir or set LOMAX_GAME_DIR)",
            file=sys.stderr,
        )
        return 2
    allowed = README_OUT if args.readme or args.launcher else DEFAULT_OUT
    target = Path(args.out) if args.out else allowed
    reason = check_out_dir(target, manifest.root, allowed)
    if reason:
        print(f"make_upscale_examples: {reason}", file=sys.stderr)
        return 2
    resolved = _resolve_section_arg(
        manifest.root, argparse.Namespace(section=0, sublevel=0)
    )
    if resolved is None:
        return 2
    try:
        world_path = resolve_world(manifest, resolved.world)
    except LookupError as exc:
        print(f"make_upscale_examples: {exc}", file=sys.stderr)
        return 2
    if not _planes_present(world_path, resolved):
        return 2

    out = target.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.launcher:
        grab_launcher(manifest.root, out / "launcher.png")
        print(f"launcher.png: {(out / 'launcher.png').stat().st_size} bytes")
        return 0
    if args.readme:
        shots = {
            name: (lambda w=width: capture(manifest, world_path, resolved, 1, w))
            for name, width in VIEWS
        }
        shots["title-menu.png"] = lambda: title_menu_frame(manifest.root)
        shots["level-map.png"] = lambda: level_map_frame(manifest.root)
        for name, make in shots.items():
            width, height, rgba = full_frame(make())
            data = encode_png(width, height, rgba)
            (out / name).write_bytes(data)
            print(f"{name}: {len(data)} bytes ({width}x{height})")
        return 0
    for name, k in SCALES:
        frame = capture(manifest, world_path, resolved, k)
        data = encode_png(OUT_W, OUT_H, render_example(frame, k))
        (out / name).write_bytes(data)
        print(f"{name}: {len(data)} bytes ({OUT_W}x{OUT_H})")
    print(
        f"level 0.0 idle, tick {CAPTURE_TICK}; source crop "
        f"x{CROP_X0} y{CROP_Y0} {CROP_W}x{CROP_H}, enlarged to {OUT_W}x{OUT_H}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
