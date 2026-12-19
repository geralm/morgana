"""Deploy-stage check (DL-181): an upgrade keeps the owner's data exactly. Standard library only.

    python upgrade_check.py before <backend executable> <home> <backup.mor>   # previous release, fresh home
    python upgrade_check.py after  <backend executable> <home>                # the candidate, same home

`before` restores the backup at setup and keeps a fingerprint of every stored row and file (from the full
export) in <home>/fingerprint.json; `after` starts the upgraded backend on the same data, logs in and compares.
It prints table names and counts only, never values (AD-21). Exit 0 = the data is the same.
"""
from __future__ import annotations

import hashlib
import http.cookiejar
import io
import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path


class UpgradeCheck:
    EMAIL = "deploy-check@morgana.invalid"
    PASSWORD = "deploy-check-password-not-secret"   # a throwaway home that is deleted after the run

    def __init__(self, executable: Path, home: Path) -> None:
        self._executable = executable
        self._home = home
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def before(self, backup: Path) -> int:
        with self._server() as base:
            self._multipart(f"{base}/api/setup/restore", {"email": self.EMAIL, "password": self.PASSWORD}, backup)
            fingerprint = self._fingerprint(base)
        (self._home / "fingerprint.json").write_text(json.dumps(fingerprint))
        print(f"before: {len(fingerprint)} stored tables and files kept")
        return 0

    def after(self) -> int:
        expected = json.loads((self._home / "fingerprint.json").read_text())
        with self._server() as base:
            body = json.dumps({"email": self.EMAIL, "password": self.PASSWORD}).encode()
            self._opener.open(urllib.request.Request(f"{base}/api/auth/login", body,
                                                     {"Content-Type": "application/json"}), timeout=30)
            found = self._fingerprint(base)
        changed = sorted(name for name in expected.keys() | found.keys() if expected.get(name) != found.get(name))
        for name in changed:
            print(f"DIFFERENT {name}")
        print("after: the data is the same" if not changed else f"after: {len(changed)} tables or files differ")
        return 0 if not changed else 1

    def _fingerprint(self, base: str) -> dict[str, str]:
        export = self._opener.open(f"{base}/api/full-export", timeout=300).read()
        with zipfile.ZipFile(io.BytesIO(export)) as archive:
            return {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()
                    if name.startswith(("data/", "files/"))}

    def _multipart(self, url: str, fields: dict[str, str], file: Path) -> None:
        boundary = uuid.uuid4().hex
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                 for k, v in fields.items()]
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\n'
                     f"Content-Type: application/octet-stream\r\n\r\n".encode() + file.read_bytes() + b"\r\n")
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
        self._opener.open(urllib.request.Request(url, body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}),
                          timeout=600)

    def _server(self) -> "_Running":
        return _Running(self._executable, self._home)


class _Running:
    """The backend on the given home folder, for the length of a `with` block; yields its address."""

    def __init__(self, executable: Path, home: Path) -> None:
        self._executable = executable
        self._home = home
        self._process: subprocess.Popen[str] | None = None

    def __enter__(self) -> str:
        home = str(self._home)
        env = dict(os.environ, HOME=home, USERPROFILE=home, LOCALAPPDATA=home, XDG_DATA_HOME=home)
        self._process = subprocess.Popen([str(self._executable)], env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True)
        assert self._process.stdout is not None
        line = self._process.stdout.readline().strip()
        if not line.startswith("MORGANA_PORT="):
            raise SystemExit(f"the backend did not start: {line!r}")
        base = f"http://127.0.0.1:{line.split('=', 1)[1]}"
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(f"{base}/api/health", timeout=3)
                return base
            except OSError:
                time.sleep(0.5)
        raise SystemExit("the backend did not answer its health check")

    def __exit__(self, *_: object) -> None:
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self._process.kill()


if __name__ == "__main__":
    mode, executable, home = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    home.mkdir(parents=True, exist_ok=True)
    check = UpgradeCheck(executable, home)
    sys.exit(check.before(Path(sys.argv[4])) if mode == "before" else check.after())
