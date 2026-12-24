"""Who may use the server from elsewhere: passwords, sessions, invitations and failed attempts.

Everything is kept in two files that only this process writes. Passwords are stored
as slow hashes, and the secrets of sessions and invitations as hashes too: whoever
reads the files can sign in with none of them.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ..storage import Kept

ADMIN = "admin"
LONG = 12  # characters of a password that can be used from elsewhere
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,30}[a-z0-9]")
# Names are folders, and Windows keeps these for devices.
DEVICES = {"con", "prn", "aux", "nul", *(f"{d}{n}" for d in ("com", "lpt") for n in range(10))}

MINUTE, HOUR, DAY = 60, 3600, 24 * 3600
SESSION = 14 * DAY  # without use
INVITATION = 48 * HOUR
USE_SAVED = 5 * MINUTE  # how old the time of the last use may get before it is written again
SPACE = 20 * 10**9  # bytes allowed for a user's songs


class Refused(Exception):
    """The message is shown to whoever asked; ``status`` is the HTTP answer."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


# --- passwords ---

_hashing = threading.BoundedSemaphore(2)  # each takes 32 MB and a quarter of a second


def _slow(password: str, salt: bytes) -> bytes:
    with _hashing:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26)


def hashed(password: str) -> dict:
    salt = secrets.token_bytes(16)
    return {"salt": salt.hex(), "hash": _slow(password, salt).hex(), "long": len(password) >= LONG}


def matches(password: str, kept: dict | None) -> bool:
    """Takes as long when there is nothing to compare with, so that the time says nothing."""
    found = _slow(password, bytes.fromhex(kept["salt"]) if kept else bytes(16))
    return hmac.compare_digest(found, bytes.fromhex(kept["hash"]) if kept else bytes(64)) and kept is not None


def _mark(secret: str) -> str:
    """What is kept of a secret made here. It is long and random, so a quick hash is enough."""
    return hashlib.sha256(secret.encode()).hexdigest()


# --- failed attempts ---


