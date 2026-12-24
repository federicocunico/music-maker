"""One answer to what is done, which answers are in force and what runs next, for everyone who asks."""

import json

import pytest
from fastapi.testclient import TestClient

from fakes import RATE, FakeTranscriber, doubtful_song, install
from music_maker import checkpoints, settings, song, stems
from music_maker.audio import write_audio
from music_maker.edits import edit
from music_maker.evaluation import compare, notes, reference
from music_maker.evaluation.runs import parse
from music_maker.models import crnn, registry
from music_maker.pipeline import Decisions
from music_maker.project import Project, import_song
from music_maker.studio.app import create_app
from music_maker.studio.jobs import Job
from test_cli import call
from test_export import needs_node

LEAD, RHYTHM, GUITAR = stems.StemId.LEAD_GUITAR, stems.StemId.RHYTHM_GUITAR, stems.StemId.GUITAR


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path / "workspace"))
    install(monkeypatch.setattr, doubtful_song())
    write_audio(tmp_path / "Tune.wav", doubtful_song().mix, RATE)
    return import_song(tmp_path / "Tune.wav", tmp_path / "workspace")


def process(project: Project):
    """What the studio's worker does."""
    return song.to_run(project).run(auto=settings.load(project).auto)


class Studio:
    """The server, with runs that are over when they have been asked for."""

    def __init__(self, project):
        app = create_app(project.root.parent)
        self.client, self.url = TestClient(app, base_url="http://localhost"), f"/api/songs/{project.name}"
        self.ran: list[str] = []
        app.state.jobs.submit = lambda p: self.ran.extend(process(p).ran) or Job(p)

    def get(self, path=""):
        answer = self.client.get(self.url + path)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def change(self, checkpoint, *commands) -> list[str]:
        """Answer a question and go on, as the page does. Returns what the page said would run again."""
        url = f"{self.url}/questions/{checkpoint}"
        value = self.get(f"/questions/{checkpoint}")["value"]
        body = {"value": value, "commands": commands}
        value = self.client.post(f"{url}/change", json=body).json()["value"]
        said = self.client.post(f"{url}/consequences", json={"value": value}).json()
        assert self.client.put(url, json={"value": value}).status_code == 200
        self.ran.clear()
        assert self.client.post(f"{self.url}/run", json={}).status_code == 200
        return [s["name"] for s in said["stages"] if s["again"]]


@needs_node
@pytest.mark.parametrize(
    "checkpoint, command, options",
    [
        ("lineup", "winds=sax", {"harmony": True}),
        ("rhythm", "shift 1", {"harmony": True, "lead_rhythm": True}),
        ("parts", "remove voice", {"harmony": True}),
    ],
)
def test_a_correction_runs_what_was_said_and_the_song_is_ready_again(project, checkpoint, command, options):
    settings.configure(project, auto=True, **options)
    process(project)
    # Older songs did not remember that nobody was asked.
    file = project.root / "settings.json"
    file.write_text(json.dumps({k: v for k, v in json.loads(file.read_text()).items() if k != "auto"}))
    if checkpoint == "parts":
        named = checkpoints.load(project, "parts").value["parts"][0]["id"]
        command = f"remove {named}"
    studio = Studio(project)
    said = studio.change(checkpoint, command)
    assert "harmony" in said and studio.ran == said
    after = studio.get()
    assert after["ready"] and after["waiting"] is None and after["confirmed"] == [checkpoint]
    assert after["secondsLeft"] == 0


def test_a_run_that_stops_at_a_question_passed_before_says_which(project):
    song.to_run(project).run(auto=True, until="parts")
    outcome = process(project)
    assert outcome.waiting_for == "lineup"
    assert Studio(project).get()["waiting"] == "lineup"


@needs_node
def test_parts_confirmed_for_another_lineup_count_for_nobody(project):
    settings.configure(project, auto=True)
    process(project)
    Decisions(project).set("parts", checkpoints.load(project, "parts").value)
    lineup = checkpoints.load(project, "lineup").value
    Decisions(project).set("lineup", edit("lineup", lineup, "winds=sax", {}))
    outcome = process(project)
    assert outcome.accepted["parts"]["problem"]

    studio = Studio(project)
    found = studio.get()
    assert found["ready"] and found["confirmed"] == ["lineup"]
    assert not studio.get("/questions/parts")["confirmed"]
    assert "not confirmed" in call("status", project.name)
    # The tab's left-out notes and the evaluation follow the parts in use, not those of the old answer.
    tracks = {t["id"] for t in studio.get("/score")["tracks"]}
    assert {c["track"] for c in studio.get("/score")["candidates"]} <= tracks
    assert (
        notes.parts_decision(project)["parts"]
        == checkpoints.load(project, "parts").proposal["value"]["parts"]
    )
    assert "sax" in tracks and "winds" not in tracks


# --- the models of a song ---


