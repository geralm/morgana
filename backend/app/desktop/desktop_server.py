from __future__ import annotations

import socket
import sys
from collections.abc import MutableMapping
from pathlib import Path
from typing import TextIO

import uvicorn

from app.desktop.desktop_paths import DesktopPaths
from app.desktop.instance_lock import InstanceLock
from app.desktop.upgrade_backup import UpgradeBackup


class DesktopServer:
    """The backend as the desktop app's sidecar (DL-181): data in the user's app-data folder, the web app served
    by the backend itself, on 127.0.0.1 only and a free port chosen by the OS.

    The shell passes its version in `MORGANA_VERSION`; the first start of a new version copies the database
    first (UpgradeBackup).

    It tells the shell how it went with one line on stdout: `MORGANA_PORT=<port>` once it listens,
    `MORGANA_RUNNING` when another instance holds the lock (exit 3), or `MORGANA_BACKUP_FAILED` when the copy
    before an update could not be made (exit 4: nothing is opened without it).
    """

    EXIT_RUNNING = 3
    EXIT_BACKUP_FAILED = 4
    HOST = "127.0.0.1"

    def __init__(self, environ: MutableMapping[str, str], out: TextIO = sys.stdout) -> None:
        self._environ = environ
        self._out = out

    def run(self) -> int:
        paths = DesktopPaths(self._environ)
        self._environ.update(paths.environment())   # read by create_app through BootstrapConfig
        lock = InstanceLock(paths.root() / "morgana.lock")
        if not lock.acquire():
            print("MORGANA_RUNNING", file=self._out, flush=True)
            return self.EXIT_RUNNING
        try:
            version = self._environ.get("MORGANA_VERSION")
            if version:
                backed_up = UpgradeBackup(Path(self._environ["APP_DATA_DIR"]), version).run()
                if not backed_up.is_success:
                    print("MORGANA_BACKUP_FAILED", file=self._out, flush=True)
                    return self.EXIT_BACKUP_FAILED
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.bind((self.HOST, 0))
            port = listener.getsockname()[1]
            config = uvicorn.Config("app.main:create_app", factory=True, workers=1, log_config=None,
                                    timeout_graceful_shutdown=10)
            server = uvicorn.Server(config)
            print(f"MORGANA_PORT={port}", file=self._out, flush=True)
            server.run(sockets=[listener])
            return 0
        finally:
            lock.release()
