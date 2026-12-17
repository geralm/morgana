"""The desktop app's backend (DL-181): `python -m app.desktop`. Started by the desktop shell, not by Compose."""
import os
import sys

from app.desktop.desktop_server import DesktopServer

sys.exit(DesktopServer(os.environ).run())
