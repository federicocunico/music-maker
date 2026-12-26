"""This computer as the server sees it: the device runs will use, and what is free now.

PyTorch takes hundreds of megabytes and several seconds to load. The server does
not need it, so the device is asked once and in another process.
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from functools import cache
from pathlib import Path

ASK = "from music_maker.models.registry import device, lent_memory; print(device(), lent_memory() or 0)"
_answer: list[str] = []
_asking = threading.Lock()


def device(wait: bool = True) -> str | None:
    """ "cuda", "mps" or "cpu"; None when it is not known yet and ``wait`` is off."""
    if not wait:
        return _answer[0] if _answer else None
    with _asking:
        if not _answer:
            told = subprocess.run([sys.executable, "-c", ASK], capture_output=True, text=True).stdout
            # When PyTorch does not even load, the run itself will say why.
            _answer.extend(told.splitlines()[-1].split() if told.strip() else ["cuda"])
    return _answer[0]


def lent_memory() -> int | None:
    """Bytes the runs may use of the graphics card, or of a Mac's memory; None when there is none, or
    it is not known. Waits as ``device`` does."""
    device()
    return int(_answer[1]) or None if len(_answer) > 1 else None


@dataclass(frozen=True)
class Card:
    name: str
    total: int  # bytes
    used: int
    busy: int  # percent


def card() -> Card | None:
    """The first graphics card as the driver sees it, all programs included; None without one."""
    ask = ["--query-gpu=name,memory.total,memory.used,utilization.gpu", "--format=csv,noheader,nounits"]
    try:
        answer = subprocess.run(["nvidia-smi", *ask], capture_output=True, text=True, timeout=10).stdout
        name, total, used, busy = (part.strip() for part in answer.splitlines()[0].rsplit(",", 3))
        return Card(name, int(total) << 20, int(used) << 20, int(busy))
    except (OSError, subprocess.TimeoutExpired, IndexError, ValueError):
        return None


def memory() -> tuple[int, int]:
    """The computer's memory: bytes used, and in all."""
    if sys.platform == "win32":

        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ("total", "free", "a", "b", "c", "d", "e")
            ]

        status = Status(size=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.total - status.free, status.total
    if sys.platform == "darwin":
        told = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
        page = int(re.search(r"page size of (\d+)", told)[1])
        pages = {name: int(n) for name, n in re.findall(r"^\"?([^:\"]+)\"?:\s+(\d+)\.", told, re.MULTILINE)}
        # As the system's own monitor counts: not what it only keeps in case it is asked again.
        used = sum(pages[f"Pages {kind}"] for kind in ("active", "wired down", "occupied by compressor"))
        return used * page, os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    lines = (line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
    known = {name: 1024 * int(value.split()[0]) for name, value in lines}
    return known["MemTotal"] - known["MemAvailable"], known["MemTotal"]


@cache
def _mac() -> tuple[ctypes.CDLL, int]:
    """The system's library, and this computer as it calls it: asking again would take another handle."""
    library = ctypes.CDLL(None)
    library.mach_host_self.restype = ctypes.c_uint
    return library, library.mach_host_self()


def _mac_times() -> list[int]:
    library, host = _mac()
    times, count, processor_load = (ctypes.c_uint * 4)(), ctypes.c_uint(4), 3
    if library.host_statistics(host, processor_load, times, ctypes.byref(count)):
        raise OSError("macOS did not say how busy the processor is.")
    return list(times)


def _processor_times() -> tuple[int, int]:
    """Time spent idle, and in all, since the computer started."""
    if sys.platform == "win32":
        idle, kernel, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        return idle.value, kernel.value + user.value  # the kernel's time includes the idle one
    if sys.platform == "darwin":
        user, kernel, idle, nice = _mac_times()
        return idle, user + kernel + idle + nice
    spent = [int(n) for n in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    return spent[3] + spent[4], sum(spent)


class Processor:
    """How busy the processor was, in percent, since the last time it was asked."""

    def __init__(self):
        self._last, self._lock = _processor_times(), threading.Lock()

    def busy(self) -> int:
        with self._lock:
            idle, total = _processor_times()
            before, self._last = self._last, (idle, total)
        passed = total - before[1]
        return round(100 * (1 - (idle - before[0]) / passed)) if passed else 0
