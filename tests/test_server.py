"""The two doors of the server: who gets in, what each person sees, and what is refused."""

import asyncio
import base64
import os
import re
import shutil
import subprocess
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from fake_studio import WORKER
from fakes import RATE, doubtful_song
from music_maker import settings, storage
from music_maker.audio import write_audio
from music_maker.project import ImportFailed, Project, file_name, import_song
from music_maker.stages import export
from music_maker.storage import write_json
from music_maker.studio import accounts as accounts_module
from music_maker.studio import door, listening, songs
from music_maker.studio.app import UNEXPECTED, create_app
from music_maker.studio.door import OPEN, Door, address, without_folders
from music_maker.studio.server import Server
from music_maker.studio.turnstile import Turnstile
from test_export import needs_node

AWAY = "https://studio.example.ts.net"
HOME = "http://127.0.0.1:4310"
PASSWORD = "correct horse battery"


@pytest.fixture(scope="module")
def sound(tmp_path_factory):
    file = tmp_path_factory.mktemp("sound") / "Tune.wav"
    write_audio(file, doubtful_song().mix, RATE)
    return file


class Place:
    """The server with its two doors, and people who come in by them."""

    def __init__(self, workspace):
        self.workspace = workspace
        self.server = Server(workspace)
        self.server.accounts.set_admin_password(PASSWORD)
        self.app = create_app(workspace, WORKER, server=self.server)
        self.home = TestClient(Door(self.app, remote=False), base_url=HOME)
        self.queue = self.app.state.queue

    def away(self, name=None, address="203.0.113.7") -> TestClient:
        """A browser elsewhere, signed in when it has a name."""
        client = TestClient(Door(self.app, remote=True), base_url=AWAY)
        client.headers |= {"Origin": AWAY, "X-Forwarded-For": address}
        if name:
            secret = self.home.post("/api/admin/users", json={"name": name}).json()["secret"]
            said = client.post("/api/invitation", json={"secret": secret, "password": PASSWORD})
            assert said.status_code == 200, said.text
        return client


@pytest.fixture
def place(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts_module, "_slow", lambda p, salt: (p.encode() + salt).ljust(64, b".")[:64])
    found = Place(tmp_path / "workspace")
    with TestClient(found.app):  # begins and ends the app
        yield found


def add(client, file, name=None):
    said = client.post("/api/songs", params={"filename": name or file.name}, content=file.read_bytes())
    assert said.status_code == 200, said.text
    return said.json()["id"]


def until(condition, seconds=30):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(0.05)


def every_route(app):
    """Each address of the interface, asking for Marta's song and everything in it."""
    values = {"name": "tune", "owner": "marta", "stem": "mix", "checkpoint": "lineup", "token": "0" * 32}
    values |= {"version": "generated", "number": "1", "file": "Tune.gp", "page": "1"}
    # Included routers are not among app.routes, but they are here.
    for template, methods in app.openapi()["paths"].items():
        path = re.sub(r"{(\w+)}", lambda m: values[m[1]], template)
        yield from ((method.upper(), path) for method in methods)


# --- the doors ---


def test_nothing_is_open_to_people_who_are_not_signed_in(place, sound):
    add(place.away("marta"), sound)
    stranger, seen = place.away(), []
    for method, path in every_route(place.app):
        said = stranger.request(method, path, params={"filename": "Tune.wav"}, json={})
        if (method, path) in OPEN:
            assert said.status_code in (200, 422), path
        else:
            assert (said.status_code, said.json()) == (401, {"detail": "Sign in first."}), path
        assert "Tune" not in said.text and "marta" not in said.text, path
        seen.append(path)
    assert len(seen) > 40 and "/api/events" in seen and "/api/admin/people" in seen


