"""The queue: what is done now, what comes next, and when it will be ready.

Songs, and bars transcribed again, are done by worker processes, so that stopping
one frees the graphics card for certain and the server never loads a model.
"""

from __future__ import annotations

import json
import logging
import math
import os
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .. import song
from ..config import PAGE_SECONDS, SHEET_SECONDS, shown
from ..project import Project
from ..settings import Settings, load
from ..sheet import limits
from ..storage import read_json, write_json
from ..timing import RETRY, Now, Times, Way
from . import computer
from .accounts import ADMIN

# A job is active in the first two, and over in the others.
DAY = 24 * 60 * 60
STATES = ("queued", "running", "waiting", "finished", "failed", "stopped")
STOP_FIRST = "Stop the run before changing this song."
# Sheets read at once. They wait for no graphics card, but each is a process, and people drop a whole folder.
SHEETS = 2
# Why a run of a sheet ended itself, by its exit code.
TOO_MUCH = {
    limits.NO_MEMORY: limits.TOO_MUCH_MEMORY,
    limits.NO_TIME: "This sheet takes longer to read than this server allows.",
}
# Ctrl+C reaches every process of the terminal. A worker that died of it before the queue was
# closed would count as a run that failed, and not go on at the next start.
APART = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
)


logger = logging.getLogger(__name__)


