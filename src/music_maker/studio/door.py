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

from .accounts import ADMIN, place_of

if TYPE_CHECKING:
    from .server import Server

REMOTE, VIEWER = "music_maker.remote", "music_maker.viewer"  # in the scope of a request
LOCAL = re.compile(r"(127\.0\.0\.1|localhost)(:\d{1,5})?", re.IGNORECASE)
# What a tunnel or a proxy adds. Nothing on this computer sends them.
FORWARDED = ("x-forwarded-for", "x-forwarded-host", "forwarded", "tailscale-funnel-request")

COOKIE = "__Host-session"
# The only addresses under /api that answer someone who is not signed in.
OPEN = {("GET", "/api/me"), ("POST", "/api/session"), ("POST", "/api/invitation")}
SAFE = ("GET", "HEAD")

# Bytes a request may have: a recording, a Guitar Pro file, whatever the pages write, and a sign-in.
RECORDING, TAB, WRITTEN, SMALL = 500 * 10**6, 50 * 10**6, 8 * 10**6, 8 * 10**3
QUIET, PROMPT = 30, 5  # seconds: without anything arriving, and for a sign-in in all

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
    told = ",".join(request.headers.getlist("x-forwarded-for")).split(",")[-1].strip()
    return told or (request.client.host if request.client else "")


def without_folders(text: str) -> str:
    """For people elsewhere: names of files stay, the folders of this computer go."""
    return re.sub(
        r"(?:\b[A-Za-z]:|(?<![\w.:/\\]))(?:[\\/]+[^\\/:*?\"'<>|\r\n]+)*[\\/]+(?=[^\\/\s])", "", text
    )


def from_here(request: Request) -> bool:
    """Whether a request at the local door comes from this computer, and from no other website,
    which can reach this port through the user's browser."""
    hosts, origins = request.headers.getlist("host"), request.headers.getlist("origin")
    if len(hosts) != 1 or not LOCAL.fullmatch(hosts[0]):
        return False
    if any(name in request.headers for name in FORWARDED):
        return False
    if any(not LOCAL.fullmatch(origin.removeprefix("http://")) for origin in origins):
        return False
    return request.headers.get("sec-fetch-site") != "cross-site"


def most(method: str, path: str) -> int:
    """How many bytes a signed-in person may send to an address."""
    if (method, path) == ("POST", "/api/songs"):
        return RECORDING
    return TAB if method == "POST" and path.endswith("/references/import") else WRITTEN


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
        name = self._server.accounts.who(request.cookies.get(COOKIE))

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
        limit = SMALL if not name else most(scope["method"], scope["path"])
        if int(request.headers.get("content-length", "0") or 0) > limit:
            return await refuse(413, TOO_LARGE)
        come_in = leave = nothing
        try:
            if name:
                receive = counted(receive, limit)
                leave = await self._server.requests.enter(name)
            else:
                # From the first byte they send to the last one they read, few of one address. Apart
                # for the pages, which can be read slowly, and for signing in, whose answers are short.
                place = place_of(address(request))
                visitors = self._server.callers if opened else self._server.readers
                come_in = await visitors.enter(place)
                if opened:
                    # Before its turn: who does not finish asking would keep the others waiting.
                    receive = await whole(counted(receive, limit, PROMPT))
                    leave = await self._server.strangers.enter(place)
        except HTTPException as e:
            come_in()
            return await refuse(e.status_code, e.detail)
        try:
            await self._app(scope, receive, with_headers(send, api, leave))
        finally:
            leave()
            come_in()


TOO_LARGE = "This is more than the server accepts at once."
STOPPED = "The request stopped arriving."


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
            if message["status"] == 408:
                headers["Connection"] = "close"  # what they still send would be taken for another request
        await send(message)

    return sending


async def whole(receive):
    """Wait for all that is sent, which is then given to the app at once."""
    parts, more = [], True
    while more:
        message = await receive()
        if message["type"] != "http.request":
            raise HTTPException(408, STOPPED)  # they left
        parts.append(message.get("body", b""))
        more = message.get("more_body", False)
    ready = [{"type": "http.request", "body": b"".join(parts), "more_body": False}]

    async def receiving():
        return ready.pop() if ready else await receive()

    return receiving


def counted(receive, limit: int, in_all: float | None = None):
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
            raise HTTPException(408, STOPPED) from None
        if message["type"] == "http.request":
            got += len(message.get("body", b""))
            more = message.get("more_body", False)
            if got > limit:
                raise HTTPException(413, TOO_LARGE)
        return message

    return receiving
