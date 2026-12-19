"""Smoke check of a built desktop backend (DL-181), the same on every stage and machine:

    python smoke.py <path to morgana-backend executable>

It runs the backend on a throwaway home folder and checks that it starts, serves the web app and the API, keeps
to one instance and runs a calculation in its sandbox; a build with the reader's models also reads
sample-receipt.pdf (read_check.py). Exit 0 = all pass. Standard library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
import urllib.request
from pathlib import Path
from typing import Any


class BackendSmoke:
    START_SECONDS = 180   # the document reader loads its models at start
    TAIL_LINES = 40

    def __init__(self, executable: Path) -> None:
        self._executable = executable
        self._failures: list[str] = []
        self._output: deque[str] = deque(maxlen=self.TAIL_LINES)   # the backend's last lines, shown on failure

    def run(self) -> int:
        with tempfile.TemporaryDirectory(prefix="morgana-smoke-") as home:
            env = dict(os.environ, HOME=home, USERPROFILE=home, LOCALAPPDATA=home, XDG_DATA_HOME=home)
            server = subprocess.Popen([str(self._executable)], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True)
            try:
                port = self._port(server)
                if port is not None:
                    self._check_http(port)
                    self._check_single_instance(env)
                self._check_sandbox(home)
                self._check_reader(env)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    server.kill()
        for failure in self._failures:
            print(f"FAIL {failure}")
        print("smoke: all pass" if not self._failures else f"smoke: {len(self._failures)} failed")
        return 0 if not self._failures else 1

    def _port(self, server: subprocess.Popen[str]) -> int | None:
        assert server.stdout is not None
        line = server.stdout.readline().strip()
        # Read the rest all along: a pipe nobody reads fills (on Windows after a few KB) and the backend then
        # blocks on its next log line.
        threading.Thread(target=self._drain, args=(server.stdout,), daemon=True).start()
        if not line.startswith("MORGANA_PORT="):
            self._failures.append(f"start: first line was {line!r}")
            return None
        port = int(line.split("=", 1)[1])
        deadline = time.monotonic() + self.START_SECONDS
        while time.monotonic() < deadline:
            if server.poll() is not None:
                self._fail_start(f"the backend exited with {server.returncode}")
                return None
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3)
                print(f"ok   started on 127.0.0.1:{port}")
                return port
            except OSError:
                time.sleep(0.5)
        self._fail_start(f"no health answer in {self.START_SECONDS} s")
        return None

    def _drain(self, stream: Any) -> None:
        for line in stream:
            self._output.append(line.rstrip())

    def _fail_start(self, reason: str) -> None:
        self._failures.append(f"start: {reason}")
        print(f"---- the backend's last {self.TAIL_LINES} lines ----")
        for line in list(self._output):
            print(f"  {line}")
        print("----")

    def _check_http(self, port: int) -> None:
        checks = {"/": "text/html", "/favicon.svg": "image/svg+xml", "/api/setup/status": "application/json"}
        for path, kind in checks.items():
            try:
                answer = urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10)
                body = answer.read()
                if answer.status != 200 or kind not in answer.headers.get("content-type", ""):
                    self._failures.append(f"GET {path}: {answer.status} {answer.headers.get('content-type')}")
                elif path == "/" and b"<title>Morgana</title>" not in body:
                    self._failures.append("GET /: the page is not titled Morgana")
                else:
                    print(f"ok   GET {path}")
            except OSError as error:
                self._failures.append(f"GET {path}: {error}")

    def _check_single_instance(self, env: dict[str, str]) -> None:
        second = subprocess.run([str(self._executable)], env=env, capture_output=True, text=True, timeout=60)
        if second.returncode == 3 and second.stdout.strip() == "MORGANA_RUNNING":
            print("ok   a second instance refuses to start")
        else:
            self._failures.append(f"single instance: exit {second.returncode}, {second.stdout.strip()!r}")

    def _check_sandbox(self, home: str) -> None:
        bootstrap = next(self._executable.parent.rglob("sandbox_bootstrap.py"), None)
        if bootstrap is None:
            self._failures.append("sandbox: sandbox_bootstrap.py is not in the bundle")
            return
        code = ("import json\nimport pandas as pd\nrows = json.load(open('input.json'))['t']\n"
                "print(int(pd.DataFrame(rows)['a'].sum()))")
        limits = {"cpu_seconds": 10, "memory_bytes": 1024 ** 3, "wall_seconds": 20, "file_size_bytes": 10 ** 7,
                  "stdout_bytes": 10240, "result_bytes": 10 ** 6}
        request = json.dumps({"code": code, "tables": {"t": [{"a": 2}, {"a": 3}]}, "limits": limits})
        work = Path(home) / "sandbox-work"
        work.mkdir()
        # the environment SubprocessSandbox gives the child: only the thread counts (no new threads are allowed,
        # so OpenBLAS must not start its own) and, on Windows, SYSTEMROOT
        child_env = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        if sys.platform == "win32":
            child_env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
        child = subprocess.run([str(self._executable), "--sandbox", str(bootstrap)], input=request, cwd=work,
                               env=child_env, capture_output=True, text=True, timeout=60)
        try:
            envelope = json.loads(child.stdout)
        except ValueError:
            self._failures.append(f"sandbox: no answer (exit {child.returncode}) {child.stderr[-300:]!r}")
            return
        if envelope.get("ok") and envelope.get("result") == 5:
            print("ok   the sandbox runs a pandas calculation")
        else:
            self._failures.append(f"sandbox: {envelope.get('error')} {envelope.get('detail')}")

    def _check_reader(self, env: dict[str, str]) -> None:
        if next(self._executable.parent.rglob("models/docling"), None) is None:
            print("skip the reader: this build has no models")
            return
        here = Path(__file__).resolve().parent
        child = subprocess.run([str(self._executable), "--sandbox", str(here / "read_check.py")],
                               env=dict(env, MORGANA_READ_CHECK_PDF=str(here / "sample-receipt.pdf")),
                               capture_output=True, text=True, timeout=300)
        lines = child.stdout.strip().splitlines()
        try:
            answer = json.loads(lines[-1]) if lines else {}
        except ValueError:
            answer = {}
        if answer.get("ok"):
            print("ok   the reader reads a PDF")
        else:
            detail = answer.get("detail") or f"exit {child.returncode} {child.stderr[-500:]!r}"
            self._failures.append(f"reader: {detail}")


if __name__ == "__main__":
    sys.exit(BackendSmoke(Path(sys.argv[1]).resolve()).run())
