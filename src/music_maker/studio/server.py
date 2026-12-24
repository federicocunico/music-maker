"""What ``make server`` adds to the studio: people, their folders and space, the rules of the queue, a log.

All of it is kept in ``workspace/.server``. The admin's songs are those of the workspace itself.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import threading
import time
from collections import deque
from pathlib import Path

from fastapi import HTTPException

from ..config import in_container
from ..project import Project, list_projects, remove_deleted
from ..storage import Kept, folder_size, remove_tree
from .accounts import ADMIN, Accounts
from .door import Viewer
from .rules import ServerRules
from .turnstile import Turnstile

FOLDER = ".server"
FLOOR = 5 * 10**9  # bytes of the disk that stay free
LEFT_OVER = (".upload-*", ".download-*", ".stems-*", ".*.tmp")  # what a server that was killed had begun


class Log:
    """Who did what, a line each, the latest kept at hand."""

    LATEST = 200
    LARGEST = 5 * 10**6  # bytes; then the file starts anew, and the one before is kept

    def __init__(self, file: Path):
        self._file, self._lock = file, threading.Lock()
        lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
        self._latest = deque((json.loads(line) for line in lines[-self.LATEST :]), self.LATEST)

    def add(self, who: str, what: str, about: str = "") -> None:
        entry = {"time": round(time.time()), "who": who[:64], "what": what, "about": about[:200]}
        with self._lock:
            self._latest.append(entry)
            if self._file.exists() and self._file.stat().st_size > self.LARGEST:
                os.replace(self._file, self._file.with_suffix(".before.jsonl"))
            with self._file.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def latest(self) -> list[dict]:
        with self._lock:
            return list(self._latest)[::-1]


class Server:
    def __init__(self, workspace: Path):
        self.workspace, self.folder = workspace, workspace / FOLDER
        self.folder.mkdir(parents=True, exist_ok=True)
        # For whoever runs the server only. In the container a folder made by Windows cannot be changed,
        # and is already as private as the account of its owner.
        with contextlib.suppress(PermissionError) if in_container() else contextlib.nullcontext():
            self.folder.chmod(0o700)
        self.accounts = Accounts(self.folder)
        self.rules = ServerRules(self.folder)
        self.log = Log(self.folder / "log.jsonl")
        self.settings = Kept(self.folder / "settings.json", {"address": None})
        # Long work, such as preparing a download, and short work, such as drawing a waveform.
        self.long, self.short = Turnstile(2, 6), Turnstile(2, 6)
        # Compressing: a song's page asks for all its recordings, and waits for them.
        self.sound = Turnstile(2, 4, patience=90)
        # Any request until its answer begins: the server has 40 threads, and some stay for this computer.
        self.requests = Turnstile(8, 24)
        # The same for people not signed in, by address.
        self.strangers = Turnstile(2, 4, line=4, crowd=40)
        # Their connections, by address, while they sign in and while they read the pages. Fewer than
        # those of the door, so that some are left for the others.
        self.callers = Turnstile(8, 40, line=8, crowd=20)
        self.readers = Turnstile(8, 80, line=40, crowd=80)

    def library(self, name: str) -> Path:
        return self.workspace if name == ADMIN else self.folder / "users" / name

    def find(self, owner: str, song: str) -> Project | None:
        project = Project(self.library(owner) / song)
        known = owner == ADMIN or owner in self.accounts.users()
        return project if known and (project.root / "project.json").is_file() else None

    def clean(self) -> None:
        """Remove what was left half done. Only at the start, when nothing is under way."""
        for name in (ADMIN, *self.accounts.users()):
            library = self.library(name)
            remove_deleted(library)
            for left in (found for pattern in LEFT_OVER for found in library.glob(pattern)):
                remove_tree(left) if left.is_dir() else left.unlink()
        remove_deleted(self.folder / "users")  # users deleted with their songs

    # --- space ---

    def check_space(self, viewer: Viewer) -> None:
        """Before anything that makes a user's songs larger."""
        if shutil.disk_usage(self.workspace).free < FLOOR:
            raise HTTPException(507, "The server's disk is almost full. The admin can free some space.")
        if self.is_full(viewer.name):
            raise HTTPException(
                507,
                f"Your songs take the {self.accounts.allowed(viewer.name) / 1e9:.0f} GB you may use. "
                "Delete some, or ask the admin for more.",
            )

    def is_full(self, name: str, size: int | None = None) -> bool:
        """Whether a user's songs take all they may. ``size`` saves walking the folder again."""
        if name == ADMIN:
            return False
        size = folder_size(self.library(name)) if size is None else size
        return size >= self.accounts.allowed(name)

    def songs(self, name: str) -> list[Project]:
        return list_projects(self.library(name))
