"""The queue: one run at a time, because there is one graphics card."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from ..config import shown
from ..project import Project
from ..storage import read_json, write_json

# Seconds of work per second of music, measured on an RTX 3090 with one song.
# Each finished step replaces its value with what this computer really needs.
USUAL = {
    "separate": 0.78,
    "lineup": 0.1,
    "rhythm": 0.06,
    "notes_mix": 1.27,
    "notes_lineup": 1.97,
    "notes_shifted": 2.27,
    "notes_stems": 1.79,
    "drum_hits": 0.1,
}
# What fast mode leaves out.
SKIPPED = {"notes_mix": 0.0, "notes_shifted": 0.0, "notes_stems": 0.0}


@dataclass
class Job:
    project: Project
    mode: str
    auto: bool
    state: str = "queued"  # then "running", and one of "waiting", "finished", "failed", "stopped"
    stage: str | None = None
    fraction: float = 0.0
    message: str = ""
    error: str | None = None
    seconds: dict[str, float] = field(default_factory=dict)  # finished steps of this run
    started: float = 0.0
    process: subprocess.Popen | None = None

    @property
    def active(self) -> bool:
        return self.state in ("queued", "running")

    def as_json(self) -> dict:
        return {
            "state": self.state,
            "stage": self.stage,
            "fraction": round(self.fraction, 4),
            "message": self.message,
            "error": self.error,
            "seconds": self.seconds,
            "mode": self.mode,
            "auto": self.auto,
        }


class Jobs:
    """Runs jobs in order. ``command`` starts the worker; the job's arguments follow."""

    def __init__(self, command: Sequence[str], changed: Callable[[Job], None] = lambda job: None):
        self._command, self._changed = list(command), changed
        self._jobs: dict[str, Job] = {}  # the last job of each song
        self._queue: list[Job] = []
        self._wake = threading.Condition()
        self._closed = False
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    def of(self, name: str) -> Job | None:
        return self._jobs.get(name)

    def ahead_of(self, job: Job) -> str | None:
        """The song that runs before a queued one."""
        running = next((j for j in self._jobs.values() if j.state == "running"), None)
        with self._wake:
            at = self._queue.index(job) if job in self._queue else 0
            before = self._queue[at - 1] if at else running
        return before.project.info["title"] if before else None

    def submit(self, project: Project, mode: str, auto: bool) -> Job:
        with self._wake:
            current = self._jobs.get(project.name)
            if current and current.active:
                return current
            job = Job(project, mode, auto)
            self._jobs[project.name] = job
            self._queue.append(job)
            self._wake.notify()
        self._changed(job)
        return job

    def cancel(self, name: str) -> None:
        """Stop a run. Returns when its process is gone."""
        with self._wake:
            job = self._jobs.get(name)
            if job is None or not job.active:
                return
            job.state = "stopped"
            if job in self._queue:
                self._queue.remove(job)
            process = job.process
        if process:
            end(process)
        self._changed(job)

    def close(self) -> None:
        with self._wake:
            self._closed = True
            self._wake.notify()
        for name in list(self._jobs):
            self.cancel(name)

    def _work(self) -> None:
        while True:
            with self._wake:
                while not self._queue and not self._closed:
                    self._wake.wait()
                if self._closed:
                    return
                job = self._queue.pop(0)
                job.state, job.started = "running", time.monotonic()
                arguments = [str(job.project.root), job.mode, "auto" if job.auto else "ask"]
                log = (job.project.root / "run.log").open("w", encoding="utf-8")
                job.process = subprocess.Popen(
                    [*self._command, *arguments],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=log,
                    encoding="utf-8",
                )
            self._changed(job)
            self._follow(job)
            log.close()

    def _follow(self, job: Job) -> None:
        stage_started = told = 0.0
        for line in job.process.stdout:
            event = json.loads(line)
            now = time.monotonic()
            if job.state != "running":
                continue
            match event["kind"]:
                case "start":
                    job.stage, job.fraction, job.message, stage_started = event["stage"], 0.0, "", now
                case "progress":
                    job.fraction, job.message = event["fraction"], event["message"]
                    if now - told < 0.25:
                        continue
                case "done":
                    job.seconds[event["stage"]] = round(now - stage_started, 1)
                    remember(job.project, job.mode, event["stage"], now - stage_started)
                    job.stage = None
                case "waiting":
                    job.state, job.stage = "waiting", None
                case "finished":
                    job.state, job.stage = "finished", None
                case "error":
                    job.state, job.error = "failed", event["message"]
                case _:
                    continue
            told = now
            self._changed(job)
        job.process.wait()
        end(job.process)
        if job.state == "running":
            job.state = "failed"
            job.error = (
                f"The run ended unexpectedly. The details are in {shown(job.project.root / 'run.log')}."
            )
            self._changed(job)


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


def timings_file(project: Project):
    return project.root.parent / ".timings.json"


def timings(project: Project) -> dict[str, dict[str, float]]:
    """Measured rates by mode, because a stage may have less to do in one of them."""
    file = timings_file(project)
    return read_json(file) if file.exists() else {}


def usual(project: Project, mode: str) -> dict[str, float]:
    return {**USUAL, **(SKIPPED if mode == "fast" else {}), **timings(project).get(mode, {})}


def remember(project: Project, mode: str, stage: str, seconds: float) -> None:
    known = timings(project)
    rate = round(seconds / project.info["duration"], 3)
    write_json(timings_file(project), {**known, mode: {**known.get(mode, {}), stage: rate}})


def seconds_left(
    project: Project, mode: str, pending: list[str], running: str | None = None, fraction: float = 0.0
) -> float:
    """Expected time to the next question or to the end."""
    rates = usual(project, mode)
    total = sum(rates.get(s, 0.02) * (1 - fraction if s == running else 1) for s in pending)
    return total * project.info["duration"]
