"""The command line with fake stages: no models, no GPU."""

import pytest
from typer.testing import CliRunner

from music_maker import cli, doctor, song
from music_maker.edits import EditError, edit
from music_maker.pipeline import PROPOSAL, Decisions, Stage
from music_maker.project import Project
from music_maker.stages import export, lineup
from music_maker.storage import read_json, write_json
from test_arrange import decision, grid_of

LINEUP = {"parts": [lineup.entry(k) for k in ("guitar", "bass", "piano")]}
DOUBT = {
    "about": "piano",
    "reason": "May be leakage.",
    "options": ["-piano"],
    "listen": ["stages/separate/piano.wav"],
}

project_runs = {}  # which fake stages ran, by song folder


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path))
    made = Project(tmp_path / "tune")
    write_json(
        made.root / "project.json", {"title": "Tune", "audio": "original.mp3", "sha256": "0", "duration": 8.0}
    )
    (made.root / "audio").mkdir()
    made.original.write_bytes(b"song")

    ran = project_runs[made.root] = []

    def propose(ctx):
        ran.append("lineup")
        write_json(ctx.out / PROPOSAL, {"value": LINEUP, "uncertain": [DOUBT]})

    def arrange(ctx):
        ran.append("arrange")
        kinds = [p["kind"] for p in ctx.decisions["lineup"]["parts"]]
        empty = {
            "notes": 0,
            "doubtful": 0,
            "candidates": 0,
            "cross_checked": True,
            "missing": [],
            "unassigned": 0,
            "problems": [],
        }
        write_json(ctx.out / "report.json", {**empty, "kinds": kinds})
        write_json(ctx.out / "score.json", {})

    def finish(ctx):
        for name in export.FILES:
            (ctx.out / name).write_text("result")

    stages = [
        Stage("lineup", propose, checkpoint="lineup", check=lineup.check),
        Stage("arrange", arrange, needs=("lineup",), decisions=("lineup",)),
        Stage("export", finish, needs=("arrange",)),
    ]
    monkeypatch.setattr(song, "STAGES", stages)
    monkeypatch.setattr(song.registry, "muscriptor_access", lambda: (True, "downloaded"))
    fine = doctor.Check("x", "ok", "")
    monkeypatch.setattr(doctor, "check_ffmpeg", lambda: fine)
    monkeypatch.setattr(doctor, "check_node", lambda: fine)
    return made


@pytest.fixture
def ran(project):
    return project_runs[project.root]


@pytest.fixture
def typed(monkeypatch):
    """Simulates a person typing the given lines."""

    def use(*lines):
        answers = iter(lines)
        monkeypatch.setattr(cli, "interactive", lambda: True)
        monkeypatch.setattr(cli.console, "input", lambda prompt: next(answers))

    return use


def call(*args, code=0):
    result = CliRunner().invoke(cli.app, list(args))
    assert result.exit_code == code, result.output
    return result.output


def kinds(project):
    return read_json(project.stage_dir("arrange") / "report.json")["kinds"]


def test_auto_never_asks_and_lists_doubts(project, monkeypatch):
    monkeypatch.setattr(cli.console, "input", lambda prompt: pytest.fail("automatic mode asked"))
    output = call("run", "tune", "--auto")
    assert "every step was reused" in call("run", "tune", "--auto")
    assert "Tab ready" in output and "May be leakage" in output
    assert (project.exports / "Tune.gp").exists() and Decisions(project).all() == {}


def test_guided_change_reaches_the_next_stage(project, typed):
    typed("piano=winds", "")
    call("run", "tune")
    assert kinds(project) == ["guitar", "bass", "winds"]


def test_mistyped_change_can_be_retried(project, typed):
    typed("piano=kazoo", "-piano", "ok")
    assert "Unknown instrument" in call("run", "tune")
    assert kinds(project) == ["guitar", "bass"]


