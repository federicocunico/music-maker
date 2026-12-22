"""Expected times: apart for the graphics card and the CPU, and in words."""

import pytest

from music_maker import timing
from music_maker.project import Project
from music_maker.song import STAGES
from music_maker.storage import write_json

STEPS = [s.name for s in STAGES]


@pytest.fixture
def project(tmp_path):
    write_json(tmp_path / "tune" / "project.json", {"title": "Tune", "duration": 100.0})
    return Project(tmp_path / "tune")


def test_measured_times_are_kept_apart_by_device_and_mode(project):
    before = timing.seconds_left(project, "quality", STEPS, "cuda")
    timing.remember(project, "quality", "cpu", "separate", 90_000)
    assert timing.seconds_left(project, "quality", STEPS, "cuda") == before
    assert timing.seconds_left(project, "quality", ["separate"], "cpu") == 90_000
    assert timing.seconds_left(project, "fast", ["separate"], "cpu") < 90_000
    timing.remember(project, "quality", "cuda", "separate", 5)
    assert timing.seconds_left(project, "quality", ["separate"], "cuda") == 5


def test_the_cpu_takes_longer_and_the_quicker_choices_less(project):
    def left(device, mode="quality", engine="muscriptor"):
        return timing.seconds_left(project, mode, STEPS, device, engine)

    assert left("cpu") > 3 * left("cuda")
    assert left("cpu") > left("cpu", "fast") > left("cpu", engine="fallback") > 0


def test_a_running_step_counts_for_what_is_missing(project):
    whole = timing.seconds_left(project, "quality", ["separate"])
    assert (
        timing.seconds_left(project, "quality", ["separate"], running="separate", fraction=0.75) == whole / 4
    )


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
