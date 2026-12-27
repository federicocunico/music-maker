"""Expected times: learned from real runs, apart for what changes them, and in words."""

import pytest

from music_maker import timing
from music_maker.song import SHEET_STAGES, STAGES, stages_of
from music_maker.timing import Now, Times, Way, remaining

STEPS = [s.name for s in STAGES]
FAST, CPU = Way("fast"), Way(device="cpu")


@pytest.fixture
def times(tmp_path):
    return Times(tmp_path / timing.FILE)


def test_every_step_has_a_time_before_it_ever_ran():
    for rates in timing.RATES.values():
        assert set(rates) == {s.name for s in stages_of(True, True)}
    assert set(timing.A_PAGE) == {s.name for s in SHEET_STAGES}
    assert timing.RATES.keys() == timing.FALLBACK.keys() == timing.LIGHTER_TAKES.keys()
    asks_models = {s.name for s in STAGES if "engine" in s.settings}
    assert asks_models == set(timing.TRANSCRIPTION)
    assert set(timing.SKIPPED) == {s.name for s in STAGES if "mode" in s.settings}


def test_a_fixed_part_and_one_that_grows_with_the_song(times):
    for minutes, seconds in ((2, 100), (4, 160), (8, 280)):
        times.learn("separate", Way(), minutes * 60, seconds)
    assert times.expected("separate", Way(), 6 * 60) == pytest.approx(220)


def test_one_measurement_grows_with_the_song(times):
    times.learn("separate", Way(), 180, 90)
    assert times.expected("separate", Way(), 360) == pytest.approx(180)


@pytest.mark.parametrize("points", [[(60, 50), (120, 40), (240, 10)], [(60, 10), (120, 100), (240, 300)]])
def test_no_part_is_ever_below_zero(times, points):
    for length, seconds in points:
        times.learn("separate", Way(), length, seconds)
    assert times.expected("separate", Way(), 1) >= 0 and times.expected("separate", Way(), 2000) >= 0


def test_only_the_latest_runs_count(times):
    for _ in range(40):
        times.learn("separate", Way(), 100, 1000)
    for _ in range(timing.LATEST):
        times.learn("separate", Way(), 100, 50)
    assert times.expected("separate", Way(), 100) == pytest.approx(50)


def test_what_changes_the_time_is_learned_apart(times):
    way, music = Way(), 100
    before = {w: times.expected("notes_mix", w, music) for w in (FAST, CPU, Way(models="fallback"))}
    times.learn("notes_mix", way, music, 500)
    assert times.expected("notes_mix", way, music) == 500
    assert {w: times.expected("notes_mix", w, music) for w in before} == before
    # Separating takes the same in either mode.
    times.learn("separate", FAST, music, 33)
    assert times.expected("separate", way, music) == 33


def test_steps_beside_another_run_say_only_how_much_it_slows_them(times):
    assert times.slowdown() == timing.SLOWDOWN
    times.learn("separate", Way(), 100, 100)
    times.learn("separate", Way(), 100, 190, shared=True)
    assert times.expected("separate", Way(), 100) == 100
    assert times.slowdown() == pytest.approx(1.9)


def test_the_cpu_takes_longer_and_the_quicker_choices_less(times):
    def left(device, mode="quality", models="muscriptor"):
        return times.left(Way(mode, models, device), 100, STEPS)

    assert left("cpu") > 3 * left("cuda")
    assert left("cpu") > left("cpu", "fast") > left("cpu", models="fallback") > 0


@pytest.mark.parametrize("device", timing.RATES)
def test_the_lighter_model_takes_less_and_only_for_the_transcription(times, device):
    large, lighter = Way(device=device), Way(models="muscriptor-medium", device=device)
    for step in (*timing.TRANSCRIPTION, timing.RETRY):
        assert 0 < times.expected(step, lighter, 100) < times.expected(step, large, 100)
    assert times.expected("separate", lighter, 100) == times.expected("separate", large, 100)
    assert timing.lengths(device, "muscriptor-medium")["quality"] < timing.lengths(device)["quality"]


def test_a_running_step_follows_its_own_pace_more_and_more():
    assert remaining(100, 80, 0.5) > 20
    assert remaining(100, 50, 0.5) == pytest.approx(50)  # as expected so far
    assert remaining(100, 180, 0.9) == pytest.approx(19, abs=1)  # its pace says 20
    assert remaining(100, 30, 0) == 70 and remaining(100, 500, 0) > 0
    assert remaining(100, 100, 1) == 0


def test_a_song_full_of_notes_corrects_the_next_transcriptions(times):
    times.learn("notes_mix", Way(), 100, 400)
    times.learn("notes_lineup", Way(), 100, 300)
    times.learn("export", Way(), 100, 5)
    full = times.left(Way(), 100, ["notes_lineup"], Now(done={"notes_mix": 600}))
    assert 300 < full <= 450
    assert times.left(Way(), 100, ["notes_lineup"], Now(done={"notes_mix": 200})) < 300
    assert times.left(Way(), 100, ["export"], Now(done={"notes_mix": 600})) == pytest.approx(5)


@pytest.mark.parametrize("way", [Way("fast"), Way(models="fallback")])
def test_steps_that_do_nothing_say_nothing_of_the_next_ones(times, way):
    times.learn("notes_shifted", way, 100, 0.1)
    before = times.left(way, 100, ["notes_stems", "notes_lineup"])
    done = Now(done={"notes_shifted": 3.0})  # thirty times what it was, and still nothing
    assert times.left(way, 100, ["notes_stems", "notes_lineup"], done) == pytest.approx(before)


@pytest.mark.parametrize(
    "seconds, words",
    [
        (20, "less than a minute"),
        (61, "about 1 minute"),
        (3600, "about 60 minutes"),
        (9100, "about 2.5 hours"),
    ],
)
def test_words(seconds, words):
    assert timing.roughly(seconds) == words
