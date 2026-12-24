"""Downloading the separated instruments: a mix or a zip of MP3s, with progress."""

import io
import json
import subprocess
import threading
import zipfile

import numpy as np
import pytest
import soundfile as sf

from music_maker.audio import write_audio
from music_maker.project import Project
from music_maker.storage import write_json
from music_maker.studio import bundle
from test_studio import add, studio, workspace  # noqa: F401

RATE = 44100
SECONDS = 3


def tone(pitch: float, level: float) -> np.ndarray:
    t = np.arange(SECONDS * RATE) / RATE
    return np.repeat((level * np.sin(2 * np.pi * pitch * t))[:, None], 2, axis=1)


def separated(songs, song, level=0.3):
    out = Project(songs / song).stage_dir("separate")
    stems = {}
    for name, pitch in (("bass", 110), ("drums", 440), ("guitar", 880), ("piano", 0)):
        write_audio(out / f"{name}.wav", tone(pitch, level), RATE)
        stems[name] = {"active": name != "piano", "seconds": SECONDS, "ranges": []}
    write_json(out / "stems.json", {"stems": stems, "wind_share": 0})


@pytest.fixture
def song(studio, tmp_path, workspace):  # noqa: F811
    name = add(studio, tmp_path)
    separated(workspace, name)
    return name


def split(songs_folder, song):
    """The same song with its guitar apart into lead and rhythm."""
    project = Project(songs_folder / song)
    write_json(project.root / "settings.json", {"lead_rhythm": True})
    out = project.stage_dir("lead_rhythm")
    stems = {}
    for name, pitch in (("lead_guitar", 440), ("rhythm_guitar", 110)):
        write_audio(out / f"{name}.wav", tone(pitch, 0.3), RATE)
        stems[name] = {"active": True, "seconds": SECONDS, "ranges": []}
    write_json(out / "stems.json", {"stems": stems})


def prepare(studio, song, kind, stems):  # noqa: F811
    answer = studio.post(f"/api/songs/{song}/downloads", json={"kind": kind, "stems": stems})
    assert answer.status_code == 200, answer.text
    return [json.loads(line) for line in answer.text.splitlines()]


def decoded(data: bytes, tmp_path) -> np.ndarray:
    (tmp_path / "got.mp3").write_bytes(data)
    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", tmp_path / "got.mp3", tmp_path / "got.wav"],
        check=True,
    )
    return sf.read(tmp_path / "got.wav")[0]


def pitches(audio: np.ndarray) -> set[int]:
    spectrum = np.abs(np.fft.rfft(audio[:, 0]))
    return {p for p in (110, 440, 880) if spectrum[p * len(audio) // RATE] > spectrum.max() / 4}


def left_over(songs):
    return list(songs.glob(".stems-*"))


def test_separate_tracks_come_as_a_zip_of_the_chosen_ones(studio, song, workspace, tmp_path):  # noqa: F811
    lines = prepare(studio, song, "tracks", ["bass", "drums"])
    fractions = [line["fraction"] for line in lines[:-1]]
    assert fractions == sorted(fractions) and fractions[-1] == 1.0
    answer = studio.get(lines[-1]["file"])
    assert "Tune%20%28stems%29.zip" in answer.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(answer.content)) as z:
        assert z.namelist() == ["Bass.mp3", "Drums.mp3"]
        bass = decoded(z.read("Bass.mp3"), tmp_path)
    assert abs(len(bass) / RATE - SECONDS) < 0.1 and pitches(bass) == {110}
    assert not left_over(workspace)
    assert studio.get(lines[-1]["file"]).status_code == 404


def test_the_mix_holds_the_chosen_instruments_only(studio, song, workspace, tmp_path):  # noqa: F811
    lines = prepare(studio, song, "mix", ["drums", "bass"])
    answer = studio.get(lines[-1]["file"])
    assert "Tune%20%28Bass%20%2B%20Drums%29.mp3" in answer.headers["content-disposition"]
    audio = decoded(answer.content, tmp_path)
    assert pitches(audio) == {110, 440}
    assert abs(np.abs(audio).max() - 0.6) < 0.08  # added at their own volume
    assert not left_over(workspace)


def test_an_unknown_instrument_is_refused_not_skipped(studio, song, workspace):  # noqa: F811
    with pytest.raises(bundle.Failed, match="kazoo"):
        bundle.make(Project(workspace / song), "tracks", ["bass", "kazoo"], lambda f: None, threading.Event())
    assert not left_over(workspace)


def test_lead_and_rhythm_come_as_tracks_and_as_a_mix(studio, song, workspace, tmp_path):  # noqa: F811
    split(workspace, song)
    parts = ["lead_guitar", "rhythm_guitar"]
    lines = prepare(studio, song, "tracks", parts)
    with zipfile.ZipFile(io.BytesIO(studio.get(lines[-1]["file"]).content)) as z:
        assert z.namelist() == ["Lead guitar.mp3", "Rhythm guitar.mp3"]
        assert pitches(decoded(z.read("Lead guitar.mp3"), tmp_path)) == {440}
    lines = prepare(studio, song, "mix", parts)
    assert pitches(decoded(studio.get(lines[-1]["file"]).content, tmp_path)) == {110, 440}
    assert not left_over(workspace)


def test_a_loud_mix_is_lowered_instead_of_clipped(studio, tmp_path, workspace):  # noqa: F811
    name = add(studio, tmp_path)
    separated(workspace, name, level=0.8)
    lines = prepare(studio, name, "mix", ["bass", "drums", "guitar"])
    audio = decoded(studio.get(lines[-1]["file"]).content, tmp_path)
    assert (np.abs(audio) > 0.995).mean() < 0.001 and np.abs(audio).max() > 0.85


@pytest.mark.parametrize("stems", [[], ["piano"], ["vocals"], ["../../x"]])
def test_only_heard_instruments_can_be_downloaded(studio, song, stems):  # noqa: F811
    answer = studio.post(f"/api/songs/{song}/downloads", json={"kind": "mix", "stems": stems})
    assert answer.status_code == 422


def test_a_song_not_yet_separated_has_nothing(studio, tmp_path):  # noqa: F811
    name = add(studio, tmp_path)
    answer = studio.post(f"/api/songs/{name}/downloads", json={"kind": "mix", "stems": ["bass"]})
    assert answer.status_code == 422


def test_a_failure_says_why_and_keeps_nothing(studio, song, workspace):  # noqa: F811
    Project(workspace / song).stage_dir("separate").joinpath("bass.wav").write_bytes(b"not audio")
    for kind in ("mix", "tracks"):
        lines = prepare(studio, song, kind, ["bass"])
        assert "Bass" in lines[-1]["detail"] and str(workspace) not in lines[-1]["detail"]
        assert not left_over(workspace)


def test_a_cancelled_preparation_keeps_nothing(studio, song, workspace):  # noqa: F811
    stop = threading.Event()

    def progress(fraction):
        stop.set()

    with pytest.raises(bundle.Cancelled):
        bundle.make(Project(workspace / song), "tracks", ["bass", "drums"], progress, stop)
    assert not left_over(workspace)


def test_an_unfetched_file_goes_when_the_studio_closes(workspace, tmp_path):  # noqa: F811
    from fastapi.testclient import TestClient

    from fake_studio import WORKER
    from music_maker.studio.app import create_app
    from test_studio import HOME

    with TestClient(create_app(workspace, WORKER), base_url=HOME) as client:
        name = add(client, tmp_path)
        separated(workspace, name)
        prepare(client, name, "mix", ["bass"])
        assert left_over(workspace)
    assert not left_over(workspace)
