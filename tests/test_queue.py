"""The queue: turns, places, room on the graphics card, restarts, and when each job is ready."""

import sys
import time

import pytest

from music_maker import song
from music_maker.project import Project
from music_maker.storage import read_json, write_json
from music_maker.studio.queue import Job, Load, Queue, Rules, chosen_for, forecast, next_start
from music_maker.studio.worker import explain
from music_maker.timing import FILE, Times, Way

# A worker that says it began, then does what the file "do" in the song's folder says.
WORKER = """
import json, os, sys, threading, time
from pathlib import Path
root = Path(sys.argv[1])
# Leaves when asked to, as the real one does.
threading.Thread(target=lambda: (sys.stdin.read(), os._exit(1)), daemon=True).start()
def say(kind, **data): print(json.dumps({"kind": kind, **data}), flush=True)
say("device", device="cuda")
stage = "retry" if len(sys.argv) > 2 else "notes_mix"
say("start", stage=stage)
say("progress", fraction=0.5, message="", held=5, peak=7)
while not (root / "do").exists():
    time.sleep(0.01)
order = (root / "do").read_text()
(root / "do").unlink()
say("done", stage=stage)
if len(sys.argv) > 2:
    say("notes", notes=[{"bar": json.loads(sys.argv[2])["first"]}])
say(order)
"""


def until(done, seconds=10):
    limit = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < limit, "waited too long"
        time.sleep(0.01)


class Bench:
    def __init__(self, folder, rules=None):
        self.folder, self.rules = folder, rules or Rules()
        self.times = Times(folder / FILE)
        (folder / "worker.py").write_text(WORKER)
        self.open()

    def open(self):
        command = [sys.executable, str(self.folder / "worker.py")]
        self.queue = Queue(
            command, self.times, rules=self.rules, find=lambda owner, name: self.song(owner, name)
        )

    def song(self, owner, name):
        root = self.folder / owner / name
        if not root.exists():
            write_json(root / "project.json", {"title": name, "sha256": name, "duration": 100.0})
        return Project(root)

    def run(self, owner, name):
        return self.queue.run(self.song(owner, name), owner)

    def going(self, *names, seconds=10):
        """Wait until exactly these songs run."""
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            now = [j.project.name for j in self.queue.jobs() if j.state == "running" and j.stage]
            if sorted(now) == sorted(names):
                return
            time.sleep(0.01)
        raise AssertionError(f"running {now}, not {names}")

    def finish(self, job, how="finished"):
        (job.project.root / "do").write_text(how)


@pytest.fixture
def bench(tmp_path, monkeypatch):
    # The songs here have no recording: only what the queue asks about them matters.
    monkeypatch.setattr(
        "music_maker.studio.queue.steps_ahead",
        lambda project, chosen: [] if project.name.startswith("cpu") else ["notes_mix"],
    )
    monkeypatch.setattr(Queue, "left", lambda self, job: 60.0)
    made = []

    def make(rules=None):
        made.append(Bench(tmp_path, rules))
        return made[-1]

    yield make
    for b in made:
        b.queue.close()


def test_the_card_is_shared_by_the_time_each_used_it(bench, monkeypatch):
    # Each run here takes as long as the others: a real one never to the millisecond.
    monkeypatch.setattr(
        Queue, "_charge", lambda self, job: self._used.setdefault(job.owner, []).append([time.time(), 60])
    )
    b = bench()
    jobs = {}
    for name in ("A1", "A2", "A3", "B1", "C1", "C2"):
        jobs[name] = b.run(name[0], name)
    order = []
    for _ in jobs:
        now = next(iter(b.queue.turns()))
        order.append(now.project.name)
        b.going(order[-1])
        b.finish(now)
        until(lambda job=now: job not in b.queue.jobs())
    assert order == ["A1", "B1", "C1", "A2", "C2", "A3"]


