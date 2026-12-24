"""Signing in and out, invitations and passwords. All of it is for the remote door."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..config import start_again
from .accounts import ADMIN, SESSION, Refused
from .door import COOKIE, VIEWER, address, is_remote
from .server import Server

Password = Annotated[str, Field(max_length=1024)]


class SignIn(BaseModel):
    name: Annotated[str, Field(max_length=64)]
    password: Password


class Invitation(BaseModel):
    secret: Annotated[str, Field(max_length=100)]
    # Without one, the page only asks whom the invitation is for.
    password: Password | None = None


class NewPassword(BaseModel):
    current: Password
    new: Password


def about(request: Request, server: Server | None) -> dict:
    """What decides which pages are shown."""
    who = request.scope.get(VIEWER)
    return {
        "server": server is not None,
        "remote": is_remote(request),
        "name": who.name if who else None,
        "admin": bool(who and who.admin),
        # Told while it still answers. People elsewhere can only ask the admin.
        "again": None if is_remote(request) else start_again(server is not None),
    }


def account_routes(server: Server) -> APIRouter:
    routes = APIRouter(prefix="/api")

    def elsewhere(request: Request) -> None:
        if not is_remote(request):
            raise HTTPException(409, "On this computer nobody needs to sign in.")

    def open_session(response: Response, secret: str) -> None:
        response.set_cookie(
            COOKIE, secret, max_age=SESSION, path="/", secure=True, httponly=True, samesite="strict"
        )

    def close_session(response: Response) -> None:
        response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")

    @routes.post("/session")
    def sign_in(request: Request, response: Response, body: SignIn) -> dict:
        elsewhere(request)
        name, place = body.name.strip().lower(), address(request)
        try:
            open_session(response, server.accounts.sign_in(name, body.password, place))
        except Refused as e:
            if e.status != 429:  # refused without a look: many of those would push the rest out of the log
                server.log.add(name[:32], "failed to sign in", f"from {place}")
            raise
        server.log.add(name, "signed in", f"from {place}")
        return {"name": name}

    @routes.delete("/session")
    def sign_out(request: Request, response: Response) -> dict:
        elsewhere(request)
        server.accounts.sign_out(request.cookies.get(COOKIE))
        close_session(response)
        return {}

    @routes.delete("/sessions")
    def sign_out_everywhere(request: Request, response: Response) -> dict:
        elsewhere(request)
        server.accounts.sign_out_everywhere(request.scope[VIEWER].name)
        close_session(response)
        return {}

    @routes.post("/invitation")
    def invitation(request: Request, response: Response, body: Invitation) -> dict:
        elsewhere(request)
        if body.password is None:
            return {"name": server.accounts.invited(body.secret)}
        name, secret = server.accounts.accept(body.secret, body.password)
        open_session(response, secret)
        server.log.add(name, "accepted the invitation", f"from {address(request)}")
        return {"name": name}

    @routes.put("/password")
    def change_password(request: Request, body: NewPassword) -> dict:
        elsewhere(request)
        name = request.scope[VIEWER].name
        if name == ADMIN:
            raise HTTPException(403, "The admin's password is changed on the server's computer.")
        session = request.cookies[COOKIE]
        server.accounts.change_password(name, body.current, body.new, session, address(request))
        server.log.add(name, "changed the password")
        return {}

    return routes
