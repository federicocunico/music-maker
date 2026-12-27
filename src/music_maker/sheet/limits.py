"""A process of its own for what opens a PDF, which may come from anyone.

A small PDF can ask for any amount of memory, in more ways than can be looked for one by one, and what
reads it takes the memory before anything can be weighed. So the process that opens it looks at how much
it has, and ends with a code that says why when that is more than a sheet needs. It also ends when its
time is over, and with the program that started it.

    begin(seconds)      in that process, before anything else
    run(module, ...)    starts it from outside and waits for it
"""

from __future__ import annotations

import ctypes
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from ..config import sheet_memory

# What it ends with. Neither Python nor a signal uses these.
NO_MEMORY, NO_TIME = 83, 84
TOO_MUCH_MEMORY = (
    "This file needs more memory than a sheet should. If it holds pictures, export them smaller: 200 to 300 dots "
    "per inch are fine enough."
)
LOOK = 0.02  # seconds between two looks: what unpacks a file fastest takes some 50 MB meanwhile
# Seconds after its time is over when it is ended from outside.
LATE = 5
# Linux also refuses what asks for very much at once, between two looks. It counts addresses, and libraries
# reserve room for this many bytes more than they touch.
RESERVED = 3 << 30
STARTED = "MUSIC_MAKER_STARTED_READER"


class Said(Exception):
    """What it wrote on its error output: the cause of an error whose message is for the user."""


@dataclass(frozen=True)
class Ended:
    code: int
    out: bytes
    said: Said | None


class Watch:
    """Ends this process when it has more than ``memory`` bytes, or takes longer than it is given."""

    def __init__(self, memory: int, seconds: float | None = None):
        self._memory = memory
        self.give(seconds)
        threading.Thread(target=self._look, daemon=True).start()

    def give(self, seconds: float | None) -> None:
        """The time from now on. None: as long as it takes."""
        self._end = math.inf if seconds is None else time.monotonic() + seconds

    def _look(self) -> None:
        while True:
            if in_use() > self._memory:
                os._exit(NO_MEMORY)
            if time.monotonic() > self._end:
                os._exit(NO_TIME)
            time.sleep(LOOK)


def begin(seconds: float | None = None) -> Watch:
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (sheet_memory() + RESERVED,) * 2)
    if os.environ.pop(STARTED, None):
        threading.Thread(target=end_with_who_started_it, daemon=True).start()
    return Watch(sheet_memory(), seconds)


def end_with_who_started_it() -> None:
    while os.read(0, 1):
        pass
    os._exit(1)


def run(
    module: str,
    *arguments: object,
    seconds: float | None = None,
    heard: Callable[[bytes], None] = lambda line: None,
) -> Ended:
    """Run a module that calls ``begin`` with these ``seconds``. ``heard`` is given each line of its
    output as it comes."""
    # -P: started from a folder of downloads, it must not take a module from there.
    command = [sys.executable, "-P", "-m", module, *map(str, arguments)]
    # One thread for its few numbers: each would reserve addresses.
    surroundings = {**os.environ, STARTED: "1", "OPENBLAS_NUM_THREADS": "1"}
    pipe, out = subprocess.PIPE, []
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=pipe, stdout=pipe, stderr=errors, env=surroundings)
        outside = Outside(process, seconds)
        try:
            for line in process.stdout:
                heard(line)
                out.append(line)
            process.wait()
        finally:
            process.kill()  # does nothing when it has ended
            process.wait()
            process.stdin.close()
            process.stdout.close()
        errors.seek(max(errors.seek(0, os.SEEK_END) - 4000, 0))
        said = errors.read().decode("utf-8", "replace").strip()
    return Ended(outside.stopped or process.returncode, b"".join(out), Said(f"\n{said}") if said else None)


class Outside(threading.Thread):
    """Looks at another process too: one long step that is not written in Python, such as making a list of
    a billion numbers, stops all its threads, and its own watch with them."""

    def __init__(self, process: subprocess.Popen, seconds: float | None):
        super().__init__(daemon=True)
        self.process, self.stopped = process, 0
        self._end = math.inf if seconds is None else time.monotonic() + seconds + LATE
        self.start()

    def run(self) -> None:
        while self.process.poll() is None:
            late = time.monotonic() > self._end
            if late or in_use(self.process) > sheet_memory():
                self.stopped = NO_TIME if late else NO_MEMORY
                self.process.kill()
                return
            time.sleep(LOOK)


# --- how much memory a process has ----------------------------------------------


def in_use(process: subprocess.Popen | None = None) -> int:
    """Bytes of memory of a process, or of this one. 0 when it has just ended."""
    if sys.platform == "win32":
        return in_use_on_windows(process)
    if sys.platform == "darwin":
        return in_use_on_a_mac(process.pid if process else os.getpid())
    # Not getrusage: on Linux a process starts with the most that the one before it had.
    try:
        with open(f"/proc/{process.pid if process else 'self'}/statm", "rb") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, IndexError):
        return 0


class MacUsage(ctypes.Structure):
    """rusage_info_v0 of sys/resource.h."""

    _fields_ = [("uuid", ctypes.c_uint8 * 16), ("numbers", ctypes.c_uint64 * 10)]


def in_use_on_a_mac(pid: int) -> int:
    found = MacUsage()
    if ctypes.CDLL(None).proc_pid_rusage(pid, 0, ctypes.byref(found)):
        return 0
    return found.numbers[7]  # ri_phys_footprint: also what the system has packed or moved to the disk


class WindowsUsage(ctypes.Structure):
    """PROCESS_MEMORY_COUNTERS of psapi.h."""

    _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32), ("numbers", ctypes.c_size_t * 8)]


def in_use_on_windows(process: subprocess.Popen | None) -> int:
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    handle = int(process._handle) if process else kernel.GetCurrentProcess()
    found = WindowsUsage(size=ctypes.sizeof(WindowsUsage))
    if not kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(found), found.size):
        return 0
    return found.numbers[6]  # PagefileUsage: also what Windows has moved to the disk