def test_who_used_the_card_least_comes_first_and_the_admin_counts_like_everyone(tmp_path):
    waiting = [Job(Project(tmp_path / o), o, number=n) for n, o in enumerate(("admin", "marta", "luca"), 1)]

    def first(used):
        return next_start(waiting, 0, 1, used, lambda job: True).owner

    assert first({}) == "admin"  # nobody used it: the first in line
    assert first({"admin": 1800}) == "marta"
    assert first({"admin": 1800, "marta": 60, "luca": 1800}) == "marta"
    assert next_start(waiting, 1, 1, {}, lambda job: True) is None


def test_what_was_used_a_day_ago_does_not_count(bench):
    b = bench()
    b.queue._used = {"A": [[time.time() - 90_000, 5000]], "B": [[time.time() - 80_000, 10]]}
    assert b.queue._shares([]) == {"A": 0, "B": 10}


def test_a_running_song_counts_once_whether_or_not_a_page_is_open(bench, monkeypatch):
    b, left = bench(), {"A1": 1800.0}
    monkeypatch.setattr(Queue, "left", lambda self, job: left.get(job.project.name, 60.0))
    job = b.run("A", "A1")
    b.going("A1")
    job.started -= 1500  # 25 of its 30 minutes pass, and nobody asks for the times
    left["A1"] = 300.0
    assert b.queue._shares([job]) == {"A": pytest.approx(1800, abs=5)}
    b.queue.turns()
    assert b.queue._shares([job]) == {"A": pytest.approx(1800, abs=5)}
    left["A1"] = 900.0  # slower than expected
    b.queue.turns()
    assert b.queue._shares([job]) == {"A": pytest.approx(2400, abs=5)}


def test_two_places_run_two_jobs_and_one_more_only_when_there_is_one(bench):
    rules = Rules()
    rules.places = 2
    b = bench(rules)
    first, second, third = b.run("A", "A1"), b.run("B", "B1"), b.run("C", "C1")
    b.going("A1", "B1")
    assert third.state == "queued"
    rules.places = 1  # lowered while two run: both go on
    b.queue.look_again()
    b.finish(first)
    b.going("B1")
    assert third.state == "queued" and third.waits == {"for": "place"}
    b.finish(second)
    b.going("C1")


def test_a_question_frees_the_place_and_costs_only_the_time_it_ran(bench):
    b = bench()
    # Before today's songs A used the card for two minutes and B for half an hour.
    b.queue._used = {"A": [[time.time(), 120]], "B": [[time.time(), 1800]]}
    asked, other, more = b.run("A", "A1"), b.run("B", "B1"), b.run("B", "B2")
    b.going("A1")
    before = b.queue.turns()
    assert before[other].starts > 0
    b.finish(asked, "waiting")
    b.going("B1")
    after = b.queue.turns()  # those behind move earlier at once
    assert after[other].starts == 0 and after[more].starts < before[more].starts
    assert asked.state == "waiting"
    b.run("A", "A1")
    b.finish(other)
    b.going("A1")
    assert more.state == "queued"


def test_work_for_the_processor_does_not_wait(bench):
    b = bench()
    b.run("A", "A1"), b.run("A", "A2")
    b.going("A1")
    b.run("B", "cpu-1")
    b.going("A1", "cpu-1")


def test_bars_go_at_once_in_the_studio_and_in_turn_where_the_rules_say(bench):
    b = bench()
    b.run("A", "A1")
    b.going("A1")
    bars = {"first": 3, "last": 4, "source": "mix", "kinds": ["bass"]}
    song = b.song("A", "A9")
    write_json(song.stage_dir("arrange") / "score.json", {"bar_times": [0, 2, 4, 6, 8, 10]})
    job = b.queue.transcribe(song, bars, "A")
    b.going("A1", "A9")
    b.finish(job)
    until(lambda: not job.active)
    assert job.notes == [{"bar": 3}]
    assert b.queue.of(job.project) is None  # it is not a run of the song


class Card(Rules):
    """A graphics card whose free memory the test decides."""

    def __init__(self, free, file=None):
        self.free, self.file, self.asked = free, file, []

    def takes_place(self, job):
        return job.place

    def look(self, running):
        self.asked.append(time.monotonic())
        return self.free

    def room(self, job, running, card):
        return None if card >= 11 or not (running or card) else {"free": card, "needed": 11}


