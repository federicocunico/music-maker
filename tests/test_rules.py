"""The server's rules: room on the graphics card, and what past runs told."""

import subprocess

import pytest

from music_maker.project import Project
from music_maker.studio import computer
from music_maker.studio.computer import Card
from music_maker.studio.queue import Job
from music_maker.studio.rules import ServerRules

GB = 1 << 30


@pytest.fixture
def rules(tmp_path):
    return ServerRules(tmp_path / ".server")


@pytest.fixture
def job(tmp_path):
    return lambda name="tune", **more: Job(Project(tmp_path / name), "marta", **more)


def card(used, total=24):
    return Card("RTX", total * GB, round(used * GB), 0)


def test_a_card_used_by_other_programs_has_no_room(rules, job):
    assert rules.room(job(), [], card(18)) == {"free": 6 * GB, "needed": 11 * GB}
    assert rules.room(job(), [], card(4)) is None


def test_a_card_too_small_for_what_is_expected_is_tried_anyway(rules, job):
    assert rules.room(job(), [], card(1, total=8)) is None


def test_a_run_that_just_started_keeps_the_room_it_will_need(rules, job):
    started = job("first", state="running", held=1 * GB)
    # The driver says 2 GB: one of another program, one of the run, which will want 11.
    assert rules.room(job(), [started], card(2)) is None
    assert rules.room(job(), [started], card(4)) == {"free": 10 * GB, "needed": 11 * GB}


def test_what_a_run_took_is_what_the_next_one_needs(rules, job, tmp_path):
    rules.over(job(peak=6 * GB, state="stopped"))
    rules.over(job(peak=5 * GB, state="stopped"))
    assert rules.needs(job()) == round(6.6 * GB)
    assert rules.needs(job(bars={})) == 11 * GB  # bars alone take less: learned apart
    assert ServerRules(tmp_path / ".server").needs(job()) == round(6.6 * GB)


def test_without_a_card_memory_is_not_looked_at(rules, job):
    assert rules.room(job(), [], None) is None


def test_estimates_are_held_against_the_real_times(rules, job):
    done = {"state": "finished", "expected": 100.0}
    for took in (90, 114, 130):
        rules.over(job(took=took, **done))
    for ignored in ({"fetched": True}, {"bars": {}}, {"place": False}, {"state": "stopped"}):
        rules.over(job(**{"took": 100, **done, **ignored}))
    found = rules.accuracy()
    assert (found["right"], found["all"]) == (2, 3)
    assert [r["took"] for r in found["latest"]] == [130, 114, 90]


def test_only_one_or_two_runs_at_once(rules, tmp_path):
    rules.set(places=2, paused=True)
    with pytest.raises(ValueError):
        rules.set(places=3)
    again = ServerRules(tmp_path / ".server")
    assert (again.places, again.paused) == (2, True)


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
