"""How long the numbers of a tab last, from the stems under or over it, its rests, dots and tuplets.

``tab.py`` groups its numbers in columns and asks here:

    has_stems(row)          does this tab show lengths at all?
    lengths(row, columns)   its bars, with the length of every column, rests and held beats included
    beat_entry(...)         a beat as notes.json has it

Every distance is in the space of the signs of music, not in that of the lines of the tab.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from .heads import Beat, Stem
from .lengths import bar_ticks, guesses, length, number, place, settle, too_long_or_short
from .lines import Staff
from .notation import Notation, bar_at, notation_of
from .page import Upright
from .reading import Row
from .rests import bar_lines, count_columns
from .tuplets import Numbers, give_numbers

# How far from the lines of a tab the free end of a stem is, and how short a stem can be.
LEAVES = (0.7, 9.0)
# How far under or over the tab it may begin: Guitar Pro leaves the upper part of the stem of a half out.
BEGINS = 2.7
SHORTEST = 0.9
# No two stems are as close as the strings in the picture of a chord.
CLOSE, FEWEST_STRINGS = 0.9, 4
# A stem without a tail this much shorter than those with one is that of a half.
HALF_STEM = 0.7
LONGER = (
    "Only some of these notes are in a circle: they last longer than the others, in a voice of their own."
)
# The same where numbers in circles show what a half is: the stem of a chord held over is shorter too.
HALF_OF_RING = 0.55
# The room between the last beat and the bar line, which does not come from its length.
AT_END = 0.8
# How far a stem may be from its numbers.
BESIDE = 0.6


@dataclass(eq=False)
class Column:
    """Numbers one over the other, which start together and have one stem.

    ``x`` is the middle of their figures, without brackets, and ``x0`` and ``x1`` where the widest
    begins and ends. ``small`` marks grace notes: they last nothing. ``things`` are the caller's own
    and are given back untouched. ``ring``: they are in a circle,
    ``part_in_ring``: only some of them.
    """

    x: float
    x0: float
    x1: float
    small: bool = False
    things: Sequence[object] = ()
    ring: bool = False
    part_in_ring: bool = False


@dataclass(eq=False)
class Measured:
    """One beat of a bar with its length. ``column`` is None for a rest, and for a stem that has no
    number: that is a chord held over, whose numbers the tab does not print again."""

    x: float
    column: Column | None
    rest: bool
    value: int  # 1, 2, 4, 8, 16, 32, 64
    dots: int
    tuplet: int  # 0, 3, 5, 6, 7 or 9
    start: Fraction  # in twelfths of a quarter, from the start of the bar
    ticks: Fraction  # 0 for a grace note
    grace: bool = False


@dataclass
class BarLengths:
    """One bar: its beats in order, and what is doubtful in it, as BarNotes has it."""

    beats: list[Measured] = field(default_factory=list)
    doubts: list[dict] = field(default_factory=list)


def has_stems(row: Row) -> bool:
    """Does this tab have stems or rests of its own? One without them shows no lengths.

    Ask every row of a tab before measuring any: where some have stems, a row without them holds
    whole notes only, and ``lengths`` reads it so. A tab under a staff leaves its rests to the staff,
    so there only stems count.
    """
    notation = notation_of(row.page)
    staff = notation.staff_of(row)
    return bool(stems_of_tab(notation, staff)) or bool(notation.beats(staff) and not over_it(notation, staff))


def lengths(row: Row, columns: Sequence[Column], rings: bool = False) -> list[BarLengths]:
    """The beats of a tab with stems, one entry for each bar of the row.

    Every column is in exactly one beat. A column without a stem is a whole note. A half and a quarter
    look alike under a tab where the stem is not shorter, so the time of the bar decides; when it does
    not add up all the same, the bar has a doubt ``length``. ``rings``: this tab draws a circle around the
    numbers of a half or a whole, so nothing needs to be guessed.
    """
    notation = notation_of(row.page)
    staff = notation.staff_of(row)
    beats = beats_of_tab(notation, staff, row, columns, rings)
    numbers = numbers_of(notation).of(staff)
    bars = []
    for i, bar in enumerate(row.bars):
        here = [b for b in beats if b.bar == i]
        counted = [b for b in here if not b.grace]
        full = bar_ticks(bar.time)
        give_numbers([n for n in numbers if bar_at(row, n.x) == i], counted, notation.space)
        settle(counted, full, bar.x1 - AT_END * notation.space, staff=False)
        place(here, full)
        doubts = too_long_or_short(here, full) + guesses(here)
        doubts += [
            {"reason": "length", "text": LONGER, "start": number(b.start)}
            for b in here
            if b.column and b.column.part_in_ring
        ]
        bars.append(BarLengths([measured(b, full) for b in here], doubts))
    return bars


def measured(beat: Beat, full: Fraction) -> Measured:
    """A beat that has its place in a bar of this length."""
    return Measured(
        beat.x,
        beat.column,
        beat.rest,
        beat.value,
        beat.dots,
        beat.tuplet,
        beat.start,
        length(beat, full),
        beat.grace,
    )


def beat_entry(beat: Measured, notes: list[dict]) -> dict:
    """A beat as notes.json has it: value, dots, tuplet, start, ticks, x, notes, and grace."""
    entry = {
        "value": beat.value,
        "dots": beat.dots,
        "tuplet": beat.tuplet,
        "start": number(beat.start),
        "ticks": number(beat.ticks),
        "x": round(beat.x, 2),
        "notes": notes,
    }
    return entry | ({"grace": True} if beat.grace else {})


# --- numbers of tuplets, for a whole page -------------------------------------------


def numbers_of(notation: Notation) -> Numbers:
    """The numbers of a page, each given to the staff or tab whose notes it speaks of."""
    if notation.numbers is None:
        tabs = [s for s in notation.staves if s.kind == "tab"]
        stems = {id(s): [as_beat(stem) for stem in stems_of_tab(notation, s)] for s in tabs}
        notation.numbers = Numbers(notation, stems)
    return notation.numbers


def as_beat(stem: Stem) -> Beat:
    return Beat(stem.x, stem.x, stem.x, 4, stem=stem)


# --- the stems of a tab --------------------------------------------------------------


def over_it(notation: Notation, staff: Staff) -> bool:
    """Is there a staff right over this tab?"""
    before = [s for s in notation.staves if s.bottom < staff.top and s.x0 < staff.x1 and staff.x0 < s.x1]
    return bool(before) and before[-1].kind == "staff"


def stems_of_tab(notation: Notation, staff: Staff) -> list[Stem]:
    """The strokes that leave a tab, with the beams or flags at their ends.

    All stems of a tab leave it on one side.
    """
    space, lines = notation.space, bar_lines(notation.page, staff, notation.edges.get(id(staff), []))
    held = {id(s) for s in notation.stems if s.heads}
    taken = {(s.x, s.y0) for s in notation.stems if id(s) in held}
    found: list[Stem] = []
    pictures = in_chord_pictures(notation.page.uprights, space)
    for u in sorted(notation.page.uprights, key=lambda u: (u.x, u.y0)):
        if id(u) in pictures:
            continue
        way = leaves(notation, staff, u.x, u.y0, u.y1)
        if way is None or (u.x, u.y0) in taken or any(abs(u.x - x) < 0.4 * space for x in lines):
            continue
        if is_hook(notation, u, space):
            continue
        same = next((s for s in found if abs(s.x - u.x) < 0.3 * space and s.up == (way == "up")), None)
        if same:
            same.y0, same.y1 = min(same.y0, u.y0), max(same.y1, u.y1)
        else:
            found.append(Stem(u.x, u.y0, u.y1, up=way == "up"))
    found = [s for s in found if s.y1 - s.y0 > SHORTEST * space]
    up = 2 * sum(s.up for s in found) > len(found)
    found = [s for s in found if s.up == up]
    for stem in found:
        notation.count_tails(stem, space, 4.2 * space)
    return found


def is_hook(notation: Notation, stroke: Upright, space: float) -> bool:
    """Is this the end of a bracket, such as that of an ending: a corner with a thin level line?"""
    return any(
        line.thick < 0.25 * space
        and line.x1 - line.x0 > 1.5 * space
        and min(abs(line.x0 - stroke.x), abs(line.x1 - stroke.x)) < 0.2 * space
        and min(abs(line.y - stroke.y0), abs(line.y - stroke.y1)) < 0.2 * space
        for line in notation.page.flats
    )


def in_chord_pictures(strokes: Iterable[Upright], space: float) -> set[int]:
    """The strings in the small pictures of chords: at least four strokes of one height, close together."""
    found: set[int] = set()
    level: dict[tuple[float, float], list[Upright]] = defaultdict(list)
    for stroke in strokes:
        level[round(stroke.y0, 1), round(stroke.y1, 1)].append(stroke)
    for own in level.values():
        run: list[Upright] = []
        for stroke in sorted(own, key=lambda u: u.x):
            if run and stroke.x - run[-1].x > CLOSE * space:
                run = []
            run.append(stroke)
            if len(run) >= FEWEST_STRINGS:
                found |= {id(u) for u in run}
    return found


def leaves(notation: Notation, staff: Staff, x: float, y0: float, y1: float) -> str | None:
    """On which side of the tab a stroke ends that begins on it or right beside it."""
    space, lines = notation.space, staff.space
    if not staff.x0 < x < staff.x1:
        return None
    near, far = LEAVES[0] * space, LEAVES[1] * space
    from_top, from_bottom = staff.top - 0.4 * lines, staff.bottom + BEGINS * space
    others = [s for s in notation.staves if s.kind == "tab" and s is not staff]
    if staff.bottom + near < y1 < staff.bottom + far and from_top < y0 < from_bottom:
        # The stem of a chord on the next tab begins there.
        return None if any(s.top - 0.4 * s.space < y0 < s.bottom for s in others) else "down"
    if (
        staff.top - far < y0 < staff.top - near
        and staff.top - BEGINS * space < y1 < staff.bottom + 0.4 * lines
    ):
        if not any(s.top - 0.4 * s.space < y0 < s.bottom + 1.6 * space for s in others):
            return "up"
    return None


# --- the beats of a tab ---------------------------------------------------------------


def beats_of_tab(
    notation: Notation, staff: Staff, row: Row, columns: Sequence[Column], rings: bool
) -> list[Beat]:
    space = notation.space
    stems = stems_of_tab(notation, staff)
    owned = give_stems(stems, columns, space)
    usual = max((free_part(s, staff) for s in stems), default=0.0)
    beats = [replace_bar(b, row) for b in notation.beats(staff)]
    for stem in stems:
        column = owned.get(id(stem))
        x = column.x if column else stem.x
        bar = bar_at(row, stem.x)
        # A half may have a shorter stem than those with a tail in its bar, or else than all others.
        tailed = [free_part(s, staff) for s in stems if s.tails and bar_at(row, s.x) == bar]
        short = free_part(stem, staff) < (HALF_OF_RING if rings else HALF_STEM) * max(tailed, default=usual)
        beat = Beat(x, column.x0 if column else x, column.x1 if column else x, 4 * 2**stem.tails, stem=stem)
        beat.column, beat.bar, beat.alike = column, bar_at(row, x), not stem.tails
        if not stem.tails and (column.ring if rings and column else short):
            beat.value = 2
        beat.alike = beat.alike and not (rings and column)
        beat.dots = dots_beside(notation, staff, stem, beat, stems)
        beats.append(beat)
    with_stem = {id(c) for c in owned.values()}
    for column in (c for c in columns if id(c) not in with_stem):
        beat = Beat(column.x, column.x0, column.x1, 1, grace=column.small, column=column)
        beat.bar = bar_at(row, column.x)
        beats.append(beat)
    return sorted(beats, key=lambda b: b.x)


def replace_bar(rest: Beat, row: Row) -> Beat:
    return Beat(
        rest.x, rest.x0, rest.x1, rest.value, rest=True, y=rest.y, dots=rest.dots, bar=bar_at(row, rest.x)
    )


def give_stems(stems: Sequence[Stem], columns: Sequence[Column], space: float) -> dict[int, Column]:
    """The column of each stem. A chord has one stem: the nearest."""
    found: dict[int, tuple[float, Stem, Column]] = {}
    for stem in stems:

        def away(column: Column, x: float = stem.x) -> float:
            return max(column.x0 - x, x - column.x1, 0.0)

        column = min(columns, key=lambda c: (away(c), abs(c.x - stem.x)), default=None)
        if column is None or column.small or away(column) >= BESIDE * space:
            continue
        aside = abs(column.x - stem.x)
        if id(column) not in found or aside < found[id(column)][0]:
            found[id(column)] = aside, stem, column
    return {id(stem): column for _, stem, column in found.values()}


def free_part(stem: Stem, staff: Staff) -> float:
    """How far a stem stands out of its tab, or how long it is when it begins outside."""
    return min(stem.y1, staff.top) - stem.y0 if stem.up else stem.y1 - max(stem.y0, staff.bottom)


def dots_beside(notation: Notation, staff: Staff, stem: Stem, beat: Beat, stems: Sequence[Stem]) -> int:
    """The dots beside a stem, anywhere along its free part."""
    space = notation.space
    if stem.up:
        top, bottom = stem.end - 1.3 * space, min(stem.y1, staff.top) + 0.3 * space
    else:
        top, bottom = max(stem.y0, staff.bottom) - 0.3 * space, stem.end + 1.3 * space
    reach = max(3.2 * space, beat.x1 - stem.x + 2 * space)
    dots = [
        dot
        for dot in notation.dots
        if 0.1 * space < dot.x0 - stem.x < reach
        and top < dot.y < bottom
        and not any(stem.x + 0.1 * space < s.x < dot.x0 for s in stems)
    ]
    notation.used |= {id(dot) for dot in dots}
    return count_columns([dot.x0 for dot in dots], space)
