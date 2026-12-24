"""Accounts of the server: passwords, sessions, invitations, and what guessing meets."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from music_maker.studio import accounts as module
from music_maker.studio.accounts import ADMIN, DAY, HOUR, MINUTE, Accounts, Refused

GOOD, OTHER = "correct horse battery", "another long password"
HERE, ELSEWHERE = "203.0.113.7", "198.51.100.9"


class Clock:
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def quick(monkeypatch):
    """Without the slow hash, for tests that are not about it."""
    monkeypatch.setattr(module, "_slow", lambda password, salt: (password.encode() + salt).ljust(64, b"."))


@pytest.fixture
def accounts(tmp_path, clock, quick):
    return Accounts(tmp_path / ".server", clock)


@pytest.fixture
def marta(accounts):
    accounts.accept(accounts.add("marta"), GOOD)
    return "marta"


def refused(status, action, *arguments):
    with pytest.raises(Refused) as said:
        action(*arguments)
    assert said.value.status == status, said.value
    return str(said.value)


# --- the admin ---


def test_the_admin_password_is_kept_as_a_slow_hash_only(tmp_path):
    accounts = Accounts(tmp_path / ".server")
    assert not accounts.admin_is_set()
    accounts.set_admin_password(GOOD)
    assert accounts.admin_is_set()
    assert all(GOOD not in f.read_text(encoding="utf-8") for f in tmp_path.rglob("*") if f.is_file())
    assert accounts.who(accounts.sign_in(ADMIN, GOOD, HERE)) == ADMIN
    refused(401, accounts.sign_in, ADMIN, OTHER, HERE)


def test_a_short_admin_password_is_for_this_computer_only(accounts):
    accounts.set_admin_password("7 chars")
    right = refused(403, accounts.sign_in, ADMIN, "7 chars", HERE)
    assert right == refused(403, accounts.sign_in, ADMIN, "wrong", HERE)
    assert "at least 12 characters" in right and not accounts.admin_from_elsewhere()


def test_nobody_is_the_admin_by_name(accounts):
    for name in (ADMIN, "Admin", " ADMIN "):
        assert "taken" in refused(409, accounts.add, name)
    for change in (accounts.invite, accounts.delete):
        refused(404, change, ADMIN)


# --- invitations ---


def test_an_invitation_works_once(accounts):
    secret = accounts.add("marta")
    assert accounts.invited(secret) == "marta"
    name, session = accounts.accept(secret, GOOD)
    assert name == accounts.who(session) == "marta"
    refused(403, accounts.accept, secret, OTHER)
    assert accounts.who(accounts.sign_in("marta", GOOD, HERE)) == "marta"


def test_an_invitation_used_twice_at_once_works_for_one(tmp_path):
    accounts = Accounts(tmp_path / ".server")  # with the slow hash, which leaves the time for it
    secret = accounts.add("marta")

    def use(password):
        try:
            return accounts.accept(secret, password) and password
        except Refused:
            return None

    with ThreadPoolExecutor(4) as pool:
        chosen = [p for p in pool.map(use, [f"{GOOD} {n}" for n in range(4)]) if p]
    assert len(chosen) == 1 and accounts.sign_in("marta", chosen[0], HERE)


def test_an_invitation_ends_after_two_days(accounts, clock):
    secret = accounts.add("marta")
    clock.now += 47 * HOUR
    assert accounts.invited(secret) == "marta"
    clock.now += 2 * HOUR
    assert "new one" in refused(403, accounts.accept, secret, GOOD)


def test_a_new_invitation_ends_the_old_one_the_password_and_the_sessions(accounts, marta):
    session, first = accounts.sign_in(marta, GOOD, HERE), accounts.invite(marta)
    second = accounts.invite(marta)
    refused(403, accounts.accept, first, OTHER)
    assert accounts.who(session) is None
    refused(401, accounts.sign_in, marta, GOOD, HERE)
    accounts.accept(second, OTHER)


@pytest.mark.parametrize(
    "name", ["a", "a" * 33, "../x", "mar ta", "-marta", "màrta", "con", "NUL", "com1", ""]
)
def test_names_that_cannot_be_folders_are_refused(accounts, name):
    refused(422, accounts.add, name)


def test_capitals_make_no_other_name(accounts, marta):
    refused(409, accounts.add, "Marta")
    assert accounts.who(accounts.sign_in("MARTA", GOOD, HERE)) == "marta"


@pytest.mark.parametrize("password", ["11 letters!", "marta-of-the-hill", "x" * 1025])
def test_short_passwords_and_the_name_are_refused_and_the_invitation_stays(accounts, password):
    secret = accounts.add("marta-of-the-hill")
    refused(422, accounts.accept, secret, password)
    accounts.accept(secret, GOOD)


# --- failed attempts ---


def fail(accounts, name, address, times):
    for _ in range(times):
        refused(401, accounts.sign_in, name, "wrong", address)


def test_guessing_is_slowed_down_from_there_and_not_for_the_owner(accounts, marta, clock):
    session = accounts.sign_in(marta, GOOD, ELSEWHERE)
    fail(accounts, marta, HERE, 5)
    assert "15 minutes" in refused(429, accounts.sign_in, marta, GOOD, HERE)
    assert accounts.who(session) == marta and accounts.sign_in(marta, GOOD, ELSEWHERE)
    clock.now += 16 * MINUTE
    fail(accounts, marta, HERE, 1)
    assert "30 minutes" in refused(429, accounts.sign_in, marta, GOOD, HERE)
    clock.now += 31 * MINUTE
    assert accounts.sign_in(marta, GOOD, HERE)
    fail(accounts, marta, HERE, 4)  # counted from the start again


def test_waiting_grows_up_to_a_day(accounts, marta, clock):
    for _ in range(14):
        try:
            accounts.sign_in(marta, "wrong", HERE)
        except Refused:
            clock.now += DAY
    fail(accounts, marta, HERE, 1)
    assert "1440 minutes" in refused(429, accounts.sign_in, marta, GOOD, HERE)


def test_many_names_from_one_address_are_one_guesser(accounts, marta):
    for n in range(20):
        fail(accounts, f"name-{n}", HERE, 1)
    refused(429, accounts.sign_in, marta, GOOD, HERE)
    assert accounts.sign_in(marta, GOOD, ELSEWHERE)


def test_attempts_sent_at_once_are_all_counted(accounts, marta, monkeypatch):
    ready, asked = threading.Barrier(20), []
    monkeypatch.setattr(module, "matches", lambda *a: asked.append(1) or False)

    def guess(n):
        ready.wait()
        with pytest.raises(Refused):
            accounts.sign_in(marta, f"guess {n}", HERE)

    with ThreadPoolExecutor(20) as pool:
        list(pool.map(guess, range(20)))
    assert len(asked) == 5


def test_a_flood_of_names_does_not_undo_a_lock(accounts, marta, monkeypatch):
    fail(accounts, marta, HERE, 5)
    for n in range(20_000):
        accounts.attempts.begin(f"name-{n}", f"10.{n >> 16}.{n >> 8 & 255}.{n & 255}")
    refused(429, accounts.sign_in, marta, GOOD, HERE)
    assert len(accounts.attempts._known) <= accounts.attempts.MANY + 2


def test_an_ipv6_customer_is_one_address(accounts, marta):
    for n in range(5):
        fail(accounts, marta, f"2001:db8:1:2::{n + 1}", 1)
    refused(429, accounts.sign_in, marta, GOOD, "2001:db8:1:2:ffff::9")
    assert accounts.sign_in(marta, GOOD, "2001:db8:1:3::1")
    fail(accounts, marta, "::ffff:203.0.113.7", 5)
    refused(429, accounts.sign_in, marta, GOOD, HERE)


def test_an_unknown_name_gets_the_same_answer_after_the_same_work(accounts, marta, monkeypatch):
    asked = []
    slow = module._slow
    monkeypatch.setattr(module, "_slow", lambda *a: asked.append(a) or slow(*a))
    said = {refused(401, accounts.sign_in, name, "wrong", HERE) for name in (marta, "nobody")}
    accounts.disable(marta, True)
    said.add(refused(401, accounts.sign_in, marta, GOOD, HERE))
    invited = accounts.add("luca") and "luca"
    said.add(refused(401, accounts.sign_in, invited, "", HERE))
    assert len(said) == 1 and len(asked) == 4


# --- sessions ---


def test_a_session_ends_after_two_weeks_without_use(accounts, marta, clock, tmp_path):
    session = accounts.sign_in(marta, GOOD, HERE)
    for _ in range(3):
        clock.now += 13 * DAY
        assert accounts.who(session) == marta
    # Also after a restart of the server.
    assert Accounts(tmp_path / ".server", clock).who(session) == marta
    clock.now += 14 * DAY + 1
    assert accounts.who(session) is None


def test_signing_out_ends_one_session_or_all(accounts, marta):
    one, two, three = (accounts.sign_in(marta, GOOD, HERE) for _ in range(3))
    accounts.sign_out(one)
    assert accounts.who(one) is None and accounts.who(two) == marta
    accounts.sign_out_everywhere(marta)
    assert accounts.who(two) is None and accounts.who(three) is None


@pytest.mark.parametrize("secret", [None, "", "x", "0" * 64])
def test_a_made_up_session_is_nobody(accounts, marta, secret):
    accounts.sign_in(marta, GOOD, HERE)
    assert accounts.who(secret) is None
    # Nor is what the file holds, for whoever reads it.
    assert all(accounts.who(mark) is None for mark in accounts._sessions.data)


def test_a_disabled_or_deleted_user_is_out_at_once(accounts, marta):
    session = accounts.sign_in(marta, GOOD, HERE)
    accounts.disable(marta, True)
    assert accounts.who(session) is None
    accounts.disable(marta, False)
    session = accounts.sign_in(marta, GOOD, HERE)
    accounts.delete(marta)
    assert accounts.who(session) is None and marta not in accounts.users()
    refused(401, accounts.sign_in, marta, GOOD, HERE)


def test_an_invitation_does_not_let_a_disabled_user_in(accounts):
    secret = accounts.add("marta")
    accounts.disable("marta", True)
    refused(403, accounts.accept, secret, GOOD)


def test_changing_the_password_ends_the_other_sessions(accounts, marta):
    here, there = accounts.sign_in(marta, GOOD, HERE), accounts.sign_in(marta, GOOD, HERE)
    refused(403, accounts.change_password, marta, "wrong", OTHER, here, HERE)
    refused(422, accounts.change_password, marta, GOOD, "short", here, HERE)
    accounts.change_password(marta, GOOD, OTHER, here, HERE)
    assert accounts.who(here) == marta and accounts.who(there) is None
    refused(401, accounts.sign_in, marta, GOOD, HERE)
    assert accounts.sign_in(marta, OTHER, HERE)


def test_what_the_admin_sees_of_a_user(accounts, marta, clock):
    accounts.add("luca")
    accounts.allow("luca", 5)
    seen = accounts.users()
    assert seen["marta"]["active"] and seen["marta"]["seen"] == clock.now and seen["marta"]["invited"] is None
    assert not seen["luca"]["active"] and seen["luca"]["invited"] == clock.now + 48 * HOUR
    assert seen["luca"]["space"] == accounts.allowed("luca") == 5
    assert not any("password" in user for user in seen.values())


def test_many_threads_at_once_lose_nothing(accounts):
    def one(n):
        name = f"user-{n}"
        _, session = accounts.accept(accounts.add(name), GOOD)
        other = accounts.sign_in(name, GOOD, f"10.0.0.{n}")
        accounts.sign_out(session)
        return accounts.who(session) is None and accounts.who(other) == name

    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(one, range(24)))
    assert len(accounts.users()) == 24 == len(accounts._sessions.data)