class Attempts:
    """Slows down guessing: by name and address together, and by address alone.

    Never by name alone, or by everyone's failures together: a stranger could then lock people out.
    """

    FOR_NAME, FROM_ADDRESS = 5, 20  # failures before attempts are refused
    WAIT, LONGEST = 15 * MINUTE, DAY
    MANY = 10_000  # entries; those that lock nothing are dropped first

    def __init__(self, clock: Callable[[], float]):
        self._clock, self._lock = clock, threading.Lock()
        # Failures, when attempts are allowed again, when the last one was.
        self._known: dict[tuple[str, ...], list[float]] = {}

    @staticmethod
    def _place(address: str) -> str:
        """An IPv6 customer has 2^64 addresses, so those count as one."""
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return "unknown"
        ip = getattr(ip, "ipv4_mapped", None) or ip
        return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)

    def begin(self, name: str, address: str) -> None:
        """Count an attempt as failed until ``worked``: many sent at once would else all be allowed."""
        now, place = self._clock(), self._place(address)
        limits = {(name, place): self.FOR_NAME, (place,): self.FROM_ADDRESS}
        with self._lock:
            until = max((self._known[k][1] for k in limits if k in self._known), default=0)
            if until > now:
                minutes = -(-(until - now) // MINUTE)
                wait = f"{minutes:.0f} minutes" if minutes > 1 else "a minute"
                raise Refused(f"Too many failed attempts from here. Try again in {wait}.", 429)
            for key, limit in limits.items():
                entry = self._known.setdefault(key, [0, 0, 0])
                entry[0], entry[2] = entry[0] + 1, now
                if entry[0] >= limit:
                    entry[1] = now + min(self.WAIT * 2 ** min(entry[0] - limit, 10), self.LONGEST)
            if len(self._known) > self.MANY:
                self._forget(now)

    def worked(self, name: str, address: str) -> None:
        place = self._place(address)
        with self._lock:
            self._known.pop((name, place), None)
            entry = self._known.get((place,))
            if entry:
                entry[0] -= 1
                if entry[0] < self.FROM_ADDRESS:
                    entry[1] = 0

    def _forget(self, now: float) -> None:
        self._known = {k: e for k, e in self._known.items() if e[1] > now or now - e[2] < DAY}
        free = sorted((e[2], k) for k, e in self._known.items() if e[1] <= now)
        for _, key in free[: max(len(self._known) - self.MANY // 2, 0)]:
            del self._known[key]


# --- accounts ---


class Accounts:
    """The admin and the people the admin invited. Safe to use from several threads."""

    WRONG = "This name and password do not match."
    NO_INVITATION = "This invitation is not valid any more. Ask the admin for a new one."

    def __init__(self, folder: Path, clock: Callable[[], float] = time.time):
        self._clock = clock
        self._users = Kept(folder / "accounts.json", {"users": {}, "invitations": {}})
        self._sessions = Kept(folder / "sessions.json", {})
        self.attempts = Attempts(clock)
        # Called with the user when sessions end: what is open for them must close.
        self.ended: Callable[[str], None] = lambda name: None

    # --- people ---

    def admin_is_set(self) -> bool:
        return ADMIN in self._users.data["users"]

    def admin_from_elsewhere(self) -> bool:
        """Whether the admin's password is long enough to be used through the remote door."""
        return self.admin_is_set() and self._users.data["users"][ADMIN]["password"]["long"]

    def set_admin_password(self, password: str) -> None:
        if not password:
            raise Refused("The password is empty.")
        kept = hashed(password)
        with self._users.changing() as data:
            data["users"].setdefault(ADMIN, self._new())["password"] = kept
        self.sign_out_everywhere(ADMIN)

    def _new(self) -> dict:
        return {"password": None, "disabled": False, "made": self._clock(), "seen": None, "space": SPACE}

    def users(self) -> dict[str, dict]:
        """By name, without the password hashes."""
        with self._users.lock:
            users = {n: dict(u) for n, u in self._users.data["users"].items()}
            invited = {i["user"]: i["made"] + INVITATION for i in self._users.data["invitations"].values()}
        for name, user in users.items():
            user["active"] = user.pop("password") is not None
            user["invited"] = until if (until := invited.get(name, 0)) > self._clock() else None
        return users

    def allowed(self, name: str) -> int:
        """Bytes a user's songs may take."""
        return self._users.data["users"][name]["space"]

    def add(self, name: str) -> str:
        """A new user, and the secret of the invitation."""
        name = name.strip().lower()
        if not NAME.fullmatch(name) or name in DEVICES:
            raise Refused("A name has 2 to 32 letters from a to z, digits and hyphens.")
        with self._users.changing() as data:
            if name == ADMIN or name in data["users"]:
                raise Refused(f"The name {name} is taken.", 409)
            data["users"][name] = self._new()
            return self._invitation(data, name)

    def invite(self, name: str) -> str:
        """A new invitation, which replaces the earlier one, the password and the sessions."""
        with self._changing_user(name) as (data, user):
            user["password"] = None
            secret = self._invitation(data, name)
        self.sign_out_everywhere(name)
        return secret

    def _invitation(self, data: dict, name: str) -> str:
        secret, now = secrets.token_urlsafe(32), self._clock()
        kept = {
            mark: i
            for mark, i in data["invitations"].items()
            if i["user"] != name and now < i["made"] + INVITATION
        }
        data["invitations"] = {**kept, _mark(secret): {"user": name, "made": now}}
        return secret

    def disable(self, name: str, disabled: bool) -> None:
        with self._changing_user(name) as (_, user):
            user["disabled"] = disabled
        if disabled:
            self.sign_out_everywhere(name)

    def allow(self, name: str, space: int) -> None:
        if space < 0:
            raise Refused("The space cannot be below zero.")
        with self._changing_user(name) as (_, user):
            user["space"] = space

    def delete(self, name: str) -> None:
        with self._changing_user(name) as (data, _):
            del data["users"][name]
            data["invitations"] = {m: i for m, i in data["invitations"].items() if i["user"] != name}
        self.sign_out_everywhere(name)

    def _changing_user(self, name: str):
        """The admin's own account is changed only in the terminal."""
        return _User(self._users, name)

    # --- coming and going ---

    def invited(self, secret: str) -> str:
        """Whom an invitation is for."""
        found = self._users.data["invitations"].get(_mark(secret))
        if not found or self._clock() >= found["made"] + INVITATION:
            raise Refused(self.NO_INVITATION, 403)
        return found["user"]

    def accept(self, secret: str, password: str) -> tuple[str, str]:
        """The user who chose a password, and their session."""
        name = self.invited(secret)
        self._check(password, name)
        with self._users.changing() as data:  # used up before the slow part: it works once
            if not data["invitations"].pop(_mark(secret), None):
                raise Refused(self.NO_INVITATION, 403)
        kept = hashed(password)
        with self._changing_user(name) as (_, user):
            user["password"] = kept
            if user["disabled"]:
                raise Refused(self.NO_INVITATION, 403)
        return name, self._open(name)

    def sign_in(self, name: str, password: str, address: str) -> str:
        """A new session. Says nothing about which names exist."""
        name = name.strip().lower()[:64]
        if name == ADMIN and not self.admin_from_elsewhere():
            raise Refused(
                f"The admin's password must have at least {LONG} characters to be used from elsewhere. "
                "It is set on the server's computer.",
                403,
            )
        self.attempts.begin(name, address)
        user = self._users.data["users"].get(name)
        if not matches(password, user and user["password"]) or user["disabled"]:
            raise Refused(self.WRONG, 401)
        self.attempts.worked(name, address)
        return self._open(name)

    def _open(self, name: str) -> str:
        secret, now = secrets.token_urlsafe(32), self._clock()
        with self._users.changing() as data:
            if name not in data["users"]:
                raise Refused(self.WRONG, 401)
            data["users"][name]["seen"] = now
        with self._sessions.changing() as sessions:
            for mark in [m for m, s in sessions.items() if now - s["used"] > SESSION]:
                del sessions[mark]
            sessions[_mark(secret)] = {"user": name, "made": now, "used": now}
        return secret

    def who(self, secret: str | None) -> str | None:
        """The user of a session that still holds."""
        mark, now = _mark(secret or ""), self._clock()
        session = self._sessions.data.get(mark)
        if not session or now - session["used"] > SESSION:
            return None
        user = self._users.data["users"].get(session["user"])
        if not user or user["disabled"]:
            return None
        if now - session["used"] > USE_SAVED:
            with self._sessions.changing() as sessions:
                if mark in sessions:
                    sessions[mark]["used"] = now
        return session["user"]

    def sign_out(self, secret: str | None) -> None:
        with self._sessions.changing() as sessions:
            session = sessions.pop(_mark(secret or ""), None)
        if session:
            self.ended(session["user"])

    def sign_out_everywhere(self, name: str, but: str | None = None) -> None:
        """End the user's sessions, except the one of ``but``."""
        kept = _mark(but) if but else None
        with self._sessions.changing() as sessions:
            for mark in [m for m, s in sessions.items() if s["user"] == name and m != kept]:
                del sessions[mark]
        self.ended(name)

    def change_password(self, name: str, current: str, new: str, session: str, address: str) -> None:
        self.attempts.begin(name, address)
        user = self._users.data["users"].get(name)
        if not matches(current, user and user["password"]):
            raise Refused("The current password is not right.", 403)
        self.attempts.worked(name, address)
        self._check(new, name)
        kept = hashed(new)
        with self._users.changing() as data:
            data["users"][name]["password"] = kept
        self.sign_out_everywhere(name, but=session)

    @staticmethod
    def _check(password: str, name: str) -> None:
        if len(password) < LONG:
            raise Refused(f"A password has at least {LONG} characters.")
        if len(password) > 1024:
            raise Refused("This password is too long.")
        if password.lower() == name:
            raise Refused("The password cannot be your name.")


class _User:
    """``with`` one user's entry open to be changed; 404 for a name that does not exist, or the admin's."""

    def __init__(self, users: Kept, name: str):
        self._change, self._name = users.changing(), name

    def __enter__(self) -> tuple[dict, dict]:
        data = self._change.__enter__()
        if self._name == ADMIN or self._name not in data["users"]:
            error = Refused("This user does not exist.", 404)
            self._change.__exit__(type(error), error, None)
            raise error
        return data, data["users"][self._name]

    def __exit__(self, *error) -> None:
        self._change.__exit__(*error)
