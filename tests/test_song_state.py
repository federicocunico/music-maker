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
from music_maker.studio import worker
from music_maker.studio.app import create_app
from music_maker.studio.queue import Job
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
    return song.to_run(project).run(auto=bool(settings.load(project).auto))


def as_before(project: Project, *forget) -> None:
    """A song as older versions left it, without some of its settings."""
    file = project.root / "settings.json"
    file.write_text(json.dumps({k: v for k, v in json.loads(file.read_text()).items() if k not in forget}))


class Studio:
    """The server, with runs that are over when they have been asked for."""

    def __init__(self, project):
        app = create_app(project.root.parent)
        self.client, self.url = TestClient(app, base_url="http://localhost"), f"/api/songs/{project.name}"
        self.ran: list[str] = []
        app.state.queue.run = lambda p, owner: self.ran.extend(process(p).ran) or Job(p)

    def get(self, path=""):
        answer = self.client.get(self.url + path)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def change(self, checkpoint, *commands, go_on=True) -> list[str]:
        """Answer a question and go on, as the page does. Returns what the page said would run again."""
        url = f"{self.url}/questions/{checkpoint}"
        value = self.get(f"/questions/{checkpoint}")["value"]
        body = {"value": value, "commands": commands}
        value = self.client.post(f"{url}/change", json=body).json()["value"]
        said = self.client.post(f"{url}/consequences", json={"value": value}).json()
        after = self.client.put(url, json={"value": value})
        assert after.status_code == 200 and after.json()["secondsLeft"] == said["seconds"]
        if not go_on:
            return [s["name"] for s in said["stages"] if s["again"]]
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
    as_before(project, "auto")
    if checkpoint == "parts":
        named = checkpoints.load(project, "parts").value["parts"][0]["id"]
        command = f"remove {named}"
    studio = Studio(project)
    said = studio.change(checkpoint, command)
    assert "harmony" in said and studio.ran == said
    after = studio.get()
    assert after["ready"] and after["waiting"] is None and after["confirmed"] == [checkpoint]
    assert after["secondsLeft"] == 0


@needs_node
def test_answers_saved_one_after_the_other_run_as_said(project):
    settings.configure(project, auto=True)
    process(project)
    studio = Studio(project)
    studio.change("rhythm", "shift 1", go_on=False)
    said = studio.change("lineup", "winds=sax")
    assert "grid" in said and "notes_lineup" in said and studio.ran == said


@needs_node
def test_ask_me_is_kept_on_a_song_made_without_asking(project):
    settings.configure(project, auto=True)
    process(project)
    studio, url = Studio(project), f"/api/songs/{project.name}"
    assert studio.client.post(f"{url}/run", json={"auto": False}).status_code == 200
    for question in ("lineup", "rhythm", "parts"):
        found = studio.get()
        assert found["waiting"] == question and not found["auto"]
        value = studio.get(f"/questions/{question}")["value"]
        studio.client.put(f"{url}/questions/{question}", json={"value": value})
        studio.client.post(f"{url}/run", json={})
    found = studio.get()
    assert found["ready"] and found["waiting"] is None and len(found["confirmed"]) == 3


@needs_node
def test_a_correction_in_the_terminal_goes_on_without_asking_too(project):
    settings.configure(project, auto=True)
    process(project)
    as_before(project, "auto")
    said = call("decide", project.name, "rhythm", "shift 1")
    assert f"run {project.name} --auto" in said
    assert Studio(project).get()["waiting"] is None


def test_a_run_that_stops_at_a_question_passed_before_says_which(project):
    song.to_run(project).run(auto=True, until="parts")
    outcome = process(project)
    assert outcome.waiting_for == "lineup"
    assert Studio(project).get()["waiting"] == "lineup"


@needs_node
def test_parts_confirmed_for_another_lineup_count_for_nobody(project):
    settings.configure(project, auto=True)
    process(project)
    everything = checkpoints.load(project, "parts").value
    gone = {"op": "remove", "part": "guitar"}
    Decisions(project).set("parts", {**everything, "operations": [gone]})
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
    shown = studio.get("/score")
    tracks = {t["id"] for t in shown["tracks"]}
    assert "guitar" in tracks and any(c["track"] == "guitar" for c in shown["candidates"])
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