def test_a_job_waits_for_memory_and_says_so(bench, monkeypatch):
    monkeypatch.setattr(Queue, "LOOK", 0.05)
    rules = Card(6)
    b = bench(rules)
    job = b.run("A", "A1")
    until(lambda: job.waits)
    assert job.as_json()["waits"] == {"for": "memory", "free": 6, "needed": 11}
    rules.free = 12
    b.going("A1")
    assert job.as_json()["waits"] is None


def test_memory_that_is_freed_is_noticed_soon():
    assert Queue.LOOK <= 10  # the run starts within 15 seconds, the time to look included


def test_the_card_is_not_looked_at_more_often_whatever_wakes_the_queue(bench, monkeypatch):
    monkeypatch.setattr(Queue, "LOOK", 0.5)
    rules = Card(6)
    b = bench(rules)
    job = b.run("A", "A1")
    until(lambda: job.waits)
    end = time.monotonic() + 1.2
    while time.monotonic() < end:
        rules.free = 11 - rules.free % 5  # other programs take and leave some all the time
        b.queue.look_again()
        time.sleep(0.01)
    assert 2 <= len(rules.asked) <= 4


def test_what_a_run_leaves_is_looked_at_again_before_another_starts(bench, monkeypatch):
    monkeypatch.setattr(Queue, "LOOK", 60.0)
    rules = Card(24)
    b = bench(rules)
    first = b.run("A", "A1")
    b.going("A1")
    rules.free = 6  # another program took the rest meanwhile
    second = b.run("B", "B1")
    b.finish(first)
    until(lambda: second.waits and second.waits["for"] == "memory")


def test_a_look_during_which_a_run_ends_does_not_count(bench, monkeypatch):
    """What that run held was taken from what others use, and is not there any more."""
    monkeypatch.setattr(Queue, "LOOK", 0.0)
    rules = Card(24)
    b = bench(rules)
    first = b.run("A", "A1")
    b.going("A1")

    def look(running):
        monkeypatch.setattr(Queue, "LOOK", 60.0)
        if not running:
            return 6
        b.queue.stop(first)
        until(lambda: first not in b.queue.jobs())
        return 24

    rules.look = look
    second = b.run("B", "B1")
    until(lambda: second.waits and second.waits["for"] == "memory")


def test_the_admin_can_start_a_job_that_waits_for_memory(bench):
    b = bench(Card(6))
    job = b.run("A", "A1")
    until(lambda: job.waits)
    b.queue.start_anyway(job)
    b.going("A1")


def test_a_job_that_cannot_start_fails_and_the_next_one_goes_on(bench, monkeypatch):
    b = bench()
    begin = Queue._begin
    monkeypatch.setattr(
        Queue, "_begin", lambda self, job: begin(self, job) if job.project.name != "A1" else 1 / 0
    )
    broken = b.run("A", "A1")
    b.run("B", "B1")
    b.going("B1")
    assert broken.state == "failed" and "could not start" in broken.error


def test_time_beside_another_run_counts_from_when_it_starts_to_when_it_ends(bench):
    rules = Rules()
    rules.places = 2
    b = bench(rules)
    first = b.run("A", "A1")
    b.going("A1")
    assert first.beside_since is None
    song = b.song("B", "B1")
    (song.root / "run.log").mkdir()  # it cannot be written, so the run cannot start
    failed = b.queue.run(song, "B")
    until(lambda: failed.state == "failed")
    assert first.beside_since is None
    second = b.run("B", "B2")
    b.going("A1", "B2")
    assert first.beside_since is not None and second.beside_since is not None
    b.finish(second)
    b.going("A1")
    until(lambda: second not in b.queue.jobs())
    assert first.beside_since is None and first.beside > 0


