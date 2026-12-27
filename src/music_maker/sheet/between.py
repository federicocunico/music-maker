"""Rests that stand between two staves of one system, as those of a piano do when two voices share a staff.

Such a rest may be of the lower voice of the staff over it, or of the upper voice of the one under it. The bars
of both tell: they are laid out with the rest on the one and on the other, and the way is taken in which both
add up and their notes start together where they stand in line.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from itertools import product

from . import voices
from .heads import Beat
from .in_line import disagree
from .lines import Staff
from .notation import Notation, bar_at
from .reading import Row
from .rhythm import numbers_of
from .voices import Layout

# More rests than this in one bar are not tried on both staves.
MOST_UNSURE = 5
# How unlikely it is that a bar does not add up, that a voice starts after a silence without a rest, and that
# two notes in line start apart.
WRONG, SILENT, OUT_OF_LINE = 4.0, 1.5, 2.0


def with_rests_between(
    notation: Notation, row: Row, index: int, beats: list[Beat], elsewhere: bool
) -> list[Beat]:
    """The beats of a bar, with those of the rests between two staves that belong here."""
    here = notation.staff_of(row)
    others = [b for b in notation.rests_between.get(id(here), []) if bar_at(row, b.x) == index]
    unsure = [*(b for b in beats if b.between), *others]
    for staff in (s for s in notation.staves if s is not here and notation.together(s, here)):
        shared = [
            b
            for b in notation.rests_between.get(id(staff), [])
            if any(is_same(b, own) for own in beats if own.between)
        ]
        shared += [b for b in others if any(is_same(b, own) for own in notation.rests.get(id(staff), []))]
        shared = [b for b in shared if place(b) not in notation.owners]
        if 0 < len(shared) <= MOST_UNSURE:
            share_out(notation, row, index, shared, (here, staff), elsewhere)
    kept = [b for b in beats if not b.between or notation.owners.get(place(b), here) is here]
    mine = [
        b for b in unsure if notation.owners.get(place(b)) is here and not any(is_same(b, o) for o in kept)
    ]
    return sorted([*kept, *(replace(b, bar=index) for b in mine)], key=lambda b: b.x)


def place(rest: Beat) -> tuple[float, float]:
    return rest.x, rest.y


def is_same(one: Beat, other: Beat) -> bool:
    return place(one) == place(other)


def share_out(
    notation: Notation,
    row: Row,
    index: int,
    rests: Sequence[Beat],
    staves: tuple[Staff, Staff],
    elsewhere: bool,
) -> None:
    """Find which of two staves each of these rests is on."""
    places = {place(rest) for rest in rests}
    sides = []
    for staff in staves:
        beats = [replace(b, bar=index, before=[]) for b in notation.beats(staff) if bar_at(row, b.x) == index]
        numbers = [n for n in numbers_of(notation).of(staff) if bar_at(row, n.x) == index]
        sides.append((staff, [b for b in beats if not (b.rest and place(b) in places)], numbers))
    # The nearer staff first: of two ways that are as good it is the likelier.
    nearer = [
        sorted(staves, key=lambda s: not any(is_same(rest, b) for b in notation.rests.get(id(s), [])))
        for rest in rests
    ]
    best = float("inf")
    for owners in product(*nearer):
        layouts = []
        for staff, beats, numbers in sides:
            own = [replace(r, bar=index) for r, owner in zip(rests, owners, strict=True) if owner is staff]
            own = sorted([*(replace(b) for b in beats), *own], key=lambda b: b.x)
            middle = (staff.top + staff.bottom) / 2
            layouts.append(
                voices.lay_out(own, numbers, row.bars[index], middle, notation.space_of(staff), elsewhere)
            )
        cost = sum(map(unlikely, layouts)) + OUT_OF_LINE * disagree(*map(moments, layouts), row.space)
        if cost < best - 0.01:
            best = cost
            notation.owners |= {place(r): owner for r, owner in zip(rests, owners, strict=True)}


def unlikely(layout: Layout) -> float:
    return layout.cost + WRONG * bool(layout.problem) + SILENT * layout.hole


def moments(layout: Layout) -> list[tuple[float, float]]:
    return [(b.x, float(b.start)) for voice in layout.voices for b in voice if b.heads]
