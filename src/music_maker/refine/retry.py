"""Transcribe a few bars again, with other instruments or from a stem.

The result is an alternative for one part: the studio shows it beside the
current notes and the user keeps one of the two. Nothing is written here.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .. import quantize, settings
from ..audio import read_audio
from ..checkpoints import load_grid
from ..project import Project
from ..stages import transcribe
from ..storage import read_json
from ..types import KINDS

# Seconds heard before and after the bars, so that the first and last notes have their context.
MARGIN = 1.0
# The model's resolution: alphaTab ticks per score tick.
SCALE = 960 // quantize.TICKS


class RetryProblem(Exception):
    """A request that cannot be transcribed; the message says why."""


def bar_range(project: Project, first: int, last: int) -> tuple[float, float]:
    score = read_json(project.stage_dir("arrange") / "score.json")
    times = score["bar_times"]
    if not 0 <= first <= last < len(times) - 1:
        raise RetryProblem(f"The tab has bars 1 to {len(times) - 1}.")
    return times[first], times[last + 1]


def check(project: Project, first: int, last: int, kinds: list[str]) -> tuple[float, float]:
    """When the bars start and end, or RetryProblem."""
    if not kinds or any(k not in KINDS for k in kinds):
        raise RetryProblem("Choose at least one known instrument.")
    return bar_range(project, first, last)


def retry(
    project: Project,
    audio_file,
    first: int,
    last: int,
    kinds: list[str],
    report: Callable[[float], None] = lambda fraction: None,
) -> list[dict]:
    """Notes heard in bars ``first`` to ``last`` (from 0), placed on the tab's sixteenths.

    Each note is ``{bar, tick, length, pitch}`` with ticks as alphaTab counts them.
    """
    start, end = check(project, first, last, kinds)
    audio, rate = read_audio(audio_file)
    begin = max(0.0, start - MARGIN)
    piece = audio[round(begin * rate) : round((end + MARGIN) * rate)]
    # The simpler models know too few instruments for this.
    engine = settings.LIGHTER if settings.load(project).models == settings.LIGHTER else settings.LARGE
    with transcribe.Transcriber(engine) as model:
        heard = model.notes(piece, rate, transcribe.labels_for(kinds), report)
    for n in heard:
        n["onset"] += begin
        n["offset"] += begin
    # The bars are chosen after the notes are put on the grid: a note played a
    # little early still belongs to the first bar.
    return place(project, heard, first, last)


def place(project: Project, notes: list[dict], first: int, last: int) -> list[dict]:
    """Put notes on sixteenths the way the tab places the notes it writes."""
    grid = load_grid(project)
    score = read_json(project.stage_dir("arrange") / "score.json")
    bar_ticks = score["beats_per_bar"] * quantize.TICKS
    consensus = read_json(project.stage_dir("consensus") / "notes.json")
    accepted = [n["onset"] for n in consensus["notes"] if n["accepted"]]
    shift = quantize.timing_shift(grid.position(np.array(accepted))) if accepted else 0.0
    placed, taken = [], set()
    for n in sorted(notes, key=lambda n: (n["onset"], n["pitch"])):
        at = round((float(grid.position(n["onset"])) - shift) * 4) * 3
        stop = round((float(grid.position(n["offset"])) - shift) * 4) * 3
        bar, tick = divmod(at, bar_ticks)
        if not first <= bar <= last or (bar, tick, n["pitch"]) in taken:
            continue
        taken.add((bar, tick, n["pitch"]))
        # A note ends at the bar line; the next bar starts with its own notes.
        length = min(max(3, stop - at), bar_ticks - tick)
        placed.append({"bar": bar, "tick": tick * SCALE, "length": length * SCALE, "pitch": n["pitch"]})
    return placed