def test_another_users_songs_do_not_exist(place, sound):
    add(place.away("marta"), sound)
    luca = place.away("luca")
    for method, path in every_route(place.app):
        if path.startswith("/api/songs/tune"):
            said = luca.request(method, path, params={"filename": "Tune.wav"}, json={})
            assert (said.status_code, said.json()) == (404, {"detail": "This song does not exist."}), path
        elif path.startswith("/api/admin"):
            assert luca.request(method, path, json={}).status_code == 403, path
    assert luca.get("/api/songs").json() == []


def test_the_local_door_is_the_admin_and_refuses_what_a_tunnel_brings(place):
    assert place.home.get("/api/me").json() == {
        "server": True,
        "remote": False,
        "name": "admin",
        "admin": True,
        "again": "with make server",
    }
    assert place.home.get("/api/admin/people").status_code == 200
    for headers in (
        {"Host": "studio.example.ts.net"},
        {"Host": "192.168.1.20:4310"},
        {"X-Forwarded-For": "203.0.113.7"},
        {"X-Forwarded-Host": "127.0.0.1"},
        {"Forwarded": "for=203.0.113.7"},
        {"Tailscale-Funnel-Request": "?1"},
        {"Origin": "https://evil.example"},
        {"Sec-Fetch-Site": "cross-site"},
    ):
        for path in ("/api/songs", "/api/admin/people", "/api/me", "/"):
            assert place.home.get(path, headers=headers).status_code == 403, (headers, path)


def test_a_request_through_no_door_comes_from_elsewhere(place):
    assert TestClient(place.app, base_url=HOME).get("/api/songs").status_code == 401


def test_the_remote_door_cannot_be_talked_into_being_the_local_one(place):
    client = place.away()
    for headers in (
        {"Host": "127.0.0.1:4310"},
        {"X-Forwarded-For": "127.0.0.1"},
        {"music_maker.remote": "0"},
    ):
        assert client.get("/api/songs", headers=headers).status_code in (401, 403)


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "https://studio.example.ts.net.evil.example"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_other_websites_are_refused_at_the_remote_door(place, headers):
    marta = place.away("marta")
    for method, path in (("GET", "/api/songs"), ("DELETE", "/api/session"), ("GET", "/api/events")):
        assert marta.request(method, path, headers=headers).status_code == 403
    assert marta.get("/api/songs").status_code == 200


def test_a_change_must_say_which_page_it_comes_from(place):
    marta = place.away("marta")
    del marta.headers["Origin"]
    assert marta.get("/api/songs").status_code == 200
    assert marta.delete("/api/session").status_code == 403


def test_remote_answers_carry_the_headers_that_protect_a_page(place):
    for path in ("/api/me", "/api/songs", "/"):
        headers = place.away().get(path).headers
        assert "frame-ancestors 'none'" in headers["content-security-policy"], path
        assert headers["x-content-type-options"] == "nosniff" and headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
    assert place.away().get("/api/me").headers["cache-control"] == "no-store"
    assert "content-security-policy" not in place.home.get("/api/me").headers


def test_the_session_cookie_is_for_this_site_and_not_for_scripts(place):
    secret = place.home.post("/api/admin/users", json={"name": "marta"}).json()["secret"]
    said = place.away().post("/api/invitation", json={"secret": secret, "password": PASSWORD})
    cookie = said.headers["set-cookie"].lower()
    assert cookie.startswith("__host-session=")
    assert all(part in cookie for part in ("httponly", "secure", "samesite=strict", "path=/"))
    assert "domain" not in cookie


def test_the_studio_of_one_person_has_no_accounts_and_no_admin_page(tmp_path):
    with TestClient(create_app(tmp_path / "workspace"), base_url=HOME) as studio:
        assert studio.get("/api/me").json() == {
            "server": False,
            "remote": False,
            "name": "admin",
            "admin": True,
            "again": "with make studio",
        }
        for path in ("/api/admin/people", "/api/session", "/api/invitation"):
            assert studio.get(path).status_code in (404, 405)
        assert studio.get("/api/songs", headers={"Host": "studio.example.ts.net"}).status_code == 403
    assert not (tmp_path / "workspace" / ".server").exists()


