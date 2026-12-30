"""Build, check, smoke-test and archive the PyInstaller bundle (FL62).

Local Linux build::

    python scripts/build_bundle.py --smoke

Windows (CI), with ``SDL2.dll`` and ``SDL2_mixer.dll`` in one folder::

    python scripts/build_bundle.py --sdl-dll-dir DIR --windowed --smoke

Standard library only; CI and local builds run this same file.  Output goes to
``.bundle-work/`` (PyInstaller scratch) and ``dist-bundle/`` (bundle + archive),
both outside ``build/``.  The bundle never contains game data: the check at the
end fails the build on a forbidden file name.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".bundle-work"
DIST = ROOT / "dist-bundle"
SPEC = ROOT / "build" / "lomax-modern.spec"
BUNDLE_NAME = "lomax-modern"
LICENSE_SOURCES = (
    "SDL2-LICENSE.txt",
    "SDL2_mixer-LICENSE.txt",
    "PyInstaller-COPYING.txt",
)

#: Never allowed anywhere in the bundle (the bundle ships no game data).
FORBIDDEN_PATTERNS = ("*.wld", "*.wav", "*.bin", "*.cue", "*.img")
#: The only ``.exe`` files a bundle may hold.
ALLOWED_EXES = frozenset({"lomax-modern.exe", "lomax-modern-launcher.exe"})

#: ``ldd`` entries NOT bundled on Linux: the C/C++ runtime, the loader, and the
#: host's display, GL, audio-server and device stack, which a machine that can show
#: a window already has and which must match the host's drivers.
LDD_EXCLUDE_PREFIXES = (
    "linux-vdso",
    "linux-gate",
    "ld-linux",
    "libc.so",
    "libm.so",
    "libdl.so",
    "libpthread.so",
    "librt.so",
    "libutil.so",
    "libresolv.so",
    "libnsl.so",
    "libstdc++",
    "libgcc_s",
    "libX",
    "libxcb",
    "libxkbcommon",
    "libGL",
    "libEGL",
    "libOpenGL",
    "libgbm",
    "libdrm",
    "libwayland",
    "libasound",
    "libpulse",
    "libudev",
    "libdbus-1",
    "libsystemd",
)


# -- pure helpers (unit-tested) ------------------------------------------------


def forbidden_files(names) -> list[str]:
    """The entries of ``names`` (relative paths, ``/`` or ``\\``) that must not ship."""
    bad = []
    for name in names:
        base = PurePosixPath(str(name).replace("\\", "/")).name.lower()
        banned = any(fnmatch.fnmatchcase(base, p) for p in FORBIDDEN_PATTERNS)
        stray_exe = base.endswith(".exe") and base not in ALLOWED_EXES
        if banned or stray_exe:
            bad.append(str(name))
    return bad


def _excluded(soname: str) -> bool:
    return soname.startswith(LDD_EXCLUDE_PREFIXES)


def ldd_filter(lines) -> list[tuple[str, str]]:
    """``(soname, path)`` of the libraries from ``ldd`` output that belong in the bundle.

    Drops :data:`LDD_EXCLUDE_PREFIXES`, entries without a path (``not found``,
    the vdso) and duplicates; keeps ``ldd``'s order.
    """
    found: dict[str, str] = {}
    for line in lines:
        match = re.match(r"\s*(\S+)\s+=>\s+(/\S+)", line)
        if not match:
            continue
        soname, path = match.groups()
        if not _excluded(soname):
            found.setdefault(soname, path)
    return list(found.items())


def missing_libs(lines) -> list[str]:
    """Sonames ``ldd`` printed as ``not found``."""
    return [
        m.group(1)
        for m in (re.match(r"\s*(\S+)\s+=>\s+not found", x) for x in lines)
        if m
    ]


def parse_ldconfig(text: str, soname: str) -> str | None:
    """The path ``ldconfig -p`` lists for ``soname`` (first x86-64/native entry)."""
    for line in text.splitlines():
        match = re.match(r"\s*(\S+)\s+\(([^)]*)\)\s+=>\s+(\S+)", line)
        if match and match.group(1) == soname:
            return match.group(3)
    return None


def dpkg_package(output: str) -> str | None:
    """The package name from ``dpkg -S`` output (``pkg[:arch]: /path``)."""
    first = output.splitlines()[0] if output.strip() else ""
    match = re.match(r"([^:,\s]+)(?::[\w-]+)?: /", first)
    return match.group(1) if match else None


def readme_first(windows: bool) -> str:
    suffix = ".exe" if windows else ""
    return (
        "lomax-modern: a modern launcher and game engine for The Adventures of Lomax"
        " (Psygnosis, 1996/97).\n"
        "You need your own copy of the game and your own disc image; none is included.\n"
        f"Run lomax-modern-launcher{suffix} (window) or lomax-modern{suffix} (command"
        " line, try --help); licences: THIRD_PARTY_NOTICES.txt and licenses/.\n"
    )


# -- steps -------------------------------------------------------------------


def run(cmd, **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, check=False, **kw)


def check_prerequisites() -> None:
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit(
            "build_bundle: tkinter is missing; the launcher needs it (python3-tk / python.org Python)"
        )
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        sys.exit(
            "build_bundle: PyInstaller is missing: pip install -r build/requirements-build.txt"
        )


def run_pyinstaller(windowed: bool) -> Path:
    env = {**os.environ, "LOMAX_BUNDLE_WINDOWED": "1" if windowed else "0"}
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--workpath", str(WORK), "--distpath", str(DIST), str(SPEC),
    ]  # fmt: skip
    if run(cmd, cwd=ROOT, env=env).returncode:
        sys.exit("build_bundle: PyInstaller failed")
    bundle = DIST / BUNDLE_NAME
    if not bundle.is_dir():
        sys.exit(f"build_bundle: {bundle} was not created")
    return bundle


def internal_dir(bundle: Path) -> Path:
    """Where PyInstaller 6 keeps libraries (``sys._MEIPASS``)."""
    inner = bundle / "_internal"
    return inner if inner.is_dir() else bundle


def copy_sdl_windows(dll_dir: Path, target: Path) -> None:
    for name in ("SDL2.dll", "SDL2_mixer.dll"):
        source = dll_dir / name
        if not source.is_file():
            sys.exit(f"build_bundle: {source} not found (--sdl-dll-dir)")
        shutil.copy2(source, target / name)


def _resolve_linux_lib(soname: str, lib_dir: Path | None) -> Path:
    if lib_dir is not None:
        path = lib_dir / soname
        if path.exists():
            return path
        sys.exit(f"build_bundle: {path} not found (--sdl-lib-dir)")
    ldconfig = shutil.which("ldconfig") or "/sbin/ldconfig"
    out = run([ldconfig, "-p"], capture_output=True, text=True).stdout
    found = parse_ldconfig(out, soname)
    if not found:
        sys.exit(f"build_bundle: {soname} not found; install it or pass --sdl-lib-dir")
    return Path(found)


def copy_sdl_linux(lib_dir: Path | None, target: Path) -> list[Path]:
    """Copy SDL2, SDL2_mixer and their non-excluded ``ldd`` closure; return the sources."""
    sdl2 = _resolve_linux_lib("libSDL2-2.0.so.0", lib_dir)
    mixer = _resolve_linux_lib("libSDL2_mixer-2.0.so.0", lib_dir)
    env = dict(os.environ)
    if lib_dir is not None:
        env["LD_LIBRARY_PATH"] = f"{lib_dir}:{env.get('LD_LIBRARY_PATH', '')}"
    ldd = run(["ldd", str(mixer)], capture_output=True, text=True, env=env)
    if ldd.returncode:
        sys.exit(f"build_bundle: ldd failed: {ldd.stderr.strip()}")
    wanted = {"libSDL2-2.0.so.0": str(sdl2), "libSDL2_mixer-2.0.so.0": str(mixer)}
    for soname, path in ldd_filter(ldd.stdout.splitlines()):
        wanted.setdefault(soname, path)
    sources = []
    for soname, path in wanted.items():
        shutil.copy2(path, target / soname)  # follows symlinks, stores under the soname
        sources.append(Path(path))
        print(f"bundled {soname} <- {path}")
    return sources


def copy_linux_package_licences(sources: list[Path], out: Path) -> None:
    """Copy each library's Debian ``copyright`` file to ``out`` (needs ``dpkg``)."""
    dpkg = shutil.which("dpkg")
    if not dpkg:
        print("note: dpkg not found; distro copyright files not copied")
        return
    out.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    for source in sources:
        for candidate in dict.fromkeys((source, source.resolve())):
            result = run([dpkg, "-S", str(candidate)], capture_output=True, text=True)
            package = dpkg_package(result.stdout) if result.returncode == 0 else None
            if package:
                break
        else:
            print(f"note: no dpkg package owns {source}")
            continue
        copyright_file = Path("/usr/share/doc") / package / "copyright"
        if package not in seen and copyright_file.is_file():
            shutil.copy2(copyright_file, out / f"{package}-copyright")
        seen.add(package)


