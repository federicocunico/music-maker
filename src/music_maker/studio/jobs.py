"""The queue: one run at a time, because there is one graphics card."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ..config import shown
from ..project import Project
from ..settings import load
from ..timing import remember

# A job is active in the first two, and over in the others.
STATES = ("queued", "running", "waiting", "finished", "failed", "stopped")


@dataclass
class Job:
    project: Project
    state: str = STATES[0]
    stage: str | None = None
    fraction: float = 0.0
    message: str = ""
    error: str | None = None
    device: str | None = None  # "cuda" or "cpu", told by the worker
    download: dict | None = None  # a model being downloaded: name, done, total, checking
    seconds: dict[str, float] = field(default_factory=dict)  # finished steps of this run
    started: float = 0.0
    process: subprocess.Popen | None = None

    @property
    def active(self) -> bool:
        return self.state in STATES[:2]

    def as_json(self) -> dict:
        return {
            "state": self.state,
            "stage": self.stage,
            "fraction": round(self.fraction, 4),
            "message": self.message,
            "error": self.error,
            "seconds": self.seconds,
            "device": self.device,
            "download": self.download if self.state == "running" else None,
        }


class Jobs:
    """Runs jobs in order. ``command`` starts the worker; the song's folder follows."""

    def __init__(self, command: Sequence[str], changed: Callable[[Job], None] = lambda job: None):
        self._command, self._changed = list(command), changed
        # The last job of each song, by its folder: two people may have songs of the same name.
        self._jobs: dict[Path, Job] = {}
        self._queue: list[Job] = []
        self._wake = threading.Condition()
        self._closed = False
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    def of(self, project: Project) -> Job | None:
        return self._jobs.get(project.root)

    def ahead_of(self, job: Job) -> str | None:
        """The song that runs before a queued one."""
        running = next((j for j in self._jobs.values() if j.state == "running"), None)
        with self._wake:
            at = self._queue.index(job) if job in self._queue else 0
            before = self._queue[at - 1] if at else running
        return before.project.info["title"] if before else None

    def submit(self, project: Project) -> Job:
        """Process a song as its settings say."""
        with self._wake:
            current = self._jobs.get(project.root)
            if current and current.active:
                return current
            job = self._jobs[project.root] = Job(project)
            self._queue.append(job)
            self._wake.notify()
        self._changed(job)
        return job

    def cancel(self, project: Project) -> None:
        """Stop a run. Returns when its process is gone."""
        with self._wake:
            job = self._jobs.get(project.root)
            if job is None or not job.active:
                return
            job.state = "stopped"
            if job in self._queue:
                self._queue.remove(job)
            process = job.process
        if process:
            end(process)
        self._changed(job)

    def forget(self, project: Project) -> None:
        """Drop what is remembered of a song that is gone. It must have no active run."""
        with self._wake:
            self._jobs.pop(project.root, None)

    def close(self) -> None:
        with self._wake:
            self._closed = True
            self._wake.notify()
        for job in list(self._jobs.values()):
            self.cancel(job.project)

    def _work(self) -> None:
        while True:
            with self._wake:
                while not self._queue and not self._closed:
                    self._wake.wait()
                if self._closed:
                    return
                job = self._queue.pop(0)
                job.state, job.started = "running", time.monotonic()
                log = (job.project.root / "run.log").open("w", encoding="utf-8")
                job.process = subprocess.Popen(
                    [*self._command, str(job.project.root)],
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
        later = None  # tells of progress that came too soon after the last time
        for line in job.process.stdout:
            event = json.loads(line)
            now = time.monotonic()
            if job.state != "running":
                continue
            match event["kind"]:
                case "device":
                    job.device = event["device"]
                case "start":
                    job.stage, job.fraction, job.message, stage_started = event["stage"], 0.0, "", now
                    job.download = None
                case "download":
                    job.download = event["download"]
                case "progress":
                    job.fraction, job.message = event["fraction"], event["message"]
                    if now - told < 0.25:
                        # Told a moment later, not dropped: the next event may be minutes away.
                        if not (later and later.is_alive()):
                            later = threading.Timer(told + 0.25 - now, self._changed, [job])
                            later.daemon = True
                            later.start()
                        continue
                case "done":
                    job.download = None
                    job.seconds[event["stage"]] = round(now - stage_started, 1)
                    chosen = load(job.project)
                    if chosen.models != "fallback":  # its times would be taken for those of MuScriptor
                        took = now - stage_started
                        remember(job.project, chosen.mode, job.device or "cuda", event["stage"], took)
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