# --- signing in ---


def test_only_in_the_container_the_folder_may_belong_to_someone_else(tmp_path, monkeypatch):
    # There, `make server` may have made it on Windows; elsewhere it would be someone else's to read.
    def refused(*_, **__):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(Path, "chmod", refused)
    monkeypatch.setenv("MUSIC_MAKER_SHOWN_WORKSPACE", "D:/songs")
    assert Server(tmp_path).folder.is_dir()
    monkeypatch.delenv("MUSIC_MAKER_SHOWN_WORKSPACE")
    with pytest.raises(PermissionError):
        Server(tmp_path)


def test_signing_in_and_out(place):
    first = place.away("marta")
    second = place.away()
    assert second.post("/api/session", json={"name": "Marta", "password": "wrong"}).status_code == 401
    assert second.get("/api/me").json()["name"] is None
    assert second.post("/api/session", json={"name": "Marta", "password": PASSWORD}).status_code == 200
    assert second.get("/api/me").json() == {
        "server": True,
        "remote": True,
        "name": "marta",
        "admin": False,
        "again": None,
    }
    second.delete("/api/session")
    assert second.get("/api/songs").status_code == 401 and first.get("/api/songs").status_code == 200
    first.delete("/api/sessions")
    assert first.get("/api/songs").status_code == 401
    said = [(e["who"], e["what"]) for e in place.home.get("/api/admin/log").json()]
    assert ("marta", "failed to sign in") in said and ("marta", "signed in") in said
    assert PASSWORD not in (place.server.folder / "log.jsonl").read_text(encoding="utf-8")


def test_the_admin_comes_in_from_elsewhere_with_a_long_password(place):
    client = place.away()
    assert client.post("/api/session", json={"name": "admin", "password": PASSWORD}).status_code == 200
    assert client.get("/api/admin/people").status_code == 200
    said = client.put("/api/password", json={"current": PASSWORD, "new": "another long one"})
    assert said.status_code == 403 and "computer" in said.json()["detail"]
    place.server.accounts.set_admin_password("7 chars")
    assert client.get("/api/songs").status_code == 401
    said = client.post("/api/session", json={"name": "admin", "password": "7 chars"})
    assert said.status_code == 403 and "at least 12" in said.json()["detail"]
    assert place.home.get("/api/admin/people").json()["adminFromElsewhere"] is False


def test_a_disabled_user_is_out_and_the_runs_leave_the_queue(place, sound):
    marta = place.away("marta")
    song = add(marta, sound, "Slow.wav")
    marta.post(f"/api/songs/{song}/run", json={"auto": True})
    until(lambda: place.queue.jobs() and place.queue.jobs()[0].state == "running")
    place.home.patch("/api/admin/users/marta", json={"disabled": True})
    assert marta.get("/api/songs").status_code == 401 and not place.queue.jobs()


# --- what each person sees ---


def test_the_same_recording_is_a_song_for_each(place, sound):
    marta, luca = place.away("marta"), place.away("luca")
    assert add(marta, sound) == add(luca, sound) == add(place.home, sound) == "tune"
    marta.put("/api/songs/tune/questions/lineup", json={"value": {}})
    luca.delete("/api/songs/tune")
    assert luca.get("/api/songs").json() == []
    assert len(marta.get("/api/songs").json()) == len(place.home.get("/api/songs").json()) == 1


def test_of_others_only_how_many_runs_are_ahead_is_told(place, sound):
    marta, luca = place.away("marta"), place.away("luca")
    add(luca, sound, "Slow secret.wav")
    add(marta, sound, "Slow mine.wav")
    luca.post("/api/songs/slow-secret/run", json={"auto": True})
    until(lambda: place.queue.jobs() and place.queue.jobs()[0].state == "running")
    marta.post("/api/songs/slow-mine/run", json={"auto": True})
    seen = marta.get("/api/songs/slow-mine")
    assert seen.json()["before"] == 1 and seen.json()["after"] is None
    assert "luca" not in seen.text.lower() and "secret" not in seen.text.lower()
    queue = place.home.get("/api/admin/state").json()["queue"]
    assert [(j["user"], j["title"]) for j in queue] == [("luca", "Slow secret"), ("marta", "Slow mine")]


