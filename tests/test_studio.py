"""The studio server: what it refuses, the queue, questions, and saved versions."""

import base64
import json
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from fake_studio import WORKER
from fakes import RATE, doubtful_song
from music_maker import youtube
from music_maker.audio import write_audio
from music_maker.models import registry
from music_maker.pipeline import Decisions
from music_maker.project import ImportFailed, Project, import_song
from music_maker.stages import export
from music_maker.storage import read_json, write_json
from music_maker.studio import songs
from music_maker.studio.app import create_app
from music_maker.studio.queue import Job, Queue, Turn
from music_maker.timing import Times
from test_cli import call
from test_export import needs_node

HOME = "http://127.0.0.1:4310"


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path / "workspace"))
    # The worker has stand-ins for the models; the server must not ask whether this computer has them.
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))
    return tmp_path / "workspace"


@pytest.fixture
def studio(workspace):
    with TestClient(create_app(workspace, WORKER), base_url=HOME) as client:
        yield client


def add(studio, tmp_path, name="Tune"):
    write_audio(tmp_path / f"{name}.wav", doubtful_song().mix, RATE)
    data = (tmp_path / f"{name}.wav").read_bytes()
    answer = studio.post("/api/songs", params={"filename": f"{name}.wav"}, content=data)
    assert answer.status_code == 200, answer.text
    return answer.json()["id"]


def send_link(studio, monkeypatch, stand_in, **headers):
    """The lines answered for a link, with a stand-in for the download."""
    monkeypatch.setattr(youtube, "import_link", stand_in)
    answer = studio.post("/api/links", json={"url": "https://youtu.be/abc"}, headers=headers)
    assert answer.status_code == 200, answer.text
    assert answer.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in answer.text.splitlines()]


def test_a_link_reports_the_download_and_then_the_song(studio, tmp_path, monkeypatch):
    asked = []

    def download(url, workspace, progress):
        asked.append(url)
        progress(0.5)
        write_audio(tmp_path / "Video.wav", doubtful_song().mix, RATE)
        return import_song(tmp_path / "Video.wav", workspace)

    first, last = send_link(studio, monkeypatch, download)
    assert asked == ["https://youtu.be/abc"]
    assert first == {"fraction": 0.5}
    assert last["song"]["title"] == "Video"
    assert [s["id"] for s in studio.get("/api/songs").json()] == [last["song"]["id"]]


@pytest.mark.parametrize(
    "error, said",
    [(ImportFailed("nope"), "nope"), (KeyError("title"), "The link could not be added: 'title'")],
)
def test_a_link_that_fails_ends_with_the_reason(studio, monkeypatch, error, said):
    def download(url, workspace, progress):
        progress(0.25)
        raise error

    assert send_link(studio, monkeypatch, download) == [{"fraction": 0.25}, {"detail": said}]


def test_other_websites_cannot_send_links(studio, monkeypatch):
    asked = []
    monkeypatch.setattr(youtube, "import_link", lambda *a, **k: asked.append(a))
    answer = studio.post(
        "/api/links", json={"url": "https://youtu.be/abc"}, headers={"Origin": "https://example.com"}
    )
    assert answer.status_code == 403 and not asked


def until(studio, song, *states, stage=None, seconds=60):
    limit = time.time() + seconds
    while time.time() < limit:
        job = studio.get(f"/api/songs/{song}").json()["job"]
        if job["state"] in states and (stage is None or job["stage"] == stage):
            return job
        assert job["state"] in ("queued", "running"), job
        time.sleep(0.1)
    raise AssertionError(f"still {job}")


def run(studio, song, auto=True, *states):
    studio.post(f"/api/songs/{song}/run", json={"auto": auto})
    return until(studio, song, *(states or (("finished",) if auto else ("waiting",))))


# --- files and refusals --------------------------------------------------------


