"""Songs made from a sheet in the studio and on the server: what is answered, and what is refused."""

import base64
import copy
import io
import json
import sys
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import fake_sheets
from fake_sheets import ASSUMED, DOUBT, HEIGHT, PROPOSAL, TITLE, WIDTH, write_pdf, write_picture
from fake_studio import WORKER
from music_maker import doctor
from music_maker.config import PAGE_SECONDS, SHEET_SECONDS
from music_maker.models import registry
from music_maker.project import Project, import_sheet
from music_maker.sheet import limits
from music_maker.sheet.vector import read_pdf
from music_maker.stages import export
from music_maker.storage import read_json
from music_maker.studio import accounts as accounts_module
from music_maker.studio import strip, worker
from music_maker.studio.app import SHEET_PAGES, create_app
from music_maker.studio.queue import Job, Load, Queue, Rules, account, forecast, next_start, startable
from music_maker.studio.review import with_surroundings
from music_maker.timing import FILE, Times
from test_export import needs_node
from test_server import Place
from test_studio import HOME, until
from test_studio import add as add_sound


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))
    with TestClient(create_app(tmp_path / "workspace", WORKER), base_url=HOME) as client:
        yield client


@pytest.fixture
def place(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts_module, "_slow", lambda p, salt: (p.encode() + salt).ljust(64, b".")[:64])
    found = Place(tmp_path / "workspace")
    with TestClient(found.app):
        yield found


def send(client, file):
    return client.post("/api/songs", params={"filename": file.name}, content=file.read_bytes())


def add(client, tmp_path, name="Song", pages=2):
    said = send(client, write_pdf(tmp_path / f"{name}.pdf", pages))
    assert said.status_code == 200, said.text
    return said.json()["id"]


def finished(client, song):
    client.post(f"/api/songs/{song}/run", json={"auto": True})
    return until(client, song, "finished")


# --- songs ---------------------------------------------------------------------


@needs_node
def test_from_a_pdf_to_the_tab(studio, tmp_path):
    song = add(studio, tmp_path)
    [new] = studio.get("/api/songs").json()
    assert (new["source"], new["pages"], new["duration"], new["title"]) == ("sheet", 2, None, "Song")
    assert [s["name"] for s in new["stages"]] == ["pages", "staves", "notes", "arrange", "export"]
    assert 0 < new["secondsLeft"] < 60 and studio.get(f"/api/songs/{song}").json()["stems"] == []

    studio.post(f"/api/songs/{song}/run", json={"auto": False})
    until(studio, song, "waiting")
    asked = studio.get(f"/api/songs/{song}").json()
    assert (asked["waiting"], asked["title"], asked["duration"]) == ("tracks", TITLE, None)

    job = finished(studio, song)
    assert set(job["seconds"]) == {"notes", "arrange", "export"} and job["device"] is None
    ready = studio.get(f"/api/songs/{song}").json()
    assert ready["ready"] and ready["duration"] == 3 and (ready["notes"], ready["doubtful"]) == (18, 1)
    assert sorted(ready["exports"]) == [f"{TITLE}.gp", f"{TITLE}.mid"]


@needs_node
def test_the_question_is_about_the_tracks(studio, tmp_path):
    song = add(studio, tmp_path)
    url = f"/api/songs/{song}/questions/tracks"
    assert studio.get(url).status_code == 404
    finished(studio, song)
    asked = studio.get(url).json()
    assert asked["value"] == PROPOSAL["value"] and asked["proposal"]["assumed"] == [ASSUMED]
    # The lines of the invented song are 7 points apart, so 70 are shown around it.
    assert asked["systems"] == [{"page": 1, "top": 30, "bottom": 400, "first": 0, "bars": 2}]
    assert asked["proposal"]["picture"] == {**PROPOSAL["picture"], "top": 30, "bottom": 400}

    commands = {"value": asked["value"], "commands": ["remove t3", "kind t2 organ"]}
    value = studio.post(f"{url}/change", json=commands).json()["value"]
    assert [t["kind"] for t in value["tracks"]] == ["guitar", "organ"]
    refused = studio.post(f"{url}/change", json={"value": asked["value"], "commands": ["join t1 t2"]})
    assert refused.status_code == 422 and "at most two staves" in refused.json()["detail"]
    assert studio.put(url, json={"value": {"tempo": 120, "tracks": [{}]}}).status_code == 422

    after = studio.post(f"{url}/consequences", json={"value": value}).json()
    assert [s["name"] for s in after["stages"] if s["again"]] == ["arrange", "export"]
    assert studio.put(url, json={"value": value}).json()["confirmed"] == ["tracks"]
    assert set(finished(studio, song)["seconds"]) == {"arrange", "export"}
    assert studio.get(f"/api/songs/{song}/questions/lineup").status_code == 404


