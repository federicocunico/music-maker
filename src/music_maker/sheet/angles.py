"""The angled lines of bends and dives on a staff: from a head to the pitch that its string is moved to.

    angles_of(page, space)           where each of them begins and ends
    bent(heads, angles, space)       tells each head at such an end where its string was before

A small head at an end is no note: it shows only a pitch, before the note or after it. A head of the usual
size at the far end is the same note, held over.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .heads import Head
from .page import Page, Point

Angle = tuple[Point, Point]

# Two strokes that meet are this near, in spaces of the staff.
MEET = 0.1
# An angle ends this near to the middle of its head, across and up.
ACROSS, UP = 0.6, 1.0


def angles_of(page: Page, space: float) -> list[Angle]:
    """Two strokes from the left to the right, the second of which begins where the first ends."""
    near = MEET * space
    lines = sorted(page.slanted, key=lambda line: line.x0)
    return [
        ((one.x0, one.y0), (two.x1, two.y1))
        for one in lines
        for two in lines
        if two is not one and abs(two.x0 - one.x1) < near and abs(two.y0 - one.y1) < near
    ]


def at_end(head: Head, angles: Iterable[Angle], space: float) -> bool:
    return any(off(head, end, space) is not None for angle in angles for end in angle)


def off(head: Head, end: Point, space: float) -> float | None:
    """How far a head is from the end of an angle, when it is near enough."""
    across, up = abs(head.x - end[0]), abs(head.y - end[1])
    return across + up if across < ACROSS * space and up < UP * space else None


def bent(heads: Sequence[Head], angles: Sequence[Angle], space: float) -> None:
    """Give the heads that angles lead to the pitch before the bend. The heads have their pitches."""

    def head_at(end: Point) -> Head | None:
        near = [(away, i) for i, h in enumerate(heads) if (away := off(h, end, space)) is not None]
        return heads[min(near)[1]] if near else None

    for start, end in sorted(angles):
        one, other = head_at(start), head_at(end)
        if one is None or other is None or other.x <= one.x or one.pitch is None:
            continue
        other.bent_from = one.pitch if one.bent_from is None else one.bent_from
        # From a small head on, the string is bent before the note is played: there it begins.
        other.tie = other.tie or not (one.grace or other.grace)
