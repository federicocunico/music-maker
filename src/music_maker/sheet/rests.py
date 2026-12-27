"""Rests and dots: which staff a rest is on, and which note or rest a dot lengthens."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from .heads import Beat, Head
from .lines import Staff
from .page import Page, Symbol

if TYPE_CHECKING:
    from .notation import Notation

RESTS = {
    "restDoubleWhole": 1,
    "restWhole": 1,
    "restHalf": 2,
    "restQuarter": 4,
    "rest8th": 8,
    "rest16th": 16,
    "rest32nd": 32,
    "rest64th": 64,
}
# How far from the edge of a bar the strokes of its line are: it may be double, or thin and thick.
AT_EDGE = 1.2
# How far over or under its staff a rest can be.
FAR_REST = 10
# So much nearer to its own lines a rest is than to those of the next system.
MUCH_NEARER = 2


# --- rests ---------------------------------------------------------------------------


def rests_of_page(notation: Notation) -> tuple[dict[int, list[Beat]], dict[int, list[Beat]]]:
    """The rests of each staff, and those of the staff over or under it that may be its own."""
    found: dict[int, list[Beat]] = defaultdict(list)
    others: dict[int, list[Beat]] = defaultdict(list)
    signs = [
        q
        for q in notation.page.symbols
        if q.name in RESTS and not notation.on_single_line((q.x0 + q.x1) / 2, (q.y0 + q.y1) / 2)
    ]
    rests = [
        Beat((q.x0 + q.x1) / 2, q.x0, q.x1, RESTS[q.name], rest=True, y=(q.y0 + q.y1) / 2) for q in signs
    ]
    # Two voices that are silent together may have their rests printed on the same place.
    rests = [r for i, r in enumerate(rests) if not any(same_rest(r, o, notation.space) for o in rests[:i])]
    reaches = {id(s): reaches_of(notation, s) for s in notation.staves}
    for rest in rests:
        staves = [s for s in notation.staves if s.x0 < rest.x0 < s.x1]
        near = [s for s in staves if s.away(rest.y, rest.y) * s.space < FAR_REST * notation.space_of(s)]
        near = sorted(near, key=lambda s: s.away(rest.y, rest.y) * s.space)[:2]
        if not near:
            continue
        staff = near[0]
        if near[0].away(rest.y, rest.y) > 0.5:
            # It was moved out of the way of the other voice: it is over or under what plays there.
            staff = min(near, key=lambda s: gap(rest, s, reaches[id(s)]))
            # The notes of the next system may be in line with it by chance.
            away = [s.away(rest.y, rest.y) * s.space / notation.space for s in near]
            if len(near) == 2 and away[1] - away[0] > MUCH_NEARER and not notation.together(*near):
                staff = near[0]
            # Which of two staves that are played together it belongs to, only their bars tell.
            for other in (s for s in near if s is not staff and notation.together(s, staff)):
                rest.between = True
                others[id(other)].append(rest)
        found[id(staff)].append(rest)
    placed = [rest for own in found.values() for rest in own]
    notation.used |= {id(q) for q in signs if any(abs(q.x0 - r.x0) + abs(q.x1 - r.x1) < 0.2 for r in placed)}
    return found, others


def reaches_of(notation: Notation, staff: Staff) -> list[tuple[float, float, float, float]]:
    """From where to where the heads and stems of a staff go."""
    heads = [h for h in notation.heads if h.staff is staff]
    stems = {id(h.stem): h.stem for h in heads if h.stem}
    return [(h.x0, h.x1, h.y, h.y) for h in heads] + [(s.x, s.x, s.y0, s.y1) for s in stems.values()]


def gap(rest: Beat, staff: Staff, reaches: Sequence[tuple[float, float, float, float]]) -> float:
    """How far a rest is from the lines of a staff, or from the notes that it plays around there."""
    wide = 3 * staff.space
    gaps = [staff.away(rest.y, rest.y) * staff.space]
    for x0, x1, top, bottom in reaches:
        if x0 - wide < rest.x1 and rest.x0 < x1 + wide:
            gaps.append(max(top - rest.y, rest.y - bottom, 0.0))
    return min(gaps) / staff.space


def same_rest(a: Beat, b: Beat, space: float) -> bool:
    return a.value == b.value and abs(a.x - b.x) < 0.1 * space and abs(a.y - b.y) < 0.1 * space


# --- dots ----------------------------------------------------------------------------


def dots_that_lengthen(notation: Notation) -> list[Symbol]:
    """A dot beside a head lengthens it. One over a head, or at the end of its stem, makes it short, and
    two in a column beside a bar line repeat."""
    dots = [q for q in notation.page.symbols if q.name == "augmentationDot"]
    others: set[int] = set()
    for staff in notation.staves:
        others |= repeat_dots(notation, staff, dots)
    notation.used |= others
    for head in notation.heads:
        space = head.staff.space
        for dot in dots:
            # Beyond the end of a stem, but on the other side right at the head.
            along = head.stem and (dot.y - head.y) * (head.stem.end - head.y) > 0
            reach = max(abs(head.stem.end - head.y), 1.2 * space) if along else 1.2 * space
            level = 0.6 * space < abs(dot.y - head.y) < reach + 1.6 * space
            if (
                level
                and abs((dot.x0 + dot.x1) / 2 - head.x) < 0.3 * space
                and not on_other(notation, dot, head)
                and not right_after(notation, dot, space)
            ):
                others.add(id(dot))
    return [dot for dot in dots if id(dot) not in others]


def right_after(notation: Notation, dot: Symbol, space: float) -> bool:
    """Does this dot stand right beside a head? Over the head of another voice it lengthens all the same."""
    return any(
        -0.1 * space < dot.x0 - h.x1 < 0.5 * space and abs(dot.y - h.y) < 0.6 * space for h in notation.heads
    )


def on_other(notation: Notation, dot: Symbol, head: Head) -> bool:
    """Is this dot on a staff that is not that of the head?"""
    near = 0.2 * notation.space
    return any(
        s is not head.staff and s.top - near < dot.y < s.bottom + near and s.x0 < dot.x0 < s.x1
        for s in notation.staves
    )


def repeat_dots(notation: Notation, staff: Staff, dots: Sequence[Symbol]) -> set[int]:
    space = notation.space_of(staff)
    middle, high = (staff.top + staff.bottom) / 2, staff.bottom - staff.top
    mine = [q for q in dots if staff.top < q.y < staff.bottom and staff.x0 < q.x0 < staff.x1]
    found = set()
    for dot in mine:
        column = [q for q in mine if abs(q.x0 - dot.x0) < 0.15 * space]
        ys = [q.y for q in column]
        # One program puts them half a space too high.
        centered = abs(sum(ys) / len(ys) - middle) < 0.6 * space
        if len(column) < 2 or not centered or max(ys) - min(ys) > 0.62 * high:
            continue
        line = min(
            (max(dot.x0 - x, x - dot.x1, 0) for x in bar_lines(notation.page, staff)), default=float("inf")
        )
        # The dots of a chord stand beside its heads, each beside its own.
        before = [h for h in notation.heads if h.staff is staff and h.x1 < dot.x0 + 0.1 * space]
        head = max(
            min((dot.x0 - h.x1 for h in before if abs(h.y - y) < 0.7 * space), default=float("inf"))
            for y in ys
        )
        if line < min(1.3 * space, head):
            found.add(id(dot))
    return found


def give_dots(notation: Notation, beats: Sequence[Beat], space: float) -> None:
    """A dot lengthens the head or rest that is nearest on its left, in its space or in the one next to
    its line."""
    found: dict[int, list[float]] = defaultdict(list)
    # The dots of both voices stand after the heads of both.
    ends = [
        max(o.x1 for o in beats if o is beat or o.stem and beat.stem and abs(o.x - beat.x) < 1.6 * space)
        for beat in beats
    ]
    for dot in notation.dots:
        near = [
            (away, i)
            for i, beat in enumerate(beats)
            if (away := dot_away(dot, beat, ends[i], space)) is not None
        ]
        if near:
            found[min(near)[1]].append(dot.x0)
            notation.used.add(id(dot))
    for i, beat in enumerate(beats):
        beat.dots = count_columns(found[i], space)
    # A chord may have a dot more than it has spaces: it stands over or under the others.
    used = [dot for dot in notation.dots if id(dot) in notation.used]
    for dot in notation.dots:
        if any(abs(dot.x0 - o.x0) < 0.2 * space and abs(dot.y - o.y) < 1.3 * space for o in used):
            notation.used.add(id(dot))


def dot_away(dot: Symbol, beat: Beat, end: float, space: float) -> float | None:
    """How far a dot is from the nearest head it could belong to, or None. ``end`` is that of all heads that
    sound together."""
    level, reach = (1.3 if beat.rest else 0.7) * space, (1.0 if beat.grace else 1.7) * space
    if dot.x0 - end >= reach:
        return None
    places = [(h.y, h.x1) for h in beat.heads] or [(beat.y, beat.x1)]
    return min(
        (
            max(dot.x0 - end, 0.0) + 2 * abs(dot.y - y) + 0.1 * max(dot.x0 - x, 0.0)
            for y, x in places
            if dot.x0 - x > -0.1 * space and abs(dot.y - y) < level
        ),
        default=None,
    )


def count_columns(places: Iterable[float], space: float) -> int:
    """How many dots stand side by side: those of a chord, one over the other, count once."""
    ordered = sorted(places)
    return min(3, sum(i == 0 or x - ordered[i - 1] > 0.3 * space for i, x in enumerate(ordered)))


def bar_lines(page: Page, staff: Staff, edges: Sequence[float] = ()) -> list[float]:
    """Where strokes at least as high as a staff cross it, and its two ends. A long stem crosses a staff too:
    where the bars are known only the strokes beside their ``edges`` count."""
    near = 0.3 * staff.space
    return [staff.x0, staff.x1] + [
        u.x
        for u in page.uprights
        if u.y0 < staff.top + near
        and u.y1 > staff.bottom - near
        and staff.x0 <= u.x <= staff.x1
        and (not edges or any(abs(u.x - x) < AT_EDGE * staff.space for x in edges))
    ]
