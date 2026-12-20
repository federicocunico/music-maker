import numpy as np
import pytest

from music_maker.grid import build_grid, grid_from_json, grid_to_json
from music_maker.stages.rhythm import check, propose, scale_tempo


def song(bpm=122.0, start=0.3, seconds=120, jitter=0.008, per_bar=4):
    rng = np.random.default_rng(1)
    beat = 60 / bpm
    beats = np.arange(start, seconds, beat)
    sixteenths = np.arange(start, seconds, beat / 4)
    onsets = np.sort(
        rng.choice(sixteenths, len(sixteenths) // 2, replace=False)
        + rng.normal(0, jitter, len(sixteenths) // 2)
    )
    detected = np.round(beats / 0.02) * 0.02  # the detector works in 20 ms steps
    return detected, detected[::per_bar], onsets


@pytest.mark.parametrize("bpm, per_bar", [(122.0, 4), (87.3, 4), (164.5, 3)])
def test_constant_tempo(bpm, per_bar):
    beats, downbeats, onsets = song(bpm, per_bar=per_bar)
    value = propose(beats, downbeats, onsets, 120, 0.3)["value"]
    assert value["tempo"] == "constant" and value["beats_per_bar"] == per_bar
    assert value["bpm"] == pytest.approx(bpm, abs=0.05)
    grid = build_grid(value, 120, 0.3)
    expected = 0.3 + np.arange(grid.bar_count) * per_bar * 60 / bpm
    assert np.abs(grid.bar_times[:-1] - expected).max() < 0.02


def test_an_edit_in_the_recording_does_not_bend_the_tempo():
    beats, downbeats, onsets = song()
    late = [np.where(x > 80, x - 0.02, x) for x in (beats, downbeats, onsets)]
    assert propose(*late, 120, 0.3)["value"]["bpm"] == 122.0


def test_wrong_intro_is_outvoted_and_flagged():
    beats, downbeats, onsets = song()
    wrong = np.concatenate([beats[:9], downbeats[downbeats > beats[9]]])
    proposal = propose(beats, wrong, onsets, 120, 0.3)
    bar = 4 * 60 / 122
    assert (proposal["value"]["first_downbeat"] - 0.3 + bar / 2) % bar - bar / 2 == pytest.approx(0, abs=0.02)
    assert proposal["uncertain"][0]["from"] < 1 and proposal["uncertain"][0]["to"] < 8


def test_varying_tempo_follows_beats():
    beats = np.cumsum(60 / np.linspace(90, 130, 240))
    value = propose(beats, beats[::4], beats, float(beats[-1]) + 0.2, beats[0])["value"]
    assert value["tempo"] == "variable"
    grid = build_grid(value, float(beats[-1]), beats[0])
    tempos = grid.tempos()
    assert tempos[0] < 95 and tempos[-1] > 122


def test_no_beat_falls_back_and_says_so():
    proposal = propose(np.array([]), np.array([]), np.array([]), 30, 0)
    assert proposal["value"]["bpm"] == 120 and proposal["uncertain"]


def test_half_and_double_tempo():
    value = {"tempo": "constant", "bpm": 120, "beats_per_bar": 4, "first_downbeat": 1.0}
    assert build_grid(scale_tempo(value, 2), 17, 1).bar_count == 16
    assert build_grid(scale_tempo(value, 0.5), 17, 1).bar_count == 4
    variable = {**value, "tempo": "variable", "beats": (1 + np.arange(33) * 0.5).tolist()}
    assert build_grid(scale_tempo(variable, 2), 17, 1).bar_count == 16
    assert build_grid(scale_tempo(variable, 0.5), 17, 1).bar_count == 4


def test_moved_downbeat_keeps_pickup():
    value = {"tempo": "constant", "bpm": 120, "beats_per_bar": 4, "first_downbeat": 1.5}
    grid = build_grid(value, 10, music_start=0.4)
    assert grid.bar_times[0] == pytest.approx(-0.5)  # the pickup stays inside a bar
    assert 1.5 in grid.bar_times.round(6) and grid.bar_times[-1] >= 10


def test_grid_positions_and_round_trip():
    grid = grid_from_json(
        grid_to_json(
            build_grid({"tempo": "constant", "bpm": 120, "beats_per_bar": 4, "first_downbeat": 0}, 10)
        )
    )
    assert grid.position(3.25) == pytest.approx(6.5) and grid.bar_of(3.25) == 2
    assert grid.bar_range(2, 3) == (2.0, 6.0)


@pytest.mark.parametrize(
    "change", [{"bpm": 0}, {"beats_per_bar": 0}, {"tempo": "?"}, {"first_downbeat": None}]
)
def test_invalid_rhythm(change):
    value = {"tempo": "constant", "bpm": 120, "beats_per_bar": 4, "first_downbeat": 0}
    assert check(value, {}) is None and check({**value, **change}, {})
