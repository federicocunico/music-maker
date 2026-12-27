"""How the server queues: a place for one or two runs at once, given when the graphics memory is
enough, and what past runs say about how much that is and how long they take."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from ..storage import Kept
from ..timing import RETRY, TRANSCRIPTION
from . import computer
from .queue import Job, Rules, chosen_for, way_of

# Before the first run has told how much it takes. Measured: 5.2 GB, and most of one more for the driver.
# Not more: on a card of 8 GB the first song would wait for whoever closes the other programs.
NEEDS = 6 << 30
SPARE = 1.1  # on top of the most it was seen to take
PLACES = (1, 2)
CLOSE = 0.15  # an estimate this near to the real time was right
LATEST = 20  # runs listed with both times
GB = 1 << 30


@dataclass(frozen=True)
class Space:
    """The memory of the graphics card, in bytes, and what other programs had of it at the last look."""

    total: int
    others: int


class ServerRules(Rules):
    # A page takes about one, and all steps of a sheet of 200 pages a minute. Who sends another kind keeps
    # the server busy.
    page_seconds, sheet_seconds = 60, 15 * 60
    # What a page that is a picture gets besides: it takes up to ten.
    picture_seconds = 30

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

    def look(self, running: list[Job]) -> Space | None:
        card = computer.card()
        return card and Space(card.total, max(card.used - sum(j.held for j in running), 0))

    @staticmethod
    def _way(job: Job) -> str:
        way = way_of(chosen_for(job), "cuda")
        return "bars" if job.bars is not None else f"{way.mode} {way.models}"

    def needs(self, job: Job) -> int:
        peak = self._kept.data["peaks"].get(self._way(job))
        return round(SPARE * peak) if peak else NEEDS

    def _free(self, running: list[Job], space: Space) -> int:
        """A run that has just started will still take what it needs."""
        return space.total - space.others - sum(max(self.needs(j), j.held) for j in running)

    def room(self, job: Job, running: list[Job], space: Space | None) -> dict | None:
        if space is None:
            return None
        needed, free = self.needs(job), max(self._free(running, space), 0)
        if free >= needed or (not running and needed > space.total):
            return None
        # In whole GB, as it is shown: told again only when that changes. ``ours``: it is enough as
        # soon as a run of the server ends, so nothing is uncertain.
        ours = bool(running) and self.room(job, [], space) is None
        return {"free": free // GB * GB, "needed": -(-needed // GB) * GB, "ours": ours}

    def together(self, jobs: list[Job], space: Space | None) -> int:
        if space is None:
            return self.places
        fit = sum(self._free(jobs[:n], space) >= 0 for n in range(1, len(jobs) + 1))
        return min(self.places, max(fit, 1))

    # --- what a run told ---

    def over(self, job: Job) -> None:
        way, made = self._way(job), way_of(job.chosen, "cuda")
        # Transcribing takes the most. A run that ended before it says only when it needs even more.
        heard = any(s == RETRY or (s in TRANSCRIPTION and not made.skips(s)) for s in job.seconds)
        if job.peak and (heard or job.peak > self.needs(job)):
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
        """How many runs took what was expected: of the latest, and of all."""
        runs = self._runs.data
        return {**runs, "latest": runs["latest"][::-1], "lately": sum(r["right"] for r in runs["latest"])}