def test_quit_and_return_shows_the_same_checkpoint(project, ran, typed):
    typed("q")
    assert "Stopped" in call("run", "tune")
    assert not project.stage_dir("arrange").exists()
    typed("")
    call("run", "tune")
    assert ran == ["lineup", "arrange"]


def test_without_a_terminal_it_stops_and_explains(project, monkeypatch):
    monkeypatch.setattr(cli, "interactive", lambda: False)
    output = call("run", "tune")
    assert "Waiting for you to confirm the lineup" in output and "decide tune lineup" in output
    call("decide", "tune", "lineup", "ok")
    assert "Tab ready" in call("run", "tune")


def test_decide_after_export_reruns_only_what_depends_on_it(project, ran):
    call("run", "tune", "--auto")
    call("decide", "tune", "lineup", "piano=winds")
    call("run", "tune", "--auto")
    assert ran == ["lineup", "arrange", "arrange"] and kinds(project)[-1] == "winds"
    call("decide", "tune", "lineup", "--reset")
    call("run", "tune", "--auto")
    assert kinds(project)[-1] == "piano"


def test_decide_refuses_nonsense(project):
    assert "no lineup proposal yet" in call("decide", "tune", "lineup", "ok", code=1)
    call("run", "tune", "--auto")
    assert "not in the lineup" in call("decide", "tune", "lineup", "tuba=sax", code=1)
    assert "Unknown checkpoint" in call("decide", "tune", "melody", code=1)


def test_status(project):
    call("run", "tune", "--auto")
    assert "proposal not confirmed" in call("status", "tune")
    assert "3/3" in call("status")


def test_export_always_includes_a_tab_without_audio(project):
    assert "no tab yet" in call("export", "tune", code=1)
    call("run", "tune", "--auto")
    names = {"Tune.gp", "Tune (no audio).gp", "Tune.mid"}
    assert {p.name for p in project.exports.glob("Tune*")} == names
    (project.exports / "Tune (no audio).gp").unlink()
    call("export", "tune")
    assert {p.name for p in project.exports.glob("Tune*")} == names


def test_clean_keeps_songs_choices_and_exports(project):
    call("run", "tune", "--auto")
    call("decide", "tune", "lineup", "ok")
    assert "--yes" in call("clean", code=1)
    call("clean", "--yes")
    assert not (project.root / "stages").exists()
    assert project.original.exists() and (project.exports / "Tune.gp").exists() and Decisions(project).all()


def test_missing_song_and_bad_mode(project):
    assert "not found" in call("run", "nothing here.mp3", code=1)
    assert "Unknown mode" in call("run", "tune", "--mode", "best", code=1)


# --- edit commands -------------------------------------------------------------

RHYTHM = {"tempo": "constant", "bpm": 120, "beats_per_bar": 4, "first_downbeat": 1.0}


@pytest.mark.parametrize(
    "command, expected",
    [
        ("half", {"bpm": 60}),
        ("double", {"bpm": 240}),
        ("bpm 121,5", {"bpm": 121.5}),
        ("meter 3", {"beats_per_bar": 3}),
        ("shift 1", {"first_downbeat": 1.5}),
        ("shift -1", {"first_downbeat": 0.5}),
        ("first 2.35", {"first_downbeat": 2.35}),
    ],
)
def test_rhythm_commands(command, expected):
    assert edit("rhythm", RHYTHM, command, {}) == {**RHYTHM, **expected}