def test_only_this_computer_is_served(studio):
    assert studio.get("/api/songs").status_code == 200
    assert studio.get("/api/songs", headers={"Origin": "http://localhost:4311"}).status_code == 200
    assert studio.get("/api/songs", headers={"Origin": "https://example.com"}).status_code == 403
    assert studio.get("/api/songs", headers={"Origin": "null"}).status_code == 403
    assert studio.get("/api/songs", headers={"Host": "example.com:4310"}).status_code == 403
    assert studio.get("/api/songs", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_a_dropped_file_becomes_a_song_with_playable_audio(studio, tmp_path, workspace):
    song = add(studio, tmp_path)
    assert [s["id"] for s in studio.get("/api/songs").json()] == [song] == ["tune"]
    assert add(studio, tmp_path) == song  # the same file again
    part = studio.get(f"/api/songs/{song}/audio/mix", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
    assert max(studio.get(f"/api/songs/{song}/peaks/mix", params={"points": 50}).json()) > 0.1
    assert not list(workspace.glob(".*"))


def test_files_that_are_not_songs_are_refused_with_a_reason(studio, workspace):
    answer = studio.post("/api/songs", params={"filename": "notes.txt"}, content=b"x")
    assert answer.status_code == 422 and "notes.txt" in answer.json()["detail"]
    answer = studio.post("/api/songs", params={"filename": "../../x.mp3"}, content=b"not audio")
    assert answer.status_code == 422 and "Cannot" in answer.json()["detail"]
    assert studio.get("/api/songs").json() == [] and not list(workspace.parent.glob("x*"))


def test_a_video_becomes_a_song_and_one_without_sound_is_refused(studio, tmp_path):
    from test_project import tone_of, video

    def send(*sound):
        (tmp_path / "Lesson.mp4").unlink(missing_ok=True)
        data = video(tmp_path / "Lesson.mp4", *sound).read_bytes()
        return studio.post("/api/songs", params={"filename": "Lesson.mp4"}, content=data)

    refused = send()
    assert refused.status_code == 422 and "no audio stream" in refused.json()["detail"]
    assert studio.get("/api/songs").json() == []
    assert send(*tone_of(440), "-c:a", "aac").json()["title"] == "Lesson"


@pytest.mark.parametrize(
    "path",
    [
        "songs/..%2F..%2Fsecret",
        "songs/tune/audio/..%2Fproject.json",
        "songs/tune/audio/..%5C..%5Cproject",
        "songs/tune/versions/..%2F..%2Fproject/file",
        "songs/tune/exports/..%2Fproject.json",
        "songs/tune/exports/..%5Cproject.json",
        "songs/tune/questions/nothing",
    ],
)
def test_paths_cannot_leave_the_song(studio, tmp_path, path):
    add(studio, tmp_path)
    assert studio.get(f"/api/{path}").status_code in (404, 422)


# --- queue ---------------------------------------------------------------------


def test_one_song_at_a_time_and_stopping_keeps_finished_steps(studio, tmp_path, workspace):
    slow, tune = add(studio, tmp_path, "Slow"), add(studio, tmp_path)
    studio.post(f"/api/songs/{slow}/run", json={"auto": True})
    until(studio, slow, "running", stage="notes_mix")
    waiting = studio.post(f"/api/songs/{tune}/run", json={"auto": True}).json()
    assert waiting["job"]["state"] == "queued" and waiting["after"] == "Slow"

    process = studio.app.state.queue.of(Project(workspace / slow)).process
    stopped = studio.post(f"/api/songs/{slow}/stop").json()
    assert process.poll() is not None and stopped["job"]["state"] == "stopped"
    done = [s["name"] for s in stopped["stages"] if s["done"]]
    assert done == ["separate", "lineup", "rhythm", "grid"]
    until(studio, tune, "running", "finished")


def test_the_page_shows_a_download_and_how_much_of_the_run_is_done(studio, tmp_path):
    song = add(studio, tmp_path, "Download")
    studio.post(f"/api/songs/{song}/run", json={"auto": True})
    limit = time.time() + 60
    while not (job := studio.get(f"/api/songs/{song}").json()["job"])["download"] and time.time() < limit:
        assert job["state"] in ("queued", "running"), job
        time.sleep(0.1)
    assert job["download"] == {
        "name": "Fake model",
        "done": 1_000_000_000,
        "total": 4_000_000_000,
        "checking": False,
    }
    progress = studio.get(f"/api/songs/{song}").json()["runProgress"]
    assert 0 < progress < 1  # separation and the rhythm are done, the transcriptions are not
    studio.post(f"/api/songs/{song}/stop")
    assert studio.get(f"/api/songs/{song}").json()["runProgress"] is None


def test_the_times_of_a_song_are_those_of_the_queue(tmp_path):
    write_audio(tmp_path / "Tune.wav", doubtful_song().mix, RATE)
    song = import_song(tmp_path / "Tune.wav", tmp_path / "songs")
    job = Job(song, state="running", stage="notes_mix", seconds={"separate": 40.0})
    job.began = time.monotonic() - 20
    queue = SimpleNamespace(of=lambda project: job, times=None)
    said = songs.summary(song, queue, {job: Turn([], 0.0, 180.0)})
    assert said["secondsLeft"] == 180 and said["runProgress"] == pytest.approx(60 / 240, abs=0.01)
    job.state, job.stage = "queued", None
    said = songs.summary(song, queue, {job: Turn([], 100.0, 400.0)})
    assert said["secondsLeft"] == 300 and said["endsAt"] - said["startsAt"] == pytest.approx(300, abs=1)


def test_the_expected_time_depends_on_the_mode(studio, tmp_path):
    slow, tune = add(studio, tmp_path, "Slow"), add(studio, tmp_path)
    studio.post(f"/api/songs/{slow}/run", json={"auto": True})
    left = {}
    for mode in ("quality", "fast"):
        left[mode] = studio.post(f"/api/songs/{tune}/run", json={"auto": True, "mode": mode}).json()[
            "secondsLeft"
        ]
        studio.post(f"/api/songs/{tune}/stop")
    assert 0 < left["fast"] < left["quality"] / 2
    studio.post(f"/api/songs/{slow}/stop")


@pytest.mark.parametrize("given, used", [(None, "127.0.0.1"), ("0.0.0.0", "0.0.0.0")])
def test_the_studio_listens_on_this_computer_unless_told_otherwise(
    workspace, monkeypatch, tmp_path, given, used
):
    from music_maker.studio import serve

    (tmp_path / "index.html").write_text("pages")
    monkeypatch.setattr(serve, "PAGES", tmp_path)
    monkeypatch.setattr(serve, "in_use", lambda port: False)
    started = {}
    monkeypatch.setattr(serve.uvicorn, "run", lambda app, **options: started.update(options, app=app))
    monkeypatch.delenv("MUSIC_MAKER_HOST", raising=False)
    if given:
        monkeypatch.setenv("MUSIC_MAKER_HOST", given)
    call("studio", "--no-browser")
    assert started["host"] == used
    # Other computers and other websites are refused whatever the address.
    with TestClient(started["app"], base_url="http://127.0.0.1:4310") as client:
        assert client.get("/api/songs").status_code == 200
        assert client.get("/api/songs", headers={"Host": "192.168.1.20:4310"}).status_code == 403
        assert client.get("/api/songs", headers={"Origin": "https://example.com"}).status_code == 403


@pytest.mark.parametrize("found", ["cuda", "mps", "cpu"])
def test_the_page_learns_what_a_run_costs_on_this_computer(studio, monkeypatch, found):
    from music_maker.studio import computer

    monkeypatch.setattr(computer, "_answer", [])
    monkeypatch.setattr(computer, "ASK", f"print('a library says hello'); print({found!r})")
    assert computer.device(wait=False) is None
    answer = studio.get("/api/computer").json()
    assert answer["device"] == found == computer.device(wait=False)
    assert answer["lengths"]["quality"] > answer["lengths"]["fast"] > 0
    assert answer["lengths"]["quality"] > answer["lighter"]["quality"] > 0


@pytest.mark.parametrize(
    "memory, told, model",
    [
        (8.0, "mps 5726633984", "muscriptor"),
        (8.0, "mps 4000000000", "muscriptor-medium"),
        (None, "cpu 0", None),
    ],
)
def test_the_page_learns_which_model_suits_this_computer(studio, monkeypatch, memory, told, model):
    from music_maker import doctor
    from music_maker.studio import computer

    monkeypatch.setattr(computer, "_answer", [])
    monkeypatch.setattr(computer, "ASK", f"print({told!r})")
    monkeypatch.setattr(doctor, "memory_gb", lambda: memory)
    suggested = studio.get("/api/computer").json()["suggested"]
    assert (suggested and suggested["model"]) == model


def test_the_worker_ends_with_the_server(workspace, tmp_path):
    with TestClient(create_app(workspace, WORKER), base_url=HOME) as studio:
        slow = add(studio, tmp_path, "Slow")
        studio.post(f"/api/songs/{slow}/run", json={"auto": True})
        until(studio, slow, "running", stage="notes_mix")
        process = studio.app.state.queue.of(Project(workspace / slow)).process
    assert process.poll() is not None


@needs_node
def test_a_failure_shows_its_reason_and_the_run_continues_from_there(studio, tmp_path, workspace):
    song = add(studio, tmp_path, "Broken")
    job = run(studio, song, True, "failed")
    assert "the model file is damaged" in job["error"]
    (workspace / song / "repaired").touch()
    job = run(studio, song)
    assert "separate" not in job["seconds"] and "notes_mix" in job["seconds"]


# --- questions -----------------------------------------------------------------


def answer(studio, song, checkpoint, *commands):
    url = f"/api/songs/{song}/questions/{checkpoint}"
    value = studio.get(url).json()["value"]
    changed = studio.post(f"{url}/change", json={"value": value, "commands": commands})
    assert changed.status_code == 200, changed.text
    assert studio.put(url, json={"value": changed.json()["value"]}).status_code == 200


@needs_node
def test_terminal_and_browser_share_their_answers(studio, tmp_path, workspace):
    song = add(studio, tmp_path)
    run(studio, song, False)
    assert studio.get(f"/api/songs/{song}").json()["waiting"] == "lineup"
    answer(studio, song, "lineup", "+organ")
    assert Decisions(Project(workspace / song)).all()["lineup"]["parts"][-1]["id"] == "organ"
    assert "organ" in call("decide", song, "lineup")

    run(studio, song, False)
    assert studio.get(f"/api/songs/{song}").json()["waiting"] == "rhythm"
    call("decide", song, "rhythm", "shift 1")
    question = studio.get(f"/api/songs/{song}/questions/rhythm").json()
    assert question["confirmed"] and question["value"]["first_downbeat"] > 0.4
    assert question["beats"][1] - question["beats"][0] == pytest.approx(0.5, abs=0.01)


@needs_node
def test_an_answer_of_another_form_is_refused_with_a_sentence(studio, tmp_path):
    song = add(studio, tmp_path)
    run(studio, song)
    parts = studio.get(f"/api/songs/{song}/questions/parts").json()["value"]
    rhythm = studio.get(f"/api/songs/{song}/questions/rhythm").json()["value"]
    before = Decisions(Project(tmp_path / "workspace" / song)).all()
    for checkpoint, value, command in (
        ("lineup", {}, "+organ"),
        ("lineup", {"parts": "abc"}, None),
        ("lineup", {"parts": [{"id": [], "kind": "bass"}]}, None),
        ("rhythm", {}, "shift 1"),
        ("rhythm", rhythm, "meter 1e999"),
        ("rhythm", {**rhythm, "beats_per_bar": 10**400}, None),
        ("parts", {**parts, "operations": ["remove"]}, None),
        ("parts", {"parts": [1]}, "remove bass"),
    ):
        url = f"/api/songs/{song}/questions/{checkpoint}"
        said = studio.post(f"{url}/change", json={"value": value, "commands": [command] if command else []})
        assert said.status_code == 422 and said.json()["detail"].endswith("."), (checkpoint, value, command)
        if not command:
            assert studio.put(url, json={"value": value}).status_code == 422
    assert Decisions(Project(tmp_path / "workspace" / song)).all() == before


@needs_node
def test_changing_an_answer_says_what_runs_again_and_changes_nothing_yet(studio, tmp_path):
    song = add(studio, tmp_path)
    run(studio, song)
    url = f"/api/songs/{song}/questions/rhythm"
    value = studio.get(url).json()["value"]
    same = studio.post(f"{url}/consequences", json={"value": value}).json()
    assert not same["again"]
    other = {**value, "first_downbeat": value["first_downbeat"] + 0.5}
    change = studio.post(f"{url}/consequences", json={"value": other}).json()
    assert [s["name"] for s in change["stages"] if s["again"]] == [
        "grid",
        "parts",
        "arrange",
        "export",
        "techniques",
    ]
    assert studio.get(f"/api/songs/{song}").json()["ready"]
    assert studio.put(url, json={"value": {"bpm": 3}}).status_code == 422

    studio.put(url, json={"value": other})
    after = studio.get(f"/api/songs/{song}").json()
    assert not after["ready"] and not after["job"]["seconds"].get("later")
    assert set(run(studio, song)["seconds"]) == {"grid", "parts", "arrange", "export", "techniques"}


# --- tab -----------------------------------------------------------------------


@needs_node
def test_doubts_and_left_out_notes_have_a_place_in_the_tab(studio, tmp_path):
    song = add(studio, tmp_path)
    run(studio, song)
    score = studio.get(f"/api/songs/{song}/score").json()
    marks = {(m["track"], m["bar"], m["tick"], m["pitch"]) for m in score["marks"]}
    # 2.125 s at two beats a second is a sixteenth after the second bar's first beat.
    assert ("guitar", 1, 240, 64) in marks
    left = {(c["track"], c["bar"], c["tick"], c["pitch"]) for c in score["candidates"]}
    assert ("guitar", 3, 240, 62) in left and not left & marks


@needs_node
def test_saved_versions_survive_a_rerun_and_export_with_the_recording(studio, tmp_path, workspace):
    song = add(studio, tmp_path)
    run(studio, song)
    folder = f"/api/songs/{song}/versions"
    gp = studio.get(f"{folder}/generated/file").content
    body = {
        "gp": base64.b64encode(gp).decode(),
        "score": studio.get(f"/api/songs/{song}/score").json()["score"],
        "sync": [{"barIndex": 0, "barPosition": 0, "barOccurence": 0, "millisecondOffset": 0}],
        "review": {"marks": [{"id": "n1"}], "candidates": []},
    }
    assert studio.post(folder, json={**body, "gp": "bm90aGluZw=="}).status_code == 422
    assert studio.post(folder, json=body).json() == {"id": "1"}

    url = f"/api/songs/{song}/questions/rhythm"
    value = studio.get(url).json()["value"]
    studio.put(url, json={"value": {**value, "first_downbeat": value["first_downbeat"] + 0.5}})
    run(studio, song)
    found = studio.get(folder).json()
    assert [(v["id"], v["outdated"], v["open"]) for v in found] == [
        ("generated", False, None),
        ("1", True, 1),
    ]
    assert studio.get(f"{folder}/1/file").content == gp

    files = studio.post(f"{folder}/1/export").json()["files"]
    with_audio, without_audio, midi = (workspace / song / "exports" / f for f in files)
    assert export.read_gp(with_audio)["audio_bytes"] and not export.read_gp(without_audio)["audio_bytes"]
    assert midi.suffix == ".mid" and "edit 1" in midi.name
    assert studio.get(f"/api/songs/{song}/exports/{files[0]}").status_code == 200
    assert read_json(workspace / song / "edits" / "1.json")["review"]["marks"]


# --- references ----------------------------------------------------------------


@needs_node
def test_references_are_copies_that_later_tabs_do_not_change(studio, tmp_path, workspace, monkeypatch):
    from music_maker.evaluation.measure import measure

    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(workspace))
    song = add(studio, tmp_path)
    run(studio, song)
    project = Project(workspace / song)
    gp = studio.get(f"/api/songs/{song}/versions/generated/file").content
    tab = studio.get(f"/api/songs/{song}/score").json()
    body = {
        "gp": base64.b64encode(gp).decode(),
        "barTimes": tab["barTimes"],
        "kinds": [t["kind"] for t in tab["tracks"]],
        "first": 2,
        "last": 5,
        "tracks": ["Guitar"],
    }
    marked = studio.post(f"/api/songs/{song}/references", json=body).json()
    assert marked["tracks"] == ["guitar"] and marked["bars"] == [2, 5] and marked["count"] > 20
    assert studio.post(f"/api/songs/{song}/references", json={**body, "tracks": ["Lute"]}).status_code == 422
    stored = (workspace / song / "reference" / "1.json").read_bytes()
    first = measure(project)
    assert first.written.with_tracks.f1 == 1.0 and first.detected.with_tracks.recall > 0.9

    # Those bars go to the winds in a new tab; the reference stays as it was.
    call("decide", song, "parts", "move guitar winds 2-3")
    run(studio, song)
    assert (workspace / song / "reference" / "1.json").read_bytes() == stored
    later = measure(project)
    assert later.written.with_tracks.f1 < 0.8 and later.written.without_tracks.f1 == 1.0

    imported = studio.post(
        f"/api/songs/{song}/references/import", params={"filename": "tab.gp", "first_bar": 1}, content=gp
    ).json()
    assert imported["id"] == "2" and imported["source"] == "imported" and imported["tracks"]
    refused = studio.post(f"/api/songs/{song}/references/import", params={"filename": "x.gp"}, content=b"no")
    assert refused.status_code == 422
    assert [r["id"] for r in studio.get(f"/api/songs/{song}/references").json()] == ["1", "2"]

    output = call("evaluate", song)
    assert "F1 written" in output and "from one song" in output
    assert studio.delete(f"/api/songs/{song}/references/2").json() == {"removed": "2"}
    assert "Reference 2: bars 1 to 2 of Bass" in call("reference", song, "--bars", "1-2", "--tracks", "Bass")
    assert "no track called" in call("reference", song, "--bars", "1-2", "--tracks", "Lute", code=1)


def test_repeated_bars_suggest_the_note_that_one_bar_lacks(studio, tmp_path):
    song = add(studio, tmp_path)
    run(studio, song)
    found = studio.get(f"/api/songs/{song}/score").json()["suggestions"]
    assert [(s["track"], s["bar"], s["was"], s["pitch"], s["of"]) for s in found] == [
        ("guitar", 5, 60, 59, 8)
    ]


def test_bars_are_transcribed_again_from_a_chosen_recording(studio, tmp_path):
    song = add(studio, tmp_path)
    run(studio, song)
    url = f"/api/songs/{song}/retry"
    answer = studio.post(url, json={"first": 2, "last": 3, "source": "bass", "kinds": ["bass"]})
    *before, last = [json.loads(line) for line in answer.text.splitlines()]
    assert before[0]["job"]["state"] in ("queued", "running")
    found = last["notes"]
    # The fake model hears the bass at every beat: four in each bar, and only in these bars.
    assert [(n["bar"], n["tick"]) for n in found] == [(b, t * 960) for b in (2, 3) for t in range(4)]
    assert {n["pitch"] for n in found} == {33, 34, 35, 36, 37}
    assert (
        studio.post(url, json={"first": 2, "last": 99, "source": "bass", "kinds": ["bass"]}).status_code
        == 422
    )
    assert (
        studio.post(url, json={"first": 2, "last": 3, "source": "bass", "kinds": ["lute"]}).status_code == 422
    )
    assert (
        studio.post(url, json={"first": 2, "last": 3, "source": "../x", "kinds": ["bass"]}).status_code == 404
    )


def test_bars_transcribed_again_say_why_they_failed(studio, tmp_path, workspace):
    song = add(studio, tmp_path, "Broken")
    (workspace / song / "repaired").touch()
    run(studio, song)
    (workspace / song / "repaired").unlink()
    body = {"first": 2, "last": 3, "source": "mix", "kinds": ["bass"]}
    answer = studio.post(f"/api/songs/{song}/retry", json=body)
    assert "damaged" in json.loads(answer.text.splitlines()[-1])["detail"]


def test_the_server_never_loads_the_models():
    """PyTorch would take hundreds of megabytes, and graphics memory, for as long as it runs."""
    ask = "import sys, music_maker.studio.app; print('torch' in sys.modules)"
    found = subprocess.run([sys.executable, "-c", ask], capture_output=True, text=True)
    assert found.stdout.strip() == "False", found.stderr


def test_a_song_is_ready_before_techniques_are_looked_for(studio, tmp_path, workspace):
    import shutil

    song = add(studio, tmp_path)
    run(studio, song)
    shutil.rmtree(workspace / song / "stages" / "techniques")
    found = studio.get(f"/api/songs/{song}").json()
    assert found["ready"] and not next(s for s in found["stages"] if s["name"] == "techniques")["done"]
    assert studio.get(f"/api/songs/{song}/score").json()["techniques"] == []


def test_lead_and_rhythm_are_chosen_with_the_run(studio, tmp_path, workspace):
    name = add(studio, tmp_path)
    project = Project(workspace / name)
    assert (
        studio.post(f"/api/songs/{name}/run", json={"mode": "fast", "lead_rhythm": True}).status_code == 200
    )
    assert read_json(project.root / "settings.json")["lead_rhythm"] is True


def test_the_lead_and_rhythm_tracks_can_be_heard(studio, tmp_path, workspace):
    name = add(studio, tmp_path)
    project = Project(workspace / name)
    folder = project.stage_dir("separate")
    folder.mkdir(parents=True)
    write_json(folder / "stems.json", {"stems": {"guitar": {"seconds": 9, "active": True}}})
    split = project.stage_dir("lead_rhythm")
    split.mkdir()
    write_json(split / "stems.json", {"stems": {"lead_guitar": {"seconds": 4, "active": True}}})
    write_audio(split / "lead_guitar.wav", doubtful_song().mix, RATE)

    def ids():
        return [s["id"] for s in studio.get(f"/api/songs/{name}").json()["stems"]]

    assert ids() == ["guitar"]  # left over from an earlier choice, so not shown
    assert studio.get(f"/api/songs/{name}/audio/lead_guitar").status_code == 404
    write_json(project.root / "settings.json", {"mode": "fast", "fallback": False, "lead_rhythm": True})
    assert ids() == ["guitar", "lead_guitar"]
    assert studio.get(f"/api/songs/{name}/audio/lead_guitar").status_code == 200


def test_a_deleted_song_is_gone_with_its_files(studio, tmp_path, workspace):
    name, other = add(studio, tmp_path), add(studio, tmp_path, "Other")
    assert studio.delete(f"/api/songs/{name}").status_code == 200
    assert [s["id"] for s in studio.get("/api/songs").json()] == [other]
    assert [p.name for p in workspace.iterdir()] == [other]
    assert studio.delete(f"/api/songs/{name}").status_code == 404
    assert add(studio, tmp_path) == name  # the same recording can be added again


def test_a_song_being_processed_is_not_deleted(studio, tmp_path, workspace):
    slow = add(studio, tmp_path, "Slow")
    studio.post(f"/api/songs/{slow}/run", json={"auto": True})
    until(studio, slow, "running", stage="notes_mix")
    answer = studio.delete(f"/api/songs/{slow}")
    assert answer.status_code == 409 and "Stop" in answer.json()["detail"]
    assert (workspace / slow / "project.json").is_file()


def test_a_song_says_how_much_disk_it_takes(studio, tmp_path, workspace):
    name = add(studio, tmp_path)
    files = [p for p in (workspace / name).rglob("*") if p.is_file()]
    [listed] = studio.get("/api/songs").json()
    assert listed["size"] == sum(p.stat().st_size for p in files) > 0


def test_what_a_cut_short_removal_left_is_removed_at_start(workspace):
    left, other = workspace / ".tune-1234abcd.deleted", workspace / ".lead-test"
    for folder in (left, other):
        (folder / "audio").mkdir(parents=True)
        (folder / "audio" / "mix.wav").write_bytes(b"sound")
    with TestClient(create_app(workspace, WORKER), base_url=HOME):
        assert not left.exists()
        assert other.exists()  # only removals are finished


def test_progress_sent_at_once_still_reaches_the_page(tmp_path, monkeypatch):
    """A step may report right after it starts and then work for minutes."""
    worker = tmp_path / "worker.py"
    worker.write_text(
        "import json, sys\n"
        "for e in ({'kind': 'start', 'stage': 'notes_mix'},\n"
        "          {'kind': 'progress', 'fraction': 0.3, 'message': 'whole mix'}):\n"
        "    print(json.dumps({'stage': 'notes_mix', **e}), flush=True)\n"
        "sys.stdin.read()\n"
    )
    told = []
    monkeypatch.setattr(Queue, "left", lambda self, job: 60.0)
    monkeypatch.setattr("music_maker.studio.queue.steps_ahead", lambda *a: ["notes_mix"])
    write_json(tmp_path / "song" / "project.json", {"title": "Song", "duration": 100.0})
    queue = Queue(
        [sys.executable, str(worker)], Times(tmp_path / "times"), lambda job: told.append(job.fraction)
    )
    queue.run(Project(tmp_path / "song"))
    deadline = time.monotonic() + 10
    while 0.3 not in told and time.monotonic() < deadline:
        time.sleep(0.02)
    reached = 0.3 in told  # before closing, which tells the page once more
    queue.close()
    assert reached


@needs_node
def test_the_harmony_track_is_chosen_with_the_run_and_kept(studio, tmp_path, workspace):
    name = add(studio, tmp_path)
    project = Project(workspace / name)
    url = f"/api/songs/{name}/run"
    assert studio.post(url, json={"auto": True, "voicing": "folk"}).status_code == 422
    assert not (project.root / "settings.json").exists()
    studio.post(url, json={"auto": True, "harmony": True, "voicing": "standard"})
    until(studio, name, "finished")
    found = studio.get(f"/api/songs/{name}").json()
    assert found["ready"] and next(s for s in found["stages"] if s["name"] == "harmony")["done"]
    files = sorted(project.exports.glob("*.gp"))
    assert len(files) == 2 and all(export.read_gp(f)["tracks"][-1]["name"] == "Harmony" for f in files)
    gp = studio.get(f"/api/songs/{name}/versions/generated/file").content
    (tmp_path / "editor.gp").write_bytes(gp)
    assert "Harmony" not in [t["name"] for t in export.read_gp(tmp_path / "editor.gp")["tracks"]]

    run(studio, name)  # a run that leaves the options out keeps them, and has nothing to do
    settings = read_json(project.root / "settings.json")
    assert settings["harmony"] is True and settings["voicing"] == "standard"
    assert studio.get(f"/api/songs/{name}").json()["job"]["seconds"] == {}
    studio.post(url, json={"auto": True, "harmony": False})
    until(studio, name, "finished")
    assert "harmony" not in [s["name"] for s in studio.get(f"/api/songs/{name}").json()["stages"]]
