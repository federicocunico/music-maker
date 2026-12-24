"""How the server queues: a place for one or two runs at once, given when the graphics memory is
enough, and what past runs say about how much that is and how long they take."""

from __future__ import annotations

import time
from pathlib import Path

from ..settings import load
from ..storage import Kept
from . import computer
from .queue import Job, Rules, way_of

# Before the first run has told how much it takes.
NEEDS = 11 << 30
SPARE = 1.1  # on top of the most it was seen to take
PLACES = (1, 2)
CLOSE = 0.15  # an estimate this near to the real time was right
LATEST = 200  # runs remembered with both times


class ServerRules(Rules):
    def __init__(self, folder: Path):
        self.file = folder / "queue.json"
        self._kept = Kept(folder / "rules.json", {"places": PLACES[0], "paused": False, "peaks": {}})
        self._runs = Kept(folder / "runs.json", {"latest": [], "right": 0, "all": 0})

    @property
    def places(self) -> int:
        return self._kept.data["places"]

    @property
    def paused(self) -> bool:
        return self._kept.data["paused"]

    def set(self, places: int | None = None, paused: bool | None = None) -> None:
        if places is not None and places not in PLACES:
            raise ValueError(f"The runs at once are {PLACES[0]} or {PLACES[-1]}.")
        with self._kept.changing() as kept:
            kept["places"] = kept["places"] if places is None else places
            kept["paused"] = kept["paused"] if paused is None else paused

    def takes_place(self, job: Job) -> bool:
        return job.place

    # --- memory ---

    def look(self) -> computer.Card | None:
        return computer.card()

    @staticmethod
    def _way(job: Job) -> str:
        way = way_of(load(job.project), "cuda")
        return "bars" if job.bars is not None else f"{way.mode} {way.models}"

    def needs(self, job: Job) -> int:
        peak = self._kept.data["peaks"].get(self._way(job))
        return round(SPARE * peak) if peak else NEEDS

    def room(self, job: Job, running: list[Job], card: computer.Card | None) -> dict | None:
        if card is None:
            return None
        needed = self.needs(job)
        others = max(card.used - sum(j.held for j in running), 0)
        # A run that has just started will still take what it needs.
        ours = sum(max(self.needs(j), j.held) for j in running)
        free = max(card.total - others - ours, 0)
        if free >= needed or (not running and needed > card.total):
            return None
        return {"free": free, "needed": needed}

    # --- what a run told ---

    def over(self, job: Job) -> None:
        if job.peak:
            way = self._way(job)
            with self._kept.changing() as kept:
                kept["peaks"][way] = max(job.peak, kept["peaks"].get(way, 0))
        # Only whole runs say whether their time was right: not those stopped, or that waited for a download.
        if job.bars is None and job.place and not job.fetched and job.state in ("finished", "waiting"):
            right = abs(job.took - job.expected) <= CLOSE * job.expected
            run = {
                "user": job.owner,
                "song": job.project.name,
                "ended": round(time.time()),
                "expected": round(job.expected),
                "took": round(job.took),
                "right": right,
            }
            with self._runs.changing() as runs:
                runs["latest"] = [*runs["latest"], run][-LATEST:]
                runs["right"] += right
                runs["all"] += 1

    def accuracy(self) -> dict:
        runs = self._runs.data
        return {**runs, "latest": runs["latest"][::-1]}