def unreachable():
    raise AssertionError("asked for the models")


def test_a_finished_song_needs_no_models(project, monkeypatch):
    settings.configure(project, auto=True)
    song.to_run(project).run(auto=True, until="parts")
    assert settings.load(project).engine == "muscriptor"
    monkeypatch.setattr(registry, "muscriptor_access", unreachable)
    assert next(s for s in Studio(project).get()["stages"] if s["name"] == "parts")["done"]
    assert song.to_run(project).run(auto=True, until="parts").ran == []
    # Out of reach is not a reason to replace notes that are there, also when asked for in the terminal.
    settings.configure(project, mode="quality", fallback=False)
    assert song.to_run(project).run(auto=True, until="parts").ran == []


def test_the_studio_keeps_the_models_chosen_in_the_terminal(project, monkeypatch):
    heard = [{"onset": 1.0, "offset": 1.2, "pitch": 40, "label": "electric_bass"}]
    monkeypatch.setattr(crnn, "notes", lambda kind, audio, rate: heard)
    settings.configure(project, auto=True, fallback=True)
    passes = FakeTranscriber.passes
    song.to_run(project).run(auto=True, until="parts")
    assert Studio(project).client.post(f"/api/songs/{project.name}/run", json={}).status_code == 200
    assert FakeTranscriber.passes == passes and settings.load(project).models == "fallback"


def test_simpler_models_nobody_asked_for_are_left_when_a_song_is_made_anew(project, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "no connection"))
    song.to_run(project)
    assert settings.load(project).models == "fallback"
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))
    settings.configure(project, mode="quality")
    song.to_run(project)
    assert settings.load(project).models == "muscriptor"


def test_choices_that_do_not_exist_are_refused_and_nothing_is_saved(project):
    for wrong in ({"mode": "best"}, {"voicing": "folk"}, {"mode": "fast", "voicing": "folk"}):
        with pytest.raises(settings.SettingsError, match="Unknown"):
            settings.configure(project, **wrong)
    assert settings.load(project) == settings.Settings()


# --- evaluation ---


def state(project):
    files = [p for p in project.root.rglob("*") if p.is_file()]
    return {str(p.relative_to(project.root)): (p.stat().st_mtime_ns, p.stat().st_size) for p in files}


@needs_node
@pytest.mark.parametrize("options", [{"lead_rhythm": True}, {"mode": "fast"}])
def test_evaluating_a_song_leaves_it_alone(project, tmp_path, options):
    settings.configure(project, auto=True, **options)
    process(project)
    tab = project.stage_dir("export") / "song.gp"
    reference.import_tab(project, tab)
    before = state(project)
    rows, _ = compare.evaluate([project], [parse("quality"), parse("lineup")], tmp_path / "runs")
    assert state(project) == before
    assert all(row.measures for row in rows)
    kinds = [p["id"] for p in notes.parts_decision(Project(tmp_path / "runs" / "lineup" / "tune"))["parts"]]
    assert (LEAD in kinds) == ("lead_rhythm" in options)
    assert len(rows) == 2 and rows[0].seconds >= 0


# --- where a part is heard ---


def heard(*ids):
    kinds = {"bass": "bass", "winds": "winds"}
    return stems.heard_on([{"id": i, "kind": kinds.get(i, "guitar")} for i in ids])


def test_lead_and_rhythm_are_heard_apart_only_when_both_play():
    assert heard(LEAD, RHYTHM, "bass", "winds") == {
        LEAD: LEAD,
        RHYTHM: RHYTHM,
        "bass": "bass",
        "winds": "other",
    }
    assert heard(RHYTHM, "bass")[RHYTHM] == GUITAR  # it has all the guitar notes
    assert heard("guitar", "guitar-2") == {"guitar": GUITAR, "guitar-2": GUITAR}
    assert set(heard(LEAD, RHYTHM, "guitar-2").values()) == {GUITAR}  # divided without the split


@needs_node
def test_every_page_is_told_where_the_guitars_are_heard(project):
    settings.configure(project, auto=True, lead_rhythm=True)
    process(project)
    studio = Studio(project)
    for checkpoint in ("lineup", "parts"):
        found = studio.get(f"/questions/{checkpoint}")["heard"]
        assert (found[LEAD], found[RHYTHM]) == (LEAD, RHYTHM)
    assert {t["id"]: t["stem"] for t in studio.get("/score")["tracks"]}["bass"] == "bass"
    value = studio.get("/questions/lineup")["value"]
    url = f"/api/songs/{project.name}/questions/lineup/change"
    left = studio.client.post(url, json={"value": value, "commands": [f"-{LEAD}"]}).json()
    assert left["heard"][RHYTHM] == GUITAR
    for doubt in studio.get("/questions/parts")["proposal"]["uncertain"]:
        for file in doubt.get("listen", []):
            assert (project.root / file).is_file()