@pytest.fixture
def simple(monkeypatch):
    """Stand-ins for the simpler models."""
    heard = [{"onset": 1.0, "offset": 1.2, "pitch": 40, "label": "electric_bass"}]
    monkeypatch.setattr(crnn, "notes", lambda kind, audio, rate: heard)


@needs_node
def test_the_studio_keeps_the_models_chosen_in_the_terminal(project, simple):
    settings.configure(project, auto=True, fallback=True)
    passes, sent = FakeTranscriber.passes, []
    worker.run(project.root, lambda kind, **data: sent.append(kind))
    assert sent[-1] == "finished"
    assert FakeTranscriber.passes == passes and settings.load(project).models == "fallback"


@needs_node
@pytest.mark.parametrize("models, later", [("muscriptor", False), ("fallback", True)])
def test_a_correction_keeps_the_models_whatever_is_within_reach(project, simple, monkeypatch, models, later):
    """Out of reach later, or within reach only later."""
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (not later, ""))
    settings.configure(project, auto=True)
    process(project)
    mix = (project.stage_dir("notes_mix") / "notes.json").read_bytes()
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (later, ""))
    studio = Studio(project)
    said = studio.change("lineup", "winds=sax")
    assert studio.ran == said and "notes_mix" not in said and settings.load(project).models == models
    assert (project.stage_dir("notes_mix") / "notes.json").read_bytes() == mix


@needs_node
def test_songs_from_before_the_models_were_remembered_are_still_ready(project, simple, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "left out at the first start"))
    settings.configure(project, auto=True)
    process(project)
    as_before(project, "engine", "auto")
    monkeypatch.setattr(registry, "muscriptor_access", unreachable)
    found = Studio(project).get()
    assert found["ready"] and found["waiting"] is None and found["secondsLeft"] == 0
    assert settings.load(project).models == "fallback"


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


@needs_node
def test_every_configuration_is_held_against_the_same_models(project, simple, tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "no connection"))
    settings.configure(project, auto=True)
    process(project)
    reference.import_tab(project, project.stage_dir("export") / "song.gp")
    monkeypatch.setattr(registry, "muscriptor_access", unreachable)
    compare.evaluate([project], [parse("quality"), parse("fast")], tmp_path / "runs")
    assert settings.load(Project(tmp_path / "runs" / "fast" / "tune")).models == "fallback"


@needs_node
def test_a_second_evaluation_transcribes_nothing_again(project, tmp_path):
    settings.configure(project, auto=True, mode="fast")
    process(project)
    reference.import_tab(project, project.stage_dir("export") / "song.gp")
    compare.evaluate([project], [parse("quality")], tmp_path / "runs")
    passes = FakeTranscriber.passes
    reference.import_tab(project, project.stage_dir("export") / "song.gp")  # one more reference
    [row], _ = compare.evaluate([project], [parse("quality")], tmp_path / "runs")
    assert FakeTranscriber.passes == passes and row.measures
    copy = tmp_path / "runs" / "quality" / "tune"
    assert len(reference.references(Project(copy))) == 2
    # Another answer makes it another song.
    lineup = checkpoints.load(project, "lineup").value
    Decisions(project).set("lineup", edit("lineup", lineup, "winds=sax", {}))
    compare.evaluate([project], [parse("quality")], tmp_path / "runs")
    assert FakeTranscriber.passes > passes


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


def test_a_guitar_left_out_changes_nothing_for_the_other_and_one_merged_into_it_does():
    parts = [{"id": i, "kind": "guitar"} for i in (LEAD, RHYTHM)]
    assert stems.heard_on(parts, [{"op": "remove", "part": LEAD}])[RHYTHM] == RHYTHM
    assert stems.heard_on(parts, [{"op": "merge", "part": LEAD, "to": RHYTHM}])[RHYTHM] == GUITAR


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
            assert file != stems.recording(GUITAR)  # each guitar has its own
    studio.change("parts", f"remove {LEAD}")
    [rhythm] = [t for t in studio.get("/score")["tracks"] if t["kind"] == "guitar"]
    assert (rhythm["id"], rhythm["stem"]) == (RHYTHM, RHYTHM)


