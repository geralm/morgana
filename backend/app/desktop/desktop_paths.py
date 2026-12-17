from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path


class DesktopPaths:
    """Where the desktop build keeps the owner's data and finds its own files (DL-181).

    The data lives in the user's app-data folder, outside the installed app, so updates and reinstalls never
    touch it: `~/Library/Application Support/Morgana` (macOS), `%LOCALAPPDATA%\\io.github.geralm.morgana`
    (Windows: the installer puts the app itself in `%LOCALAPPDATA%\\Morgana`, and its uninstaller removes this
    folder only when the user ticks "delete the application data"), `$XDG_DATA_HOME/morgana` or
    `~/.local/share/morgana` (Linux).
    The bundled web app and reader models sit inside the frozen app (`sys._MEIPASS`); run from source they come
    from `APP_WEB_DIR` and `APP_MODELS_DIR` instead.
    """

    IDENTIFIER = "io.github.geralm.morgana"   # the app's identifier in desktop/src-tauri/tauri.conf.json

    def __init__(self, environ: Mapping[str, str], platform: str = sys.platform, home: Path | None = None) -> None:
        self._environ = environ
        self._platform = platform
        self._home = home or Path.home()

    def root(self) -> Path:
        if self._platform == "darwin":
            return self._home / "Library" / "Application Support" / "Morgana"
        if self._platform == "win32":
            base = self._environ.get("LOCALAPPDATA")
            return (Path(base) if base else self._home / "AppData" / "Local") / self.IDENTIFIER
        base = self._environ.get("XDG_DATA_HOME")
        return (Path(base) if base else self._home / ".local" / "share") / "morgana"

    def bundle(self) -> Path | None:
        """The frozen app's own folder, or None when run from source."""
        bundled = getattr(sys, "_MEIPASS", None)
        return Path(bundled) if bundled else None

    def environment(self) -> dict[str, str]:
        """The bootstrap settings (architecture.md §4) for this machine; a variable already set wins."""
        root = self.root()
        defaults = {
            "APP_DATA_DIR": str(root / "data"),
            "APP_FILES_DIR": str(root / "files"),
            "APP_KEYS_DIR": str(root / "keys"),
        }
        bundle = self.bundle()
        if bundle is not None:
            defaults["APP_WEB_DIR"] = str(bundle / "web")
            if (bundle / "models").is_dir():
                defaults["APP_MODELS_DIR"] = str(bundle / "models")
        return {key: self._environ.get(key) or value for key, value in defaults.items()}