@needs_node
def test_the_tab_of_a_sheet_comes_with_its_doubts_and_places(studio, tmp_path):
    song = add(studio, tmp_path)
    assert studio.get(f"/api/songs/{song}/score").status_code == 404
    finished(studio, song)
    tab = studio.get(f"/api/songs/{song}/score").json()
    assert (tab["source"], tab["title"], tab["beatsPerBar"]) == ("sheet", TITLE, 4)
    assert (tab["barTimes"], tab["times"], tab["repeats"]) == ([0, 2, 3], [[4, 4], [2, 4]], True)
    assert [t["stem"] for t in tab["tracks"]] == [None] * 3 and tab["assumed"] == [ASSUMED]
    for heard in ("marks", "candidates", "suggestions", "techniques", "rejected"):
        assert tab[heard] == []
    # Ticks are those of the page: 960 in a quarter note, and 12 in the files of the steps.
    kept = {k: DOUBT[k] for k in ("id", "track", "bar", "reason", "text")}
    assert tab["doubts"] == [{**kept, "tick": 960}]
    here = {"page": 1, "top": 30, "bottom": 400, "x0": 300, "x1": 540, "number": 2}
    # Each track that is shown there, from the first line of its staff to the last of its tab.
    assert tab["places"][1] == {**here, "tracks": {"t1": [214, 342]}}
    assert tab["pages"] == [{"width": WIDTH, "height": HEIGHT}] * 2


@needs_node
def test_accepted_doubts_are_saved_with_the_version_and_exported_without_audio(studio, tmp_path):
    song = add(studio, tmp_path)
    finished(studio, song)
    here = f"/api/songs/{song}"
    tab, info = studio.get(f"{here}/versions/generated/file").content, studio.get(f"{here}/score").json()
    review = {"marks": [], "candidates": [], "barTimes": info["barTimes"], "tracks": [], "passes": 0}
    body = {"gp": base64.b64encode(as_the_page_writes_it(tab)).decode(), "score": info["score"], "sync": []}
    for doubts in (info["doubts"], []):
        assert studio.post(
            f"{here}/versions", json={**body, "review": {**review, "doubts": doubts}}
        ).is_success
    versions = studio.get(f"{here}/versions").json()
    assert [(v["id"], v["open"], v["outdated"]) for v in versions] == [
        ("generated", None, False),
        ("2", 0, False),
        ("1", 1, False),
    ]
    assert studio.get(f"{here}/versions/1").json()["review"]["doubts"] == info["doubts"]
    assert studio.get(here).json()["doubtful"] == 0
    files = studio.post(f"{here}/versions/2/export").json()["files"]
    assert files == [f"{TITLE} (edit 2).gp", f"{TITLE} (edit 2).mid"]
    saved = tmp_path / "workspace" / song / "exports" / files[0]
    with zipfile.ZipFile(saved) as z:
        assert b'<Repeat start="true" end="false" count="0"' in z.read("Content/score.gpif")
    found = export.read_gp(saved)
    assert found["times"] == [[4, 4], [2, 4]] and not found["audio_bytes"]


