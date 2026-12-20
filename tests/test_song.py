"""The real stages from audio to export, with the neural models replaced."""

import numpy as np
import pytest

from music_maker import song
from music_maker.audio import write_audio
from music_maker.models import crnn, registry
from music_maker.pipeline import Decisions
from music_maker.project import import_song
from music_maker.stages import export, rhythm, separate, transcribe
from music_maker.storage import read_json
from test_export import needs_node

RATE, SECONDS, BEAT = 44100, 16, 0.5
BASS = [(i * BEAT, 33 + i % 5) for i in range(32)]
GUITAR = [(i * BEAT + BEAT / 2, 52 + p) for i in range(32) for p in (0, 4, 7)]


def tones(events, level=0.2):
    audio = np.zeros(RATE * SECONDS)
    t = np.arange(int(0.2 * RATE)) / RATE
    for onset, pitch in events:
        at = int(onset * RATE)
        audio[at : at + len(t)] += (
            level * np.sin(2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t) * np.exp(-t * 8)
        )
    return audio[:, None].repeat(2, 1).astype(np.float32)


def clicks(times):
    audio = np.zeros(RATE * SECONDS)
    for time in times:
        at = int(time * RATE)
        audio[at : at + 800] += np.random.default_rng(0).normal(0, 0.2, 800) * np.exp(-np.arange(800) / 150)
    return audio[:, None].repeat(2, 1).astype(np.float32)


class FakeTranscriber:
    passes = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def notes(self, audio, rate, labels, report, lead=0.0):
        FakeTranscriber.passes += 1
        report(0.5)
        found = [(t, p, "electric_bass") for t, p in BASS] + [
            (t, p, "clean_electric_guitar") for t, p in GUITAR
        ]
        found += [(i * BEAT, 36, "drums") for i in range(32)]
        return [
            {"onset": t, "offset": t + 0.2, "pitch": p, "label": label}
            for t, p, label in sorted(found)
            if labels is None or label in labels
        ]


@pytest.fixture
def project(tmp_path, monkeypatch):
    silence = np.zeros((RATE * SECONDS, 2), dtype=np.float32)
    beats = np.arange(0, SECONDS, BEAT)
    stems = {
        "bass": tones(BASS),
        "guitar": tones(GUITAR),
        "drums": clicks(beats),
        "piano": silence,
        "other": silence,
    }
    splits = {
        registry.SIX_STEMS.filename: {**stems, "vocals": silence},
        registry.LEAD_BACKING.filename: {"vocals": silence, "instrumental": silence},
        registry.DRUM_PIECES.filename: {
            **dict.fromkeys(("snare", "toms", "hh", "ride", "crash"), silence),
            "kick": stems["drums"],
        },
        registry.WINDS.filename: {"woodwinds": silence},
    }
    monkeypatch.setattr(separate.separator, "separate", lambda audio, rate, weights: splits[weights.filename])
    monkeypatch.setattr(rhythm.beat_model, "detect", lambda path: (beats, beats[::4]))
    monkeypatch.setattr(transcribe, "Transcriber", FakeTranscriber)
    monkeypatch.setattr(
        transcribe.adtof, "hits", lambda path: [{"onset": float(t), "piece": "kick"} for t in beats]
    )
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))
    monkeypatch.setattr(FakeTranscriber, "passes", 0)
    write_audio(tmp_path / "Tune.wav", sum(stems.values()), RATE)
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
    assert [f.suffix for f in export.publish(project, audio=True)] == [".gp", ".mid"]

    again = song.make_pipeline(project).run(auto=True)
    assert again.ran == [] and FakeTranscriber.passes == 5


@needs_node
def test_later_choices_do_not_repeat_the_heavy_work(project):
    song.make_pipeline(project).run(auto=True)
    parts = read_json(project.stage_dir("parts") / "proposal.json")["value"]
    next(p for p in parts["parts"] if p["id"] == "bass")["tuning"] = "bass-5-string"
    Decisions(project).set("parts", parts)
    assert song.make_pipeline(project).run(auto=True).ran == ["arrange", "export"]

    beat = read_json(project.stage_dir("rhythm") / "proposal.json")["value"]
    Decisions(project).set("rhythm", {**beat, "first_downbeat": beat["first_downbeat"] + BEAT})
    assert song.make_pipeline(project).run(auto=True).ran == ["grid", "parts", "arrange", "export"]
    assert track(project, "bass")[0] == (3.0, 33)  # a pickup of one beat


@needs_node
def test_fast_mode_uses_one_pass_and_says_so(project):
    song.make_pipeline(project, mode="fast").run(auto=True)
    assert FakeTranscriber.passes == 1 and report(project)["cross_checked"] is False
    assert len(track(project, "bass")) == 32
    assert song.saved_settings(project)["mode"] == "fast"


@needs_node
def test_without_access_the_fallback_completes_and_lists_what_is_missing(project, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "access not granted"))
    labels = {"bass": ("electric_bass", BASS), "guitar": ("clean_electric_guitar", GUITAR)}

    def notes(kind, audio, rate):
        label, events = labels[kind]
        return [{"onset": t, "offset": t + 0.2, "pitch": p, "label": label} for t, p in sorted(events)]

    monkeypatch.setattr(crnn, "notes", notes)
    pipeline = song.make_pipeline(project)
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
