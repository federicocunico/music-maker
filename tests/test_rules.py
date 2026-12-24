"""The server's rules: room on the graphics card, and what past runs told."""

import subprocess

import pytest

from music_maker.project import Project
from music_maker.studio import computer
from music_maker.studio.computer import Card
from music_maker.studio.queue import Job
from music_maker.studio.rules import LATEST, ServerRules, Space

GB = 1 << 30
HEARD = {"separate": 90.0, "notes_mix": 200.0}  # the steps of a run that transcribed


@pytest.fixture
def rules(tmp_path, monkeypatch):
    monkeypatch.setattr("music_maker.studio.rules.NEEDS", 11 * GB)  # what was measured may change
    return ServerRules(tmp_path / ".server")


@pytest.fixture
def job(tmp_path):
    return lambda name="tune", **more: Job(Project(tmp_path / name), "marta", **more)


def card(others, total=24):
    """The card with this many GB taken by other programs."""
    return Space(total * GB, round(others * GB))


def test_a_card_used_by_other_programs_has_no_room(rules, job):
    assert rules.room(job(), [], card(18)) == {"free": 6 * GB, "needed": 11 * GB, "ours": False}
    assert rules.room(job(), [], card(4)) is None


def test_a_card_too_small_for_what_is_expected_is_tried_anyway(rules, job):
    assert rules.room(job(), [], card(1, total=8)) is None


def test_a_run_that_just_started_keeps_the_room_it_will_need(rules, job):
    started = job("first", state="running", held=1 * GB)
    # The run has one GB, and will want 11.
    assert rules.room(job(), [started], card(1)) is None
    assert rules.room(job(), [started], card(3)) == {"free": 10 * GB, "needed": 11 * GB, "ours": True}
    # On a card too small for what is expected it goes alone, as soon as that run ends.
    assert rules.room(job(), [started], card(1, total=8))["ours"]
    # When that run ends there will not be enough either.
    assert rules.room(job(), [started], card(14)) == {"free": 0, "needed": 11 * GB, "ours": False}


def test_what_the_runs_here_hold_is_not_taken_for_another_programs(rules, job, monkeypatch):
    monkeypatch.setattr(computer, "card", lambda: Card("RTX", 24 * GB, 9 * GB, 50))
    assert rules.look([]) == Space(24 * GB, 9 * GB)
    assert rules.look([job(held=6 * GB), job(held=1 * GB)]) == Space(24 * GB, 2 * GB)
    monkeypatch.setattr(computer, "card", lambda: None)
    assert rules.look([]) is None


def test_memory_is_told_in_whole_gb_and_never_as_enough_when_it_is_not(rules, job):
    rules.over(job(peak=round(9.3 * GB), seconds=HEARD))  # 10.2 with what is kept free
    assert rules.room(job(), [], card(13.9)) == {"free": 10 * GB, "needed": 11 * GB, "ours": False}
    assert rules.room(job(), [], card(14.2))["free"] == 9 * GB  # 9.8


def test_the_forecast_knows_how_many_runs_really_fit(rules, job):
    rules.set(places=2)
    jobs = [job(n) for n in ("one", "two", "three")]
    assert rules.together(jobs, card(1)) == 2
    assert rules.together(jobs, card(3)) == 1
    assert rules.together(jobs, card(20)) == 1  # one starts sooner or later
    assert rules.together(jobs, None) == 2
    rules.set(places=1)
    assert rules.together(jobs, card(1)) == 1


def test_what_a_run_took_is_what_the_next_one_needs(rules, job, tmp_path):
    rules.over(job(peak=4 * GB, state="waiting", seconds={"separate": 90.0}))
    assert rules.needs(job()) == 11 * GB  # it stopped before what takes the most
    rules.over(job(peak=6 * GB, state="stopped", seconds=HEARD))
    rules.over(job(peak=5 * GB, state="finished", seconds=HEARD))
    assert rules.needs(job()) == round(6.6 * GB)
    assert rules.needs(job(bars={})) == 11 * GB  # bars alone take less: learned apart
    assert ServerRules(tmp_path / ".server").needs(job()) == round(6.6 * GB)
    rules.over(job(peak=12 * GB, state="failed"))  # more than was thought, however it ended
    assert rules.needs(job()) == round(13.2 * GB)
    rules.over(job(peak=3 * GB, bars={}, seconds={"retry": 9.0}))
    assert rules.needs(job(bars={})) == round(3.3 * GB)


def test_without_a_card_memory_is_not_looked_at(rules, job):
    assert rules.room(job(), [], None) is None


def test_estimates_are_held_against_the_real_times(rules, job):
    done = {"state": "finished", "expected": 100.0}
    for took in (90, 114, 130):
        rules.over(job(took=took, **done))
    for ignored in ({"fetched": True}, {"bars": {}}, {"place": False}, {"state": "stopped"}):
        rules.over(job(**{"took": 100, **done, **ignored}))
    found = rules.accuracy()
    assert (found["right"], found["all"], found["lately"]) == (2, 3, 2)
    assert [r["took"] for r in found["latest"]] == [130, 114, 90]
    for _ in range(LATEST):
        rules.over(job(took=200, **done))
    found = rules.accuracy()
    assert (found["right"], found["all"], found["lately"]) == (2, 23, 0)
    assert len(found["latest"]) == LATEST


def test_only_one_or_two_runs_at_once(rules, tmp_path):
    rules.set(places=2, paused=True)
    with pytest.raises(ValueError):
        rules.set(places=3)
    again = ServerRules(tmp_path / ".server")
    assert (again.places, again.paused) == (2, True)


@pytest.mark.real_card
def test_the_driver_is_asked_for_the_card(monkeypatch):
    def answers(text):
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, text, ""))

    answers("NVIDIA GeForce RTX 3090, 24576, 4063, 19\n")
    assert computer.card() == Card("NVIDIA GeForce RTX 3090", 24 * GB, 4063 << 20, 19)
    answers("")
    assert computer.card() is None


def test_memory_and_processor_of_this_computer():
    used, total = computer.memory()
    assert 0 < used < total
    assert 0 <= computer.Processor().busy() <= 100