# --- the lighter model ---------------------------------------------------------


@pytest.fixture
def lighter(monkeypatch):
    """The lighter model is on this computer. Lists the sizes loaded from here on."""
    monkeypatch.setattr(registry, "check_medium", lambda: None)
    monkeypatch.setattr(FakeTranscriber, "engines", [])
    return FakeTranscriber.engines


def test_the_lighter_model_makes_every_pass_of_the_large_one(project, lighter):
    settings.configure(project, auto=True, lighter=True)
    ran = song.to_run(project).run(auto=True, until="consensus").ran
    assert {"notes_mix", "notes_lineup", "notes_shifted", "notes_stems"} <= set(ran)
    assert set(lighter) == {"muscriptor-medium"} and settings.load(project).models == "muscriptor-medium"


def test_changing_size_repeats_the_transcription_and_not_the_separation(project, lighter):
    settings.configure(project, auto=True)
    song.to_run(project).run(auto=True, until="consensus")
    settings.configure(project, lighter=True)
    ran = song.to_run(project).run(auto=True, until="consensus").ran
    assert "notes_mix" in ran and "separate" not in ran
    settings.configure(project, lighter=False)
    assert settings.load(project).models == "muscriptor"


@needs_node
def test_a_correction_keeps_the_lighter_model(project, lighter):
    settings.configure(project, auto=True, lighter=True)
    process(project)
    lighter.clear()
    Studio(project).change("rhythm", "shift 1")
    assert set(lighter) <= {"muscriptor-medium"} and settings.load(project).lighter


def test_without_the_lighter_model_nothing_runs_and_nothing_takes_its_place(project, monkeypatch):
    def refuse():
        raise registry.NoAccess("Accept its terms.")

    monkeypatch.setattr(registry, "check_medium", refuse)
    settings.configure(project, auto=True, lighter=True)
    with pytest.raises(registry.NoAccess):
        song.to_run(project)
    assert not any(step.done for step in song.make_pipeline(project).steps())
    assert settings.load(project).models == "muscriptor-medium"


def test_the_lighter_and_the_simpler_models_exclude_each_other(project):
    with pytest.raises(settings.SettingsError, match="not both"):
        settings.configure(project, lighter=True, fallback=True)
    settings.configure(project, fallback=True)
    assert settings.configure(project, lighter=True).models == "muscriptor-medium"
    chosen = settings.configure(project, fallback=True)
    assert chosen.models == "fallback" and not chosen.lighter


@needs_node
def test_the_page_chooses_the_lighter_model_and_shows_which_is_in_use(project, lighter):
    studio = Studio(project)
    assert studio.get()["model"] == "muscriptor"
    assert studio.client.post(f"{studio.url}/run", json={"auto": True, "lighter": True}).status_code == 200
    assert studio.get()["model"] == "muscriptor-medium" and set(lighter) == {"muscriptor-medium"}


@needs_node
def test_on_a_mac_the_cost_and_the_model_that_suits_it_are_said_first(project, lighter, monkeypatch):
    from music_maker import cli, doctor

    monkeypatch.setattr(cli, "_announced", set())
    monkeypatch.setattr(registry, "device", lambda: "mps")
    monkeypatch.setattr(registry, "lent_memory", lambda: int(5.33 * 2**30))
    monkeypatch.setattr(doctor, "memory_gb", lambda: 8.0)
    out = " ".join(call("run", "tune", "--auto", "--lighter").split())
    assert out.index("on the graphics of this Mac and will take") < out.index("Tab ready")
    assert out.index("MuScriptor large is suggested") < out.index("Tab ready")
    assert "This run uses MuScriptor medium" in out and "CPU" not in out
    # What was heard is kept, so there is nothing to suggest.
    monkeypatch.setattr(cli, "_announced", set())
    assert "suggested" not in call("run", "tune", "--auto", "--lighter")
