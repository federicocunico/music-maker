"""The real server: two ports, one queue, one end; and the commands around it."""

import contextlib
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from fake_server import PASSWORD
from music_maker.studio import online, serve
from music_maker.studio.accounts import Accounts
from music_maker.studio.serve import PAGES, StudioError, alone, serve_everyone
from music_maker.studio.server import Server
from test_cli import call
from test_export import needs_node

needs_pages = pytest.mark.skipif(not (PAGES / "index.html").exists(), reason="the pages are not built")
HERE = Path(__file__).parent


def until(condition, seconds):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(0.5)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Running:
    def __init__(self, workspace):
        self.workspace, self.home, self.away = workspace, free_port(), free_port()
        self.start()

    def start(self):
        self.process = subprocess.Popen(
            [
                sys.executable,
                str(HERE / "fake_server.py"),
                str(self.workspace),
                str(self.home),
                str(self.away),
            ],
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        for _ in range(300):
            if serve.in_use(self.home) and serve.in_use(self.away):
                return
            assert self.process.poll() is None, self.process.stdout.read()
            time.sleep(0.1)
        raise AssertionError("the server did not start")

    def stop(self) -> int:
        """As Ctrl+C does."""
        self.process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
        code = self.process.wait(20)
        self.said = self.process.stdout.read()
        return code

    def ask(self, path, method="GET", body=None, port=None, headers=None, raw=None):
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        port = port or self.home
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data, method=method)
        request.add_header("Origin", f"http://127.0.0.1:{port}")
        if raw is None and data is not None:
            request.add_header("Content-Type", "application/json")
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return answer.status, answer.read(), answer.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def session(self, name) -> dict:
        _, said, _ = self.ask("/api/admin/users", "POST", {"name": name})
        invitation = {"secret": json.loads(said)["secret"], "password": PASSWORD}
        status, said, headers = self.ask("/api/invitation", "POST", invitation, self.away)
        assert status == 200, said
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}


@pytest.fixture
def running(tmp_path):
    server = Running(tmp_path / "workspace")
    yield server
    if server.process.poll() is None:
        server.process.kill()
        server.process.wait()


@needs_pages
def test_two_doors_one_queue_one_end(running, tmp_path):
    assert running.ask("/api/me")[0] == 200
    assert json.loads(running.ask("/api/me")[1])["admin"]
    assert running.ask("/api/songs", port=running.away)[0] == 401
    status, page, headers = running.ask("/", port=running.away)
    assert status == 200 and b"<div id=" in page and "server" not in headers
    # Nothing answers at the computer's address on its network.
    here = socket.gethostbyname(socket.gethostname())
    if not here.startswith("127."):
        for port in (running.home, running.away):
            with socket.socket() as s:
                s.settimeout(2)
                assert s.connect_ex((here, port)) != 0

    # One of another person goes on after a restart, and the one behind it still waits.
    marta = running.session("marta")
    slow = (tmp_path / "Slow.wav").read_bytes()
    for name in ("Slow%20one.wav", "Slow%20two.wav"):
        assert running.ask(f"/api/songs?filename={name}", "POST", None, running.away, marta, slow)[0] == 200
    for song in ("slow-one", "slow-two"):
        assert running.ask(f"/api/songs/{song}/run", "POST", {"auto": True}, running.away, marta)[0] == 200

    def queue():
        found = json.loads(running.ask("/api/admin/state")[1])["queue"]
        return [(j["user"], j["song"], j["job"]["state"]) for j in found]

    expected = [("marta", "slow-one", "running"), ("marta", "slow-two", "queued")]
    for _ in range(100):
        if queue() == expected:
            break
        time.sleep(0.1)
    assert queue() == expected
    assert running.stop() == 0, running.said
    assert "Traceback" not in running.said
    assert not serve.in_use(running.home) and not serve.in_use(running.away)
    running.start()
    for _ in range(100):
        if queue() == expected:
            break
        time.sleep(0.1)
    assert queue() == expected
    assert running.ask("/api/songs", port=running.away, headers=marta)[0] == 200


class Heard:
    """What a page is told while it is open."""

    def __init__(self, running, headers):
        self.connection = http.client.HTTPConnection("127.0.0.1", running.away, timeout=30)
        self.connection.request("GET", "/api/events", headers=headers)
        self.answer = self.connection.getresponse()
        self.status, self.lines, self.over = self.answer.status, [], threading.Event()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        with contextlib.suppress(ConnectionError):  # the server ends with the test
            for line in self.answer:
                if line.startswith(b"data"):
                    self.lines.append(line.decode())
        self.over.set()