# --- space, limits and hostile files ---


def test_a_user_over_the_space_allowed_can_only_look_and_delete(place, sound):
    marta = place.away("marta")
    song = add(marta, sound)
    place.home.patch("/api/admin/users/marta", json={"space": 1000})
    for path, body in (("/api/links", {"url": "https://youtu.be/x"}), (f"/api/songs/{song}/run", {})):
        said = marta.post(path, json=body)
        assert said.status_code == 507 and "ask the admin" in said.json()["detail"], path
    said = marta.post("/api/songs", params={"filename": "B.wav"}, content=sound.read_bytes())
    assert said.status_code == 507
    assert marta.get(f"/api/songs/{song}/audio/mix").status_code == 200
    assert marta.delete(f"/api/songs/{song}").status_code == 200
    assert (
        marta.post("/api/songs", params={"filename": "B.wav"}, content=sound.read_bytes()).status_code == 200
    )


def test_nobody_adds_anything_to_a_full_disk(place, sound, monkeypatch):
    real = shutil.disk_usage(place.workspace)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: real._replace(free=4 * 10**9))
    for client in (place.home, place.away("marta")):
        said = client.post("/api/songs", params={"filename": "B.wav"}, content=sound.read_bytes())
        assert said.status_code == 507 and "disk" in said.json()["detail"]


def test_too_much_is_refused_while_it_arrives(place, monkeypatch):
    marta, stranger = place.away("marta"), place.away()
    assert stranger.post("/api/session", json={"name": "a", "password": "x" * 9000}).status_code == 413
    monkeypatch.setattr(door, "RECORDING", 5 * 10**5)

    def endless():  # says no length
        for _ in range(20):
            yield bytes(10**5)

    said = marta.post("/api/songs", params={"filename": "B.wav"}, content=endless())
    assert said.status_code == 413
    monkeypatch.setattr(door, "WRITTEN", 1000)
    assert marta.post("/api/links", json={"url": "x" * 2000}).status_code == 413
    library = place.server.library("marta")
    assert not library.exists() or not list(library.iterdir())


def test_only_files_may_be_large(place):
    assert door.most("POST", "/api/songs") > door.most("POST", "/api/songs/tune/references/import")
    for path in ("/api/songs/tune/versions", "/api/songs/tune/references", "/api/links"):
        assert door.most("POST", path) == door.WRITTEN < 10**7


def test_attempts_refused_without_a_look_do_not_fill_the_log(place):
    stranger = place.away()
    for _ in range(12):
        stranger.post("/api/session", json={"name": "marta", "password": "guess"})
    # An admin's password that is too short to be used from there is no way around it.
    place.server.accounts.set_admin_password("7 chars")
    for _ in range(12):
        stranger.post("/api/session", json={"name": "admin", "password": "guess"})
    failed = [e["who"] for e in place.server.log.latest() if e["what"] == "failed to sign in"]
    assert sorted(failed) == ["admin"] * 5 + ["marta"] * 5


def test_who_reads_the_pages_slowly_keeps_nobody_from_signing_in(place):
    marta = place.away("marta")

    async def taken():
        # As if every place for reading the pages were held from elsewhere.
        place.server.readers = Turnstile(0, 0, patience=0.01)

    asyncio.run(taken())
    assert place.away().get("/").status_code == 429
    assert place.away().get("/api/me").status_code == 200
    assert place.away().post("/api/session", json={"name": "marta", "password": PASSWORD}).status_code == 200
    assert marta.get("/").status_code != 429


