from __future__ import annotations

import asyncio
import ctypes
import os
import signal
import sys


class _RusageInfoV0(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [
        (name, ctypes.c_uint64) for name in ("user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups",
                                             "pageins", "wired_size", "resident_size", "phys_footprint",
                                             "proc_start_abstime", "proc_exit_abstime")]


class MacMemoryWatch:
    """The sandbox child's memory limit on macOS (AD-14, DL-181), where `RLIMIT_AS` cannot be set: this side reads
    the child's physical footprint every 50 ms and kills it above the limit. Not a hard limit like Linux's: the
    child may pass it by what it allocates in one interval (measured: ~0.2 GB over a 0.5 GB limit) before it stops."""

    INTERVAL = 0.05

    def __init__(self, pid: int, limit_bytes: int) -> None:
        self._pid = pid
        self._limit = limit_bytes
        self.exceeded = False

    async def run(self) -> None:
        """Runs until the child is gone; cancel it when the child has answered."""
        if sys.platform != "darwin":
            return
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        info = _RusageInfoV0()
        while libproc.proc_pid_rusage(self._pid, 0, ctypes.byref(info)) == 0:   # 0 = RUSAGE_INFO_V0
            if info.phys_footprint > self._limit:
                self.exceeded = True
                try:
                    os.killpg(self._pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                return
            await asyncio.sleep(self.INTERVAL)
