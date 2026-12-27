"""How long a song will take, learned from the songs already made on this computer.

A step takes a fixed time, mostly loading its model, and a time that grows with
the song. Both are fitted to the latest times it really took. What was learned is
kept in one file beside the songs, apart for whatever changes the time: the
device, whether another run shared the graphics card and, for the transcription,
the mode and the models. The steps of a sheet grow with its pages, and are kept
apart from those of a recording.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from statistics import median

from .config import MODES
from .settings import LARGE, LIGHTER, SIMPLE, every_pass
from .storage import Kept

# Seconds of work per second of music, before a step has run here. Two songs of 2:36 and 4:05
# on an RTX 3090; see docs/evaluation.md.
ON_GPU = {
    "separate": 0.78,
    "lead_rhythm": 0.2,  # not measured
    "lineup": 0.0,
    "rhythm": 0.03,
    "grid": 0.003,
    "notes_mix": 1.63,
    "notes_lineup": 1.92,
    "notes_shifted": 2.21,
    "notes_stems": 1.72,
    "drum_hits": 0.04,
    "consensus": 0.02,
    "parts": 0.013,
    "arrange": 0.005,
    "export": 0.035,
    "harmony": 0.12,
    "techniques": 0.1,
}
# One minute of music on an Intel i9-12900F (12 threads), in the container; see docs/evaluation.md.
# The steps that are not here do not use the graphics card.
ON_CPU = ON_GPU | {
    "separate": 12.7,
    "lead_rhythm": 2.4,  # one song on a Ryzen CPU
    "rhythm": 0.07,
    "notes_mix": 30.1,
    "notes_lineup": 24.8,
    "notes_shifted": 22.5,
    "notes_stems": 22.9,
}
# A song of 4:06 on a Mac with an M2 and 8 GB, other programs open; see docs/evaluation.md. The steps
# that are not here do not use the graphics, and take as long as beside an NVIDIA card or less.
ON_MAC = ON_GPU | {
    "separate": 2.93,
    "lead_rhythm": 0.8,  # 20 seconds of it
    "notes_mix": 2.15,
    "notes_lineup": 2.57,
    "notes_shifted": 2.5,
    "notes_stems": 2.02,
}
RATES = {"cuda": ON_GPU, "mps": ON_MAC, "cpu": ON_CPU}
# Seconds for each page of a sheet, before one was read here. Set high: a sheet takes seconds, and one
# that is ready before its time troubles nobody.
A_PAGE = {"pages": 1.0, "staves": 0.3, "notes": 0.7, "arrange": 0.1, "export": 0.4}
# The same for the first step of a page that is a picture, on the processor of a Mac. The other steps do not
# notice.
A_PICTURE = 9.0
# The one pass of the freely downloadable models. On a Mac they run on the processor.
FALLBACK = {"cuda": 0.1, "mps": 0.42, "cpu": 0.42}
# The time of the lighter main model, as a share of that of the large one. Measured on a Mac only.
LIGHTER_TAKES = {"cuda": 0.4, "mps": 0.23, "cpu": 0.25}
# What fast mode and those models leave out.
SKIPPED = ("notes_mix", "notes_shifted", "notes_stems")
TRANSCRIPTION = ("notes_mix", "notes_lineup", "notes_shifted", "notes_stems")
# Steps only some songs have.
OPTIONS = ("lead_rhythm", "harmony")
# A few bars transcribed again: loading the model, then as the pass over the known instruments.
RETRY = "retry"
RETRY_LOADS = 20.0

FILE = ".times.json"  # in the folder of the songs
LATEST = 30  # times kept for each step
# How much a finished transcription says about the others, against what was expected.
DOUBT = 0.25
# How much slower two runs go together, until it has been seen. Measured: 508 s alone, 738 s together.
SLOWDOWN = 1.5


@dataclass(frozen=True)
class Way:
    """What a song is made with, as far as time goes."""

    mode: str = MODES[0]
    models: str = LARGE
    device: str = "cuda"
    # Read from a sheet: its length is in pages, and nothing of the above matters.
    sheet: bool = False
    pictures: float = 0.0  # which share of those pages are pictures

    def skips(self, step: str) -> bool:
        """The step only writes that there is nothing."""
        return step in SKIPPED and not every_pass(self.mode, self.models)


@dataclass(frozen=True)
class Now:
    """How far a run is: the running step, and the seconds the finished ones took. All as if it had
    the graphics card for itself, which is what is expected of the steps."""

    step: str | None = None
    since: float = 0.0
    fraction: float = 0.0
    done: dict[str, float] = field(default_factory=dict)


def before_running(step: str, way: Way, length: float) -> float:
    """Expected seconds of a step that never ran here."""
    if way.sheet:
        return (A_PICTURE if step == "pages" and way.pictures else A_PAGE.get(step, 0.0)) * length
    rate = RATES[way.device].get("notes_lineup" if step == RETRY else step, 0.0)
    if way.models == LIGHTER and (step == RETRY or step in TRANSCRIPTION):
        rate *= LIGHTER_TAKES[way.device]
    if step == RETRY:
        return RETRY_LOADS + length * rate
    if way.skips(step):
        return 0.0
    if step == "notes_lineup" and way.models == SIMPLE:
        rate = FALLBACK[way.device]
    return rate * length


class Times:
    """The times learned here. Safe to use from several threads."""

    def __init__(self, file: Path):
        self._known = Kept(file, {})

    @staticmethod
    def _key(step: str, way: Way, shared: bool) -> str:
        if way.sheet:
            # "arrange" and "export" are steps of a recording too.
            return "sheet pictures" if step == "pages" and way.pictures else f"sheet {step}"
        made = [way.mode, way.models] if step in TRANSCRIPTION else []
        return " ".join([step, way.device, *made, *(["shared"] if shared else [])])

    def learn(self, step: str, way: Way, length: float, seconds: float, shared: bool = False) -> None:
        if step == "pages" and 0 < way.pictures < 1:
            return  # nobody knows which pages took how long
        key = self._key(step, way, shared)
        with self._known.changing() as known:
            known[key] = [*known.get(key, []), [round(length, 1), round(seconds, 2)]][-LATEST:]

    def expected(self, step: str, way: Way, length: float) -> float:
        """Seconds a step takes when nothing else uses the graphics card."""
        if step == "pages" and 0 < way.pictures < 1:
            kinds = {0.0: 1 - way.pictures, 1.0: way.pictures}
            return sum(self.expected(step, replace(way, pictures=k), length * s) for k, s in kinds.items())
        found = self._known.data.get(self._key(step, way, False))
        return line(found)(length) if found else before_running(step, way, length)

    def slowdown(self) -> float:
        """How many times longer a step takes beside another run."""
        known = self._known.data
        ratios = []
        for key, shared in list(known.items()):
            alone = known.get(key.removesuffix(" shared")) if key.endswith(" shared") else None
            if alone:
                ratios += [seconds / usual for n, seconds in shared if (usual := line(alone)(n)) > 1]
        return max(1.0, median(ratios)) if ratios else SLOWDOWN

    def left(self, way: Way, length: float, steps: list[str], now: Now | None = None) -> float:
        """Expected seconds for these steps, the first of which may be running."""
        now = now or Now()
        expect = {s: self.expected(s, way, length) for s in {*steps, *now.done}}
        heard = [s for s in now.done if s in TRANSCRIPTION and not way.skips(s) and expect[s] > 0]
        usual, real = sum(expect[s] for s in heard), sum(now.done[s] for s in heard)
        # The time of a transcription follows the notes more than the length, and the passes agree on them.
        fuller = (real + DOUBT * usual) / (usual + DOUBT * usual) if usual else 1.0
        total = 0.0
        for step in steps:
            seconds = expect[step] * (fuller if step in TRANSCRIPTION else 1.0)
            total += remaining(seconds, now.since, now.fraction) if step == now.step else seconds
        return total


def remaining(expected: float, since: float, fraction: float) -> float:
    """Seconds left of a running step: from what was expected, and more and more from its own pace."""
    if fraction <= 0:
        return max(expected - since, expected / 10)
    return (1 - fraction) * ((1 - fraction) * expected + since)


def line(points: list) -> Callable[[float], float]:
    """The time for a length, as a fixed part and one that grows with it, neither below zero."""
    lengths, seconds = [p[0] for p in points], [p[1] for p in points]
    grows = sum(seconds) / sum(lengths)
    fixed = 0.0
    if len(set(lengths)) >= 3:
        n, mean_length, mean_seconds = len(points), sum(lengths) / len(points), sum(seconds) / len(points)
        spread = sum((x - mean_length) ** 2 for x in lengths) / n
        slope = (
            sum((x - mean_length) * (y - mean_seconds) for x, y in zip(lengths, seconds, strict=True))
            / n
            / spread
        )
        if slope < 0:
            grows, fixed = 0.0, mean_seconds
        elif mean_seconds - slope * mean_length >= 0:
            grows, fixed = slope, mean_seconds - slope * mean_length
    return lambda length: fixed + grows * length


def lengths(device: str, models: str = LARGE) -> dict[str, float]:
    """For each mode, how many times the length of a song it takes."""
    # The split and the harmony track are optional, so they are not part of what a song is said to take.
    steps = [s for s in ON_GPU if s not in OPTIONS]
    return {m: round(sum(before_running(s, Way(m, models, device), 1.0) for s in steps), 1) for m in MODES}


def roughly(seconds: float) -> str:
    if seconds < 50:
        return "less than a minute"
    minutes = int(seconds / 60 + 0.5)  # as the pages do: Python would round 2.5 down, and 3.5 up
    if minutes < 90:
        return "about 1 minute" if minutes == 1 else f"about {minutes} minutes"
    hours = int(minutes / 30 + 0.5) / 2
    return f"about {hours:g} hours"