def test_the_last_address_told_is_the_one_the_tunnel_wrote(place):
    sent = [("x-forwarded-for", "1.1.1.1, 2.2.2.2"), ("x-forwarded-for", "203.0.113.9")]
    request = Request({"type": "http", "headers": [(k.encode(), v.encode()) for k, v in sent]})
    assert address(request) == "203.0.113.9"


def test_few_bars_of_one_user_are_transcribed_again_at_once(place, sound):
    marta = place.away("marta")
    add(marta, sound)
    project = place.server.find("marta", "tune")
    write_json(project.stage_dir("arrange") / "score.json", {"bar_times": [0, 2, 4, 6, 8]})
    jobs = [place.queue.transcribe(project, {"first": 0, "last": n}, "marta", 2) for n in (1, 2, 3)]
    assert jobs[2] is None and all(jobs[:2])
    assert place.queue.transcribe(project, {"first": 0, "last": 1}, "luca", 2)


@pytest.mark.parametrize(
    "sent, name",
    [
        ("C:\\songs\\Tune.mp3", "Tune.mp3"),
        ("../../a<b>.gp", "a_b_.gp"),
        ("..", "_.."),
        ("", "_"),
        ("NUL.gp", "_NUL.gp"),
        ("con", "_con"),
        ("x" * 300 + ".wav", "x" * 150 + ".wav"),
        ("...Baby.mp3", "...Baby.mp3"),
    ],
)
def test_the_name_of_a_file_someone_sends_can_be_written_here(sent, name):
    assert file_name(sent) == name


def test_a_place_in_the_sound_must_be_a_number(place, sound):
    marta = place.away("marta")
    add(marta, sound)
    assert marta.get("/api/songs/tune/peaks/mix", params={"start": "nan"}).status_code == 422


@pytest.fixture(scope="module")
def ffmpeg(tmp_path_factory):
    folder = tmp_path_factory.mktemp("hostile")

    def make(name, *arguments):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *arguments, str(folder / name)], check=True)
        return folder / name

    return make


def test_ten_hours_in_a_small_file_are_never_written_out(place, ffmpeg):
    long = ffmpeg("Long.mp3", "-f", "lavfi", "-i", "anullsrc=r=8000:cl=mono", "-t", "1500", "-b:a", "8k")
    marta = place.away("marta")
    said = marta.post("/api/songs", params={"filename": "Long.mp3"}, content=long.read_bytes())
    assert said.status_code == 422 and "longer than 20 minutes" in said.json()["detail"]
    assert not list(place.server.library("marta").iterdir())


def test_a_recording_that_lies_about_its_length_is_cut_short(tmp_path, ffmpeg, monkeypatch):
    long = ffmpeg("Lies.mp3", "-f", "lavfi", "-i", "anullsrc=r=8000:cl=mono", "-t", "100", "-b:a", "8k")
    monkeypatch.setattr("music_maker.project.probe_duration", lambda path: 5.0 if path == long else 11.0)
    with pytest.raises(ImportFailed, match="longer than"):
        import_song(long, tmp_path / "workspace", longest=10)
    assert not [p for p in (tmp_path / "workspace").iterdir() if not p.name.startswith(".")]


def test_a_playlist_named_as_a_song_opens_no_other_file(place, sound, tmp_path):
    secret = tmp_path / "secret.wav"
    shutil.copy(sound, secret)
    marta = place.away("marta")
    playlists = (
        f"#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\n{secret.as_uri()}\n#EXT-X-ENDLIST\n",
        f"ffconcat version 1.0\nfile '{secret.as_posix()}'\n",
        "#EXTM3U\n#EXTINF:10,\nhttp://127.0.0.1:9/x.mp3\n",
    )
    for text in playlists:
        said = marta.post("/api/songs", params={"filename": "song.mp3"}, content=text.encode())
        assert said.status_code == 422, text
        assert "secret" not in said.text and str(tmp_path.name) not in said.text
    assert marta.get("/api/songs").json() == []


