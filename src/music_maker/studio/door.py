"""Which door a request came through, who is behind it, and what is refused before the app sees it.

``make studio`` has one door, for this computer. ``make server`` has two: that one,
which needs no sign-in and acts as the admin, and the remote one, for people elsewhere,
which a tunnel publishes. A request cannot say which door it used: ``Door`` writes it.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders

from .accounts import ADMIN

if TYPE_CHECKING:
    from .server import Server

REMOTE, VIEWER = "music_maker.remote", "music_maker.viewer"  # in the scope of a request
LOCAL = {"127.0.0.1", "localhost"}
# What a tunnel or a proxy adds. Nothing on this computer sends them.
FORWARDED = ("x-forwarded-for", "x-forwarded-host", "forwarded", "tailscale-funnel-request")

COOKIE = "__Host-session"
# The only addresses under /api that answer someone who is not signed in.
OPEN = {("GET", "/api/me"), ("POST", "/api/session"), ("POST", "/api/invitation")}
SAFE = ("GET", "HEAD")

RECORDING, OTHER, SMALL = 500 * 10**6, 50 * 10**6, 8 * 10**3  # bytes a request may have
QUIET, IN_ALL = 30, 20  # seconds: without anything arriving, and for a small request in all

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; media-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
}


@dataclass(frozen=True)
class Viewer:
    """Who asks, and the folder of the songs they see."""

    name: str
    library: Path
    admin: bool = False
    remote: bool = False


class Door:
    """The app behind one port."""

    def __init__(self, app, remote: bool):
        self._app, self._remote = app, remote

    async def __call__(self, scope, receive, send) -> None:
        await self._app({**scope, REMOTE: self._remote}, receive, send)


def viewer(request: Request) -> Viewer:
    found = request.scope.get(VIEWER)
    if found is None:
        raise HTTPException(401, "Sign in first.")
    return found


def admin(request: Request) -> Viewer:
    found = viewer(request)
    if not found.admin:
        raise HTTPException(403, "Only the admin can do this.")
    return found


def is_remote(request: Request) -> bool:
    return request.scope.get(REMOTE, False)


def address(request: Request) -> str:
    """Where a request at the remote door comes from: the tunnel writes it, whatever was sent."""
    told = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return told or (request.client.host if request.client else "")


def without_folders(text: str) -> str:
    """For people elsewhere: names of files stay, the folders of this computer go."""
    return re.sub(
        r"(?:\b[A-Za-z]:|(?<![\w.:/\\]))(?:[\\/]+[^\\/:*?\"'<>|\r\n]+)*[\\/]+(?=[^\\/\s])", "", text
    )


def from_here(request: Request) -> bool:
    """Whether a request at the local door comes from this computer, and from no other website,
    which can reach this port through the user's browser."""
    if urlsplit(f"//{request.headers.get('host', '')}").hostname not in LOCAL:
        return False
    if any(name in request.headers for name in FORWARDED):
        return False
    origin = request.headers.get("origin")
    if origin is not None and urlsplit(origin).hostname not in LOCAL:
        return False
    return request.headers.get("sec-fetch-site") != "cross-site"


def from_our_pages(request: Request) -> bool:
    """The same at the remote door, whose name is not known beforehand."""
    origin = request.headers.get("origin")
    if origin is None:
        # Browsers always name the page that changes something.
        if request.method not in SAFE:
            return False
    elif urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower():
        return False
    return request.headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")


class Guard:
    """Stands in front of every route, and refuses by default."""

    def __init__(self, app, workspace: Path, server: Server | None = None):
        self._app, self._workspace, self._server = app, workspace, server

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":  # the studio has nothing else, such as a websocket
            return
        # An app made for the server takes a request that came through no door as one from elsewhere.
        remote = self._server is not None and scope.get(REMOTE, True)
        scope = {**scope, REMOTE: remote}
        request = Request(scope)
        if not remote:
            if not from_here(request):
                return await refusal(403, "Only this computer can use the studio.")(scope, receive, send)
            scope[VIEWER] = Viewer(ADMIN, self._workspace, admin=True)
            return await self._app(scope, receive, send)

        api = scope["path"].startswith("/api")
        opened = (scope["method"], scope["path"]) in OPEN
        name = self._server.accounts.who(request.cookies.get(COOKIE)) if api else None

        async def refuse(status: int, why: str) -> None:
            await refusal(status, why)(scope, receive, with_headers(send, api))

        if not api and scope["method"] not in SAFE:
            return await refuse(405, "Nothing can be sent here.")
        if api and not from_our_pages(request):
            return await refuse(403, "This request did not come from the studio's pages.")
        if api and not name and not opened:
            return await refuse(401, "Sign in first.")
        if name:
            scope[VIEWER] = Viewer(name, self._server.library(name), name == ADMIN, remote=True)
        adding = (scope["method"], scope["path"]) == ("POST", "/api/songs")
        limit = SMALL if opened or not api else RECORDING if adding else OTHER
        if int(request.headers.get("content-length", "0") or 0) > limit:
            return await refuse(413, TOO_LARGE)
        turns, who = (self._server.requests, name) if name else (self._server.strangers, address(request))
        try:
            leave = await turns.enter(who) if api else nothing
        except HTTPException as e:
            return await refuse(e.status_code, e.detail)
        try:
            took = IN_ALL if limit == SMALL else None
            await self._app(scope, counted(receive, limit, took), with_headers(send, api, leave))
        finally:
            leave()


TOO_LARGE = "This is more than the server accepts at once."


def nothing() -> None:
    pass


def refusal(status: int, why: str) -> JSONResponse:
    return JSONResponse({"detail": why}, status_code=status)


def with_headers(send, api: bool, begun: Callable[[], None] = nothing):
    async def sending(message) -> None:
        if message["type"] == "http.response.start":
            begun()
            headers = MutableHeaders(scope=message)
            for name, value in HEADERS.items():
                headers[name] = value
            if api:
                headers.setdefault("Cache-Control", "no-store")
        await send(message)

    return sending


def counted(receive, limit: int, in_all: float | None):
    """What is sent, given up when it is too much or stops coming."""
    clock = asyncio.get_running_loop().time
    got, more, end = 0, True, clock() + in_all if in_all else None

    async def receiving():
        nonlocal got, more
        if not more:
            return await receive()  # only waits for the page to go away
        try:
            wait = QUIET if end is None else max(min(QUIET, end - clock()), 0)
            message = await asyncio.wait_for(receive(), wait)
        except TimeoutError:
            raise HTTPException(408, "The request stopped arriving.") from None
        if message["type"] == "http.request":
            got += len(message.get("body", b""))
            more = message.get("more_body", False)
            if got > limit:
                raise HTTPException(413, TOO_LARGE)
        return message

    return receiving