def _first(paths) -> Path | None:
    return next(iter(sorted(paths)), None)


def write_licences(bundle: Path) -> None:
    folder = bundle / "licenses"
    folder.mkdir(exist_ok=True)
    for name in LICENSE_SOURCES:
        source = ROOT / "build" / "licenses" / name
        if not source.is_file():
            sys.exit(
                f"build_bundle: {source} is missing (verbatim upstream licence text)"
            )
        shutil.copy2(source, folder / name)
    shutil.copy2(ROOT / "LICENSE", bundle / "LICENSE")
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.txt", bundle / "THIRD_PARTY_NOTICES.txt")

    base = Path(sys.base_prefix)
    python_text = base / "LICENSE.txt"
    if python_text.is_file():
        shutil.copy2(python_text, folder / "PYTHON-LICENSE.txt")
    else:
        (folder / "PYTHON-LICENSE.txt").write_text(
            "Python licence text: https://docs.python.org/3/license.html\n",
            encoding="utf-8",
        )
    tcl_terms = (
        _first((base / "tcl").rglob("license.terms"))
        if (base / "tcl").is_dir()
        else None
    )
    if tcl_terms:
        shutil.copy2(tcl_terms, folder / "TCL-TK-LICENSE.txt")
    else:
        (folder / "TCL-TK-LICENSE.txt").write_text(
            "Tcl/Tk licence text: https://www.tcl-lang.org/software/tcltk/license.html\n",
            encoding="utf-8",
        )
    (bundle / "README-FIRST.txt").write_text(
        readme_first(sys.platform == "win32"), encoding="utf-8", newline="\n"
    )


