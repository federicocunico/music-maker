"""The comparison of two installations: same, moved, missing and added notes."""

import importlib.util
import shutil
from pathlib import Path

import numpy as np
import pytest

from music_maker.audio import write_audio
from music_maker.song import STAGES
from music_maker.storage import read_json, write_json

spec = importlib.util.spec_from_file_location(
    "compare_workspaces", Path(__file__).parents[1] / "scripts" / "compare_workspaces.py"
)
comparing = importlib.util.module_from_spec(spec)
# Dataclasses look their module up by name.
import sys  # noqa: E402

sys.modules[spec.name] = comparing
spec.loader.exec_module(comparing)

NOTES = [{"onset": 0.5 * i, "offset": 0.5 * i + 0.4, "pitch": 50 + i, "label": "guitar"} for i in range(8)]


@pytest.fixture
def workspaces(tmp_path):
    song = tmp_path / "a" / "tune"
    write_json(song / "project.json", {"title": "Tune", "audio": "original.mp3", "sha256": "1"})
    sound = 0.1 * np.sin(np.arange(4410) / 20)[:, None].repeat(2, 1).astype(np.float32)
    (song / "audio").mkdir()
    write_audio(song / "audio" / "mix.wav", sound, 44100)
    empty = {
        "drum_hits": ("hits.json", {"adtof": []}),
        "consensus": ("notes.json", {"notes": [], "drums": []}),
        "arrange": ("score.json", {"beats_per_bar": 4, "bar_times": [0, 2], "tracks": []}),
    }
    for stage in STAGES:
        name, data = empty.get(stage.name, ("notes.json", {"notes": NOTES}))
        write_json(song / "stages" / stage.name / name, data)
        write_json(song / "stages" / stage.name / "manifest.json", {"seconds": 1})
    shutil.copytree(tmp_path / "a", tmp_path / "b")
    return tmp_path / "a", tmp_path / "b"


def compare(workspaces, capsys):
    code = comparing.main([str(w) for w in workspaces])
    return code, capsys.readouterr().out


def change(workspaces, stage, edit):
    file = workspaces[1] / "tune" / "stages" / stage / "notes.json"
    data = read_json(file)
    edit(data["notes"])
    write_json(file, data)


def test_identical_songs(workspaces, capsys):
    write_json(workspaces[1] / "tune" / "stages" / "separate" / "manifest.json", {"seconds": 99})
    code, out = compare(workspaces, capsys)
    assert code == 0 and "Everything is the same" in out and "DIFFERENT" not in out


@pytest.mark.parametrize(
    "edit, expected",
    [
        (lambda notes: notes[2].update(onset=notes[2]["onset"] + 0.03), "7 same, 1 moved"),
        (lambda notes: notes.pop(3), "7 same, 1 missing"),
        (lambda notes: notes.append({**notes[0], "pitch": 80}), "8 same, 1 added"),
        (lambda notes: notes[4].update(pitch=90), "7 same, 1 missing, 1 added"),
    ],
)
def test_each_kind_of_difference_and_the_first_step(workspaces, capsys, edit, expected):
    change(workspaces, "notes_lineup", edit)
    change(workspaces, "notes_stems", lambda notes: notes.pop())
    code, out = compare(workspaces, capsys)
    assert code == 1 and expected in out and "First difference: notes_lineup" in out


def test_other_sound_with_the_same_notes_is_reported_but_accepted(workspaces, capsys):
    mix = workspaces[1] / "tune" / "audio" / "mix.wav"
    write_audio(mix, comparing.read_audio(mix)[0] * 1.001, 44100)
    code, out = compare(workspaces, capsys)
    assert code == 0 and "First difference: decoded song" in out and "-60 dB" in out


def test_different_recordings_and_nothing_in_common(workspaces, capsys):
    file = workspaces[1] / "tune" / "project.json"
    write_json(file, {**read_json(file), "sha256": "2"})
    assert compare(workspaces, capsys)[0] == 1
    shutil.rmtree(workspaces[1] / "tune")
    assert compare(workspaces, capsys)[0] == 2