def test_part_commands():
    question = {
        "about": "instrument",
        "bars": [2, 3],
        "from": 2.0,
        "to": 6.0,
        "options": ["guitar", "winds"],
    }
    proposal = {"uncertain": [question]}

    def ops(command):
        return edit("parts", decision(), command, proposal, grid_of())["operations"]

    moved = {"op": "reassign", "part": "guitar", "to": "winds", "start": 2.0, "end": 6.0}
    assert ops("move guitar winds 2-3") == [moved]
    assert ops("answer 1 winds") == [{**moved, "doubtful": True}]
    assert ops("answer 1 guitar") == [{**moved, "part": "winds", "to": "guitar", "doubtful": True}]
    assert ops("merge winds guitar") == [{"op": "merge", "part": "winds", "to": "guitar"}]
    assert ops("swap guitar winds 2-3") == [{**moved, "op": "swap"}]
    assert ops("copy guitar winds 2-3") == [{**moved, "op": "copy"}]
    assert (
        edit("parts", decision(), "rename winds Horn section", proposal)["parts"][4]["name"] == "Horn section"
    )
    assert edit("parts", decision(), "tuning bass 23,28,33,38", proposal)["parts"][1]["tuning"] == [
        23,
        28,
        33,
        38,
    ]


@pytest.mark.parametrize(
    "command",
    [
        "move guitar winds 3-99",
        "move guitar drums 1",
        "swap guitar guitar 1",
        "copy guitar drums 1",
        "answer 5 winds",
        "tuning drums x",
        "tuning bass nope",
        "rename",
        "dance",
    ],
)
def test_bad_part_commands(command):
    with pytest.raises(EditError):
        edit("parts", decision(), command, {"uncertain": []}, grid_of())


def test_run_goes_back_to_the_most_accurate_mode(project):
    from music_maker.settings import load

    call("run", "tune", "--auto", "--mode", "fast")
    assert load(project).mode == "fast"
    call("run", "tune", "--auto")
    assert load(project).mode == "quality"


@pytest.mark.parametrize(
    "options, mode, engine, offered",
    [
        ((), "quality", "muscriptor", ("--mode fast", "--lighter", "--fallback")),
        (("--mode", "fast"), "fast", "muscriptor", ("--lighter", "--fallback")),
        (("--lighter",), "quality", "muscriptor-medium", ("--mode fast", "--fallback")),
        (("--fallback",), "quality", "fallback", ()),
    ],
)
def test_the_cpu_is_announced_and_changes_nothing_else(project, monkeypatch, options, mode, engine, offered):
    from music_maker import pipeline
    from music_maker.models import registry

    monkeypatch.setattr(cli, "_announced", set())
    used = []
    run = pipeline.Pipeline.run
    monkeypatch.setattr(
        pipeline.Pipeline, "run", lambda self, **o: (used.append(dict(self.settings)), run(self, **o))[1]
    )
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))
    monkeypatch.setattr(registry, "check_medium", lambda: None)
    monkeypatch.setattr(registry, "device", lambda: "cpu")
    out = " ".join(call("run", "tune", "--auto", *options).split())
    assert out.index("runs on the CPU and will take") < out.index("Tab ready")
    for quicker in ("--mode fast", "--lighter", "--fallback"):
        assert (quicker in out) == (quicker in offered)
    assert used == [{"mode": mode, "engine": engine}]
    # Nothing is left to calculate, so there is nothing to warn about.
    assert "runs on the CPU" not in call("run", "tune", "--auto", *options)


def test_the_lighter_and_the_simpler_models_are_not_both(project):
    assert "not both" in call("run", "tune", "--auto", "--lighter", "--fallback", code=1)


@pytest.mark.parametrize("problem", ["access", "memory", "unknown"])
def test_what_stops_a_run_is_said_in_words(project, monkeypatch, problem):
    from music_maker.models import registry
    from music_maker.pipeline import Pipeline

    def stop(*args, **kwargs):
        raise {
            "access": registry.NoAccess("Accept its terms at PAGE."),
            "memory": RuntimeError("MPS backend out of memory (MPS allocated: 5 GB)"),
            "unknown": ZeroDivisionError("a mistake of ours"),
        }[problem]

    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))
    monkeypatch.setattr(Pipeline, "run", stop)
    if problem == "unknown":
        result = CliRunner().invoke(cli.app, ["run", "tune", "--auto"])
        assert isinstance(result.exception, ZeroDivisionError)  # with all its lines, to find the mistake
        return
    monkeypatch.setattr(cli, "_announced", {("tune", "cost")})  # it names the lighter model too
    out = " ".join(call("run", "tune", "--auto", code=1).split())
    assert ("PAGE" if problem == "access" else "Close games") in out
    assert ("--lighter" in out) == (problem == "memory")
    monkeypatch.setattr(registry, "check_medium", lambda: None)
    assert "--lighter" not in call("run", "tune", "--auto", "--lighter", code=1)