@needs_pages
def test_live_updates_are_about_ones_own_songs_and_end_with_the_session(running, tmp_path):
    marta, luca = running.session("marta"), running.session("luca")
    tune = (tmp_path / "Broken.wav").read_bytes()
    hers, his, again = Heard(running, marta), Heard(running, luca), Heard(running, luca)
    assert running.ask("/api/songs?filename=Broken.wav", "POST", None, running.away, marta, tune)[0] == 200
    assert running.ask("/api/songs/broken/run", "POST", {"auto": True}, running.away, marta)[0] == 200
    for _ in range(100):
        if hers.lines:
            break
        time.sleep(0.1)
    assert hers.lines and not his.lines

    def freed():
        return running.ask("/api/admin/songs/marta/broken/results", "DELETE")[0] == 200

    until(freed, 30)  # refused while the run lasts
    time.sleep(0.5)
    told = len(hers.lines)
    assert freed()
    until(lambda: len(hers.lines) > told, 5)
    assert running.ask("/api/session", "DELETE", None, running.away, luca)[0] == 200
    assert his.over.wait(5) and again.over.wait(5) and not his.lines
    assert running.ask("/api/admin/users/marta", "PATCH", {"disabled": True})[0] == 200
    assert hers.over.wait(5)
    # A few pages of one person may listen, not any number.
    luca = {**running.session("anna")}
    pages = [Heard(running, luca) for _ in range(7)]
    assert [p.status for p in pages] == [200] * 6 + [429]


@needs_pages
def test_one_user_cannot_take_the_server_from_the_others(running, tmp_path):
    marta = running.session("marta")
    tune = (tmp_path / "Tune.wav").read_bytes()
    assert running.ask("/api/songs?filename=Tune.wav", "POST", None, running.away, marta, tune)[0] == 200

    def ask(n):
        # Each a different part of the sound, so that none is remembered.
        path = f"/api/songs/tune/peaks/mix?points=4000&start=0&end={3 + n / 1000}"
        return running.ask(path, port=running.away, headers=marta)[0]

    with ThreadPoolExecutor(120) as pool:
        asked = [pool.submit(ask, n) for n in range(120)]
        began = time.monotonic()
        assert running.ask("/api/admin/state")[0] == 200
        assert time.monotonic() - began < 5
        said = {a.result() for a in asked}
    assert said == {200, 429}


@needs_node
@needs_pages
def test_bars_asked_again_leave_the_queue_with_the_page(running, tmp_path):
    marta = running.session("marta")
    for name in ("Tune", "Slow"):
        sound = (tmp_path / f"{name}.wav").read_bytes()
        path = f"/api/songs?filename={name}.wav"
        assert running.ask(path, "POST", None, running.away, marta, sound)[0] == 200
    running.ask("/api/songs/tune/run", "POST", {"auto": True}, running.away, marta)
    until(
        lambda: json.loads(running.ask("/api/songs/tune", port=running.away, headers=marta)[1])["ready"], 60
    )
    running.ask("/api/songs/slow/run", "POST", {"auto": True}, running.away, marta)

    def queue():
        found = json.loads(running.ask("/api/admin/state")[1])["queue"]
        return [(j["song"], j["bars"], j["job"]["state"]) for j in found]

    until(lambda: queue() == [("slow", None, "running")], 20)
    page = http.client.HTTPConnection("127.0.0.1", running.away, timeout=30)
    body = json.dumps({"first": 0, "last": 1, "source": "mix", "kinds": ["bass"]})
    origin = {"Origin": f"http://127.0.0.1:{running.away}", "Content-Type": "application/json"}
    page.request("POST", "/api/songs/tune/retry", body, {**marta, **origin})
    answer = page.getresponse()
    assert answer.status == 200 and json.loads(answer.readline())["job"]["state"] == "queued"
    until(lambda: ("tune", [0, 1], "queued") in queue(), 5)
    more = http.client.HTTPConnection("127.0.0.1", running.away, timeout=30)
    more.request("POST", "/api/songs/tune/retry", body, {**marta, **origin})
    assert more.getresponse().status == 200
    assert running.ask("/api/songs/tune/retry", "POST", json.loads(body), running.away, marta)[0] == 429
    more.close()
    answer.close()
    page.close()
    until(lambda: queue() == [("slow", None, "running")], 10)


