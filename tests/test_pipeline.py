import pytest

from music_maker.pipeline import PROPOSAL, Decisions, Pipeline, Stage
from music_maker.project import Project
from music_maker.storage import read_json, write_json


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "song"
    root.mkdir()
    write_json(root / "project.json", {"title": "song", "audio": "a.wav", "sha256": "abc", "duration": 10})
    return Project(root)


class Fake:
    """separate -> rhythm [checkpoint] -> notes, arrange (notes + rhythm decision)"""

    def __init__(self):
        self.calls = []
        self.fail = False

    def stages(self, check=None):
        def step(name):
            def run(ctx):
                self.calls.append(name)
                (ctx.out / "partial.txt").write_text("x")
                if name == "notes" and self.fail:
                    raise KeyboardInterrupt
                if name == "rhythm":
                    write_json(ctx.out / PROPOSAL, {"value": {"bpm": 120}, "uncertain": ["intro"]})
                if name == "arrange":
                    write_json(ctx.out / "bpm.json", ctx.decisions["rhythm"])

            return run

        return [
            Stage("separate", step("separate")),
            Stage("rhythm", step("rhythm"), needs=("separate",), checkpoint="rhythm", check=check),
            Stage("notes", step("notes"), needs=("separate",), settings=("mode",)),
            Stage("arrange", step("arrange"), needs=("notes",), decisions=("rhythm",)),
        ]


def make(project, fake, mode="quality", **kw):
    return Pipeline(project, fake.stages(**kw), {"mode": mode})


def test_second_run_does_no_work(project):
    fake = Fake()
    make(project, fake).run(auto=True)
    fake.calls.clear()
    outcome = make(project, fake).run(auto=True)
    assert fake.calls == [] and outcome.ran == [] and len(outcome.reused) == 4


@pytest.mark.parametrize("error", [FileNotFoundError, PermissionError])
def test_a_stage_replaced_while_it_is_looked_at_counts_as_not_done(project, monkeypatch, error):
    fake = Fake()
    make(project, fake).run(auto=True)

    def vanished(path):
        if path.name == "manifest.json":
            raise error(path)
        return read_json(path)

    monkeypatch.setattr("music_maker.pipeline.read_json", vanished)
    pipeline = make(project, fake)
    assert not any(pipeline._is_complete(stage, "any") for stage in pipeline.stages)


def test_guided_waits_then_continues_after_confirmation(project):
    fake = Fake()
    outcome = make(project, fake).run()
    assert outcome.waiting_for == "rhythm" and outcome.proposal["value"] == {"bpm": 120}
    assert fake.calls == ["separate", "rhythm"]
    assert make(project, fake).run().waiting_for == "rhythm"  # leaving and coming back
    Decisions(project).set("rhythm", {"bpm": 120})
    assert make(project, fake).run().waiting_for is None
    assert fake.calls == ["separate", "rhythm", "notes", "arrange"]


def test_changed_decision_reruns_only_dependents(project):
    fake = Fake()
    make(project, fake).run(auto=True)
    fake.calls.clear()
    Decisions(project).set("rhythm", {"bpm": 90})
    make(project, fake).run()
    assert fake.calls == ["arrange"]
    assert read_json(project.stage_dir("arrange") / "bpm.json") == {"bpm": 90}


def test_confirming_the_accepted_proposal_changes_nothing(project):
    fake = Fake()
    make(project, fake).run(auto=True)
    fake.calls.clear()
    Decisions(project).set("rhythm", {"bpm": 120})
    make(project, fake).run()
    assert fake.calls == []


def test_changed_setting_reruns_dependents(project):
    fake = Fake()
    make(project, fake).run(auto=True)
    fake.calls.clear()
    make(project, fake, mode="fast").run(auto=True)
    assert fake.calls == ["notes", "arrange"]


def test_interrupted_stage_is_redone(project):
    fake = Fake()
    fake.fail = True
    with pytest.raises(KeyboardInterrupt):
        make(project, fake).run(auto=True)
    assert not project.stage_dir("notes").exists()
    fake.fail = False
    fake.calls.clear()
    make(project, fake).run(auto=True)
    assert fake.calls == ["notes", "arrange"]


def test_auto_never_stores_answers_and_reports_them(project):
    outcome = make(project, Fake()).run(auto=True)
    assert outcome.waiting_for is None
    assert outcome.accepted["rhythm"]["uncertain"] == ["intro"]
    assert Decisions(project).all() == {}


def test_reset_asks_again(project):
    Decisions(project).set("rhythm", {"bpm": 90})
    fake = Fake()
    assert make(project, fake).run().waiting_for is None
    assert Decisions(project).reset("rhythm") and not Decisions(project).reset("rhythm")
    assert make(project, fake).run().waiting_for == "rhythm"


def test_decision_that_no_longer_fits_is_asked_again(project):
    Decisions(project).set("rhythm", {"bpm": -1})
    outcome = make(
        project, Fake(), check=lambda value, proposal: "tempo must be positive" if value["bpm"] <= 0 else None
    ).run()
    assert outcome.waiting_for == "rhythm" and outcome.problem == "tempo must be positive"


def test_status_does_not_run_anything(project):
    fake = Fake()
    assert [s for _, s in make(project, fake).status()] == ["pending"] * 4
    make(project, fake).run()
    assert dict(make(project, fake).status())["rhythm"] == "done, proposal not confirmed"
    assert fake.calls == ["separate", "rhythm"]
