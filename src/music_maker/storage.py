"""Small file helpers shared by every stage."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    # Windows refuses to open a file in the instant it is being replaced.
    return json.loads(_retry(lambda: path.read_text(encoding="utf-8"), attempts=5, wait=0.02))


def write_json(path: Path, data: Any) -> None:
    """Write through a temporary file so a reader never sees half a document."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")  # its own, if two are written at once
    try:
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        _retry(lambda: os.replace(tmp, path))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


class Kept:
    """A JSON file that one process owns: read once, then kept in memory, which is the truth.

    Threads that read and write the file itself get in each other's way, above all on Windows. ::

        with kept.changing() as data:
            data["name"] = "value"

    ``data`` is what was last written, and is never changed in place: whoever reads it needs no
    lock, and a change that fails leaves no trace.
    """

    def __init__(self, path: Path, new: Any):
        self.path, self.lock = path, threading.RLock()
        self.data = read_json(path) if path.exists() else new

    @contextlib.contextmanager
    def changing(self) -> Iterator[Any]:
        with self.lock:
            data = copy.deepcopy(self.data)
            yield data
            write_json(self.path, data)
            self.data = data


@contextlib.contextmanager
def locked(file: Path, wait: bool = False) -> Iterator[None]:
    """One at a time; without ``wait``, BlockingIOError if another is inside. The system lets go after a crash."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a+b") as f:
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if not wait:
                    raise BlockingIOError(f"{file} is in use") from None
                time.sleep(0.5)
        yield


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(data: Any) -> str:
    text = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def folder_size(folder: Path) -> int:
    """Bytes taken by all the files in a folder."""
    total = 0
    for where, _, files in os.walk(folder):
        for name in files:
            with contextlib.suppress(FileNotFoundError):  # a run replaces its files as it goes
                total += os.lstat(os.path.join(where, name)).st_size
    return total


def remove_tree(path: Path) -> None:
    if path.exists():
        _retry(lambda: shutil.rmtree(path))


def move_new(src: Path, dst: Path) -> None:
    """Rename a folder to a name that is not taken; OSError if another folder has it."""
    _retry(lambda: os.rename(src, dst))


def replace_dir(src: Path, dst: Path) -> None:
    remove_tree(dst)
    _retry(lambda: os.replace(src, dst))


def _retry(action, attempts: int = 20, wait: float = 0.1) -> Any:
    """Windows briefly locks fresh files (antivirus, indexer); wait for it."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(wait)