def as_the_page_writes_it(tab: bytes) -> bytes:
    """The same file without what the export step adds to what alphaTab writes."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(tab)) as old, zipfile.ZipFile(out, "w") as new:
        for entry in old.namelist():
            new.writestr(entry, old.read(entry).replace(b' count="0"', b""))
    return out.getvalue()


@needs_node
@pytest.mark.parametrize("damage", ["torn", "bomb"])
def test_a_saved_version_that_cannot_be_unpacked_is_refused(studio, tmp_path, monkeypatch, damage):
    song = add(studio, tmp_path)
    finished(studio, song)
    here = f"/api/songs/{song}"
    tab, info = studio.get(f"{here}/versions/generated/file").content, studio.get(f"{here}/score").json()
    review = {"marks": [], "candidates": [], "barTimes": info["barTimes"], "tracks": [], "passes": 0}
    sent = tab[: len(tab) // 2] if damage == "torn" else tab
    body = {"gp": base64.b64encode(sent).decode(), "score": info["score"], "sync": [], "review": review}
    assert studio.post(f"{here}/versions", json=body).is_success
    if damage == "bomb":
        monkeypatch.setattr(export, "UNPACKED", 1000)
    answer = studio.post(f"{here}/versions/1/export")
    assert 400 <= answer.status_code < 500
    assert ("damaged" if damage == "torn" else "too large") in answer.text


def test_what_needs_a_recording_is_refused_and_says_why(studio, tmp_path):
    here = f"/api/songs/{add(studio, tmp_path)}"
    bars = {"first": 0, "last": 1, "source": "mix", "kinds": ["guitar"]}
    marked = {"gp": "", "barTimes": [], "kinds": [], "first": 1, "last": 2, "tracks": []}
    for method, path, body in (
        ("GET", "audio/mix", None),
        ("GET", "listen/mix", None),
        ("GET", "peaks/mix", None),
        ("POST", "downloads", {"kind": "mix", "stems": ["guitar"]}),
        ("GET", "downloads/0", None),
        ("POST", "retry", bars),
        ("GET", "references", None),
        ("POST", "references", marked),
        ("POST", "references/import?filename=tab.gp", None),
        ("DELETE", "references/1", None),
    ):
        said = studio.request(method, f"{here}/{path}", json=body)
        assert said.status_code == 409 and "made from a sheet" in said.json()["detail"], path
    said = studio.post(f"{here}/run", json={"auto": True, "mode": "fast"})
    assert said.status_code == 422 and "not heard" in said.json()["detail"]


@needs_node
def test_an_answer_of_another_form_is_refused_with_a_sentence(studio, tmp_path):
    song = add(studio, tmp_path)
    finished(studio, song)
    url = f"/api/songs/{song}/questions/tracks"
    value = studio.get(url).json()["value"]
    half = copy.deepcopy(value)
    half["tracks"][0]["name"] = "Lead \ud83c"  # half an emoji
    for path, body in (
        ("/change", {"value": {}, "commands": ["tempo 120"]}),
        ("/change", {"value": {"tempo": 1, "tracks": "abc"}, "commands": ["rename t1 a"]}),
        ("/change", {"value": value, "commands": ["tuning t1 1e999"]}),
        ("/change", {"value": value, "commands": ["capo t1 " + "9" * 5000]}),
        ("/consequences", {"value": half}),
        ("", {"value": half}),
        ("", {"value": {**value, "more": float("nan")}}),
        ("", {"value": {**value, "tempo": 10**400}}),
    ):
        # Not ``json=body``, which refuses to send some of these.
        sent = {"content": json.dumps(body), "headers": {"Content-Type": "application/json"}}
        said = studio.request("POST" if path else "PUT", url + path, **sent)
        assert said.status_code == 422 and said.json()["detail"].endswith("."), (body, said.text)
    folder = tmp_path / "workspace" / song
    assert not (folder / "decisions.json").exists() and not list(folder.glob("*.tmp"))


def test_a_pdf_that_is_no_sheet_leaves_nothing_behind(studio, tmp_path):
    said = send(studio, write_pdf(tmp_path / "Letter.pdf", staves=False))
    assert said.status_code == 422 and "No staff was found in Letter.pdf" in said.json()["detail"]
    assert studio.get("/api/songs").json() == [] and list((tmp_path / "workspace").iterdir()) == []


@needs_node
def test_a_sheet_does_not_wait_for_the_graphics_card(studio, tmp_path):
    slow, song = add_sound(studio, tmp_path, "Slow"), add(studio, tmp_path)
    studio.post(f"/api/songs/{slow}/run", json={"auto": True})
    until(studio, slow, "running", stage="notes_mix")
    finished(studio, song)
    assert studio.get(f"/api/songs/{slow}").json()["job"]["state"] == "running"
    studio.post(f"/api/songs/{slow}/stop")


@needs_node
def test_a_run_of_a_sheet_asks_nothing_about_sound(tmp_path, monkeypatch):
    fake_sheets.install(monkeypatch.setattr)

    def forbidden(*args, **kwargs):
        raise AssertionError("asked about sound")

    monkeypatch.setattr(doctor, "check_ffmpeg", forbidden)
    monkeypatch.setattr(registry, "device", forbidden)
    monkeypatch.setattr(registry, "muscriptor_access", forbidden)
    song, told = import_sheet(write_pdf(tmp_path / "Song.pdf"), tmp_path / "workspace"), []
    worker.run(song.root, lambda kind, **data: told.append(kind))
    assert told[-1] == "waiting" and "device" not in told


def test_what_a_sheet_takes_is_learned_by_its_pages(tmp_path):
    song = import_sheet(write_pdf(tmp_path / "Song.pdf", 3), tmp_path / "workspace")
    queue = Queue(["none"], Times(tmp_path / FILE))
    try:
        job = queue.run(song)
        assert (job.length, job.sheet, job.place) == (3, True, False)
        queue._learn(job, "pages", 6.0, 0.0)
        assert queue.times._known.data == {"sheet pages": [[3, 6.0]]}
    finally:
        queue.close()


def test_the_sheets_of_one_user_do_not_hold_back_those_of_another(tmp_path):
    def job(owner, number, resumed=False):
        root = Project(tmp_path / f"{owner}{number}")
        return Job(root, owner, number=number, sheet=True, place=False, resumed=resumed)

    def first(waiting, used):
        return next_start(waiting, 0, 1, used, lambda job: job.place)

    marta, luca = [job("marta", n) for n in range(10)], job("luca", 10)
    loads = [*[Load(j, 900.0, False) for j in marta], Load(luca, 5.0, False)]
    assert forecast([], loads, {}, 1, 1.5)[luca] == (0, 5)
    waiting = [marta[2], luca]
    assert first(waiting, {account(marta[0]): 900}) == luca
    assert first(waiting, {account(marta[0]): 900, account(luca): 1800}) == marta[2]
    # Hours of the graphics card are no reason to wait for a sheet.
    assert first(waiting, {"marta": 7200}) == marta[2]
    assert first([marta[2], job("luca", 11, resumed=True)], {account(luca): 900}).owner == "luca"


def test_what_a_user_read_is_remembered_apart_from_the_graphics_card(tmp_path):
    rules = Rules()
    rules.file = tmp_path / "queue.json"
    queue = Queue([sys.executable, "-c", "pass"], Times(tmp_path / FILE), rules=rules)
    try:
        song = import_sheet(write_pdf(tmp_path / "Song.pdf"), tmp_path / "workspace")
        job = queue.run(song, "marta")
        while job in queue.jobs():
            time.sleep(0.01)
        assert list(read_json(rules.file)["used"]) == ["marta (sheets)"]
    finally:
        queue.close()


@pytest.mark.parametrize(
    "code, said", [(limits.NO_MEMORY, "more memory than"), (limits.NO_TIME, "takes longer")]
)
def test_a_run_that_took_too_much_fails_with_the_reason_and_does_not_start_again(tmp_path, code, said):
    rules = Rules()
    rules.file = tmp_path / "queue.json"
    song = import_sheet(write_pdf(tmp_path / "Song.pdf"), tmp_path / "workspace")

    def queue():
        ends = [sys.executable, "-c", f"import os; os._exit({code})"]
        return Queue(ends, Times(tmp_path / FILE), rules=rules, find=lambda owner, name: song)

    first = queue()
    job = first.run(song)
    while job in first.jobs():
        time.sleep(0.01)
    assert job.state == "failed" and said in job.error and not job.unexpected
    first.close()
    second = queue()
    assert second.jobs() == []
    second.close()


def test_a_folder_of_sheets_is_read_two_at_a_time_beside_the_graphics_card(tmp_path):
    jobs = [Job(Project(tmp_path / f"s{n}"), number=n, sheet=True, place=False) for n in range(3)]
    heard = Job(Project(tmp_path / "tune"), number=9)
    loads = [Load(job, 10.0, job.place) for job in (*jobs, heard)]
    found = forecast([], loads, {}, 1, 1.5)
    assert [found[job] for job in jobs] == [(0, 10), (0, 10), (10, 20)] and found[heard] == (0, 10)
    assert startable([jobs[2], heard], jobs[:2]) == [heard]


# --- the picture of a page -----------------------------------------------------


def picture(said):
    assert said.status_code == 200 and said.headers["content-type"] == "image/png", said.text
    return Image.open(io.BytesIO(said.content)).convert("L")


def dark_rows(image):
    """Rows of the picture that have a line of a staff."""
    middle = image.width // 2
    return [y for y in range(image.height) if image.getpixel((middle, y)) < 160]


def test_a_strip_of_a_page_shows_what_is_there(studio, tmp_path):
    url = f"/api/songs/{add(studio, tmp_path)}/sheet/2"
    whole = picture(studio.get(url, params={"width": WIDTH}))
    assert whole.size == (WIDTH, HEIGHT)
    # The last staff of the page is drawn at 600 to 628 from its bottom, so at 214 to 242 from its top.
    strip = picture(studio.get(url, params={"top": 200, "bottom": 260, "width": 2 * WIDTH}))
    assert strip.size == (2 * WIDTH, 120)
    rows = dark_rows(strip)
    assert abs(rows[0] - 2 * 14) <= 2 and abs(rows[-1] - 2 * 42) <= 2
    assert dark_rows(picture(studio.get(url, params={"top": 245, "bottom": 300}))) == []


@pytest.mark.parametrize(
    "paper, size",
    [
        ("/MediaBox [0 0 595 842] /CropBox [30 50 565 800] /Rotate 180", (535, 750)),
        ("/MediaBox [0 0 595 842] /CropBox [565 800 30 50]", (535, 750)),
        ("/MediaBox [0 0 595 842] /CropBox [-40 -60 700 1000]", (595, 842)),
        ("/MediaBox [0 0 595 842] /CropBox [0 0 0 0]", (595, 842)),
        ("/MediaBox [595 842 0 0]", (595, 842)),
        ("/MediaBox [0 0 595 842] /Rotate 45", (595, 842)),
        ("/MediaBox [0 0 595 842] /UserUnit 2", (595, 842)),
        ("", (612, 792)),
    ],
)
def test_a_page_is_read_and_drawn_in_the_same_places(tmp_path, paper, size):
    """Turned, cut, and with boxes that no program should write."""
    file = write_pdf(tmp_path / "Song.pdf", paper=paper)
    [page] = read_pdf(file)
    drawn = Image.open(io.BytesIO(strip.draw(file, 1, 0, None, 2 * size[0]))).convert("L")
    assert (page.width, page.height) == size and drawn.size == (2 * size[0], 2 * size[1])
    lines = [flat.y for flat in page.flats]
    assert len(lines) == 30 and all(any(abs(y - 2 * line) < 3 for y in dark_rows(drawn)) for line in lines)


def test_the_list_shows_the_first_line_of_a_sheet(studio, tmp_path):
    song = add(studio, tmp_path)
    url = f"/api/songs/{song}/sheet/line"
    # Before anything is read, the top of the page.
    assert picture(studio.get(url, params={"width": WIDTH})).size == (WIDTH, 200)
    studio.post(f"/api/songs/{song}/run", json={"auto": False})
    until(studio, song, "waiting")
    assert picture(studio.get(url, params={"width": WIDTH})).size == (WIDTH, 370)
    assert studio.get(f"/api/songs/{add_sound(studio, tmp_path)}/sheet/line").status_code == 404


def test_a_line_is_shown_with_what_is_written_around_it():
    def system(page, top, bottom, space=5):
        return {"page": page, "top": top, "bottom": bottom, "staves": {"s1": {"lines": [top, top + space]}}}

    staves = {
        "pages": [{"width": WIDTH, "height": HEIGHT}] * 2,
        "systems": [system(1, 40, 80), system(1, 140, 300), system(1, 420, 800), system(2, 20, 60, 7)],
    }
    seen = with_surroundings(staves)
    # Up to half way to the next line, to the edge of the page, or as far as anything of the line reaches.
    assert [(s["page"], s["top"], s["bottom"]) for s in seen] == [
        (1, 0, 110),
        (1, 110, 350),
        (1, 370, HEIGHT),
        (2, 0, 130),
    ]
    assert all(s["staves"] == was["staves"] for s, was in zip(seen, staves["systems"], strict=True))


def test_the_browser_keeps_a_strip_and_asks_whether_it_still_may(studio, tmp_path):
    url = f"/api/songs/{add(studio, tmp_path)}/sheet/1"
    first = studio.get(url, params={"top": 100, "bottom": 200})
    assert first.headers["cache-control"] == "private, no-cache"
    known = {"If-None-Match": first.headers["etag"]}
    again = studio.get(url, params={"top": 100, "bottom": 200}, headers=known)
    assert again.status_code == 304 and not again.content
    assert studio.get(url, params={"top": 100, "bottom": 201}, headers=known).status_code == 200


def test_a_strip_has_limits(studio, tmp_path, monkeypatch):
    sheet = add(studio, tmp_path)
    url = f"/api/songs/{sheet}/sheet"
    huge = picture(studio.get(f"{url}/1", params={"width": 10**9, "top": -500, "bottom": 10**9}))
    assert huge.width <= strip.WIDEST and huge.width * huge.height <= strip.MOST + strip.WIDEST
    assert picture(studio.get(f"{url}/1", params={"width": -5})).width == strip.NARROWEST
    for page in (0, 3, -1):
        assert studio.get(f"{url}/{page}").status_code == 404
    for wrong in ({"top": 200, "bottom": 100}, {"top": "nan"}, {"bottom": "inf"}, {"width": "wide"}):
        assert studio.get(f"{url}/1", params=wrong).status_code == 422, wrong
    assert studio.get(f"/api/songs/{add_sound(studio, tmp_path)}/sheet/1").status_code == 404
    Project(tmp_path / "workspace" / sheet).sheet.write_bytes(b"no longer a PDF")
    said = studio.get(f"{url}/1")
    assert said.status_code == 422 and said.json()["detail"] == "Page 1 could not be drawn."


# --- the server ----------------------------------------------------------------


def test_the_server_refuses_too_many_pages_from_elsewhere_only(place, tmp_path):
    long = write_pdf(tmp_path / "Long.pdf", SHEET_PAGES + 1)
    said = send(place.away("marta"), long)
    assert said.status_code == 422 and f"up to {SHEET_PAGES}" in said.json()["detail"]
    assert "/" not in said.json()["detail"]
    assert send(place.home, long).json()["pages"] == SHEET_PAGES + 1


def test_a_sheet_is_seen_by_its_owner_only(place, tmp_path):
    marta, luca = place.away("marta"), place.away("luca")
    song = add(marta, tmp_path)
    assert marta.get(f"/api/songs/{song}/sheet/1").status_code == 200
    assert place.away().get(f"/api/songs/{song}/sheet/1").status_code == 401
    assert luca.get(f"/api/songs/{song}/sheet/1").status_code == 404
    assert luca.get("/api/songs").json() == [] and place.home.get("/api/songs").json() == []
    # The same file is a song for each: that another one has it is not told.
    assert add(luca, tmp_path) == song and len(luca.get("/api/songs").json()) == 1


def test_a_sheet_counts_in_the_space_a_user_may_take(place, tmp_path):
    marta = place.away("marta")
    add(marta, tmp_path)
    place.home.patch("/api/admin/users/marta", json={"space": 1})
    assert send(marta, write_pdf(tmp_path / "Other.pdf", sharp="other")).status_code == 507


@pytest.mark.parametrize("pictures", [False, True])
def test_only_the_server_limits_the_time_of_a_page(place, tmp_path, monkeypatch, pictures):
    assert Rules.page_seconds is None and Rules.sheet_seconds is None
    marta, asked = place.away("marta"), []
    file = write_picture(tmp_path / "Song.png") if pictures else write_pdf(tmp_path / "Song.pdf", 2)
    song = send(marta, file).json()["id"]

    def begin(command, env, **more):
        asked.append(env)
        raise OSError("not now")

    monkeypatch.setattr("music_maker.studio.queue.subprocess.Popen", begin)
    marta.post(f"/api/songs/{song}/run", json={"auto": True})
    end = time.monotonic() + 10
    while not asked and time.monotonic() < end:
        time.sleep(0.02)
    assert [float(asked[0][name]) for name in (PAGE_SECONDS, SHEET_SECONDS)] == [
        60,
        930 if pictures else 900,  # a page that is a picture takes longer
    ]
