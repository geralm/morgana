"""Runs inside the sandbox child (`python -I`, DL-128). Standard library only: it imports nothing from the app.

Reads `{"code", "tables", "limits"}` from stdin; sets its own limits; writes `input.json` in its work directory (its cwd,
made private by the parent); adds an audit hook; runs the code; writes one envelope on stdout:
`{"ok", "result", "stdout", "error", "detail"}`.
"""
from __future__ import annotations

import io
import json
import os
import sys
import traceback
from typing import Any


class SandboxBootstrap:
    """architecture.md §6 steps 2–4 in the child, plus the audit hook of DL-130."""

    _WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
    _BLOCKED_PREFIXES = ("socket.", "subprocess.", "ctypes.", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
                         "pty.", "webbrowser.", "urllib.", "http.", "ftplib.", "smtplib.", "telnetlib.")
    _BLOCKED = frozenset({"os.system", "os.forkpty", "os.kill", "os.killpg", "signal.pthread_kill", "sys.addaudithook",
                          "sys.remote_exec",
                          # Windows: open a file with its program, start a process, write the registry or a hive
                          # file (reading the local registry stays allowed: dateutil reads its time zones there)
                          "os.startfile", "_winapi.CreateProcess", "_winapi.CreateJunction",
                          "winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey", "winreg.DeleteValue",
                          "winreg.SaveKey", "winreg.LoadKey", "winreg.DisableReflectionKey",
                          "winreg.EnableReflectionKey"})
    _PATH_EVENTS = frozenset({"os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.chown", "os.link",
                              "os.symlink", "os.truncate", "os.utime", "shutil.rmtree",
                              "shutil.copyfile", "shutil.move", "os.chdir", "os.chflags", "os.lchown"})

    _LIST_EVENTS = frozenset({"os.listdir", "os.scandir"})   # read-only: allowed where reading is (imports list folders)

    def __init__(self) -> None:
        self._work = os.path.realpath(os.getcwd())
        self._readable = tuple(os.path.realpath(p) for p in
                               {sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix,
                                *[p for p in sys.path if p], "/usr/share/zoneinfo", "/usr/lib/locale",
                                # frozen into the desktop app (DL-181), imports read the archive in the executable
                                *([sys.executable] if getattr(sys, "frozen", False) else [])})
        self._real_stdout = sys.stdout

    def main(self) -> None:
        request = json.loads(sys.stdin.read())
        packages = request.get("packages") or []   # set by the parent only for a Windows venv (SubprocessSandbox)
        sys.path.extend(packages)
        self._readable += tuple(os.path.realpath(p) for p in packages)
        limits = request["limits"]
        with open("input.json", "w", encoding="utf-8") as f:   # before the limits: the tables are ours, not the code's
            json.dump(request["tables"], f)
        del request["tables"]
        self._limit(limits)
        # Loaded before the hook, so the hook refuses every ctypes event: importing ctypes opens the running program
        # (POSIX) or kernel32 (Windows), and numpy and pandas import it.
        import ctypes  # noqa: F401
        sys.addaudithook(self._hook)
        captured = io.StringIO()
        sys.stdout = captured
        try:
            exec(compile(request["code"], "<custom calculation>", "exec"), {"__name__": "__main__"})
        except MemoryError:
            return self._answer(False, None, captured, limits, "memory", "MemoryError")
        except BaseException as error:   # the generated code's failure is a result, not a crash of the bootstrap
            return self._answer(False, None, captured, limits, "code_error", self._describe(error))
        finally:
            sys.stdout = self._real_stdout
        text = captured.getvalue().strip()
        try:
            value = json.loads(text)
        except ValueError:
            return self._answer(False, None, captured, limits, "code_error", "The code must print one JSON value.")
        if len(text) > limits["result_bytes"]:
            return self._answer(False, None, captured, limits, "code_error", "The result is too large.")
        return self._answer(True, value, captured, limits, None, None)

    def _limit(self, limits: dict[str, Any]) -> None:
        if sys.platform == "win32":
            return   # no setrlimit: the parent has put this process in a Job Object with the limits (DL-181)
        import resource
        cpu, memory, size = limits["cpu_seconds"], limits["memory_bytes"], limits["file_size_bytes"]
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        if sys.platform != "darwin":   # macOS refuses it; the parent watches the memory there (DL-181)
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))   # no new processes or threads

    def _hook(self, event: str, args: tuple[Any, ...]) -> None:
        if event == "winreg.ConnectRegistry" and args and args[0] is not None:
            raise PermissionError(f"Not allowed in a custom calculation: {event}")   # another computer's registry
        if event in self._BLOCKED or event.startswith(self._BLOCKED_PREFIXES):
            raise PermissionError(f"Not allowed in a custom calculation: {event}")
        if event == "open":
            self._check_open(args)
        elif event in self._LIST_EVENTS:
            path = args[0] if args else None
            if isinstance(path, (str, bytes)) and not self._readable_path(path):
                raise PermissionError(f"Not allowed outside the work directory: {event}")
        elif event in self._PATH_EVENTS:
            for arg in args:
                if isinstance(arg, (str, bytes)) and not self._inside(arg, self._work):
                    raise PermissionError(f"Not allowed outside the work directory: {event}")

    def _check_open(self, args: tuple[Any, ...]) -> None:
        path, mode, flags = (list(args) + [None, None, None])[:3]
        if not isinstance(path, (str, bytes)):
            return                                    # an already open descriptor
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) \
            or (isinstance(flags, int) and flags & self._WRITE_FLAGS)
        if self._inside(path, self._work) or (not writing and self._readable_path(path)):
            return
        raise PermissionError("Not allowed outside the work directory: open")

    def _readable_path(self, path: str | bytes) -> bool:
        return self._inside(path, self._work) or any(self._inside(path, root) for root in self._readable)

    @staticmethod
    def _inside(path: str | bytes, root: str) -> bool:
        real = os.path.normcase(os.path.realpath(os.fsdecode(path)))
        root = os.path.normcase(root)   # Windows paths compare without case
        return real == root or real.startswith(root.rstrip(os.sep) + os.sep)

    @staticmethod
    def _describe(error: BaseException) -> str:
        last = traceback.extract_tb(error.__traceback__)
        line = next((f.lineno for f in reversed(last) if f.filename == "<custom calculation>"), None)
        where = f" (line {line})" if line else ""
        return f"{type(error).__name__}: {error}{where}"[:500]

    def _answer(self, ok: bool, value: Any, captured: io.StringIO, limits: dict[str, Any], error: str | None,
                detail: str | None) -> None:
        stdout = captured.getvalue()[: limits["stdout_bytes"]]
        envelope = {"ok": ok, "result": value, "stdout": stdout, "error": error, "detail": detail}
        self._real_stdout.write(json.dumps(envelope))
        self._real_stdout.flush()


if __name__ == "__main__":
    SandboxBootstrap().main()