def test_a_small_guitar_pro_file_that_unpacks_to_too_much_is_refused(tmp_path, monkeypatch):
    bomb = tmp_path / "bomb.gp"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Content/score.gpif", bytes(20 * 10**6))
    assert bomb.stat().st_size < 10**5
    monkeypatch.setattr(export, "UNPACKED", 10**7)
    monkeypatch.setattr(export, "node", lambda *a: pytest.fail("it must not be opened"))
    with pytest.raises(export.ExportFailed, match="too large"):
        export.read_gp(bomb)
    (tmp_path / "old.gpx").write_bytes(b"BCFZ" + (2 * 10**9).to_bytes(4, "little") + b"x")
    with pytest.raises(export.ExportFailed, match="too large"):
        export.read_gp(tmp_path / "old.gpx")


@pytest.mark.parametrize(
    "text, expected",
    [
        (r"Cannot open C:\Users\ann\Music Maker\workspace\tune\mix.wav.", "Cannot open mix.wav."),
        ("Cannot open /app/workspace/.server/users/marta/tune/mix.wav", "Cannot open mix.wav"),
        (r"\\nas\share\a b\song.gp is damaged", "song.gp is damaged"),
        ("FileNotFoundError: 'D:/x/y.json'", "FileNotFoundError: 'y.json'"),
        ("Bars 3/4 and 50% are fine; see https://youtu.be/abc", None),
    ],
)
def test_folders_are_taken_out_of_messages(text, expected):
    assert without_folders(text) == (expected or text)


def test_a_failed_run_says_no_path_and_the_admin_reads_why(place, sound):
    marta = place.away("marta")
    song = add(marta, sound, "Broken.wav")
    marta.post(f"/api/songs/{song}/run", json={"auto": True})
    until(lambda: marta.get(f"/api/songs/{song}").json()["job"]["state"] == "failed")
    assert marta.get(f"/api/songs/{song}").json()["job"]["error"] == UNEXPECTED
    details = place.home.get(f"/api/admin/songs/marta/{song}/log").json()
    assert "the model file is damaged" in details["error"]
    assert any("Traceback" in line for line in details["lines"])


# --- the admin ---


def test_invitation_links_begin_with_the_address(place):
    said = place.home.post("/api/admin/users", json={"name": "marta"}).json()
    assert said["link"] is None
    for wrong in ("http://a.ts.net", "https://", "https://a.ts.net/x", "javascript:alert(1)"):
        assert place.home.put("/api/admin/address", json={"address": wrong}).status_code == 422
    place.home.put("/api/admin/address", json={"address": AWAY + "/"})
    said = place.home.post("/api/admin/users/marta/invitation").json()
    assert said["link"] == f"{AWAY}/#/invite/{said['secret']}"
    kept = "".join(f.read_text(encoding="utf-8") for f in place.server.folder.glob("*.json*"))
    assert said["secret"] not in kept


def test_the_admin_sees_the_space_and_frees_results(place, sound):
    marta = place.away("marta")
    song = add(marta, sound)
    project = Project(place.server.library("marta") / song)
    (project.root / "stages" / "separate").mkdir(parents=True)
    (project.root / "stages" / "separate" / "big.wav").write_bytes(bytes(10**6))
    project.exports.mkdir()
    (project.exports / "Tune.gp").write_bytes(b"PK")
    found = place.home.get("/api/admin/people").json()
    [person] = [p for p in found["people"] if p["name"] == "marta"]
    assert person["results"] == 10**6 < person["size"] and person["songs"][0]["title"] == "Tune"
    assert place.home.delete(f"/api/admin/songs/marta/{song}/results").status_code == 200
    assert marta.get(f"/api/songs/{song}/exports/Tune.gp").content == b"PK"
    [person] = [p for p in place.home.get("/api/admin/people").json()["people"] if p["name"] == "marta"]
    assert person["results"] == 0
    # The song's page offers them, and what was open in the editor can still be kept.
    assert marta.get(f"/api/songs/{song}").json()["exports"] == ["Tune.gp"]
    edited = {"gp": base64.b64encode(b"PK and more").decode(), "score": "x", "sync": [], "review": {}}
    assert marta.post(f"/api/songs/{song}/versions", json=edited).json() == {"id": "1"}


