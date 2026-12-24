"""Starts the studio, for this computer alone or as a server with a second door, and opens it."""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import signal
import socket
import subprocess
import threading
import webbrowser
from collections.abc import Callable, Iterator
from pathlib import Path

import uvicorn
from uvicorn.protocols.http.h11_impl import H11Protocol

from ..config import REPO, in_container
from .app import PAGES, create_app
from .door import Door
from .server import FOLDER, Server

HOST = "127.0.0.1"  # this computer only
DEV_PORT = 4311
REMOTE_PORT = 4320
CONNECTIONS = 200  # at once, at the remote door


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
    if not dev:
        check_built()
    check_free(port, "--port")
    workspace.mkdir(parents=True, exist_ok=True)
    with alone(workspace) if (workspace / FOLDER).exists() else contextlib.nullcontext():
        _serve(workspace, port, browser, dev, say, host)


def _serve(
    workspace: Path, port: int, browser: bool, dev: bool, say: Callable[[str], None], host: str
) -> None:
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


def check_built() -> None:
    if not (PAGES / "index.html").exists():
        raise StudioError("The studio is not built yet. Run `make setup` first.")


def check_free(port: int, option: str) -> None:
    if in_use(port):
        raise StudioError(
            f"Port {port} is in use. The studio may already be open at http://{HOST}:{port}; "
            f"otherwise choose another one with {option}."
        )


# --- the server ---


class Patient(H11Protocol):
    """A connection at the remote door. uvicorn would wait for ever for the rest of a request, or
    for someone who does not read the answer, and a stranger could take all the connections so.

    Of its two protocols, the one that takes no more than 64 KB of headers, and no second request
    before the first is answered.
    """

    LOOK, CHANCES = 10, 2  # seconds between two looks, and how many may find that nothing moved

    def connection_made(self, transport) -> None:
        super().connection_made(transport)
        self._held, self._moved, self._still, self._last = False, True, 0, None
        self._next = self.loop.call_later(self.LOOK, self._look)

    def connection_lost(self, exc) -> None:
        self._next.cancel()
        super().connection_lost(exc)

    def pause_writing(self) -> None:
        self._held = True  # more is waiting to be read than is kept for them
        super().pause_writing()

    def resume_writing(self) -> None:
        self._held, self._moved = False, True
        super().resume_writing()

    def _look(self) -> None:
        answering = self.cycle is not None and not self.cycle.response_complete and not self._held
        moved = self._moved or self.cycle is not self._last or answering
        self._still = 0 if moved else self._still + 1
        self._moved, self._last = False, self.cycle
        if self._still >= self.CHANCES:
            self.transport.abort()  # to close it would wait for what they do not read
        else:
            self._next = self.loop.call_later(self.LOOK, self._look)


class _One(uvicorn.Server):
    """One of the two doors: whoever starts both also stops both."""

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


def serve_everyone(
    workspace: Path,
    port: int,
    remote_port: int,
    browser: bool,
    say: Callable[[str], None],
    host: str = HOST,
    worker: tuple[str, ...] | None = None,
) -> None:
    """Run the studio as a server until it is closed."""
    check_built()
    if port == remote_port:
        raise StudioError("The two doors need different ports.")
    check_free(port, "--port")
    check_free(remote_port, "--remote-port")
    with alone(workspace):
        server = Server(workspace)
        if not server.accounts.admin_is_set():
            command = "make docker-server-password" if in_container() else "make server-password"
            raise StudioError(f"The admin has no password yet. Set it with `{command}`.")
        server.clean()
        with _listening(host, port) as home, _listening(host, remote_port) as away:
            app = create_app(workspace, server=server, **({"worker": worker} if worker else {}))
            address = server.settings.data["address"]
            say(f"This computer: [bold]http://{HOST}:{port}[/], as the admin.")
            say(
                f"Elsewhere: [bold]{address}[/]"
                if address
                else "Elsewhere: run `make funnel-on` to go online."
            )
            say("Press Ctrl+C to close. What is running or waiting goes on at the next start.")
            if browser:
                threading.Timer(1, webbrowser.open, [f"http://{HOST}:{port}"]).start()
            asyncio.run(_both(app, home, away))


async def _both(app, home: socket.socket, away: socket.socket) -> None:
    def door(remote: bool) -> _One:
        return _One(
            uvicorn.Config(
                Door(app, remote),
                http=Patient if remote else "auto",
                log_level="warning",
                lifespan="off",  # the app begins and ends once, below
                proxy_headers=False,  # door.py reads what the tunnel says
                server_header=False,
                limit_concurrency=CONNECTIONS if remote else None,
                timeout_graceful_shutdown=1,
            )
        )

    doors = [door(remote=False), door(remote=True)]

    def close(*_) -> None:
        for one in doors:
            one.force_exit = one.should_exit  # the second time
            one.should_exit = True

    kinds = [signal.SIGINT, signal.SIGTERM, *([signal.SIGBREAK] if os.name == "nt" else [])]
    before = {kind: signal.signal(kind, close) for kind in kinds}
    try:
        async with app.router.lifespan_context(app):
            try:
                await asyncio.gather(*(d.serve([s]) for d, s in zip(doors, (home, away), strict=True)))
            finally:
                close()
    finally:
        for kind, handler in before.items():
            signal.signal(kind, handler)


@contextlib.contextmanager
def _listening(host: str, port: int) -> Iterator[socket.socket]:
    """The port, taken before anything begins, so that one that is not free stops the start."""
    with socket.socket() as s:
        # On Windows the usual option would share the port with whoever has it.
        s.setsockopt(
            socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if os.name == "nt" else socket.SO_REUSEADDR, 1
        )
        try:
            s.bind((host, port))
        except OSError:
            raise StudioError(f"Port {port} is in use.") from None
        s.setblocking(False)
        yield s


@contextlib.contextmanager
def alone(workspace: Path) -> Iterator[None]:
    """Only one server, or studio beside one, at a time. The system lets go of the lock after a crash."""
    file = workspace / FOLDER / "lock"
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise StudioError("The server is running on these songs. Close it first.") from None
        yield


def in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((HOST, port)) == 0
