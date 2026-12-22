# PyInstaller spec (FL62): one Analysis, two executables, one one-folder bundle.
#
#   lomax-modern            console  (command line)
#   lomax-modern-launcher   windowed when LOMAX_BUNDLE_WINDOWED=1 (the Windows build)
#
# Both run build/lomax_modern_entry.py, which calls ``cli.main``.  Run it through
# ``scripts/build_bundle.py`` (it sets the environment and copies SDL2 + licences).
# ruff: noqa
import os

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
WINDOWED = os.environ.get("LOMAX_BUNDLE_WINDOWED") == "1"

# UPS-5: the launcher's example screenshots, when the folder exists
EXAMPLES = os.path.join(ROOT, "src", "lomax_modern", "assets", "upscale-examples")
EXAMPLE_DATAS = (
    [(EXAMPLES, "lomax_modern/assets/upscale-examples")] if os.path.isdir(EXAMPLES) else []
)

a = Analysis(
    [os.path.join(SPECPATH, "lomax_modern_entry.py")],
    pathex=[os.path.join(ROOT, "src")],
    # the GUI is imported lazily, so the analysis cannot see it
    hiddenimports=["lomax_modern.launcher.gui", *collect_submodules("lomax_modern")],
    datas=EXAMPLE_DATAS,
    noarchive=False,
)
pyz = PYZ(a.pure)

cli_exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="lomax-modern",
    console=True,
)
launcher_exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="lomax-modern-launcher",
    console=not WINDOWED,
)
coll = COLLECT(
    cli_exe,
    launcher_exe,
    a.binaries,
    a.datas,
    name="lomax-modern",
)