@dataclass(eq=False)
class Job:
    project: Project
    owner: str = ADMIN
    # Bars to transcribe again (source, first, last, kinds); None for a run of the song.
    bars: dict | None = None
    length: float = 0.0  # seconds of music, or pages of a sheet
    sheet: bool = False
    pictures: float = 0.0  # which share of its pages are pictures
    # What the song is made with, as last read: see ``chosen_for``.
    chosen: Settings = field(default_factory=Settings)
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
    device: str | None = None  # "cuda", "mps" or "cpu", told by the worker
    download: dict | None = None  # a model being downloaded: name, done, total, checking
    # The finished steps of this run: what they took, and what they would have without another run beside.
    seconds: dict[str, float] = field(default_factory=dict)
    alone: dict[str, float] = field(default_factory=dict)
    held: int = 0  # bytes of graphics memory it has now
    peak: int = 0
    notes: list[dict] | None = None  # what was heard in the bars transcribed again
    expected: float = 0.0  # seconds until it ends, as forecast when it started
    # Seconds it has left, and takes in all, on a card of its own, when last worked out.
    work: float = 0.0
    whole: float = 0.0
    started: float = 0.0
    took: float = 0.0
    fetched: bool = False  # it had to download a model
    process: subprocess.Popen | None = None
    # Seconds beside another job on the graphics card, and since when it is beside one now.
    beside: float = 0.0
    beside_since: float | None = None
    # About the running step: when it began, how much of ``beside`` was before it, whether a model was downloaded.
    began: float = 0.0
    beside_before: float = 0.0
    downloaded: bool = False

    @property
    def active(self) -> bool:
        return self.state in STATES[:2]

    @property
    def log(self) -> Path:
        """What a run says stays with the song; bars transcribed again do not write over it."""
        return self.project.root / ("run.log" if self.bars is None else "bars.log")

    def spent(self) -> float:
        """Seconds of work done."""
        return sum(self.seconds.values()) + (time.monotonic() - self.began if self.stage else 0.0)

    def as_json(self) -> dict:
        return {
            "state": self.state,
            "active": self.active,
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
    # The longest a page of a sheet may take, and a whole run of one, in seconds.
    page_seconds: float | None = None
    sheet_seconds: float | None = None
    picture_seconds: float = 0.0  # more for each page that is a picture

    def takes_place(self, job: Job) -> bool:
        return job.place and job.bars is None

    def look(self, running: list[Job]) -> object | None:
        """The graphics card as it is now, for ``room``; None when it does not matter."""
        return None

    def room(self, job: Job, running: list[Job], card: object | None) -> dict | None:
        """Why the job does not fit on the card, or None."""
        return None

    def together(self, jobs: list[Job], card: object | None) -> int:
        """How many of these, in this order, can have a place at once."""
        return self.places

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
    """The job that starts now, if any: one that needs no place or, while one is free, one that does.
    Of several it is that of the user who has used the least; then the one queued first."""

    def turn(job: Job) -> tuple:
        return not job.resumed, used.get(account(job), 0.0), job.number

    free = [j for j in waiting if not takes_place(j)]
    if free or busy >= places:
        # What is no sheet starts at once anyway, whoever asks.
        return min(free, key=lambda j: (j.sheet, *turn(j)), default=None)
    return min(waiting, key=turn, default=None)


def account(job: Job) -> str:
    """Where the time of a job is counted. Sheets have their own: they wait only for each other, so hours
    of the graphics card are no reason to wait longer for one, nor the other way round."""
    return f"{job.owner} (sheets)" if job.sheet else job.owner


def startable(waiting: list[Job], running: list[Job]) -> list[Job]:
    """Those waiting, without the sheets while enough of them are being read."""
    full = sum(j.sheet for j in running) >= SHEETS
    return [j for j in waiting if not (full and j.sheet)]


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
            ready = startable(list(left), [g[0].job for g in going])
            job = next_start(ready, busy, max(places, 1), used, lambda j: left[j].place)
            if job is None:
                break
            load = left.pop(job)
            going.append([load, load.seconds, now])
            if load.place or job.sheet:
                used[account(job)] = used.get(account(job), 0.0) + load.seconds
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
        # When each job that waits for a turn ended, and the seconds it took, by ``account``.
        self._used: dict[str, list[list[float]]] = {}
        self._number = 0
        # The graphics card when it was last looked at, and when that was.
        self._card: object | None = None
        self._looked = -math.inf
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
        """Seconds of work until it ends or stops at a question, on a card of its own."""
        if not job.active:
            return 0.0  # its process is leaving
        chosen = chosen_for(job)
        ahead = [RETRY] if job.bars is not None else steps_ahead(job.project, chosen)
        steps = [s for s in ahead if s not in job.alone]
        return self.times.left(
            way_of(chosen, job.device, job.sheet, job.pictures), job.length, steps, self._now(job)
        )

    def _now(self, job: Job) -> Now:
        """How far a job is, in seconds it would have taken alone."""
        if job.state != "running":
            return Now()
        since = time.monotonic() - job.began if job.stage else 0.0
        return Now(job.stage, self._alone(since, _beside(job) - job.beside_before), job.fraction, job.alone)

    def _alone(self, seconds: float, beside: float) -> float:
        """What work would have taken without another run beside it for some of the time."""
        return max(seconds - beside * (1 - 1 / self.times.slowdown()), 0.0)

    def turns(self) -> dict[Job, Turn]:
        """The queue played forward: when each active job starts and ends."""
        with self._wake:
            running, waiting = list(self._running), list(self._waiting)
        if not running and not waiting:
            return {}
        takes = self.rules.takes_place

        def loads(jobs):
            for job in jobs:
                try:
                    job.work = self.left(job)
                except Exception:  # its files are being changed or are gone: that is about this job alone
                    logger.exception("What is left of %s could not be worked out", job.project.name)
            return [Load(j, j.work, takes(j)) for j in jobs]

        places = self.rules.together([j for j in [*running, *waiting] if takes(j)], self._card)
        going = loads(running)
        for job in running:
            job.whole = self._share(job)[1] + job.work
        found = forecast(going, loads(waiting), self._shares(running), places, self.times.slowdown())
        order = sorted(waiting, key=lambda j: (found[j][0], j.number))
        in_order = [*running, *order]
        return {
            job: Turn([] if job in running else in_order[: in_order.index(job)], *found[job])
            for job in in_order
        }

    # --- changing ---

    def run(self, project: Project, owner: str = ADMIN) -> Job:
        """Process a song as its settings say. One already waiting or running stays as it is."""
        with self._wake:
            current = self._runs.get(project.root)
            if current and current.active:
                return current
            job = self._runs[project.root] = self._add(run_of(project, owner))
        self._tell()
        return job

    def transcribe(
        self, project: Project, bars: dict, owner: str = ADMIN, most: int | None = None
    ) -> Job | None:
        """Transcribe a few bars again; the notes will be in the job. None when the owner has ``most`` already."""
        # Now: the song's bars may change while these wait.
        times = read_json(project.stage_dir("arrange") / "score.json")["bar_times"]
        length = times[bars["last"] + 1] - times[bars["first"]]
        with self._wake:
            theirs = [j for j in [*self._running, *self._waiting] if j.bars and j.owner == owner]
            if most is not None and len(theirs) >= most:
                return None
            job = self._add(Job(project, owner, bars=bars, length=length, chosen=load(project)))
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
            self._keep()  # without the runs that have just ended, whose process may still be leaving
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
        # With what the running ones have used so far: they may not end before the server does.
        used = {owner: list(ends) for owner, ends in self._used.items()}
        for job in self._running:
            if self._counts(job):
                used.setdefault(account(job), []).append(self._share(job))
        anyhow(write_json, self.rules.file, {"used": used, "jobs": kept})

    def _counts(self, job: Job) -> bool:
        """Whether what it takes puts its owner behind others."""
        return job.sheet or self.rules.takes_place(job)

    def _share(self, job: Job) -> list[float]:
        """When it had its place until now, and for how many seconds, beside nobody."""
        return [round(time.time()), round(self._alone(time.monotonic() - job.started, _beside(job)), 1)]

    def _restore(self, find: Callable[[str, str], Project | None]) -> None:
        if self.rules.file is None or not self.rules.file.exists():
            return
        try:
            kept = read_json(self.rules.file)
        except ValueError:  # cut short with the current: the songs are there, and can be run again
            logger.exception("The queue of the last time could not be read")
            return
        self._used = kept["used"]
        for entry in kept["jobs"]:
            project = find(entry["owner"], entry["song"])
            if project:
                try:
                    job = run_of(project, entry["owner"], resumed=entry["going"])
                except Exception:  # one song that cannot be read must not keep the server from starting
                    logger.exception("The run of %s could not be taken up again", project.name)
                    continue
                self._number += 1
                job.number = self._number
                self._waiting.append(job)
                self._runs[project.root] = job

    def _today(self, whose: str) -> list[list[float]]:
        """What an account had in the last day."""
        now = time.time()
        return [e for e in self._used.get(whose, []) if now - e[0] < DAY]

    def _shares(self, running: list[Job]) -> dict[str, float]:
        """Seconds each account had in the last day, a running job with all it is expected to take."""
        used = {whose: sum(seconds for _, seconds in self._today(whose)) for whose in self._used}
        for job in running:
            if self._counts(job):
                used[account(job)] = used.get(account(job), 0.0) + max(self._share(job)[1], job.whole)
        return used

    def _charge(self, job: Job) -> None:
        self._used[account(job)] = [*self._today(account(job)), self._share(job)]

    # --- doing ---

    def _work(self) -> None:
        while not self._closed:
            try:
                self._step()
            except Exception:
                # One thread starts everything: whatever goes wrong with one job, the others go on.
                logger.exception("The queue could not go on")
                time.sleep(1)

    def _step(self) -> None:
        with self._wake:
            asks = any(self.rules.takes_place(j) for j in self._waiting)
            running = [j for j in self._running if j.state == "running"]
        # Not more often, whatever wakes the queue: other programs change what they use all the time.
        if asks and time.monotonic() - self._looked >= self.LOOK:
            card = self.rules.look(running)  # may take a moment, so nobody waits for it
            with self._wake:
                if any(j.state != "running" for j in running):
                    return  # is what it held still taken? Look again
                self._card, self._looked = card, time.monotonic()
        told: list[Job] = []
        with self._wake:
            if self._closed:
                return
            job = self._pick(self._card, told)
            if job is None and not told:
                memory = any(j.waits and j.waits["for"] == "memory" for j in self._waiting)
                self._wake.wait(max(self._looked + self.LOOK - time.monotonic(), 0.01) if memory else None)
                return
            if job:
                self._waiting.remove(job)
                try:
                    self._begin(job)
                except Exception as e:  # its files are gone or cannot be read
                    logger.exception("%s could not start", job.project.name)
                    if job.process:
                        job.process.kill()
                        job.process = None
                    job.state, job.error = "failed", f"The run could not start: {e}"
                    self._running = [j for j in self._running if j is not job]
                    self._note_company()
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
            used = self._shares(self._running)
            ready = startable(self._waiting, self._running)
            chosen = next_start(ready, len(busy), rules.places, used, rules.takes_place)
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
        whole = self.rules.sheet_seconds
        if whole and job.sheet:
            whole += self.rules.picture_seconds * job.length * job.pictures
        most = {PAGE_SECONDS: self.rules.page_seconds, SHEET_SECONDS: whole}
        with job.log.open("w", encoding="utf-8") as errors:
            job.process = subprocess.Popen(
                [*self._command, *arguments],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errors,
                encoding="utf-8",
                env={**os.environ, **{name: str(limit) for name, limit in most.items() if limit}},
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
            logger.exception("The run of %s could not be followed", job.project.name)
        finally:
            end(job.process)
        if job.state == "running":
            known = TOO_MUCH.get(job.process.returncode)
            job.unexpected = known is None
            job.state = "failed"
            job.error = known or f"The run ended unexpectedly. The details are in {shown(job.log)}."
        job.took = time.monotonic() - job.started
        with self._wake:
            if self._counts(job):
                self._charge(job)
            self._running.remove(job)
            self._note_company()
            self._looked = -math.inf  # what it held is free
            self._keep()
            self._wake.notify()
        anyhow(self.rules.over, job)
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
                    job.download, job.downloaded, job.beside_before = None, False, _beside(job)
                case "download":
                    job.download = event["download"]  # None when it ends
                    job.downloaded = job.fetched = True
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
                    took, beside = moment - job.began, _beside(job) - job.beside_before
                    job.seconds[event["stage"]] = round(took, 1)
                    job.alone[event["stage"]] = self._alone(took, beside)
                    self._learn(job, event["stage"], took, beside)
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

    def _learn(self, job: Job, step: str, took: float, beside: float) -> None:
        if job.downloaded:
            return  # the time of a download says nothing of the next time
        if took > 0 and 0.1 < beside / took < 0.9:
            return  # neither alone nor beside another
        shared = took > 0 and beside / took >= 0.9
        way = way_of(chosen_for(job), job.device, job.sheet, job.pictures)
        anyhow(self.times.learn, step, way, job.length, took, shared)


def _beside(job: Job) -> float:
    """Seconds it has spent beside another job on the graphics card."""
    since = job.beside_since  # another thread may end it at any moment
    return job.beside + (0.0 if since is None else time.monotonic() - since)


def anyhow(what: Callable, *args) -> None:
    """For what is only remembered: when it cannot be, as on a full disk, the work goes on."""
    try:
        what(*args)
    except OSError:
        logger.exception("The queue could not save what it learned")


def run_of(project: Project, owner: str, resumed: bool = False) -> Job:
    chosen = load(project)
    place = any(song.KNOWN_STAGES[name].gpu for name in steps_ahead(project, chosen))
    sheet = not project.has_sound
    return Job(
        project,
        owner,
        length=project.length,
        sheet=sheet,
        pictures=project.pictures,
        chosen=chosen,
        place=place,
        resumed=resumed,
    )


def chosen_for(job: Job) -> Settings:
    """What its song is made with. The run itself may settle the models, so it is read again; when
    it cannot be read, what was read last holds, and the others in the queue notice nothing."""
    try:
        found = load(job.project)
    except (OSError, ValueError, TypeError):
        logger.warning("The settings of %s cannot be read", job.project.name)
    else:
        if (job.project.root / "project.json").exists():  # else it was deleted, and these are of no song
            job.chosen = found
    return job.chosen


def way_of(chosen: Settings, device: str | None, sheet: bool = False, pictures: float = 0.0) -> Way:
    """``device`` is None until the worker has told it. For a sheet it is never asked."""
    if sheet:
        return Way(sheet=True, pictures=pictures)
    return Way(chosen.mode, chosen.models, device or computer.device(wait=False) or "cuda")


def steps_ahead(project: Project, chosen: Settings) -> list[str]:
    """What a run would do before it ends or stops at a question."""
    pipeline = song.make_pipeline(project)
    steps = pipeline.steps()
    names, _ = pipeline.ahead(song.goes_alone(chosen, steps), steps)
    return names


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
