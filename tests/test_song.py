"""The real stages from audio to export, with the neural models replaced."""

import pytest

from fakes import BASS, BEAT, GUITAR, RATE, FakeTranscriber, install, plain_song
from music_maker import settings, song
from music_maker.audio import write_audio
from music_maker.models import crnn, registry
from music_maker.pipeline import Decisions
from music_maker.project import import_song
from music_maker.stages import export
from music_maker.storage import read_json
from test_export import needs_node


@pytest.fixture
def project(tmp_path, monkeypatch):
    install(monkeypatch.setattr, plain_song())
    monkeypatch.setattr(FakeTranscriber, "passes", 0)
    write_audio(tmp_path / "Tune.wav", plain_song().mix, RATE)
    return import_song(tmp_path / "Tune.wav", tmp_path / "workspace")


def track(project, name):
    score = read_json(project.stage_dir("arrange") / "score.json")
    return [
        (bar * 4 + beat["start"] / 12, note.get("pitch", note.get("percussion")))
        for bar, beats in enumerate(next(t for t in score["tracks"] if t["id"] == name)["bars"])
        for beat in beats
        for note in beat["notes"]
        if not note["tie"]
    ]


def report(project):
    return read_json(project.stage_dir("arrange") / "report.json")


@needs_node
def test_audio_becomes_the_expected_tab(project):
    outcome = song.make_pipeline(project).run(auto=True)
    assert outcome.waiting_for is None and len(outcome.ran) == len(song.STAGES)
    assert track(project, "bass") == [(t / BEAT, p) for t, p in BASS]
    assert track(project, "guitar") == [(t / BEAT, p) for t, p in GUITAR]
    assert track(project, "drums") == [(float(i), 36) for i in range(32)]
    assert (
        report(project)["cross_checked"] and FakeTranscriber.passes == 5
    )  # three over the mix, two stem groups
    with_audio, without_audio, midi = export.publish(project)
    assert export.read_gp(with_audio)["audio_bytes"] and not export.read_gp(without_audio)["audio_bytes"]
    assert midi.suffix == ".mid"

    again = song.make_pipeline(project).run(auto=True)
    assert again.ran == [] and FakeTranscriber.passes == 5


@needs_node
def test_later_choices_do_not_repeat_the_heavy_work(project):
    song.make_pipeline(project).run(auto=True)
    parts = read_json(project.stage_dir("parts") / "proposal.json")["value"]
    next(p for p in parts["parts"] if p["id"] == "bass")["tuning"] = "bass-5-string"
    Decisions(project).set("parts", parts)
    assert song.make_pipeline(project).run(auto=True).ran == ["arrange", "export", "techniques"]

    beat = read_json(project.stage_dir("rhythm") / "proposal.json")["value"]
    Decisions(project).set("rhythm", {**beat, "first_downbeat": beat["first_downbeat"] + BEAT})
    assert song.make_pipeline(project).run(auto=True).ran == [
        "grid",
        "parts",
        "arrange",
        "export",
        "techniques",
    ]
    assert track(project, "bass")[0] == (3.0, 33)  # a pickup of one beat


@needs_node
def test_fast_mode_uses_one_pass_and_says_so(project):
    song.make_pipeline(project, mode="fast").run(auto=True)
    assert FakeTranscriber.passes == 1 and report(project)["cross_checked"] is False
    assert len(track(project, "bass")) == 32
    assert settings.load(project).mode == "fast"


@needs_node
def test_without_access_the_fallback_completes_and_lists_what_is_missing(project, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "access not granted"))
    labels = {"bass": ("electric_bass", BASS), "guitar": ("clean_electric_guitar", GUITAR)}

    def notes(kind, audio, rate):
        label, events = labels[kind]
        return [{"onset": t, "offset": t + 0.2, "pitch": p, "label": label} for t, p in sorted(events)]

    monkeypatch.setattr(crnn, "notes", notes)
    pipeline = song.to_run(project)
    assert settings.load(project).engine == "fallback"
    pipeline.run(auto=True, until="lineup")
    lineup = read_json(project.stage_dir("lineup") / "proposal.json")["value"]
    lineup["parts"].append({"id": "winds", "kind": "winds", "name": "Winds"})
    Decisions(project).set("lineup", lineup)
    outcome = song.make_pipeline(project).run(auto=True)
    assert outcome.waiting_for is None and FakeTranscriber.passes == 0
    assert report(project)["missing"] == ["winds"] and not report(project)["cross_checked"]
    assert track(project, "bass") == [(t / BEAT, p) for t, p in BASS]


def test_interrupted_transcription_restarts_without_repeating_separation(project, monkeypatch):
    def stop(*args):
        raise KeyboardInterrupt

    with monkeypatch.context() as broken:
        broken.setattr(FakeTranscriber, "notes", stop)
        with pytest.raises(KeyboardInterrupt):
            song.make_pipeline(project).run(auto=True)
    outcome = song.make_pipeline(project).run(auto=True, until="notes_mix")
    assert outcome.ran == ["notes_mix"]


@needs_node
def test_a_second_guitar_takes_some_notes_and_none_are_lost(project):
    from music_maker.edits import edit

    song.make_pipeline(project).run(auto=True)
    lineup = read_json(project.stage_dir("lineup") / "proposal.json")["value"]
    Decisions(project).set("lineup", edit("lineup", lineup, "+guitar", {}))
    song.make_pipeline(project).run(auto=True)
    parts = read_json(project.stage_dir("parts") / "proposal.json")["value"]["parts"]
    guitars = [p["id"] for p in parts if p["kind"] == "guitar"]
    assert len(guitars) == 2
    written = sorted(n for g in guitars for n in track(project, g))
    assert written == [(t / BEAT, p) for t, p in GUITAR]
