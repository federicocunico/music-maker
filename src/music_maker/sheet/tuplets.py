"""Whose number is it: the figures of tuplets, and the notes that each speaks of.

A number has a bracket on both sides, or stands beside a beam, or over a single note. Between two staves
it may belong to either, so all numbers of a page are shared out at once.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

from .figures import Number, bracket_of, find_numbers, level_lines, numbers_in_letters
from .heads import Beat, Stem
from .lengths import fills
from .lines import Staff
from .notation import Notation, beam_at

# How far from its beam a number can be.
FROM_BEAM = 2.6
NOWHERE = float("inf")
# A bracket whose notes do not make up a tuplet may be that of the next staff, this much farther off.
NOT_FILLED = 3
# A number in ordinary letters stands this near to the middle of its notes, and its bracket this near to
# one of them.
AT_MIDDLE, FAR_LETTER = 1.0, 6


class Numbers:
    """The numbers of tuplets on a page."""

    def __init__(self, notation: Notation, stems: dict[int, list[Beat]]):
        """``stems`` are those of each tab, as beats without a column."""
        self.notation = notation
        self.space = notation.space
        self.beats = {id(s): stems.get(id(s), []) + notation.beats(s) for s in notation.staves}
        self.all = find_numbers(notation)
        lines = level_lines(notation.page, self.space)
        for number in self.all:
            number.bracket = bracket_of(number, lines, self.space)
        self.all = without_fingers(self.all)
        for number in numbers_in_letters(notation):
            number.bracket = bracket_of(number, lines, self.space)
            if self.names_group(number):
                self.all.append(number)
        for number in self.all:
            number.span = self.span_of(number)
            distances = [(self.distance(number, s), i) for i, s in enumerate(notation.staves)]
            number.staves = [(away, notation.staves[i]) for away, i in sorted(distances)[:2]]
        self.share_out()

    def names_group(self, number: Number) -> bool:
        """Does a number in ordinary letters stand at the middle of notes that make up its tuplet? It might
        as well be that of a finger or of a bar."""
        if number.bracket and abs(sum(number.bracket) / 2 - number.x) > AT_MIDDLE * self.space:
            return False
        for staff in self.notation.staves:
            if number.bracket:
                near = [abs(y - number.y) for b in self.under(number, staff) for y in reach_of(b)]
                if min(near, default=NOWHERE) < FAR_LETTER * self.space and self.fits(number, staff):
                    return True
            elif found := self.beside_beam(number, staff):
                runs = runs_of(number, found[1])
                if any(off_middle(number, run) < AT_MIDDLE * self.space for run in runs):
                    return True
        return False

    def under(self, number: Number, staff: Staff) -> list[Beat]:
        left, right = number.reach(self.space)
        return [b for b in self.beats[id(staff)] if left < b.x < right and not b.grace]

    def of(self, staff: Staff) -> list[Number]:
        return [n for n in self.all if n.staves[0][1] is staff and n.staves[0][0] < 30 * self.space]

    def span_of(self, number: Number) -> tuple[float, float]:
        if number.bracket:
            return number.bracket
        left, right = number.x - 0.7 * self.space, number.x + 0.7 * self.space
        for staff in self.notation.staves:
            if found := self.beside_beam(number, staff):
                left, right = min(left, found[1][0].x), max(right, found[1][-1].x)
        return left, right

    def beside_beam(self, number: Number, staff: Staff) -> tuple[float, list[Beat]] | None:
        """How far the nearest beam of a staff is from a number, and its notes."""
        return beside_beam(number, self.beats[id(staff)], self.space)

    def distance(self, number: Number, staff: Staff) -> float:
        """How far a number is from the notes that it would speak of on this staff."""
        space = self.space
        if not number.bracket and (found := self.beside_beam(number, staff)):
            return found[0]
        left, right = number.reach(space)
        near = [b for b in self.around(staff) if left < b.x < right and not b.grace]
        heights = (
            tab_heights(staff, near, number.y, space) if staff.kind == "tab" else heights_of(staff, near)
        )
        if not heights:
            return NOWHERE
        if number.bracket:
            first, last, (a, b) = near[0], near[-1], number.bracket
            aside = min(abs(first.x0 - a), abs(first.x - a)) + min(abs(last.x1 - b), abs(last.x - b))
            aside += 0 if self.fits(number, staff) else NOT_FILLED * space
        else:
            aside = min(abs(b.x - number.x) for b in near)
        return min(abs(number.y - y) for y in heights) + 1.5 * aside

    def one_each(self, number: Number, other: Number) -> bool:
        """Two voices, with a number over the first and one under the second."""
        staff = number.staves[0][1]
        middle = (staff.top + staff.bottom) / 2
        left, right = number.reach(self.space)
        near = [b for b in self.around(staff) if left < b.x < right and not b.grace]
        two = len({b.stem.up for b in near if b.stem}) == 2 or any(
            b.x - a.x < 0.5 * self.space for a, b in pairwise(near)
        )
        return two and (number.y < middle) != (other.y < middle)

    def fits(self, number: Number, staff: Staff) -> bool:
        """Do the notes of this staff under a bracket make up a tuplet? A tab has only its stems to tell,
        and some programs print a number for each note."""
        if staff.kind == "tab" or not number.bracket:
            return True
        left, right = number.reach(self.space)
        near = [b for b in self.around(staff) if left < b.x < right and not b.grace]
        return any(fills(some, number.count) for some in each_voice(near))

    def around(self, staff: Staff) -> list[Beat]:
        """The beats of a staff. A tab leaves its rests to the staff above it."""
        beats = self.beats[id(staff)]
        if staff.kind == "tab":
            above = [s for s in self.notation.written if s.top < staff.top]
            if above:
                beats = beats + [b for b in self.beats[id(above[-1])] if b.rest]
        return sorted(beats, key=lambda b: b.x)

    def share_out(self) -> None:
        """A group of notes has one number. When two claim it, the one almost as near to another staff goes
        there: that of a tab, printed under the beams of the staff above it."""
        space = self.space
        for number in self.all:
            # Where two staves are as near, it belongs with the numbers that stand in line with it.
            if len(number.staves) > 1 and number.staves[1][0] - number.staves[0][0] < space:
                first, second = (staff for _, staff in number.staves)
                line = [
                    n.staves[0][1] for n in self.all if n is not number and abs(n.y - number.y) < 0.1 * space
                ]
                if sum(s is second for s in line) > sum(s is first for s in line):
                    number.staves.reverse()
        for i, number in enumerate(self.all):
            for other in self.all[:i]:
                wide = max(n.span[1] - n.span[0] for n in (number, other)) / 2
                same = number.staves[0][1] is other.staves[0][1]
                if not same or abs(number.x - other.x) >= wide + 0.5 * space or self.one_each(number, other):
                    continue
                if abs(number.y - other.y) > 0.6 * space:
                    movable = [
                        n
                        for n in (number, other)
                        if len(n.staves) > 1
                        and self.fits(n, n.staves[1][1])
                        and n.staves[1][0] < 6 * space
                        and n.staves[1][0] - n.staves[0][0] < 3 * space
                    ]
                    if movable:
                        best = min(movable, key=lambda n: n.staves[1][0] - n.staves[0][0])
                        best.staves.reverse()


def without_fingers(numbers: Sequence[Number]) -> list[Number]:
    """The numbers of fingers are signs in some programs. There is a 1 among them, which no tuplet has."""
    ones = [n for n in numbers if n.count == 1]
    return [
        n
        for n in numbers
        if n.count > 1 and (n.bracket or not any(abs(n.high / one.high - 1) < 0.1 for one in ones))
    ]


def beside_beam(number: Number, beats: Sequence[Beat], space: float) -> tuple[float, list[Beat]] | None:
    """How far the nearest beam is from a number, and its notes. The number need not be over its middle."""
    best = None
    for stem in (b.stem for b in beats if b.stem and not b.grace):
        for block in stem.beams:
            crossing = beam_at(block, number.x, 0.6 * space)
            if crossing is None:
                continue
            away = abs(crossing[0] - number.y)
            if (best is None or away < best[0]) and on_free_side(stem, number.y, crossing[0], space):
                best = away, block
    if best is None or best[0] >= FROM_BEAM * space:
        return None
    return best[0], [b for b in beats if b.stem and any(block is best[1] for block in b.stem.beams)]


def each_voice(beats: Sequence[Beat]) -> list[list[Beat]]:
    """All beats as one voice, and those of each voice if there are two."""
    up, down = ([b for b in beats if b.stem is None or b.stem.up == way] for way in (True, False))
    stems = [[b for b in beats if b.stem and b.stem.up == way] for way in (True, False)]
    return [list(beats), up, down, *stems]


def on_free_side(stem: Stem, y: float, beam: float, space: float) -> bool:
    return (stem.end - y) * (1 if stem.up else -1) > -0.3 * space - abs(beam - stem.end)


def reach_of(beat: Beat) -> list[float]:
    """The heights of the heads of a beat and of the ends of its stem."""
    return [h.y for h in beat.heads] + ([beat.stem.y0, beat.stem.y1] if beat.stem else [])


def heights_of(staff: Staff, beats: Sequence[Beat]) -> list[float]:
    if not beats:
        return []
    stems = [y for b in beats if b.stem for y in (b.stem.y0, b.stem.y1)]
    return [staff.top, staff.bottom, *stems, *(h.y for b in beats for h in b.heads)]


def tab_heights(staff: Staff, beats: Sequence[Beat], y: float, space: float) -> list[float]:
    found = [
        b.stem.end for b in beats if b.stem and (y - b.stem.end) * (-1 if b.stem.up else 1) > -0.5 * space
    ]
    if any(b.rest for b in beats):
        found += [staff.bottom] if y > staff.bottom else [staff.top] if y < staff.top else []
    return found


# --- the notes of a number -----------------------------------------------------------


def give_numbers(numbers: Sequence[Number], beats: Sequence[Beat], space: float) -> None:
    """Give each beat of one voice its tuplet."""
    for number in (n for n in numbers if n.bracket):
        for beat in under_bracket(number, beats, space):
            beat.tuplet = number.count
    free = [n for n in numbers if not n.bracket]
    over = {id(b): n for n in free for b in beats if abs(b.x - n.x) < 1.1 * space}
    for number in free:
        others = [b for b in beats if b.tuplet or over.get(id(b), number) is not number]
        for beat in without_bracket(number, beats, others, space):
            beat.tuplet = number.count


def under_bracket(number: Number, beats: Sequence[Beat], space: float) -> list[Beat]:
    left, right = number.reach(space)
    a, b = number.bracket
    under = [beat for beat in beats if left < beat.x < right]
    if fills(under, number.count):
        return under
    # The middle of the last note lies left of the end. One at the end or beyond is of the next group, if
    # this group is full without it.
    inside = [
        beat
        for beat in under
        if a + 0.1 * space < beat.x < b - 0.05 * space
        or (a - 0.1 * space < beat.x <= a + 0.1 * space and beat is under[0])
    ]
    return inside if fills(inside, number.count) else under


def without_bracket(
    number: Number, beats: Sequence[Beat], others: Sequence[Beat], space: float
) -> Sequence[Beat]:
    """The run of notes whose middle the number marks and that fills the tuplet, or else the note under it."""
    found = beside_beam(number, beats, space)
    group = [id(b) for b in found[1]] if found else []
    if found and is_whole(number, found[1]) and not any(b is o for b in found[1] for o in others):
        return found[1]  # a rest between them may be of the other voice
    for inside in (True, False) if group else (False,):  # first among the notes of its beam
        runs = []
        for i, first in enumerate(beats):
            for j in range(i, min(len(beats), i + number.count)):
                run = beats[i : j + 1]
                if beats[j].bar != first.bar:
                    break
                if j == i or not fills(run, number.count) or any(b is o for b in run for o in others):
                    continue
                away = off_middle(number, run)
                if inside:
                    if id(first) not in group or id(run[-1]) not in group:
                        continue
                    if not first.x - 1.3 * space < number.x < run[-1].x + 1.3 * space:
                        continue
                    # A tuplet starts where the beam starts, or where another one ended.
                    away += 0.6 * space * (group.index(id(first)) % number.count > 0)
                elif away > 1.3 * space:
                    continue
                runs.append((away, i, run))
        if runs:
            return min(runs, key=lambda r: r[:2])[2]
    near = min(beats, key=lambda b: abs(b.x - number.x), default=None)
    return [near] if near and abs(near.x - number.x) < 1.3 * space else []


def is_whole(number: Number, beam: Sequence[Beat]) -> bool:
    """Does a beam join as many notes as its number says, and nothing else?"""
    return len(beam) == number.count and fills(beam, number.count)


def runs_of(number: Number, beats: Sequence[Beat]) -> list[Sequence[Beat]]:
    """The notes side by side that would make up a tuplet of this number."""
    return [
        beats[i:j]
        for i in range(len(beats))
        for j in range(i + 2, min(len(beats), i + number.count) + 1)
        if fills(beats[i:j], number.count)
    ]


def off_middle(number: Number, run: Sequence[Beat]) -> float:
    first, last = run[0], run[-1]
    away = abs((first.x + last.x) / 2 - number.x)
    if first.stem and last.stem:
        away = min(away, abs((first.stem.x + last.stem.x) / 2 - number.x))
    return away
