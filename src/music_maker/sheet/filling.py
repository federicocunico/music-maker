"""Rests that fill a stretch of a bar, in the way they are usually written."""

from __future__ import annotations

from collections.abc import Iterable
from fractions import Fraction

from .lengths import QUARTER, number, ticks_of

VALUES = (1, 2, 4, 8, 16, 32, 64)
TUPLETS = (3, 5, 7, 9)


def bar_rest(full: Fraction) -> dict:
    """The rest of a bar in which nothing is played: a whole one, whatever the time."""
    return {"value": 1, "dots": 0, "tuplet": 0, "start": 0, "ticks": number(full), "notes": []}


def rests_from(start: Fraction, end: Fraction) -> list[dict]:
    """Rests from one place of a bar to another. Inside a beat, short ones come first."""
    rests: list[dict] = []
    at = Fraction(start)
    while at < end:
        found = next(plain_rests(at, end), None) or next(in_tuplet(at, end), None)
        if found is None:
            break  # what is left is shorter than any rest
        value, tuplet = found
        ticks = ticks_of(value, 0, tuplet)
        rest = {"value": value, "dots": 0, "tuplet": tuplet, "start": number(at), "ticks": number(ticks)}
        rests.append({**rest, "notes": []})
        at += ticks
    return rests


def plain_rests(at: Fraction, end: Fraction) -> Iterable[tuple[int, int]]:
    """The rests that may begin here, from the longest: one of two beats begins on an even beat."""
    return ((v, 0) for v in VALUES if at + ticks_of(v) <= end and at % ticks_of(v) == 0)


def in_tuplet(at: Fraction, end: Fraction) -> Iterable[tuple[int, int]]:
    """The rests that end a tuplet begun before. They stay inside their beat."""
    beat = min(end, at - at % QUARTER + QUARTER)
    return (
        (value, tuplet)
        for tuplet in TUPLETS
        for value in VALUES
        if at + ticks_of(value, 0, tuplet) <= beat and at % QUARTER % ticks_of(value, 0, tuplet) == 0
    )
