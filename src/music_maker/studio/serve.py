"""Starts the studio and opens it in the browser."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import webbrowser
from collections.abc import Callable
from pathlib import Path

import uvicorn

from ..config import REPO
from .app import PAGES, create_app

HOST = "127.0.0.1"  # this computer only
DEV_PORT = 4311


class StudioError(Exception):
    """The message is shown to the user."""


def serve(
    workspace: Path, port: int, browser: bool, dev: bool, say: Callable[[str], None], host: str = HOST
) -> None:
    """Run the studio until it is closed.

    ``host`` is the address to listen on. A container listens on all of its own
    and publishes the port to this computer alone. Requests that name another
    host are refused in either case.
    """
    if not dev and not (PAGES / "index.html").exists():
        raise StudioError("The studio is not built yet. Run `make setup` first.")
    if in_use(port):
        raise StudioError(
            f"Port {port} is in use. The studio may already be open at http://{HOST}:{port}; "
            f"otherwise choose another one with --port."
        )
    workspace.mkdir(parents=True, exist_ok=True)
    pages = None
    if dev:
        npm = shutil.which("npm")
        if not npm:
            raise StudioError("npm was not found. It comes with Node.js.")
        pages = subprocess.Popen(
            [npm, "run", "dev", "--prefix", str(REPO / "web")], env={**os.environ, "MUSIC_MAKER_HOST": host}
        )
    url = f"http://{HOST}:{DEV_PORT if dev else port}"
    say(
        f"The studio is at [bold]{url}[/]. Press Ctrl+C to close it; a running song stops and can be resumed."
    )
    if browser:
        threading.Timer(3 if dev else 1, webbrowser.open, [url]).start()
    try:
        uvicorn.run(
            create_app(workspace), host=host, port=port, log_level="warning", timeout_graceful_shutdown=1
        )
    finally:
        if pages:
            pages.terminate()


def in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((HOST, port)) == 0