def test_the_space_that_refuses_is_the_one_the_admin_sees(place, sound):
    marta = place.away("marta")
    add(marta, sound)

    def over():
        found = place.home.get("/api/admin/people").json()["people"]
        return [p["over"] for p in found]

    assert over() == [False, False]
    place.home.patch("/api/admin/users/marta", json={"space": 1000})
    assert over() == [False, True]
    assert marta.post("/api/songs/tune/run", json={"auto": True}).status_code == 507


@pytest.mark.skipif(os.name != "nt", reason="elsewhere a file can be removed while it is read")
def test_what_is_being_listened_to_is_removed_whole_or_not_at_all(place, sound, monkeypatch):
    monkeypatch.setattr(storage.time, "sleep", lambda _: None)
    marta = place.away("marta")
    song = add(marta, sound)
    root = place.server.library("marta") / song
    write_json(root / "stages" / "separate" / "a.json", {})
    assert marta.get(f"/api/songs/{song}/listen/mix").status_code == 200
    [heard] = (root / "stages" / "listening").glob("*.webm")
    with heard.open("rb"):
        for refused in (
            place.home.delete(f"/api/admin/songs/marta/{song}/results"),
            place.home.delete(f"/api/admin/songs/marta/{song}"),
            place.home.delete("/api/admin/users/marta"),
            marta.delete(f"/api/songs/{song}"),
        ):
            assert (refused.status_code, "Try again" in refused.json()["detail"]) == (409, True) or (
                refused.status_code == 401  # their sessions end before the songs go
            )
        assert (root / "stages" / "separate" / "a.json").exists() and (root / "project.json").exists()
        [person] = [p for p in place.home.get("/api/admin/people").json()["people"] if p["name"] == "marta"]
        assert person["disabled"]  # and nothing new keeps the songs in use
    assert place.home.delete("/api/admin/users/marta").status_code == 200
    assert not root.exists()


def test_deleting_a_user_ends_the_runs_and_removes_the_songs(place, sound):
    luca = place.away("luca")
    song = add(luca, sound, "Slow.wav")
    luca.post(f"/api/songs/{song}/run", json={"auto": True})
    until(lambda: place.queue.jobs() and place.queue.jobs()[0].state == "running")
    assert place.home.delete("/api/admin/users/luca").status_code == 200
    assert not place.queue.jobs() and luca.get("/api/songs").status_code == 401
    assert place.queue.of(Project(place.server.library("luca") / song)) is None
    assert not (place.server.folder / "users" / "luca").exists()
    assert place.home.delete("/api/admin/users/admin").status_code == 404
    assert place.workspace.exists()


def test_the_admin_stops_pauses_and_sets_the_queue(place, sound):
    luca = place.away("luca")
    song = add(luca, sound, "Slow.wav")
    assert place.home.post("/api/admin/queue", json={"paused": True}).status_code == 200
    luca.post(f"/api/songs/{song}/run", json={"auto": True})
    until(lambda: luca.get(f"/api/songs/{song}").json()["job"]["waits"])
    seen = luca.get(f"/api/songs/{song}").json()
    assert seen["job"]["state"] == "queued" and seen["job"]["waits"]["for"] == "paused"
    place.home.post("/api/admin/queue", json={"paused": False, "places": 2})
    until(lambda: place.queue.jobs()[0].state == "running")
    state = place.home.get("/api/admin/state").json()
    assert state["places"] == 2 and not state["paused"] and state["memory"]["total"] > 0
    assert place.home.post(f"/api/admin/jobs/{state['queue'][0]['number']}/stop").status_code == 200
    assert luca.get(f"/api/songs/{song}").json()["job"]["state"] == "stopped"
    assert any(
        e["what"] == "stopped" and "luca" in e["about"] for e in place.home.get("/api/admin/log").json()
    )
    assert place.home.post("/api/admin/queue", json={"places": 9}).status_code == 422


