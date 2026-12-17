"""The desktop app's backend (DL-181): `python -m app.desktop`. Started by the desktop shell, not by Compose.

Frozen, the same executable also runs the sandbox child: `morgana-backend --sandbox <sandbox_bootstrap.py>`
(SubprocessSandbox, AD-14), checked before anything of the app is imported.
"""
import os
import runpy
import sys

if len(sys.argv) == 3 and sys.argv[1] == "--sandbox":
    runpy.run_path(sys.argv[2], run_name="__main__")
    sys.exit(0)

from app.desktop.desktop_server import DesktopServer  # noqa: E402 - after the sandbox dispatch, on purpose

sys.exit(DesktopServer(os.environ).run())