# --- the harmony track ---------------------------------------------------------


@pytest.fixture
def chords(project, monkeypatch):
    """A stand-in for the harmony stage, that notes the shapes it was asked for."""
    asked = []

    def add_track(ctx):
        asked.append(ctx.settings["voicing"])
        for name in ("song.gp", "song-no-audio.gp"):
            (ctx.out / name).write_text("with chords")

    monkeypatch.setattr(
        song, "HARMONY", Stage("harmony", add_track, needs=("export",), settings=("voicing",))
    )
    return asked


def published(project):
    return sorted(p.read_text() for p in project.exports.glob("*.gp"))


def test_run_adds_the_harmony_track_only_when_asked(project, chords):
    from music_maker.settings import load

    call("run", "tune", "--auto")
    assert chords == [] and not load(project).harmony
    assert published(project) == ["result", "result"]
    call("run", "tune", "--auto", "--harmony")
    assert chords == ["jazz"] and published(project) == ["with chords", "with chords"]
    call("run", "tune", "--auto", "--voicing", "standard")
    assert chords == ["jazz", "standard"]
    output = call("run", "tune", "--auto")  # a later run without the options keeps them
    assert chords == ["jazz", "standard"] and "every step was reused" in output
    assert load(project).harmony and load(project).voicing == "standard"
    call("run", "tune", "--auto", "--no-harmony")
    assert published(project) == ["result", "result"]


def test_run_refuses_unknown_shapes(project, chords):
    assert "Unknown chord shapes 'folk'" in call("run", "tune", "--auto", "--voicing", "folk", code=1)
    assert chords == [] and not project.stage_dir("arrange").exists()


def test_harmony_command_writes_beside_the_original_and_replaces_its_own_track(tmp_path):
    from music_maker import harmony
    from test_harmony import CM, G7, make_gp, whole

    gp = make_gp(tmp_path / "song.gp", [whole(CM, "C"), whole(G7, "G")])
    original = gp.read_bytes()
    output = call("harmony", str(gp))
    made = tmp_path / "song (harmony).gp"
    assert "Key: " in output and "Written:" in output and gp.read_bytes() == original
    assert [t.name for t in harmony.read_gp(made).tracks] == ["Guitar", "Bass", "Harmony"]

    call("harmony", str(made), "--replace", "--voicing", "standard")
    assert [t.name for t in harmony.read_gp(made).tracks] == ["Guitar", "Bass", "Harmony"]
    call("harmony", str(gp), "--output", str(tmp_path / "other.gp"))
    assert (tmp_path / "other.gp").exists()
    assert "not both" in call("harmony", str(gp), "--replace", "--output", "x.gp", code=1)


def test_harmony_command_uses_a_song_and_refuses_other_files(project, tmp_path):
    from test_harmony import CM, G7, make_gp, whole

    gp = make_gp(tmp_path / "song.gp", [whole(CM, "C"), whole(G7, "G")])
    assert "Written:" in call("harmony", str(gp), "--song", "tune")  # a song without stems: the notes alone
    old = tmp_path / "old.gp5"
    old.write_bytes(b"\x18FICHIER GUITAR PRO v5.00" + bytes(100))
    output = call("harmony", str(old), code=1)
    assert "Nothing was written" in output and "not a Guitar Pro 7 or 8 file" in output
    assert not (tmp_path / "old (harmony).gp").exists()
    assert "Unknown chord shapes" in call("harmony", str(gp), "--voicing", "folk", code=1)
