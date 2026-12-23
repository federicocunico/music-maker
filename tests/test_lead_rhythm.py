"""Lead and rhythm guitar apart: the optional split, and that songs without it are as before."""

from types import SimpleNamespace

import numpy as np
import pytest
import torch

from fakes import RATE, doubtful_song, install, tones
from music_maker import song
from music_maker.audio import write_audio
from music_maker.models import lead_rhythm as model
from music_maker.models.registry import ModelRefused
from music_maker.pipeline import Decisions
from music_maker.project import import_song
from music_maker.stages import lead_rhythm, lineup, parts
from music_maker.stages.lead_rhythm import LEAD, RHYTHM
from music_maker.storage import read_json


class Half(torch.nn.Module):
    """A stand-in for the network: half of what it hears is lead."""

    def forward(self, audio):
        return audio[:, None] * 0.5


def test_chunks_are_blended_back_into_the_whole_song():
    audio = np.random.default_rng(0).normal(0, 0.1, (10_000, 2)).astype(np.float32)
    seen = []
    lead = model.overlap_add(audio, Half(), 4096, seen.append)
    np.testing.assert_allclose(lead, audio * 0.5, atol=1e-4)
    assert seen == sorted(seen) and seen[-1] == 1


def test_a_changed_model_file_is_refused(tmp_path, monkeypatch):
    (tmp_path / "weights").write_bytes(b"not the model")
    monkeypatch.setattr(model, "hub_file", lambda repo, name, revision: tmp_path / "weights")
    with pytest.raises(ModelRefused, match="SHA-256"):
        model.fetch(model.WEIGHTS)


def test_a_lead_counts_only_when_both_guitars_carry_the_track():
    guitar = np.full((RATE * 20, 2), 0.2, np.float32)
    assert lead_rhythm.seconds_carrying(guitar * 0.8, guitar, RATE) == 20
    assert lead_rhythm.seconds_carrying(guitar * 0.05, guitar, RATE) == 0  # leakage, 26 dB down


STEMS = {
    s: {"active": s in ("guitar", "bass"), "seconds": 0} for s in ("guitar", "bass", "drums", "lead_vocals")
}
STEMS |= {s: {"active": False, "seconds": 0} for s in ("other", "piano", "backing_vocals")}


def guitars(split):
    return [p["name"] for p in lineup.propose(STEMS, 0.0, split)["value"]["parts"] if p["kind"] == "guitar"]


def test_two_guitar_parts_only_when_a_lead_is_heard():
    heard = {"heard": {LEAD: 30.0, RHYTHM: 100.0}}
    assert guitars({**heard, "two_parts": True}) == ["Lead guitar", "Rhythm guitar"]
    assert guitars({**heard, "two_parts": False}) == ["Guitar"]
    assert guitars(None) == ["Guitar"]


def test_without_the_split_the_stages_are_those_songs_were_made_with():
    assert song.stages_of(False) is song.STAGES
    assert "lead_rhythm" not in [s.name for s in song.STAGES]
    with_it = {s.name: s for s in song.stages_of(True)}
    assert with_it["lineup"].needs == ("separate", "lead_rhythm")


@pytest.fixture
def project(tmp_path, monkeypatch):
    tune = doubtful_song()
    install(monkeypatch.setattr, tune)
    write_audio(tmp_path / "Tune.wav", tune.mix, RATE)
    monkeypatch.setattr(model, "split", lambda audio, rate, report=None: (audio * 0.7, audio * 0.6))
    return import_song(tmp_path / "Tune.wav", tmp_path / "workspace")


def test_a_song_with_the_split_gets_both_parts_and_loses_no_note(project):
    song.set_lead_rhythm(project, True)
    outcome = song.make_pipeline(project).run(auto=True, until="parts")
    assert "lead_rhythm" in outcome.ran
    parts = read_json(project.stage_dir("lineup") / "proposal.json")["value"]["parts"]
    assert {LEAD, RHYTHM} <= {p["id"] for p in parts}
    owner = read_json(project.stage_dir("parts") / "assignment.json")["owner"]
    # The stand-in's lead is the louder track everywhere, so it takes the guitar notes.
    assert LEAD in owner and RHYTHM not in owner


def test_changing_the_choice_asks_the_lineup_again(project):
    song.make_pipeline(project).run(auto=True, until="parts")
    Decisions(project).set("lineup", read_json(project.stage_dir("lineup") / "proposal.json")["value"])
    Decisions(project).set("rhythm", {"kept": True})
    saved = project.root / "edits" / "1.gp"  # where the studio keeps saved versions
    saved.parent.mkdir()
    saved.write_bytes(b"PK")
    song.set_lead_rhythm(project, False)  # no change, nothing forgotten
    assert "lineup" in Decisions(project).all()
    song.set_lead_rhythm(project, True)
    assert set(Decisions(project).all()) == {"rhythm"}
    assert saved.read_bytes() == b"PK"
    assert song.make_pipeline(project, mode="fast").settings["lead_rhythm"] is True  # kept by a later run


def test_a_song_made_before_is_reused_whole(project):
    first = song.make_pipeline(project).run(auto=True, until="parts")
    again = song.make_pipeline(project).run(auto=True, until="parts")
    assert again.ran == [] and again.reused == first.ran
    assert "lead_rhythm" not in first.ran
    assert not project.stage_dir("lead_rhythm").exists()
    assert "lead_rhythm" not in song.make_pipeline(project).settings


def test_each_note_goes_to_the_track_that_plays_it(tmp_path):
    # A low rhythm note every second and a high solo note half a second later.
    low, high = [(i, 52) for i in range(4)], [(i + 0.5, 76) for i in range(4)]
    write_audio(tmp_path / f"{LEAD}.wav", tones(high, 5), RATE)
    write_audio(tmp_path / f"{RHYTHM}.wav", tones(low, 5), RATE)
    notes = [{"onset": float(t), "pitch": p} for t, p in low + high]
    owner, margins, seconds = [RHYTHM] * 4 + [RHYTHM] * 3 + ["bass"], np.zeros(8), [None] * 8
    parts.divide_lead_rhythm(SimpleNamespace(stage=lambda name: tmp_path), notes, owner, margins, seconds)
    assert owner == [RHYTHM] * 4 + [LEAD] * 3 + ["bass"]  # other instruments are left alone
    assert margins[:7].min() > 0.9


def test_removing_the_lead_keeps_every_note_in_one_part(project):
    song.set_lead_rhythm(project, True)
    song.make_pipeline(project).run(auto=True, until="parts")
    before = read_json(project.stage_dir("parts") / "assignment.json")["owner"]
    lineup_value = read_json(project.stage_dir("lineup") / "proposal.json")["value"]
    kept = [p for p in lineup_value["parts"] if p["id"] != LEAD]
    Decisions(project).set("lineup", {"parts": kept})
    song.make_pipeline(project).run(auto=True, until="parts")
    after = read_json(project.stage_dir("parts") / "assignment.json")["owner"]
    assert LEAD not in after
    assert after.count(RHYTHM) == before.count(LEAD) + before.count(RHYTHM)