# --- sound ---


def test_sound_is_sent_compressed_and_only_once(place, sound):
    marta = place.away("marta")
    song = add(marta, sound)
    whole = marta.get(f"/api/songs/{song}/audio/mix")
    small = marta.get(f"/api/songs/{song}/listen/mix")
    assert small.headers["content-type"] == "audio/webm" and small.content[:4] == b"\x1aE\xdf\xa3"
    assert len(small.content) < len(whole.content) / 5
    assert small.headers["cache-control"] == "private, no-cache"
    again = marta.get(f"/api/songs/{song}/listen/mix", headers={"If-None-Match": small.headers["etag"]})
    assert again.status_code == 304 and not again.content
    assert place.away().get(f"/api/songs/{song}/listen/mix").status_code == 401
    assert marta.get(f"/api/songs/{song}/listen/nothing").status_code == 404


def test_the_same_sound_asked_twice_at_once_is_sent_twice(place, sound):
    project = Project(place.workspace / add(place.home, sound))
    begun = Barrier(4)

    def listen(_):
        begun.wait(10)
        with listening.compressed(project, "mix").open("rb") as f:
            time.sleep(0.3)
            return len(f.read())

    with ThreadPoolExecutor(4) as pool:
        [size] = set(pool.map(listen, range(4)))
    [kept] = (project.root / "stages" / "listening").iterdir()
    assert kept.suffix == ".webm" and kept.stat().st_size == size


def test_a_computer_that_cannot_compress_says_so(place, sound, monkeypatch):
    marta = place.away("marta")
    song = add(marta, sound)
    monkeypatch.setattr(listening.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1))
    assert marta.get(f"/api/songs/{song}/listen/mix").status_code == 501


def test_what_a_killed_server_left_is_removed(place):
    left = [
        place.workspace / ".tune-1.deleted",
        place.server.folder / "users" / ".luca-1.deleted",
        place.workspace / "tune" / ".stages-1.deleted",
        place.workspace / ".download-1",
        place.workspace / ".upload-1",
    ]
    for folder in left:
        folder.mkdir(parents=True)
    place.server.clean()
    assert not any(folder.exists() for folder in left)


@needs_node
def test_exports_are_offered_without_their_folder(place, sound):
    marta = place.away("marta")
    song = add(marta, sound)
    marta.post(f"/api/songs/{song}/run", json={"auto": True})
    until(lambda: marta.get(f"/api/songs/{song}").json()["ready"], 60)
    said = marta.post(f"/api/songs/{song}/versions/generated/export").json()
    assert said["folder"] is None and "Tune.gp" in said["files"]
    assert marta.get(f"/api/songs/{song}/exports/Tune.gp").content.startswith(b"PK")


# --- the state of a song ---


def test_a_run_that_stops_while_its_song_is_read_is_not_told_as_stopped_at_nothing(place, sound, monkeypatch):
    """The page would show neither the run nor the question, and nothing would tell it again."""
    song = add(place.home, sound, "Slow.wav")
    place.home.post(f"/api/songs/{song}/run", json={"auto": False})
    until(lambda: place.queue.jobs() and place.queue.jobs()[0].state == "running")
    job = place.queue.jobs()[0]
    real = settings.load

    def meanwhile(project):
        job.state = "waiting"
        return real(project)

    monkeypatch.setattr(songs, "settings", SimpleNamespace(load=meanwhile))
    found = place.home.get(f"/api/songs/{song}").json()
    monkeypatch.undo()
    assert job.state == "waiting"
    assert found["job"]["state"] == "running" or found["waiting"]
    job.state = "running"
