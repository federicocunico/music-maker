"""Lay out the beats of one bar in every way that they can be read, and take the most likely.

Stems up are the first voice and stems down the second. A rest or a whole note has no stem, a rest may
be printed once for both voices or not at all, and an x looks the same for a quarter and a half. What is
unlikely has a cost, and the cheapest way in which the voices fill the bar is taken.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import product
from math import log2

from .heads import ALIKE, Beat, column_of
from .lengths import QUARTER, ticks_of

# Lengths are counted in whole numbers here: this many for a twelfth of a quarter.
FINE = 2**6 * 3 * 5 * 7 * 11 * 13
# Lengths of a silence without a rest, in quarters.
SILENCES = [Fraction(q) for q in ("1/8 1/6 1/4 1/3 3/8 1/2 2/3 3/4 1 5/4 3/2 7/4 2 5/2 3").split()]
# What is unlikely, and how much. From 1 on the bar is not as printed, and other ways are tried.
A_HALF = 0.3  # an x read as a half
OTHER_TUPLET = 0.2  # the number of the other voice counts here too
NO_TUPLET = 0.1  # a number near by does not count here
WRONG_SIDE = 0.05  # a rest of the first voice in the lower half
FOR_BOTH = 0.1
HOLE = {1: 1.2, 2: 0.7}  # a silence without a rest in each voice
SHORT = {1: 1.2, 2: 0.7}
EMPTY = 1.5  # nothing at all in the second voice
ONE_VOICE = 1.5  # a hole where the other voice cannot explain it
STEMS_BOTH_WAYS = 0.7  # yet read as one voice, in a staff that has two elsewhere
# How much it counts that a longer beat takes more room, when all is printed and when not.
SPACING = {False: 0.02, True: 0.8}
MOST_KEPT = 80
# How much more another reading may cost to be kept beside the best, and how many of them.
UNSURE, MOST_OTHERS = 1.0, 3


@dataclass(frozen=True)
class Reading:
    """One way to read a beat: in these voices, with this length."""

    voices: tuple[int, ...]
    value: int
    tuplet: int
    cost: float


@dataclass(frozen=True)
class Now:
    """How far the bar is laid out: where each voice ends, and when the last two columns started."""

    first: int = 0
    second: int = 0
    last: int = -1
    before: int = -1

    def end(self, voice: int) -> int:
        return self.first if voice == 1 else self.second


@dataclass(frozen=True)
class Step:
    """How a state was reached. ``readings`` are those of the beats of one column, and ``others`` the ways
    to the same state that cost more."""

    cost: float
    came_from: Now | None = None
    readings: tuple[Reading, ...] = ()
    others: tuple[Step, ...] = ()


# A beat, how it is read, and when it starts.
Laid = tuple[Beat, Reading, int]


@dataclass(frozen=True)
class Found:
    """The cheapest layout, and how much more the next one costs in which a note starts at another time or
    has another length."""

    cost: float
    laid: list[Laid]
    margin: float


def together(a: Beat, b: Beat, space: float) -> bool:
    """One over the other, not merely close: some programs leave less than a space between two beats."""
    (a0, a1), (b0, b1) = column_of(a), column_of(b)
    shared = min(a1, b1) - max(a0, b0)
    if a.rest and b.rest:
        return abs(a.x - b.x) < 0.5 * space
    if a.stem and b.stem:
        on_one_line = abs(a.stem.x - b.stem.x) < 0.3 * space
        return a.stem.up != b.stem.up and (on_one_line or shared > 0.3 * space)
    return shared > 0.3 * min(a1 - a0, b1 - b0)


def pushed_aside(a: Beat, b: Beat, space: float) -> bool:
    """Do two voices stand side by side, because their heads would touch in one column?"""
    if not (a.stem and b.stem) or a.stem.up == b.stem.up or max(a.x0, b.x0) - min(a.x1, b.x1) > 0.3 * space:
        return False
    return any(abs(one.y - other.y) < 0.6 * space for one in a.heads for other in b.heads)


def columns_of(beats: Sequence[Beat], space: float) -> list[list[Beat]]:
    columns: list[list[Beat]] = []
    for i, beat in enumerate(beats):
        last = columns[-1] if columns else []
        if any(together(other, beat, space) for other in last):
            last.append(beat)
        elif (
            len(last) == 1
            and pushed_aside(last[0], beat, space)
            and not (i + 1 < len(beats) and together(beat, beats[i + 1], space))
        ):
            last.append(beat)
        else:
            columns.append([beat])
    return columns


def voice_of(beat: Beat) -> int:
    if beat.side:
        return beat.side
    return 0 if beat.stem is None else 1 if beat.stem.up else 2


# --- laying out ------------------------------------------------------------------------


class Bar:
    """The columns of one bar and the ways to lay them out."""

    def __init__(
        self,
        beats: Sequence[Beat],
        maybe: dict[int, int],
        full: Fraction,
        end: float,
        middle: float,
        space: float,
    ):
        self.columns = columns_of(beats, space)
        self.maybe = maybe
        self.full = fine(full)
        self.middle = middle
        self.places = [*(min(b.x for b in column) for column in self.columns), end]
        self.silences = [fine(QUARTER * s) for s in SILENCES]

    def best(self, both_ways: bool) -> Found | None:
        """The cheapest layout. ``both_ways``: stems go up and down where the staff has two voices."""
        more = STEMS_BOTH_WAYS if both_ways else 0.0
        found = [self.lay_out(1, False, more), self.lay_out(2, False)]
        best = cheapest(found)
        if best is None or best.cost >= 1:
            # Those with silences hold the ones without too, and weigh the distances in one way.
            best = cheapest([self.lay_out(1, True, more), self.lay_out(2, True)])
        return best

    def lay_out(self, voices: int, holes: bool, more: float = 0.0) -> Found | None:
        """The cheapest way with one voice or two. With ``holes`` a silence may have no rest."""
        states = {Now(): Step(more)}
        trail = [states]
        for i, column in enumerate(self.columns):
            if len(column) > voices:
                return None
            ways = [list(self.readings(beat, column, voices)) for beat in column]
            following: dict[Now, Step] = {}
            for now, step in states.items():
                for readings in product(*ways):
                    for state, cost in self.after(i, column, now, readings, voices, holes):
                        new = Step(round(step.cost + cost, 6), now, readings)
                        following[state] = joined(following[state], new) if state in following else new
            if not following:
                return None
            if len(following) > MOST_KEPT:
                kept = sorted(following.items(), key=lambda s: s[1].cost)[:MOST_KEPT]
                following = dict(kept)
            states = following
            trail.append(states)
        ends = {now: round(step.cost + self.at_end(now, voices, holes), 6) for now, step in states.items()}
        now = min(ends, key=ends.__getitem__)
        laid = self.back(trail, len(self.columns), now)
        rivals = [(ends[o] - ends[now], self.back(trail, len(self.columns), o)) for o in ends if o != now]
        cost, after = ends[now], []
        for i in range(len(self.columns), 0, -1):
            step = trail[i][now]
            for other in step.others:
                rivals.append((other.cost - step.cost, [*self.back(trail, i, now, other), *after]))
            after = [*self.column(i, now, step), *after]
            now = step.came_from
        margin = min((more for more, other in rivals if sounds(other) != sounds(laid)), default=UNSURE)
        return Found(cost, laid, margin)

    def back(
        self, trail: Sequence[dict[Now, Step]], i: int, now: Now, step: Step | None = None
    ) -> list[Laid]:
        """The layout of the first ``i`` columns that ends in this state, or that ends with this step."""
        laid: list[Laid] = []
        while i:
            step = step or trail[i][now]
            laid = [*self.column(i, now, step), *laid]
            now, step, i = step.came_from, None, i - 1
        return laid

    def column(self, i: int, now: Now, step: Step) -> list[Laid]:
        return [(b, r, now.last) for b, r in zip(self.columns[i - 1], step.readings, strict=True)]

    def readings(self, beat: Beat, column: Sequence[Beat], voices: int) -> Iterator[Reading]:
        """The ways to read one beat, the plain one first."""
        maybe = self.maybe.get(id(beat), 0)
        near = next((n for b in column if (n := b.tuplet or self.maybe.get(id(b), 0))), 0)
        lengths = [(beat.value, beat.tuplet, 0.0)]
        if maybe and not beat.tuplet:
            lengths = [(beat.value, maybe, 0.0), (beat.value, 0, NO_TUPLET)]
        elif near and not beat.tuplet:
            lengths.append((beat.value, near, OTHER_TUPLET))
        if beat.alike:
            lengths += [(2, tuplet, cost + A_HALF) for _, tuplet, cost in lengths]
        elif beat.value == 2 and beat.heads and all(h.shape in ALIKE for h in beat.heads):
            lengths += [(4, tuplet, cost + A_HALF) for _, tuplet, cost in lengths]
        for value, tuplet, cost in lengths:
            for where, aside in self.voices_for(beat, voices):
                yield Reading(where, value, tuplet, cost + aside)

    def voices_for(self, beat: Beat, voices: int) -> list[tuple[tuple[int, ...], float]]:
        if voices == 1:
            return [((1,), 0.0)]
        if voice := voice_of(beat):
            return [((voice,), 0.0)]
        height = beat.y if beat.rest else sum(h.y for h in beat.heads) / len(beat.heads)
        upper = height < self.middle
        return [
            ((1,), 0.0 if upper else WRONG_SIDE),
            ((2,), WRONG_SIDE if upper else 0.0),
            ((1, 2), FOR_BOTH),
        ]

    def after(
        self,
        i: int,
        column: Sequence[Beat],
        now: Now,
        readings: Sequence[Reading],
        voices: int,
        holes: bool,
    ) -> Iterator[tuple[Now, float]]:
        """The states that follow when this column is read so, with what each costs."""
        used = [voice for reading in readings for voice in reading.voices]
        if len(set(used)) < len(used):
            return
        base = max(now.end(voice) for voice in used)
        plain = sum(reading.cost for reading in readings)
        lengths = [self.length(b, r.value, r.tuplet, b.dots) for b, r in zip(column, readings, strict=True)]
        for start in self.starts(now, base, holes):
            ends = {1: now.first, 2: now.second}
            for reading, ticks in zip(readings, lengths, strict=True):
                ends |= {voice: start + ticks for voice in reading.voices}
            if max(ends.values()) > self.full:
                continue
            silent = [voice for voice in used if now.end(voice) < start]
            cost = plain + sum(HOLE[voice] + (ONE_VOICE if voices == 1 else 0) for voice in silent)
            if holes and start > base:
                cost += sum(
                    off_beat(start, self.length(b, r.value, r.tuplet, 0))
                    for b, r in zip(column, readings, strict=True)
                )
            if now.before >= 0:
                cost += SPACING[holes] * self.uneven(i, start - now.last, now.last - now.before)
            yield Now(ends[1], ends[2], start, now.last), cost

    def starts(self, now: Now, base: int, holes: bool) -> Iterator[int]:
        """When the next column can start: where its voices are, or after a silence."""
        if base > now.last:
            yield base
        if holes:
            after = {max(now.last, 0) + silence for silence in self.silences} | {now.first, now.second}
            after |= {0} if now.last < 0 else set()
            yield from sorted(s for s in after if max(base, now.last) < s < self.full)

    def length(self, beat: Beat, value: int, tuplet: int, dots: int) -> int:
        if beat.rest and value == 1 and len(self.columns) == 1:
            return self.full
        return fine(ticks_of(value, dots, tuplet))

    def uneven(self, i: int, length: int, before: int) -> float:
        """How far the room of two beats is from what their lengths ask: twice as long is half as much
        wider again."""
        x0, x1, x2 = self.places[i - 2 : i + 1]
        return abs(log2(max(x2 - x1, 0.1) / max(x1 - x0, 0.1)) - 0.5 * log2(length / before))

    def at_end(self, now: Now, voices: int, holes: bool) -> float:
        """What is missing at the end of the bar."""
        cost = SHORT[1] if now.first < self.full else 0.0
        if voices == 2:
            cost += EMPTY if now.second == 0 else SHORT[2] if now.second < self.full else 0.0
        if now.before >= 0 and now.last < self.full:
            cost += SPACING[holes] * self.uneven(
                len(self.columns), self.full - now.last, now.last - now.before
            )
        return cost


def cheapest(found: Sequence[Found | None]) -> Found | None:
    """The cheapest of them. The next one may be as good as another reading in the same voices."""
    some = sorted((f for f in found if f), key=lambda f: f.cost)
    if not some:
        return None
    others = [f.cost - some[0].cost for f in some[1:] if sounds(f.laid) != sounds(some[0].laid)]
    return replace(some[0], margin=min([some[0].margin, *others]))


def joined(old: Step, new: Step) -> Step:
    """The cheaper of two ways to one state, which keeps the other when it costs little more."""
    first, second = (new, old) if new.cost < old.cost else (old, new)
    others = [s for s in (*first.others, second, *second.others) if s.cost - first.cost < UNSURE]
    others = sorted((replace(s, others=()) for s in others), key=lambda s: s.cost)
    return replace(first, others=tuple(others[:MOST_OTHERS]))


def sounds(laid: Sequence[Laid]) -> list[tuple[int, int, int, int]]:
    """What is heard of a layout: which beat starts when, and its length."""
    return sorted((start, id(b), r.value, r.tuplet) for b, r, start in laid if not b.rest)


def fine(ticks: Fraction) -> int:
    return round(ticks * FINE)


def off_beat(start: int, length: int) -> float:
    """After a silence without a rest, a beat starts on a multiple of its length, or of half of it."""
    if start % length == 0:
        return 0.0
    return 0.1 if length > 0.45 * QUARTER * FINE and start % (length // 2) == 0 else 1.5
