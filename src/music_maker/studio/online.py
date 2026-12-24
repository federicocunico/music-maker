"""Puts the remote door on the internet with Tailscale Funnel."""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from .serve import HOST, StudioError, alone
from .server import Server

HTTPS = 443
WINDOWS = Path(r"C:\Program Files\Tailscale\tailscale.exe")


class NotOnline(Exception):
    """The message is shown to the user."""


def _program() -> str:
    found = shutil.which("tailscale") or (str(WINDOWS) if WINDOWS.exists() else None)
    if not found:
        raise NotOnline(
            "Tailscale is not installed on this computer. Get it from https://tailscale.com/download, "
            "sign in, then run this again. Nothing was changed."
        )
    return found


def _status(program: str) -> dict:
    said = subprocess.run([program, "status", "--json"], capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(said.stdout)
    except json.JSONDecodeError:
        return {}


def on(remote_port: int) -> str:
    """Publish the remote door, and return its address."""
    program = _program()
    status = _status(program)
    if status.get("BackendState") != "Running":
        raise NotOnline("Tailscale is not signed in. Open it and sign in, then run this again.")
    # Its words are shown as they come: the first time it gives a page where Funnel is allowed.
    done = subprocess.run([program, "funnel", "--bg", f"--https={HTTPS}", str(remote_port)])
    if done.returncode:
        raise NotOnline("Tailscale could not publish the server. Its reason is above.")
    name = (_status(program).get("Self") or {}).get("DNSName", "").rstrip(".")
    if not name:
        raise NotOnline("Tailscale did not say the name of this computer. Turn on MagicDNS in its settings.")
    return f"https://{name}"


def off() -> None:
    """Only what ``on`` published: other uses of Tailscale stay."""
    if subprocess.run([_program(), "funnel", f"--https={HTTPS}", "off"]).returncode:
        raise NotOnline("Tailscale could not do this. Its reason is above.")


def tell(workspace: Path, address: str, port: int) -> None:
    """Give the address to the server, for its invitation links: to the one running, or to its files."""
    request = urllib.request.Request(
        f"http://{HOST}:{port}/api/admin/address",
        json.dumps({"address": address}).encode(),
        {"Content-Type": "application/json"},
        method="PUT",
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            return
    except urllib.error.HTTPError as e:
        if e.code != 404:  # which a studio that is no server answers
            raise NotOnline(f"The server did not take its address: {e}") from None
    except OSError:
        pass  # it is not running
    try:
        with alone(workspace), Server(workspace).settings.changing() as settings:
            settings["address"] = address
    except StudioError as e:
        raise NotOnline(str(e)) from None