def held(port: int, request: bytes) -> socket.socket:
    """A connection that asks this much, and reads nothing."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
    s.connect(("127.0.0.1", port))
    s.sendall(request)
    return s


def ended(s: socket.socket) -> bool:
    s.settimeout(40)  # they are ended after 20 to 30
    try:
        while s.recv(1 << 16):
            pass
    except TimeoutError:
        return False
    except OSError:
        pass
    return True


@needs_pages
def test_connections_on_which_nothing_moves_are_ended(running):
    page = max(PAGES.rglob("*.js"), key=lambda f: f.stat().st_size).relative_to(PAGES).as_posix()
    host = f"Host: 127.0.0.1:{running.away}\r\n".encode()
    whole = b"GET /" + page.encode() + b" HTTP/1.1\r\n" + host
    begun = [held(running.away, b"GET / HTTP/1.1\r\nHost") for _ in range(100)]
    unread = [held(running.away, whole + b"\r\n") for _ in range(100)]
    try:
        until(lambda: running.ask("/", port=running.away)[0] == 200, 60)
        assert ended(begun[0])
    finally:
        for s in begun + unread:
            s.close()


@needs_pages
def test_headers_without_end_are_refused(running):
    s = held(running.away, b"GET / HTTP/1.1\r\n")
    try:
        s.settimeout(10)
        with contextlib.suppress(OSError):  # it may be closed while they are sent
            for _ in range(64):
                s.sendall(b"X-More: " + b"a" * 4000 + b"\r\n")
        try:
            assert s.recv(100).startswith(b"HTTP/1.1 400")
        except ConnectionError:
            pass
        assert ended(s)
    finally:
        s.close()


@needs_pages
def test_sign_ins_that_are_never_sent_do_not_keep_others_waiting(running):
    head = f"POST /api/session HTTP/1.1\r\nHost: 127.0.0.1:{running.away}\r\n"
    head += f"Origin: http://127.0.0.1:{running.away}\r\nContent-Length: 60\r\n"
    waiting = [
        held(running.away, f"{head}X-Forwarded-For: 203.0.113.{n}\r\n\r\n".encode()) for n in range(16)
    ]
    try:
        time.sleep(0.5)
        began = time.monotonic()
        assert running.ask("/api/me", port=running.away)[0] == 200
        assert time.monotonic() - began < 2
        assert all(ended(s) for s in waiting[:3])
    finally:
        for s in waiting:
            s.close()


@needs_pages
def test_a_second_one_does_not_start_beside_it(running):
    with pytest.raises(StudioError, match="is running on these songs"):
        serve_everyone(running.workspace, free_port(), free_port(), False, print)
    with pytest.raises(StudioError, match="in use"):
        serve_everyone(running.workspace, running.home, free_port(), False, print)
    with pytest.raises(StudioError, match="in use.*--remote-port"):
        serve_everyone(running.workspace, free_port(), running.away, False, print)
    with pytest.raises(StudioError, match="is running on these songs"):
        serve.serve(running.workspace, free_port(), False, False, print)


@needs_pages
def test_it_does_not_start_without_an_admin_password(tmp_path):
    with pytest.raises(StudioError, match="make server-password"):
        serve_everyone(tmp_path, free_port(), free_port(), False, print)


# --- commands ---


def test_the_password_is_typed_twice_and_only_in_a_terminal(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path))
    assert "in a terminal" in call("server-password", code=1)
    monkeypatch.setattr("music_maker.cli.interactive", lambda: True)
    typed = []
    monkeypatch.setattr("typer.prompt", lambda text, **how: typed.append(how) or "short")
    assert "this computer only" in call("server-password")
    assert typed == [{"hide_input": True, "confirmation_prompt": True}]
    accounts = Accounts(tmp_path / ".server")
    assert accounts.admin_is_set() and not accounts.admin_from_elsewhere()
    with alone(tmp_path):
        assert "Close it first" in call("server-password", code=1)


def test_the_server_listens_on_this_computer_only():
    assert "this computer only" in call("server", "--host", "0.0.0.0", code=1)


@pytest.fixture
def tailscale(monkeypatch):
    """Stands in for the program: what it was asked, and what it answers."""
    asked, state = [], {"BackendState": "Running", "Self": {"DNSName": "pc.tail1234.ts.net."}}

    def run(command, **_):
        asked.append(command[1:])
        return subprocess.CompletedProcess(command, 0, json.dumps(state), "")

    monkeypatch.setattr(online.shutil, "which", lambda name: name)
    monkeypatch.setattr(online.subprocess, "run", run)
    return asked, state


def test_going_online_publishes_the_remote_door_and_keeps_the_address(tmp_path, monkeypatch, tailscale):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path))
    said = call("funnel", "on", "--port", str(free_port()))
    assert "https://pc.tail1234.ts.net" in said
    assert ["funnel", "--bg", "--https=443", "4320"] in tailscale[0]
    assert Server(tmp_path).settings.data["address"] == "https://pc.tail1234.ts.net"
    call("funnel", "off")
    assert tailscale[0][-1] == ["funnel", "--https=443", "off"]


def test_going_online_says_what_is_missing(tmp_path, monkeypatch, tailscale):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path))
    tailscale[1]["BackendState"] = "NeedsLogin"
    assert "sign in" in call("funnel", "on", code=1)
    monkeypatch.setattr(online.shutil, "which", lambda name: None)
    monkeypatch.setattr(online, "WINDOWS", tmp_path / "none.exe")
    assert "https://tailscale.com/download" in call("funnel", "on", code=1)
    assert not any("--bg" in a for a in tailscale[0]) and not (tmp_path / ".server").exists()


@needs_pages
def test_going_online_tells_the_server_that_runs(running, monkeypatch, tailscale):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(running.workspace))
    call("funnel", "on", "--port", str(running.home))
    found = json.loads(running.ask("/api/admin/people")[1])
    assert found["address"] == "https://pc.tail1234.ts.net"
