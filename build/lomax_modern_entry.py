"""PyInstaller entry script for both executables (FL62).

``lomax-modern`` (console) and ``lomax-modern-launcher`` (windowed) share it:
``cli.main`` opens the launcher when frozen and given no arguments, and runs the
CLI otherwise.  The launcher re-executes its own exe as ``play ...`` (see
``launcher.core.play_argv``), so the windowed exe must accept CLI arguments too.
"""

from lomax_modern.cli import main

raise SystemExit(main())
