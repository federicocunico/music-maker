"""How far separation has got, counted from the chunk bars of audio-separator."""

import os
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest
from tqdm import tqdm

from music_maker import chunks, downloads
from music_maker.audio import write_audio
from music_maker.pipeline import Context
from music_maker.stages import separate


@pytest.fixture
def clock(monkeypatch):
    """Every look at the clock is ten seconds after the one before: chunks are slow."""
    now = [0.0]

    def monotonic():
        now[0] += 10
        return now[0]

    monkeypatch.setattr(chunks, "time", SimpleNamespace(monotonic=monotonic))


def test_every_finished_chunk_is_reported_and_nothing_is_printed(clock, capsys):
    done = []
    with chunks.counting(done.append):
        for _ in tqdm([0, 100, 200, 300], disable=True):  # turned off by TQDM_DISABLE
            pass
    assert done == [0.25, 0.5, 0.75, 1.0]
    assert capsys.readouterr() == ("", "")


def test_quick_and_preparing_bars_are_not_progress(clock, monkeypatch):
    done = []
    with chunks.counting(done.append):
        list(tqdm(range(4, 0, -1)))  # the VR models load their bands, counting down
        tqdm(total=10, unit="B").update(10)
        tqdm(total=10, unit="iB").update(10)
        monkeypatch.setattr(chunks, "time", SimpleNamespace(monotonic=lambda: 5.0))
        list(tqdm(range(1000)))  # the VR models cut their patches, all at once
    assert done == []


def test_tqdm_is_given_back_even_after_a_failure():
    original = tqdm.__init__, tqdm.update
    with pytest.raises(KeyError), chunks.counting(lambda done: None):
        raise KeyError
    assert (tqdm.__init__, tqdm.update) == original


def test_model_downloads_are_still_reported_around_and_inside(clock):
    heard, done = [], []
    undo = downloads.follow(heard.append)
    try:
        followed = tqdm.__init__, tqdm.update
        with chunks.counting(done.append), downloads.downloading("weights"):
            tqdm(total=10, unit="iB").update(10)
        assert (tqdm.__init__, tqdm.update) == followed
    finally:
        undo()
    assert heard[0]["done"] == 10 and done == []


def test_bars_turned_off_by_the_environment_are_still_counted():
    script = """
from types import SimpleNamespace
from tqdm import tqdm
from music_maker import chunks
ticks = iter(range(0, 1000, 10))
chunks.time = SimpleNamespace(monotonic=lambda: next(ticks))
done = []
with chunks.counting(done.append):
    list(tqdm([1, 2]))
print(done)
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        env={**os.environ, "TQDM_DISABLE": "1"},
        capture_output=True,
        text=True,
        check=True,
    )
    assert (result.stdout.strip(), result.stderr) == ("[0.5, 1.0]", "")


def test_separation_moves_forward_within_each_of_its_parts(clock, monkeypatch, tmp_path):
    noise = np.random.default_rng(0).normal(0, 0.1, (3 * 44100, 2)).astype(np.float32)
    write_audio(tmp_path / "mix.wav", noise, 44100)
    names = [*separate.BAND, *separate.PIECES, "instrumental", "woodwinds"]

    def model(audio, rate, weights):
        for _ in tqdm(range(2), disable=True):
            pass
        return dict.fromkeys(names, noise)

    monkeypatch.setattr(separate.separator, "separate", model)
    reports = []
    out = tmp_path / "out"
    out.mkdir()
    project = SimpleNamespace(mix=tmp_path / "mix.wav")
    separate.run(Context(project, {}, {}, out, lambda f, m: reports.append((round(f, 3), m))))
    assert reports == [
        (0.0, "instruments"),
        (0.175, "instruments"),
        (0.35, "instruments"),
        (0.35, "lead and backing vocals"),
        (0.525, "lead and backing vocals"),
        (0.7, "lead and backing vocals"),
        (0.7, "drum pieces"),
        (0.8, "drum pieces"),
        (0.9, "drum pieces"),
        (0.9, "wind instruments"),
        (0.95, "wind instruments"),
        (1.0, "wind instruments"),
    ]


def test_a_bar_that_was_already_there_is_left_alone(clock):
    bar = tqdm(total=2, file=downloads._Nowhere(), disable=False)
    done = []
    with chunks.counting(done.append):
        bar.update(1)
    bar.close()
    assert done == []
