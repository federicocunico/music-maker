"""How long a beat lasts, and what only the length of its bar can tell.

Lengths are in twelfths of a quarter note, as fractions: groups of five and seven do not come out even.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from itertools import combinations

from .heads import ALIKE, Beat

QUARTER = 12
# How many notes of its kind a tuplet takes the time of. The others are not in time, such as 8 or 1.
IN_THE_TIME_OF = {2: 3, 3: 2, 4: 6, 5: 4, 6: 4, 7: 4, 9: 8, 10: 8, 11: 8, 12: 8, 13: 8}
# A place is clearly wider than another when it is by this much of its width: on a staff, and on a tab, where
# every note without a flag may be a half and those of the other staves push it about.
CLEAR = {True: 0.05, False: 0.25}
# More beats that could be one thing or the other than this are not tried in all ways.
MOST_TRIED = 10


def ticks_of(value: int, dots: int = 0, tuplet: int = 0) -> Fraction:
    plain = Fraction(4 * QUARTER, value) * (2 - Fraction(1, 2**dots))
    return plain * Fraction(IN_THE_TIME_OF.get(tuplet, 1), tuplet) if tuplet in IN_THE_TIME_OF else plain


def bar_ticks(time: tuple[int, int]) -> Fraction:
    return Fraction(4 * QUARTER * time[0], time[1])


def length(beat: Beat, full: Fraction) -> Fraction:
    """How long a beat lasts in a bar of this length."""
    if beat.grace:
        return Fraction(0)
    return full if beat.whole_bar else ticks_of(beat.value, beat.dots, beat.tuplet)


def total(beats: Sequence[Beat], full: Fraction) -> Fraction:
    return sum((length(beat, full) for beat in beats), Fraction(0))


def fills(beats: Sequence[Beat], count: int) -> bool:
    """Are these as long as ``count`` equal notes, whatever they are without their number?"""
    whole = sum((ticks_of(b.value, b.dots) for b in beats), Fraction(0))
    note = whole / (3 * count)
    return whole > 0 and is_power_of_two(note.numerator) and is_power_of_two(note.denominator)


def is_power_of_two(number: int) -> bool:
    return number & (number - 1) == 0


def settle(beats: Sequence[Beat], full: Fraction, end: float, staff: bool) -> None:
    """Choose between readings that look the same, so that one voice fills its bar.

    ``beats`` are those of the voice without its grace notes, ``end`` is where the bar line stands, and
    ``staff`` says that they are on a staff and not on a tab. Where nothing fits, nothing changes.
    """
    if len(beats) == 1 and beats[0].rest and (beats[0].value == 1 or not staff):
        # Some programs show a silent bar of a tab as one quarter rest.
        beats[0].value, beats[0].dots, beats[0].tuplet, beats[0].whole_bar = 1, 0, 0, True
        return
    if staff:
        number_rests(beats, full)
        shorten(beats, full)
    lengthen(beats, full, end, CLEAR[staff])


def number_rests(beats: Sequence[Beat], full: Fraction) -> None:
    """Rests in a row that fill the bar only as a triplet: some programs leave out the 3 over rests."""
    over = total(beats, full) - full
    if over <= 0:
        return
    found = []
    for i, j in combinations(range(len(beats)), 2):
        run = beats[i : j + 1]
        silent = all(b.rest and not b.tuplet for b in run)
        if silent and total(run, full) / 3 == over and fills(run, 3):
            found.append(run)
    if len(found) == 1:
        for beat in found[0]:
            beat.tuplet = 3


def shorten(beats: Sequence[Beat], full: Fraction) -> None:
    """In a bar that is too full, crosses and diamonds that a program draws open for a quarter too."""
    over = total(beats, full) - full
    halves = [b for b in beats if b.value == 2 and b.heads and all(h.shape in ALIKE for h in b.heads)][:8]
    found = [some for some in choices(halves) if over > 0 and total(some, full) / 2 == over]
    if len(found) == 1:
        for beat in found[0]:
            beat.value = 4


def lengthen(beats: Sequence[Beat], full: Fraction, end: float, clear: float) -> None:
    """In a bar that is not full, what may be a half as well as a quarter: the widest places get the half."""
    missing = full - total(beats, full)
    alike = [b for b in beats if b.alike]
    if missing <= 0 or not alike or len(alike) > MOST_TRIED:
        return
    # A number in brackets is wider on one side, and its stem stands where the beat is.
    places = [*(b.stem.x if b.column and b.stem else b.x for b in beats), end]
    wide = {id(b): places[i + 1] - b.x for i, b in enumerate(beats)}

    def lead(some: Sequence[Beat]) -> float:
        """How much wider the narrowest of these is than the widest of the others."""
        others = [wide[id(b)] for b in alike if not any(b is s for s in some)]
        return min(wide[id(b)] for b in some) - max(others, default=0.0)

    found = [some for some in choices(alike) if total(some, full) == missing]
    if found:
        best = max(found, key=lead)
        for beat in best:
            beat.value = 2
            beat.guessed = len(found) > 1 and lead(best) < clear * min(wide[id(b)] for b in best)


def choices(beats: Sequence[Beat]) -> list[tuple[Beat, ...]]:
    return [some for count in range(1, len(beats) + 1) for some in combinations(beats, count)]


def place(beats: Sequence[Beat], full: Fraction) -> None:
    """Let the beats of a voice start one after the other."""
    at = Fraction(0)
    for beat in beats:
        beat.start = at
        at += length(beat, full)


def too_long_or_short(beats: Sequence[Beat], full: Fraction) -> list[dict]:
    """The doubt of a voice that does not last as long as its bar."""
    lasts = total(beats, full)
    if lasts == full or not beats:
        return []
    return [{"reason": "length", "text": f"The notes last {quarters(lasts)} instead of {quarters(full)}."}]


def guesses(beats: Sequence[Beat]) -> list[dict]:
    """The doubt of a bar where it is not clear which of its notes is the half."""
    guessed = next((b for b in beats if b.guessed), None)
    if guessed is None:
        return []
    text = "A half and a quarter look alike here: which one is longer is a guess."
    return [{"reason": "length", "text": text, "start": number(guessed.start)}]


def quarters(ticks: Fraction) -> str:
    count = number(ticks / QUARTER)
    shown = count if isinstance(count, int) else round(count, 2)
    return f"{shown} quarter" if count == 1 else f"{shown} quarters"


def number(value: Fraction) -> int | float:
    return int(value) if value.denominator == 1 else round(float(value), 6)