def test_a_paused_queue_lets_runs_finish_and_starts_none(bench):
    b = bench()
    first = b.run("A", "A1")
    b.going("A1")
    b.rules.paused = True
    second, light = b.run("B", "B1"), b.run("B", "cpu-1")
    b.finish(first)
    b.going()
    assert second.state == light.state == "queued" and second.waits == {"for": "paused"}
    b.rules.paused = False
    b.queue.look_again()
    b.going("B1", "cpu-1")


def test_the_queue_is_taken_up_after_a_restart(bench, tmp_path):
    rules = Card(20, tmp_path / "queue.json")
    b = bench(rules)
    b.run("A", "A1"), b.run("A", "A2"), b.run("B", "B1")
    b.going("A1")
    b.queue.close()
    kept = read_json(rules.file)
    assert [(j["song"], j["going"]) for j in kept["jobs"]] == [("A1", True), ("A2", False), ("B1", False)]
    b.open()
    # The song that was going goes on first, although its owner has used the card.
    b.going("A1")
    assert [j.project.name for j in b.queue.turns()] == ["A1", "B1", "A2"]


def test_a_song_that_cannot_be_read_stops_neither_the_queue_nor_the_next_start(bench, tmp_path):
    from music_maker.studio.rules import ServerRules

    folder = tmp_path / ".server"
    b = bench(ServerRules(folder))
    b.run("A", "A1"), b.run("B", "B1"), b.run("C", "C1")
    b.going("A1")
    broken = b.song("B", "B1").root / "settings.json"
    broken.write_text("")  # cut short with the current
    assert {j.project.name for j in b.queue.turns()} == {"A1", "B1", "C1"}
    b.queue.close()
    (b.song("B", "B1").root / "project.json").write_text("")
    b.open()
    assert [j.project.name for j in b.queue.turns()] == ["A1", "C1"]
    b.queue.close()
    (folder / "queue.json").write_text("")
    b.open()
    assert not b.queue.jobs()


def test_a_song_deleted_while_it_runs_keeps_what_it_was_made_with(tmp_path):
    project = Project(tmp_path / "tune")
    write_json(project.root / "project.json", {"title": "Tune", "duration": 100.0})
    write_json(project.root / "settings.json", {"mode": "fast"})
    job = Job(project)
    assert chosen_for(job).mode == "fast"
    project.delete()
    assert chosen_for(job).mode == "fast"


def test_a_run_that_has_just_ended_is_not_taken_up_again(bench, tmp_path):
    b = bench(Card(20, tmp_path / "queue.json"))
    job = b.run("A", "A1")
    b.going("A1")
    job.state = "failed"  # while its process is still leaving
    b.queue.close()
    assert read_json(b.rules.file)["jobs"] == []


@pytest.mark.parametrize(
    "error",
    [
        MemoryError(),
        type("OutOfMemoryError", (RuntimeError,), {})("CUDA out of memory."),
        RuntimeError("MPS backend out of memory (MPS allocated: 5.10 GB)"),
        RuntimeError("Attempted to access the data pointer on an invalid python storage."),
    ],
)
def test_too_little_memory_is_said_in_words(error):
    assert "ran out of memory" in explain(error)
    assert explain(RuntimeError("something else")) is None


def test_stopping_a_waiting_job_takes_it_out_and_a_running_one_frees_the_place(bench):
    b = bench()
    first, second, third = b.run("A", "A1"), b.run("B", "B1"), b.run("C", "C1")
    b.going("A1")
    b.queue.stop(second)
    b.queue.stop(first)
    assert first.process.poll() is not None
    b.going("C1")
    assert (first.state, second.state, third.state) == ("stopped", "stopped", "running")


# --- what is learned ---


def test_a_job_that_cannot_be_followed_fails_and_frees_the_place(bench, monkeypatch):
    b = bench()
    first = b.run("A", "A1")
    b.run("B", "B1")
    b.going("A1")
    monkeypatch.setattr(Queue, "_learn", lambda *a: 1 / 0)
    b.finish(first)
    b.going("B1")
    assert first.state == "failed" and "run.log" in first.error