def list_files(bundle: Path) -> list[str]:
    names = sorted(
        str(p.relative_to(bundle)).replace(os.sep, "/")
        for p in bundle.rglob("*")
        if p.is_file() or p.is_symlink()
    )
    print(f"{len(names)} files in {bundle.name}/:")
    for name in names:
        print(f"  {name}")
    return names


def package_version() -> str:
    text = (ROOT / "src" / "lomax_modern" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return match.group(1) if match else "unknown"


def make_archive(bundle: Path) -> Path:
    if sys.platform == "win32":
        tag, suffix = "windows-x64", ".zip"
    else:
        tag, suffix = f"linux-{platform.machine()}", ".tar.gz"
    archive = DIST / f"lomax-modern-{package_version()}-{tag}{suffix}"
    if suffix == ".zip":
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
            for path in sorted(bundle.rglob("*")):
                out.write(path, Path(bundle.name, path.relative_to(bundle)).as_posix())
    else:
        with tarfile.open(archive, "w:gz") as out:
            out.add(bundle, arcname=bundle.name)
    return archive


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_summary(archive: Path, digest: str, count: int) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if not target:
        return
    with open(target, "a", encoding="utf-8") as handle:
        handle.write(
            f"### {archive.name}\n\n| | |\n|---|---|\n| size | {archive.stat().st_size:,} bytes |\n"
            f"| SHA-256 | `{digest}` |\n| files | {count} |\n\n"
        )


def _load_fixtures():
    spec = importlib.util.spec_from_file_location(
        "smoke_fixtures", ROOT / "build" / "smoke_fixtures.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def smoke(bundle: Path, *, x11: bool = False) -> bool:
    """Run the BUILT executable on synthetic fixtures; ``True`` when every step passes.

    By default SDL uses its ``dummy`` video driver.  With ``x11`` the caller's real
    display is kept (CI runs this under ``xvfb-run``): the dummy driver never reaches
    the window-system and GL code, which is how a 0.5.0 Linux bundle that segfaulted
    in ``play`` on X11 passed CI (FIX-S).
    """
    exe = bundle / (BUNDLE_NAME + (".exe" if sys.platform == "win32" else ""))
    fixtures = _load_fixtures()
    ok = True
    with tempfile.TemporaryDirectory(prefix="lomax-smoke-") as tmp:
        tmp_path = Path(tmp)
        cue = fixtures.write_disc(tmp_path / "disc")
        game = fixtures.write_install(tmp_path / "game")
        env = {
            **os.environ,
            "SDL_AUDIODRIVER": "dummy",
            "LOMAX_RECORDINGS_DIR": str(tmp_path / "recordings"),
            "LOMAX_CONFIG": str(tmp_path / "cfg" / "config.json"),
            "LOMAX_LOG_DIR": str(tmp_path / "logs"),
            "PYTHONIOENCODING": "utf-8",
        }
        if x11:
            if not os.environ.get("DISPLAY"):
                print("smoke: --smoke-x11 needs a display (run it under xvfb-run)")
                return False
        else:
            env["SDL_VIDEODRIVER"] = "dummy"
        steps = [
            ("--version", [exe, "--version"], "lomax-modern"),
            (
                "launcher --report",
                [
                    exe,
                    "launcher",
                    "--report",
                    "--game-dir",
                    game,
                    "--config",
                    tmp_path / "cfg" / "l.json",
                ],
                "Install: OK",
            ),
            ("cdinfo", [exe, "cdinfo", cue], "1 audio"),
            ("play --seconds 2", [exe, "play", game, "--seconds", "2"], "120 frames"),
            ("window-selftest", [exe, "window-selftest"], "window-selftest: ok"),
            # E2E-2: record a level, then replay it as the launcher's Verify does
            (
                "play --record-tape",
                [exe, "play", game, "--seconds", "2", "--record-tape"],
                "recording: ",
            ),
            ("verify-recordings", None, '"passed": true'),
        ]
        if x11:
            steps += [
                (
                    f"play --seconds 2 {' '.join(extra)}",
                    [exe, "play", game, "--seconds", "2", *extra],
                    "120 frames",
                )
                for extra in (
                    ["--filter", "sharp"],
                    ["--scale", "3", "--scanlines"],
                    ["--widescreen"],
                    ["--fullscreen"],
                )
            ]
        for label, cmd, expect in steps:
            if cmd is None:  # the files exist only once the step before has run
                files = sorted((tmp_path / "recordings").glob("*.json"))
                cmd = [exe, "verify-recordings", "--game-dir", game, *files]
            result = subprocess.run(
                [str(c) for c in cmd],
                check=False, env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=180,
            )  # fmt: skip
            good = result.returncode == 0 and expect in result.stdout
            ok &= good
            print(
                f"smoke {label}: {'PASS' if good else 'FAIL'} (exit {result.returncode})"
            )
            if not good:
                print(result.stdout[-2000:], result.stderr[-2000:], sep="\n")
    return ok


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--windowed",
        action="store_true",
        help="launcher exe without a console (Windows)",
    )
    parser.add_argument(
        "--sdl-lib-dir",
        type=Path,
        help="Linux: folder with libSDL2-2.0.so.0 and libSDL2_mixer-2.0.so.0",
    )
    parser.add_argument(
        "--sdl-dll-dir",
        type=Path,
        help="Windows: folder with SDL2.dll and SDL2_mixer.dll",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="run the built executable on synthetic fixtures",
    )
    parser.add_argument(
        "--smoke-x11",
        action="store_true",
        help="only smoke-test the already built bundle on the real display (xvfb-run)",
    )
    args = parser.parse_args(argv)

    if args.smoke_x11:
        return 0 if smoke(DIST / BUNDLE_NAME, x11=True) else 1
    check_prerequisites()
    if sys.platform == "win32" and not args.sdl_dll_dir:
        sys.exit("build_bundle: --sdl-dll-dir is required on Windows")
    bundle = run_pyinstaller(args.windowed)
    target = internal_dir(bundle)
    if sys.platform == "win32":
        copy_sdl_windows(args.sdl_dll_dir, target)
    else:
        sources = copy_sdl_linux(args.sdl_lib_dir, target)
        copy_linux_package_licences(sources, bundle / "licenses" / "linux")
    write_licences(bundle)

    names = list_files(bundle)
    bad = forbidden_files(names)
    if bad:
        print(
            "build_bundle: forbidden files in the bundle:",
            *bad,
            sep="\n  ",
            file=sys.stderr,
        )
        return 1
    if args.smoke and not smoke(bundle):
        return 1

    archive = make_archive(bundle)
    digest = sha256(archive)
    print(f"archive: {archive} ({archive.stat().st_size:,} bytes)\nsha256: {digest}")
    write_summary(archive, digest, len(names))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
