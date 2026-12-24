"""The queue: what is done now, what comes next, and when it will be ready.

Songs, and bars transcribed again, are done by worker processes, so that stopping
one frees the graphics card for certain and the server never loads a model.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .. import song
from ..config import shown
from ..pipeline import Pipeline
from ..project import Project
from ..settings import Settings, load
from ..storage import read_json, write_json
from ..timing import RETRY, Now, Times, Way
from . import computer

# A job is active in the first two, and over in the others.
DAY = 24 * 60 * 60
STATES = ("queued", "running", "waiting", "finished", "failed", "stopped")
OWNER = "admin"
# Ctrl+C reaches every process of the terminal. A worker that died of it before the queue was
# closed would count as a run that failed, and not go on at the next start.
APART = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
)


@dataclass(eq=False)
class Job:
    project: Project
    owner: str = OWNER
    # Bars to transcribe again (source, first, last, kinds); None for a run of the song.
    bars: dict | None = None
    number: int = 0  # grows with every job
    # Whether it uses the graphics card, and so takes one of the places.
    place: bool = True
    # It was going when the server stopped, so it goes on first.
    resumed: bool = False
    # Started by the admin although the graphics memory did not seem enough.
    anyway: bool = False
    state: str = STATES[0]
    # Why it does not start: {"for": "place" | "memory" | "paused", ...}.
    waits: dict | None = None
    stage: str | None = None
    fraction: float = 0.0
    message: str = ""
    error: str | None = None
    unexpected: bool = False  # nobody foresaw the error, so it says little to who reads it
    device: str | None = None  # "cuda" or "cpu", told by the worker
    download: dict | None = None  # a model being downloaded: name, done, total, checking
    seconds: dict[str, float] = field(default_factory=dict)  # finished steps of this run
    held: int = 0  # bytes of graphics memory it has now
    peak: int = 0
    notes: list[dict] | None = None  # what was heard in the bars transcribed again
    expected: float = 0.0  # seconds, when it started
    started: float = 0.0
    took: float = 0.0
    fetched: bool = False  # it had to download a model
    process: subprocess.Popen | None = None
    # About the running step: when it began, whether a model was downloaded, seconds beside another run.
    began: float = 0.0
    downloaded: bool = False
    beside: float = 0.0
    beside_since: float | None = None

    @property
    def active(self) -> bool:
        return self.state in STATES[:2]

    def as_json(self) -> dict:
        return {
            "state": self.state,
            "waits": self.waits if self.state == "queued" else None,
            "stage": self.stage,
            "fraction": round(self.fraction, 4),
            "message": self.message,
            "error": self.error,
            "seconds": self.seconds,
            "device": self.device,
            "download": self.download if self.state == "running" else None,
        }


class Rules:
    """How the studio of one person queues: one song at a time, and bars transcribed again at once."""

    places = 1
    paused = False
    # Where the queue is kept, to be taken up again after a restart.
    file: Path | None = None

    def takes_place(self, job: Job) -> bool:
        return job.place and job.bars is None

    def look(self) -> object | None:
        """The graphics card as it is now, for ``room``; None when it does not matter."""
        return None

    def room(self, job: Job, running: list[Job], card: object | None) -> dict | None:
        """Why the job does not fit on the card, or None."""
        return None

    def over(self, job: Job) -> None:
        """A job has ended, in any way."""


@dataclass(frozen=True)
class Load:
    """A job as far as the forecast goes."""

    job: Job
    seconds: float  # of work left, alone on the graphics card
    place: bool


@dataclass(frozen=True)
class Turn:
    """Where an active job is in the queue."""

    before: list[Job]  # those that start earlier, or have started
    starts: float  # seconds from now
    ends: float


def next_start(
    waiting: list[Job], busy: int, places: int, used: dict[str, float], takes_place: Callable[[Job], bool]
) -> Job | None:
    """The job that starts now, if any: one that needs no place or, while one is free, that of the
    user who has used the graphics card least; then the one queued first."""
    free = next((j for j in waiting if not takes_place(j)), None)
    if free or busy >= places:
        return free
    return min(waiting, key=lambda j: (not j.resumed, used.get(j.owner, 0.0), j.number), default=None)


def forecast(
    running: list[Load], waiting: list[Load], used: dict[str, float], places: int, slowdown: float
) -> dict[Job, tuple[float, float]]:
    """In how many seconds each job starts and ends, playing the queue forward."""
    used, now, found = dict(used), 0.0, {}
    going = [[load, load.seconds, 0.0] for load in running]
    left = {load.job: load for load in waiting}
    while going or left:
        while True:
            busy = sum(g[0].place for g in going)
            job = next_start(list(left), busy, max(places, 1), used, lambda j: left[j].place)
            if job is None:
                break
            load = left.pop(job)
            going.append([load, load.seconds, now])
            if load.place:
                used[job.owner] = used.get(job.owner, 0.0) + load.seconds
        crowded = sum(g[0].place for g in going) > 1

        def pace(g, crowded=crowded) -> float:
            return slowdown if g[0].place and crowded else 1.0

        step = min(g[1] * pace(g) for g in going)
        now += step
        for g in going:
            g[1] -= step / pace(g)
        for g in [g for g in going if g[1] <= 1e-6]:
            found[g[0].job] = (g[2], now)
            going.remove(g)
    return found


class Queue:
    """Does jobs in turns. ``command`` starts the worker; the song's folder follows."""

    # Seconds between two looks at the graphics card while a job waits for its memory.
    LOOK = 5.0

    def __init__(
        self,
        command: Sequence[str],
        times: Times,
        changed: Callable[[Job], None] = lambda job: None,
        rules: Rules | None = None,
        find: Callable[[str, str], Project | None] = lambda owner, name: None,
    ):
        """``find`` gives the song of a user by name, to take up a kept queue again."""
        self._command, self.times, self._changed, self.rules = list(command), times, changed, rules or Rules()
        # The last run of each song, by its folder: two people may have songs of the same name.
        self._runs: dict[Path, Job] = {}
        self._waiting: list[Job] = []
        self._running: list[Job] = []
        # When each job that took a place ended, and for how many seconds it had it, by user.
        self._used: dict[str, list[list[float]]] = {}
        self._number = 0
        self._wake = threading.Condition()
        self._closed = False
        self._restore(find)
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    # --- asking ---

    def of(self, project: Project) -> Job | None:
        """The last run of a song."""
        return self._runs.get(project.root)

    def jobs(self) -> list[Job]:
        """Those running, then those waiting, by when they were queued. ``turns`` has the order."""
        with self._wake:
            return [*self._running, *self._waiting]

    def busy(self, project: Project) -> bool:
        """Whether anything is being done to a song."""
        return any(j.project.root == project.root for j in self.jobs())

    def left(self, job: Job) -> float:
        """Seconds of work until it ends or stops at a question."""
        length = job.project.info["duration"]
        if job.bars is not None:
            way = way_of(load(job.project), job.device)
            since = time.monotonic() - job.began if job.state == "running" else 0.0
            return self.times.left(way, length_of(job), [RETRY], Now(RETRY, since, job.fraction))
        pipeline, chosen = song.make_pipeline(job.project), load(job.project)
        until, _ = pipeline.ahead(bool(chosen.auto))
        return self.times.left(way_of(chosen, job.device), length, until, now(job))

    def turns(self) -> dict[Job, Turn]:
        """The queue played forward: when each active job starts and ends."""
        with self._wake:
            running, waiting, used = list(self._running), list(self._waiting), self._shares()
        if not running and not waiting:
            return {}
        takes = self.rules.takes_place

        def loads(jobs):
            return [Load(j, self.left(j), takes(j)) for j in jobs]

        found = forecast(loads(running), loads(waiting), used, self.rules.places, self.times.slowdown())
        order = sorted(waiting, key=lambda j: (found[j][0], j.number))
        in_order = [*running, *order]
        return {
            job: Turn([] if job in running else in_order[: in_order.index(job)], *found[job])
            for job in in_order
        }

    # --- changing ---

    def run(self, project: Project, owner: str = OWNER) -> Job:
        """Process a song as its settings say. One already waiting or running stays as it is."""
        with self._wake:
            current = self._runs.get(project.root)
            if current and current.active:
                return current
            job = self._runs[project.root] = self._add(Job(project, owner, place=uses_card(project)))
        self._tell()
        return job

    def transcribe(self, project: Project, bars: dict, owner: str = OWNER) -> Job:
        """Transcribe a few bars again; the notes will be in the job."""
        with self._wake:
            job = self._add(Job(project, owner, bars=bars))
        self._tell()
        return job

    def _add(self, job: Job) -> Job:
        self._number += 1
        job.number = self._number
        self._waiting.append(job)
        self._keep()
        self._wake.notify()
        return job

    def stop(self, job: Job | None) -> None:
        """Returns when its process is gone."""
        with self._wake:
            if job is None or not job.active:
                return
            job.state = "stopped"
            if job in self._waiting:
                self._waiting.remove(job)
            process = job.process
            self._keep()
            self._wake.notify()
        if process:
            end(process)
        self._tell(job)

    def stop_all(self, project: Project) -> None:
        for job in self.jobs():
            if job.project.root == project.root:
                self.stop(job)

    def forget(self, project: Project) -> None:
        """Drop what is remembered of a song that is gone. It must have no active run."""
        with self._wake:
            self._runs.pop(project.root, None)

    def look_again(self) -> None:
        """The rules changed."""
        with self._wake:
            self._wake.notify()
        self._tell()

    def _tell(self, *also: Job) -> None:
        """The queue moved, so what every page says about when a song is ready changed."""
        for job in dict.fromkeys([*also, *self.jobs()]):
            self._changed(job)

    def start_anyway(self, job: Job) -> None:
        """Do not wait for graphics memory."""
        job.anyway = True
        self.look_again()

    def close(self) -> None:
        """Stop everything. A kept queue stays as it was, to be taken up at the next start."""
        with self._wake:
            self._closed = True
            self._wake.notify()
        for job in self.jobs():
            self.stop(job)

    # --- keeping ---

    def _keep(self) -> None:
        if self.rules.file is None or self._closed:
            return
        runs = [j for j in [*self._running, *self._waiting] if j.bars is None and j.active]
        kept = [
            {"owner": j.owner, "song": j.project.name, "going": j.state == "running" or j.resumed}
            for j in runs
        ]
        write_json(self.rules.file, {"used": self._used, "jobs": kept})

    def _restore(self, find: Callable[[str, str], Project | None]) -> None:
        if self.rules.file is None or not self.rules.file.exists():
            return
        kept = read_json(self.rules.file)
        self._used = kept["used"]
        for entry in kept["jobs"]:
            project = find(entry["owner"], entry["song"])
            if project:
                job = Job(project, entry["owner"], place=uses_card(project), resumed=entry["going"])
                self._number += 1
                job.number = self._number
                self._waiting.append(job)
                self._runs[project.root] = job

    def _shares(self) -> dict[str, float]:
        """Seconds each user had a place in the last day, a running job with all it is expected to take."""
        now = time.time()
        used = {owner: sum(s for end, s in ends if now - end < DAY) for owner, ends in self._used.items()}
        for job in self._running:
            if self.rules.takes_place(job):
                since = time.monotonic() - job.started
                used[job.owner] = used.get(job.owner, 0.0) + max(job.expected, since)
        return used

    def _charge(self, job: Job) -> None:
        now = time.time()
        ends = [e for e in self._used.get(job.owner, []) if now - e[0] < DAY]
        self._used[job.owner] = [*ends, [round(now), round(job.took, 1)]]

    # --- doing ---

    def _work(self) -> None:
        while not self._closed:
            try:
                self._step()
            except Exception:
                # One thread starts everything: whatever goes wrong with one job, the others go on.
                logging.getLogger(__name__).exception("The queue could not go on")
                time.sleep(1)

    def _step(self) -> None:
        with self._wake:
            asks = any(self.rules.takes_place(j) for j in self._waiting)
        card = self.rules.look() if asks else None  # may take a moment, so nobody waits for it
        told: list[Job] = []
        with self._wake:
            if self._closed:
                return
            job = self._pick(card, told)
            if job is None and not told:
                memory = any(j.waits and j.waits["for"] == "memory" for j in self._waiting)
                self._wake.wait(self.LOOK if memory else None)
                return
            if job:
                self._waiting.remove(job)
                try:
                    self._begin(job)
                except Exception as e:  # its files are gone or cannot be read
                    logging.getLogger(__name__).exception("%s could not start", job.project.name)
                    job.state, job.error = "failed", f"The run could not start: {e}"
                    self._running = [j for j in self._running if j is not job]
                    self._keep()
        if job is None:
            for other in told:
                self._changed(other)
        else:
            self._tell(job)
            if job.process:
                threading.Thread(target=self._follow, args=(job,), daemon=True).start()

    def _pick(self, card: object | None, told: list[Job]) -> Job | None:
        """The job to start now, if any. Says of each of the others what it waits for."""
        rules, chosen, short = self.rules, None, None
        busy = [j for j in self._running if rules.takes_place(j)]
        if not rules.paused:
            chosen = next_start(self._waiting, len(busy), rules.places, self._shares(), rules.takes_place)
            if chosen and rules.takes_place(chosen) and not chosen.anyway:
                short = rules.room(chosen, busy, card)
        for job in self._waiting:
            waits = {"for": "paused" if rules.paused else "place"}
            if job is chosen:
                waits = {"for": "memory", **short} if short else job.waits
            if job.waits != waits:
                job.waits = waits
                told.append(job)
        return None if short else chosen

    def _begin(self, job: Job) -> None:
        job.state, job.waits, job.started = "running", None, time.monotonic()
        self._running.append(job)
        self._note_company()
        self._keep()
        arguments = [str(job.project.root)] + ([] if job.bars is None else [json.dumps(job.bars)])
        # The log of a run stays with the song; bars transcribed again do not write over it.
        log = job.project.root / ("run.log" if job.bars is None else "bars.log")
        with log.open("w", encoding="utf-8") as errors:
            job.process = subprocess.Popen(
                [*self._command, *arguments],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errors,
                encoding="utf-8",
                **APART,
            )
        job.expected = self.turns()[job].ends

    def _note_company(self) -> None:
        """Count the time each running step spends beside another job on the graphics card."""
        moment = time.monotonic()
        using = [j for j in self._running if j.place]
        for job in using:
            if len(using) > 1 and job.beside_since is None:
                job.beside_since = moment
            elif len(using) < 2 and job.beside_since is not None:
                job.beside += moment - job.beside_since
                job.beside_since = None

    def _follow(self, job: Job) -> None:
        try:
            self._listen(job)
        except Exception:
            # Whatever goes wrong here, the place is freed and the job does not look busy for ever.
            logging.getLogger(__name__).exception("The run of %s could not be followed", job.project.name)
        finally:
            end(job.process)
        if job.state == "running":
            job.unexpected = True
            job.state = "failed"
            job.error = (
                f"The run ended unexpectedly. The details are in {shown(job.project.root / 'run.log')}."
            )
        job.took = time.monotonic() - job.started
        with self._wake:
            self._running.remove(job)
            if self.rules.takes_place(job):
                self._charge(job)
            self._note_company()
            self._keep()
            self._wake.notify()
        self.rules.over(job)
        self._tell(job)

    def _listen(self, job: Job) -> None:
        told = 0.0
        later = None  # tells of progress that came too soon after the last time
        for text in job.process.stdout:
            event = json.loads(text)
            moment = time.monotonic()
            if job.state != "running":
                continue
            job.held = event.get("held", job.held)
            job.peak = max(job.peak, job.held, event.get("peak", 0))
            match event["kind"]:
                case "device":
                    job.device = event["device"]
                case "start":
                    job.stage, job.fraction, job.message, job.began = event["stage"], 0.0, "", moment
                    job.download, job.downloaded, job.beside = None, False, 0.0
                    if job.beside_since is not None:
                        job.beside_since = moment
                case "download":
                    job.download, job.downloaded, job.fetched = event["download"], True, True
                case "progress":
                    job.fraction, job.message = event["fraction"], event["message"]
                    if moment - told < 0.25:
                        # Told a moment later, not dropped: the next event may be minutes away.
                        if not (later and later.is_alive()):
                            later = threading.Timer(told + 0.25 - moment, self._changed, [job])
                            later.daemon = True
                            later.start()
                        continue
                case "done":
                    job.download = None
                    job.seconds[event["stage"]] = round(moment - job.began, 1)
                    self._learn(job, event["stage"], moment)
                    job.stage = None
                    self._tell(job)  # what a step took corrects what the next ones will take
                    continue
                case "notes":
                    job.notes = event["notes"]
                case "waiting" | "finished":
                    job.state, job.stage = event["kind"], None
                case "error":
                    job.unexpected = event.get("unexpected", False)
                    job.state, job.error = "failed", event["message"]
                case _:
                    continue
            told = moment
            self._changed(job)

    def _learn(self, job: Job, step: str, moment: float) -> None:
        if job.downloaded:
            return  # the time of a download says nothing of the next time
        took = moment - job.began
        beside = job.beside + (moment - job.beside_since if job.beside_since is not None else 0.0)
        if took > 0 and 0.1 < beside / took < 0.9:
            return  # neither alone nor beside another
        length = job.project.info["duration"] if job.bars is None else length_of(job)
        shared = took > 0 and beside / took >= 0.9
        self.times.learn(step, way_of(load(job.project), job.device), length, took, shared)


def way_of(chosen: Settings, device: str | None) -> Way:
    """``device`` is None until the worker has told it."""
    return Way(chosen.mode, chosen.models, device or computer.device(wait=False) or "cuda")


def now(job: Job | None) -> Now:
    """How far a run is, for the time it has left."""
    if job is None or job.state != "running":
        return Now()
    return Now(job.stage, time.monotonic() - job.began, job.fraction, job.seconds)


def uses_card(project: Project) -> bool:
    """Whether a run would do anything on the graphics card."""
    pipeline: Pipeline = song.make_pipeline(project)
    names, _ = pipeline.ahead(bool(load(project).auto))
    return any(song.KNOWN_STAGES[name].gpu for name in names)


def length_of(job: Job) -> float:
    """Seconds of music of the bars to transcribe again."""
    times = read_json(job.project.stage_dir("arrange") / "score.json")["bar_times"]
    return times[job.bars["last"] + 1] - times[job.bars["first"]]


def end(process: subprocess.Popen) -> None:
    """Closing stdin asks the worker to leave; after a moment it is made to."""
    try:
        process.stdin.close()
    except OSError:
        pass
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
