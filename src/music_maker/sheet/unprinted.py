"""The time of a sheet that prints none at its start, as an excerpt from the middle of a piece may.

    time_that_fits(pages, staves, untimed)      what nearly all its bars add up to, or None

The bars are read once for each time that may be right, and the one in which most of them are full is taken.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from fractions import Fraction

from . import notes
from .lengths import QUARTER, bar_ticks
from .notation import notation_of
from .page import Page
from .reading import Row
from .rhythm import stems_of_tab

Time = tuple[int, int]

USUAL: Time = (4, 4)
# How many of the bars must agree, and how many that is at least.
NEARLY_ALL = 0.8
FEWEST = 2
# So many bars tell the time of a long sheet too.
ENOUGH_BARS = 16
# How many of the lengths that bars seem to have are tried, besides three and four quarters.
MOST_TRIED = 3
# A longer bar is rather one whose bar lines were not found.
LONGEST = 7 * QUARTER
# The middle of a beat stands beside its stem, by this many spaces at most.
BESIDE_STEM = 0.9


def time_that_fits(pages: Sequence[Page], staves: dict, untimed: int) -> Time | None:
    """``untimed`` is how many bars there are before the first printed time."""
    count = min(untimed, ENOUGH_BARS)
    systems = sum(system["first"] < count for system in staves["systems"])
    pages = pages[: staves["systems"][systems - 1]["page"]]
    best, most, tried = None, 0.0, [USUAL, (3, 4)]
    for time in tried:
        timed = {**staves, "bars": [bar | {"time": list(time)} for bar in staves["bars"]]}
        read = notes.read(pages, timed, systems=systems)
        full, others = full_bars(read["staves"], read["doubts"], count)
        if time == USUAL:
            seem = [written(ticks) for ticks, _ in Counter(others).most_common(MOST_TRIED)]
            tried += [other for other in seem if other and other not in tried]
        share = full / max(full + len(others), 1)
        if full < FEWEST or share < max(NEARLY_ALL, most):
            continue
        # Where stems do not tell a half from a quarter, two times may fit equally well: then none is known.
        best, most = None if share == most else time, share
        if time == (3, 4) and best:
            rows = [row for i in range(systems) for row in notes.rows_of(pages, timed, i)]
            best = (6, 8) if in_two_halves(rows, read["staves"], count) else best
        if most == 1 and not may_be_shorter(read["staves"], count):
            break
    return best


def may_be_shorter(found: dict, count: int) -> bool:
    """Does nearly every bar hold a half, which may be a quarter in a shorter bar?"""
    bars = [beats for own in found.values() for bar in own[:count] if (beats := played_in(bar))]
    return sum(any(b["value"] == 2 for b in beats) for beats in bars) >= NEARLY_ALL * len(bars)


def full_bars(found: dict, doubts: Sequence[dict], count: int) -> tuple[int, list[Fraction]]:
    """How many bars last as long as their time says, and how long the others are.

    Silent bars are full in any time, and so are those of a tab that shows no lengths: they do not count.
    """
    wrong = {(doubt["staff"], doubt["bar"]) for doubt in doubts if doubt["reason"] == "length"}
    full, others = 0, []
    for staff, bars in found.items():
        for i, bar in enumerate(bars[:count]):
            beats = beats_in(bar)
            if not played_in(bar) or bar.get("estimated"):
                continue
            if (staff, i) in wrong:
                others.append(max(Fraction(b["start"] + b["ticks"]).limit_denominator(1000) for b in beats))
            else:
                full += 1
    return full, others


def written(ticks: Fraction) -> Time | None:
    """The time of a bar of this length, as it is usually written."""
    if ticks == 6 * QUARTER:
        return 12, 8
    if ticks > LONGEST or ticks % (QUARTER // 2):
        return None
    return (int(ticks) // QUARTER, 4) if ticks % QUARTER == 0 else (2 * int(ticks) // QUARTER, 8)


def in_two_halves(rows: Sequence[Row], found: dict, count: int) -> bool:
    """Do the beams join eighths by threes, as in 6/8, and not by beats, as in 3/4?"""
    half, votes = bar_ticks((3, 8)), Counter()
    for row in rows:
        stems = stems_by_beam(row)
        for bar in (b for b in row.bars if b.index < count):
            beats = beats_in(found[row.staff["id"]][bar.index])
            for places in stems:
                starts = [
                    b["start"]
                    for b in beats
                    if any(abs(b["x"] - x) < BESIDE_STEM * row.space for x in places)
                ]
                if not starts:
                    continue
                if min(starts) < half <= max(starts):
                    votes["by beats"] += 1
                elif min(starts) // QUARTER != max(starts) // QUARTER:
                    votes["by threes"] += 1
    return votes["by threes"] > votes["by beats"]


def stems_by_beam(row: Row) -> list[list[float]]:
    """Where the stems of each beam of a row stand."""
    notation = notation_of(row.page)
    staff = notation.staff_of(row)
    stems = [beat.stem for beat in notation.beats(staff) if beat.stem] or stems_of_tab(notation, staff)
    beams: dict[int, list[float]] = defaultdict(list)
    for stem in stems:
        for beam in stem.beams:
            beams[id(beam)].append(stem.x)
    return list(beams.values())


def beats_in(bar: dict | None) -> list[dict]:
    return [beat for voice in bar["voices"] for beat in voice] if bar else []


def played_in(bar: dict | None) -> list[dict]:
    return [beat for beat in beats_in(bar) if beat["notes"]]
