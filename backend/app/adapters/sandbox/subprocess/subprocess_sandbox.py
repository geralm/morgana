from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import shutil
import signal
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.adapters.sandbox.subprocess.mac_memory_watch import MacMemoryWatch
from app.adapters.sandbox.subprocess.windows_job import WindowsJob
from app.domain.rules.import_allowlist import ImportAllowlist
from app.ports.sandbox import SandboxError, SandboxLimits, SandboxResult


class SubprocessSandbox:
    """`ISandbox` as a child process of the app (DL-128): `python -I -B` running `sandbox_bootstrap.py` in a fresh
    private temp directory (its cwd, deleted afterwards), with only the thread-count variables in its environment
    (DL-129), code and tables on stdin and one JSON envelope on stdout. The child sets its own CPU, memory, process and
    file-size limits and adds the audit hook (DL-130); this side enforces the wall-clock limit and runs one at a time.
    On Windows, which has no `setrlimit`, this side puts the child in a Job Object instead (WindowsJob, DL-181);
    on macOS, which cannot limit address space, this side watches the child's memory (MacMemoryWatch, DL-181).
    Nothing about the code, the tables or the result is logged (AD-21)."""

    _ENV = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    _BOOTSTRAP = Path(__file__).with_name("sandbox_bootstrap.py")

    def __init__(self, allowlist: ImportAllowlist, python: str = sys.executable) -> None:
        self._allowlist = allowlist
        # Frozen into the desktop app (DL-181) there is no `python`: the app's own executable runs the bootstrap
        # file when given `--sandbox` (app/desktop/__main__.py).
        self._command = (python, "--sandbox") if getattr(sys, "frozen", False) else (python, "-I", "-B")
        self._packages: list[str] = []
        if sys.platform == "win32" and not getattr(sys, "frozen", False) and sys.prefix != sys.base_prefix:
            # A Windows venv's python.exe only starts the real interpreter as a second process, which the job's
            # one-process limit refuses: run the real one, and give it the venv's packages through the request.
            self._command = (getattr(sys, "_base_executable", python), "-I", "-B")
            self._packages = [path for path in sys.path if path.startswith(sys.prefix)]
        self._lock = asyncio.Lock()

    async def run(self, code: str, tables: dict[str, list[dict[str, Any]]],
                  limits: SandboxLimits | None = None) -> SandboxResult:
        limits = limits or SandboxLimits()
        checked = self._allowlist.check(code)
        if not checked.is_success:
            kind = SandboxError.IMPORT_REFUSED if checked.error_details.code == "import_refused" else SandboxError.CODE_ERROR
            return SandboxResult(False, None, "", kind, checked.error_details.message)
        async with self._lock:
            work = tempfile.mkdtemp(prefix="sandbox-")   # 0700, owned by the app user
            try:
                return await self._run(code, tables, limits, work)
            finally:
                shutil.rmtree(work, ignore_errors=True)

    async def _run(self, code: str, tables: dict[str, list[dict[str, Any]]], limits: SandboxLimits,
                   work: str) -> SandboxResult:
        request = json.dumps({"code": code, "tables": tables, "limits": dataclasses.asdict(limits),
                              "packages": self._packages},
                             default=str).encode()
        env = dict(self._ENV)
        if sys.platform == "win32":
            env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")   # Python cannot start without it
        try:
            process = await asyncio.create_subprocess_exec(
                *self._command, str(self._BOOTSTRAP), cwd=work, env=env,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True)
        except OSError:
            return SandboxResult(False, None, "", SandboxError.UNAVAILABLE, "The sandbox could not be started.")
        job = WindowsJob()
        try:
            if sys.platform == "win32" and not job.confine(process.pid, limits):
                # never run generated code without its limits (AD-14)
                self._kill(process)
                await process.wait()
                return SandboxResult(False, None, "", SandboxError.UNAVAILABLE, "The sandbox could not be limited.")
            memory = MacMemoryWatch(process.pid, limits.memory_bytes)
            watching = asyncio.create_task(memory.run())
            try:
                out, _ = await asyncio.wait_for(process.communicate(request), timeout=limits.wall_seconds)
            except asyncio.TimeoutError:
                self._kill(process)
                await process.wait()
                return SandboxResult(False, None, "", SandboxError.TIMEOUT,
                                     f"Stopped after {limits.wall_seconds:g} s.")
            finally:
                watching.cancel()
            if memory.exceeded:
                return SandboxResult(False, None, "", SandboxError.MEMORY,
                                     f"Stopped above {limits.memory_bytes // 1024 ** 2} MB of memory.")
        finally:
            job.close()
        return self._read(process.returncode, out, limits)

    def _read(self, returncode: int | None, out: bytes, limits: SandboxLimits) -> SandboxResult:
        stopped_for_cpu = ((WindowsJob.EXIT_CPU_LIMIT,) if sys.platform == "win32"
                           else (-signal.SIGXCPU, -signal.SIGKILL))
        if returncode in stopped_for_cpu and not out:
            return SandboxResult(False, None, "", SandboxError.TIMEOUT, f"Stopped after {limits.cpu_seconds} s of CPU.")
        try:
            envelope = json.loads(out.decode("utf-8", errors="replace"))
        except ValueError:
            # the child died before answering: out of memory while importing or allocating, most often
            kind = SandboxError.MEMORY if returncode not in (0, None) else SandboxError.CODE_ERROR
            return SandboxResult(False, None, "", kind, f"The calculation ended without a result (exit {returncode}).")
        error = envelope.get("error")
        return SandboxResult(bool(envelope.get("ok")), envelope.get("result"), str(envelope.get("stdout") or ""),
                             SandboxError(error) if error else None, envelope.get("detail"))

    @staticmethod
    def _kill(process: asyncio.subprocess.Process) -> None:
        try:
            if sys.platform == "win32":
                process.kill()   # the job allows the child no processes of its own
            else:
                os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