def test_a_finished_step_is_learned_and_one_with_a_download_is_not(bench, tmp_path):
    b = bench()
    job = b.run("A", "A1")
    b.going("A1")
    b.finish(job)
    until(lambda: job not in b.queue.jobs())
    assert (job.held, job.peak) == (5, 7) and job.expected == pytest.approx(60)
    [(key, points)] = read_json(tmp_path / FILE).items()
    assert key == "notes_mix cuda quality muscriptor" and points[0][0] == 100
    job.downloaded = True
    b.queue._learn(job, "separate", 50.0, 0.0)
    assert len(read_json(tmp_path / FILE)) == 1


@pytest.mark.parametrize(
    "beside, learned", [(0.0, "separate cuda"), (95.0, "separate cuda shared"), (50.0, None)]
)
def test_steps_beside_another_run_are_learned_apart(bench, tmp_path, beside, learned):
    b = bench()
    job = Job(b.song("A", "A1"), "A", device="cuda", length=100.0)
    b.queue._learn(job, "separate", 100.0, beside)
    file = tmp_path / FILE
    assert (list(read_json(file)) if file.exists() else []) == ([learned] if learned else [])


# --- playing the queue forward ---


def loads(tmp_path, *work):
    return [
        Load(Job(Project(tmp_path / f"{owner}{n}"), owner, number=n), seconds, place)
        for n, (owner, seconds, place) in enumerate(work, 1)
    ]


def named(found):
    return {job.project.name: times for job, times in found.items()}


def test_a_queued_song_starts_when_the_one_before_is_ready(tmp_path):
    running, queued = loads(tmp_path, ("A", 600, True), ("B", 1200, True))
    found = named(forecast([running], [queued], {"A": 600}, 1, 2.0))
    assert found == {"A1": (0, 600), "B2": (600, 1800)}


def test_the_forecast_shares_the_card_in_the_same_way(tmp_path):
    first, *others = loads(tmp_path, ("A", 10, True), ("A", 10, True), ("A", 10, True), ("B", 10, True))
    found = named(forecast([first], others, {"A": 10}, 1, 2.0))
    assert [n for n, _ in sorted(found.items(), key=lambda f: f[1])] == ["A1", "B4", "A2", "A3"]


def test_two_at_once_slow_each_other_only_while_both_run(tmp_path):
    one, two = loads(tmp_path, ("A", 100, True), ("B", 300, True))
    found = named(forecast([], [one, two], {}, 2, 1.5))
    # A needs 100 at 1.5 times: 150. By then B has done 100 of 300, and the rest goes alone.
    assert found["A1"] == (0, pytest.approx(150)) and found["B2"] == (0, pytest.approx(350))


def test_work_for_the_processor_neither_waits_nor_slows(tmp_path):
    busy, light, queued = loads(tmp_path, ("A", 100, True), ("B", 30, False), ("B", 50, True))
    found = named(forecast([busy], [light, queued], {"A": 100}, 1, 2.0))
    assert found == {"A1": (0, 100), "B2": (0, 30), "B3": (100, 150)}


def test_bars_that_are_gone_meanwhile_stop_neither_the_pages_nor_the_queue(bench):
    b = bench(Card(24))
    b.run("A", "A1")
    b.going("A1")
    song = b.song("B", "B1")
    score = song.stage_dir("arrange") / "score.json"
    write_json(score, {"bar_times": [0, 2, 4, 6, 8, 10]})
    job = b.queue.transcribe(song, {"first": 3, "last": 4, "source": "mix", "kinds": ["bass"]}, "B")
    assert job.length == 4 and job.log.name == "bars.log"  # that of the song's run stays
    write_json(score, {"bar_times": [0, 2]})
    assert job in b.queue.turns()


def test_work_that_is_over_is_not_counted_while_the_process_leaves(tmp_path):
    queue = Queue(["none"], Times(tmp_path / FILE))
    bars = Job(Project(tmp_path / "tune"), bars={"first": 1}, length=10.0, state="running", stage="retry")
    bars.began = time.monotonic()
    assert queue.left(bars) > 0
    bars.stage, bars.alone = None, {"retry": 25.0}
    assert queue.left(bars) == 0
    assert queue.left(Job(Project(tmp_path / "tune"), length=100.0, state="stopped")) == 0
    queue.close()


