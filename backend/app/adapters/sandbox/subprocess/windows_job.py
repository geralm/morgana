from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from app.ports.sandbox import SandboxLimits


class _BasicLimits(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                     "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _BasicLimits), ("IoInfo", _IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class WindowsJob:
    """The sandbox child's limits on Windows (AD-14, DL-181), where `resource.setrlimit` does not exist: a Job
    Object caps the child's CPU time and memory, allows no second process, and kills the child when the job is
    closed. Windows has no per-file size limit; writes stay confined to the work directory by the audit hook.

    The child is put in the job before it is sent its code: it waits on stdin until then, so no generated code
    runs outside the limits."""

    # The exit codes of a child the job stopped for CPU time: STATUS_QUOTA_EXCEEDED (seen on Windows Server 2025)
    # and ERROR_NOT_ENOUGH_QUOTA (the documented one).
    EXIT_CPU_LIMIT = (0xC0000044, 1816)

    _EXTENDED_LIMIT_INFORMATION = 9
    _LIMIT_PROCESS_TIME = 0x00000002
    _LIMIT_ACTIVE_PROCESS = 0x00000008
    _LIMIT_PROCESS_MEMORY = 0x00000100
    _LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
    _LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001

    def __init__(self) -> None:
        self._handle: int | None = None

    def confine(self, pid: int, limits: SandboxLimits) -> bool:
        """Puts the process in a new job with the limits. False when Windows refused; the caller then stops it."""
        if sys.platform != "win32":
            return False
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return False
        self._handle = job
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = (self._LIMIT_PROCESS_TIME | self._LIMIT_ACTIVE_PROCESS
                                                 | self._LIMIT_PROCESS_MEMORY | self._LIMIT_DIE_ON_UNHANDLED_EXCEPTION
                                                 | self._LIMIT_KILL_ON_JOB_CLOSE)
        info.BasicLimitInformation.PerProcessUserTimeLimit = limits.cpu_seconds * 10_000_000   # 100 ns units
        info.BasicLimitInformation.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = limits.memory_bytes
        if not kernel32.SetInformationJobObject(wintypes.HANDLE(job), self._EXTENDED_LIMIT_INFORMATION,
                                                ctypes.byref(info), ctypes.sizeof(info)):
            return False
        process = kernel32.OpenProcess(self._PROCESS_SET_QUOTA | self._PROCESS_TERMINATE, False, pid)
        if not process:
            return False
        try:
            return bool(kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(process)))
        finally:
            kernel32.CloseHandle(wintypes.HANDLE(process))

    def close(self) -> None:
        """Closing the job kills whatever still runs in it."""
        if self._handle is not None and sys.platform == "win32":
            ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(self._handle))
        self._handle = None
