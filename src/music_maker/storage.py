"""Small file helpers shared by every stage."""

from __future__ import annotations

import contextlib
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
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    _retry(lambda: os.replace(tmp, path))


class Kept:
    """A JSON file that one process owns: read once, then kept in memory, which is the truth.

    Threads that read and write the file itself get in each other's way, above all on Windows. ::

        with kept.changing() as data:
            data["name"] = "value"
    """

    def __init__(self, path: Path, new: Any):
        self.path, self.lock = path, threading.RLock()
        self.data = read_json(path) if path.exists() else new

    @contextlib.contextmanager
    def changing(self) -> Iterator[Any]:
        with self.lock:
            yield self.data
            write_json(self.path, self.data)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(data: Any) -> str:
    text = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