def test_the_forecast_lets_as_many_go_together_as_the_card_does(bench):
    class Full(Card):
        places = 2

        def together(self, jobs, card):
            return 1

    b = bench(Full(24))
    b.run("A", "A1")
    b.going("A1")
    b.rules.paused = True
    second = b.run("B", "B1")
    assert b.queue.turns()[second].starts == pytest.approx(60)


def test_a_song_that_cannot_be_read_spoils_the_times_of_no_other(bench, monkeypatch):
    b = bench()

    def left(self, job):
        if job.owner == "B":
            raise OSError("its files are gone")
        return 60.0

    monkeypatch.setattr(Queue, "left", left)
    b.run("A", "A1"), b.run("B", "B1"), b.run("C", "C1")
    b.going("A1")
    assert {j.project.name for j in b.queue.turns()} == {"A1", "B1", "C1"}


def test_a_run_that_could_not_be_begun_leaves_no_process(bench, monkeypatch):
    b, seen, turns = bench(), [], Queue.turns

    def broken(self):
        begun = [j for j in self._running if j.process and j.owner == "A"]
        if begun:
            seen.extend(j.process for j in begun)
            raise RuntimeError("it could not be read")
        return turns(self)

    monkeypatch.setattr(Queue, "turns", broken)
    failed, other = b.run("A", "A1"), b.run("B", "B1")
    b.going("B1")
    assert failed.state == "failed" and seen[0].wait(10) is not None
    assert other.state == "running"


def test_a_full_disk_does_not_stop_the_queue(bench, monkeypatch, tmp_path):
    b = bench(Card(24, tmp_path / "queue.json"))
    first, second = b.run("A", "A1"), b.run("B", "B1")
    b.going("A1")

    def full(*args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("music_maker.studio.queue.write_json", full)
    monkeypatch.setattr(b.times, "learn", full)
    told = []
    b.queue._changed = lambda job: told.append((job, job in b.queue.jobs()))
    b.rules.over = full
    b.finish(first)
    b.going("B1")
    assert (first.state, second.state) == ("finished", "running")
    time.sleep(0.3)  # until its progress, which may be told a little later, was told
    b.finish(second)
    until(lambda: (second, False) in told)  # the pages still hear that it is over


def test_what_a_run_used_before_a_restart_is_counted(bench, tmp_path):
    file = tmp_path / "queue.json"
    b = bench(Card(24, file))
    job = b.run("A", "A1")
    b.going("A1")
    job.started -= 600
    b.queue.close()
    [[_, seconds]] = read_json(file)["used"]["A"]
    assert seconds >= 600


def test_time_beside_another_run_counts_as_what_it_would_have_taken_alone(tmp_path):
    times = Times(tmp_path / FILE)
    for shared, seconds in ((False, 100), (True, 200)):
        times.learn("notes_mix", Way(), 100, seconds, shared)
    queue = Queue(["none"], times)
    job, moment = Job(Project(tmp_path / "tune"), state="running", stage="notes_mix"), time.monotonic()
    job.began, job.beside_since = moment - 90, moment - 60
    assert queue._now(job).since == pytest.approx(60, abs=1)  # 30 alone, and 60 that count for 30
    job.beside_since, job.beside, job.beside_before = None, 60.0, 60.0  # all in an earlier step
    assert queue._now(job).since == pytest.approx(90, abs=1)
    job.started = moment - 100
    assert queue._share(job)[1] == pytest.approx(70, abs=1)  # what its user is charged
    queue.close()


def test_only_steps_marked_so_use_the_card():
    uses = {s.name for s in song.KNOWN_STAGES.values() if s.gpu}
    assert uses == {
        "separate", "lead_rhythm", "rhythm", "notes_mix", "notes_lineup", "notes_shifted", "notes_stems", "drum_hits",
    }  # fmt: skip
    assert Way().device == "cuda"
