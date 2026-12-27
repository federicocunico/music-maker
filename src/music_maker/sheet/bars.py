"""Find the bars of a system: bar lines, repeats, double lines and time signatures.

``space`` is the distance between two lines of a staff, and every distance is in it.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise

from .lines import carries_stems
from .page import Upright
from .systems import Bar, Row, System

# Strokes that are less apart belong to one sign, and one that is thicker is the thick one of a repeat.
ONE_SIGN, THICK = 0.85, 0.25
# How far a bar line may be at another place in another staff, and end before or after its staff.
ASIDE, OFF_END = 0.35, 0.25
# A head this near to a stroke is on its stem. A grace note may be as near to a bar line.
TOUCHES, GRACE = 0.35, 0.8
# How far over or under its staff, or beyond the end of its stem, such a head can be.
AT_STAFF = 0.6
# The dashes of a bar line, at least so many, have holes that are no longer than this.
DASHES, HOLE = 3, 1.0
# After a clef, a key or a time, an empty place wider than this is a bar with nothing in it.
EMPTY_AFTER_SIGN, EMPTY = 4.5, 3.0
# A time signature between a bar line and the sign that starts a repeat makes them this far apart at most.
TIME_BEFORE_REPEAT = 12
FIGURES = {f"timeSig{i}": str(i) for i in range(10)}
WHOLE_TIMES = {"timeSigCommon": (4, 4), "timeSigCutCommon": (2, 2)}
# What stands before the music of a bar and is not music.
BEFORE_MUSIC = ("accidental", "timeSig", "gClef", "fClef", "cClef", "unpitched", "6string", "4string")
TWO_BARS = "repeat2Bars"
MUSIC = ("notehead", "rest", "repeat1Bar", TWO_BARS)
# Blocks that rest for one bar, and for two or more: before there was a sign for rests of many bars.
LONG_REST = "restDoubleWhole"
BLOCKS = ("restWhole", LONG_REST)


@dataclass(frozen=True)
class Stroke:
    """What may be a bar line, at one staff."""

    x: float
    thick: float
    top: float
    bottom: float


@dataclass
class Sign:
    """Upright strokes that stand together, with the dots beside them."""

    strokes: list[tuple[float, float]]  # place and thickness; none for the open end of a staff
    x0: float
    x1: float
    ends: bool = False  # a repeat ends here
    starts: bool = False


def find_bars(system: System) -> list[Bar]:
    """The bars of a system from the left."""
    signs = without_lines_in_repeats(system, signs_of(system))
    space = system.space
    starts_after: dict[int, float] = {}
    if len(signs) > 2 and not holds_bar(system, signs[0].x1, signs[1].x0):
        absorb(signs, 0, starts_after)
    if len(signs) > 2 and not holds_bar(system, signs[-2].x1, signs[-1].x0):
        signs.pop()  # the time or key of the next line
    i = 1
    while i < len(signs) - 1:
        this, after = signs[i], signs[i + 1]
        near = after.starts and not after.ends and after.x0 - this.x1 < TIME_BEFORE_REPEAT * space
        if near and not holds_bar(system, this.x1, after.x0):
            absorb(signs, i, starts_after)
        i += 1
    bars = []
    for left, right in zip(signs, signs[1:], strict=False):
        x0 = left.x0 if left is signs[0] else (left.x0 + left.x1) / 2
        inside = starts_after.get(id(left), left.x1)
        bar = Bar(x0, (right.x0 + right.x1) / 2, inside, repeat_start=left.starts)
        bar.repeat_end = 2 if right.ends else 0
        bar.double = is_double(right, space)
        bars.append(bar)
    place_times(system, bars)
    for bar in bars:
        bar.count = count_of(system, bar)
    return bars


def absorb(signs: list[Sign], i: int, starts_after: dict[int, float]) -> None:
    """Take a sign into the one before it, because there is no bar between them."""
    signs[i].starts |= signs[i + 1].starts
    starts_after[id(signs[i])] = signs[i + 1].x1
    del signs[i + 1]


def is_double(sign: Sign, space: float) -> bool:
    """Two thin strokes, alone or before the two strokes that start a repeat."""
    if sign.ends:
        return False
    if sign.starts:
        return len(sign.strokes) > 3
    return len(sign.strokes) > 1 and all(thick < THICK * space for _, thick in sign.strokes)


# --- bar lines -------------------------------------------------------------------


def signs_of(system: System) -> list[Sign]:
    space = system.space
    signs: list[Sign] = []
    for x, thick in lines_of(system):
        left, right = x - thick / 2, x + thick / 2
        if signs and left - signs[-1].x1 < ONE_SIGN * space:
            signs[-1].strokes.append((x, thick))
            signs[-1].x1 = max(signs[-1].x1, right)
        else:
            signs.append(Sign([(x, thick)], left, right))
    for sign in signs:
        if len(sign.strokes) > 1 or sign.strokes[0][1] > THICK * space:
            sign.ends = has_dots(system, sign.x0 - 1.9 * space, sign.x0)
            sign.starts = has_dots(system, sign.x1, sign.x1 + 1.9 * space)
    if not signs or signs[0].x0 > system.x0 + 1.2 * space:
        signs.insert(0, Sign([], system.x0, system.x0))
    if signs[-1].x1 < system.x1 - 1.5 * space:
        signs.append(Sign([], system.x1, system.x1))
    return signs


def without_lines_in_repeats(system: System, signs: list[Sign]) -> list[Sign]:
    """Without the strokes that are a part of a sign that repeats two bars.

    That sign stands on the line between its two bars. Where it stands in the first of them, the second is
    blank, and the stroke through it is no bar line.
    """
    two = [q for q in system.page.symbols if q.name == TWO_BARS and on_staff(system.rows[0], q.y0, q.y1)]
    kept = []
    for i, sign in enumerate(signs):
        inside = any(q.x0 < (sign.x0 + sign.x1) / 2 < q.x1 for q in two)
        after = signs[i + 1 : i + 3]
        blank = len(after) == 2 and not any(after[0].x1 < x < after[1].x0 for x in music_of(system))
        if not (inside and blank):
            kept.append(sign)
    return kept


def lines_of(system: System) -> list[tuple[float, float]]:
    """Place and thickness of the strokes that cross every staff of the system at the same place."""
    each = [list(crossing(system, i)) for i in range(len(system.rows))]
    if not all(each):
        return []
    found = []
    for stroke in each[0]:
        same = [stroke, *(min(own, key=lambda s: abs(s.x - stroke.x)) for own in each[1:])]
        in_line = all(abs(s.x - stroke.x) < ASIDE * system.space for s in same)
        if in_line and not is_stem(system, same):
            found.append((stroke.x, max(s.thick for s in same)))
    return found


def crossing(system: System, index: int) -> Iterator[Stroke]:
    """The strokes from the first line of a staff to the last, or on to the next staff."""
    row = system.rows[index]
    space = row.space
    reach = [
        u
        for u in system.page.uprights
        if row.staff.x0 - 0.4 * space < u.x < row.staff.x1 + 0.6 * space
        and u.y0 < row.bottom
        and u.y1 > row.top
    ]
    highest, lowest = edge(reach, row)
    for pieces in same_place(reach, 0.12 * space):
        top, bottom = whole(pieces, row)
        covers = top <= row.top + OFF_END * space and bottom >= row.bottom - OFF_END * space
        # Over the first staff and under the last a bar line does not go on, as a stem does.
        over = index == 0 and top < highest - ASIDE * space
        under = index == len(system.rows) - 1 and bottom > lowest + ASIDE * space
        if (covers and not over and not under) or is_dashed(pieces, row):
            thick = max(u.thick for u in pieces)
            yield Stroke(sum(u.x for u in pieces) / len(pieces), thick, top, bottom)


def edge(strokes: Iterable[Upright], row: Row) -> tuple[float, float]:
    """How far up and down the line at the left of a staff goes. It may lead to a staff that is hidden."""
    left = [u for u in strokes if abs(u.x - row.staff.x0) < 0.4 * row.space]
    return min([row.top, *(u.y0 for u in left)]), max([row.bottom, *(u.y1 for u in left)])


def same_place(strokes: Iterable[Upright], near: float) -> Iterator[list[Upright]]:
    """Strokes one over the other. A bar line can be drawn in a piece for each staff."""
    pieces: list[Upright] = []
    for stroke in sorted(strokes, key=lambda u: u.x):
        if pieces and stroke.x - pieces[-1].x >= near:
            yield pieces
            pieces = []
        pieces.append(stroke)
    if pieces:
        yield pieces


def whole(pieces: Sequence[Upright], row: Row) -> tuple[float, float]:
    """From where to where the pieces go without a hole, at the height of this staff."""
    ordered = sorted(pieces, key=lambda u: u.y0)
    top, bottom = ordered[0].y0, ordered[0].y1
    for piece in ordered[1:]:
        if piece.y0 <= bottom + 0.3 * row.space:
            bottom = max(bottom, piece.y1)
        elif bottom < row.top + OFF_END * row.space:
            top, bottom = piece.y0, piece.y1  # what came before is over the staff
    return top, bottom


def is_dashed(pieces: Sequence[Upright], row: Row) -> bool:
    """Do short strokes lead from the first line to the last, all alike and as far apart?"""
    ordered = sorted(pieces, key=lambda u: u.y0)
    holes = [b.y0 - a.y1 for a, b in pairwise(ordered)]
    if len(ordered) < DASHES or not all(0.05 * row.space < hole < HOLE * row.space for hole in holes):
        return False
    inner = [u.y1 - u.y0 for u in ordered[1:-1]]
    alike = max(inner) < 1.3 * min(inner) and max(holes) - min(holes) < 0.25 * row.space
    # A dash or a hole may lie at the ends of the staff.
    off = max(holes) + OFF_END * row.space
    return alike and abs(ordered[0].y0 - row.top) < off and abs(ordered[-1].y1 - row.bottom) < off


def is_stem(system: System, strokes: Sequence[Stroke]) -> bool:
    """A stem has a head beside it or ends in a beam, and is no bar line even when it is as long as the staff.

    Two stems of a piano can stand in line, one on each staff. Over the whole height of a tab no stem
    goes: it begins at a number.
    """
    return all(
        row.kind != "tab" and (touches_head(system, row, stroke) or holds_beam(system, row, stroke))
        for row, stroke in zip(system.rows, strokes, strict=True)
    )


def touches_head(system: System, row: Row, stroke: Stroke) -> bool:
    """Is there a head at this stroke: on the staff, or on ledger lines, where the stem then ends?"""
    near, reach = TOUCHES * row.space, AT_STAFF * row.space
    return any(
        q.name.startswith("notehead")
        and q.size > GRACE
        and min(abs(q.x0 - stroke.x), abs(q.x1 - stroke.x)) < near
        and (
            row.top - reach < q.y < row.bottom + reach
            or min(abs(q.y - stroke.top), abs(q.y - stroke.bottom)) < reach
        )
        for q in system.page.symbols
    )


def holds_beam(system: System, row: Row, stroke: Stroke) -> bool:
    """Does a beam join this stroke to another one, both on the same side of it? The head of a stem may be a
    sign that is not known."""
    near = 0.2 * row.space

    def ends(stem: Upright | Stroke, x: float, ys: Sequence[float]) -> set[str]:
        """Which ends of a stroke are at this side of a beam."""
        if abs(stem.x - x) > near:
            return set()
        top, bottom = (stem.top, stem.bottom) if isinstance(stem, Stroke) else (stem.y0, stem.y1)
        return {end for end, y in (("top", top), ("bottom", bottom)) if min(ys) - near < y < max(ys) + near}

    for block in system.page.blocks:
        xs, _ = zip(*block.points, strict=True)
        if max(xs) - min(xs) < row.space:
            continue
        sides = [(x, [b for a, b in block.points if abs(a - x) < near]) for x in (min(xs), max(xs))]
        for here, there in (sides, sides[::-1]):
            if (own := ends(stroke, *here)) and any(own & ends(u, *there) for u in system.page.uprights):
                return True
    return False


def has_dots(system: System, x0: float, x1: float) -> bool:
    """Do most staves have two dots here, one over the other and as far from the middle?"""
    rows = sum(row_has_dots(system, row, x0, x1) for row in system.rows)
    return 2 * rows >= len(system.rows)


def row_has_dots(system: System, row: Row, x0: float, x1: float) -> bool:
    dots = []
    for q in system.page.symbols:
        if x0 < (q.x0 + q.x1) / 2 < x1 and row.top < (q.y0 + q.y1) / 2 < row.bottom:
            if q.name == "repeatDots":
                return True
            # A tab has no heads: what looks like one is a large dot.
            if q.name == "augmentationDot" or (row.kind == "tab" and q.name == "noteheadBlack"):
                dots.append(((q.x0 + q.x1) / 2, (q.y0 + q.y1) / 2 - row.middle))
    return any(are_pair(a, b, row.space) for a in dots for b in dots)


def are_pair(a: tuple[float, float], b: tuple[float, float], space: float) -> bool:
    """Two dots, given by how far they are to the right and under the middle of the staff."""
    near = 0.25 * space
    if abs(a[0] - b[0]) > near:
        return False
    # One font sets both of them half a space too high.
    mirrored = abs(a[1] + b[1]) < near and b[1] - a[1] > 0.6 * space
    return mirrored or (abs(b[1] - a[1] - space) < near and abs(a[1] + b[1]) < 1.2 * space)


# --- what is in a bar ------------------------------------------------------------


def holds_bar(system: System, x0: float, x1: float) -> bool:
    """Is there a bar between two signs, and not only a clef, a key or a time?"""
    space = system.space
    if any(x0 < x < x1 for x in music_of(system)):
        return True
    taken = sorted(
        (q.x0, q.x1)
        for q in system.page.symbols
        if q.name.startswith(BEFORE_MUSIC)
        and x0 < (q.x0 + q.x1) / 2 < x1
        and any(r.top - 3 * space < (q.y0 + q.y1) / 2 < r.bottom + 3 * space for r in system.rows)
    )
    taken += [(q.x0, q.x1) for q in system.page.letters if q.text in "TAB" and in_tab(system, q, x0, x1)]
    at, widest = x0, 0.0
    for left, right in [*sorted(taken), (x1, x1)]:
        widest = max(widest, left - at)
        at = max(at, right)
    return widest > (EMPTY_AFTER_SIGN if taken else EMPTY) * space


def in_tab(system: System, letter, x0: float, x1: float) -> bool:
    x, y = (letter.x0 + letter.x1) / 2, (letter.y0 + letter.y1) / 2
    half = 0.5 * system.space
    return x0 < x < x1 and any(r.kind == "tab" and r.top - half < y < r.bottom + half for r in system.rows)


def music_of(system: System) -> list[float]:
    """Where the heads, rests and numbers of a system stand."""
    space = system.space
    rows = [(r.top - 4 * space, r.bottom + 4 * space) for r in system.rows]
    found = [
        (q.x0 + q.x1) / 2
        for q in system.page.symbols
        if q.name.startswith(MUSIC) and any(top < (q.y0 + q.y1) / 2 < bottom for top, bottom in rows)
    ]
    found += [
        (q.x0 + q.x1) / 2
        for q in system.page.letters
        if q.text.isdigit() and in_tab(system, q, system.x0, system.x1)
    ]
    return sorted(found)


def count_of(system: System, bar: Bar) -> int:
    """How many bars this one stands for: a rest with a number over its middle, as a thick bar on the staff or
    as the blocks that stood for so many bars before."""
    row, space = system.rows[0], system.space
    ends = long_rests(system, bar)
    if not ends:
        return 1
    middle = (min(e[0] for e in ends) + max(e[1] for e in ends)) / 2
    signs = [(q.x0, q.x1, q.y0, q.y1, FIGURES.get(q.name)) for q in system.page.symbols]
    signs += [(q.x0, q.x1, q.y0, q.y1, q.text) for q in system.page.letters if q.text.isdigit()]
    over = sorted(
        (x0, x1, figure)
        for x0, x1, y0, y1, figure in signs
        if figure
        and row.top - 6 * space < y0
        and y1 < row.top + 0.2 * space
        and abs((x0 + x1) / 2 - middle) < 3 * space
    )
    centered = over and abs((over[0][0] + over[-1][1]) / 2 - middle) < space
    return max(int("".join(figure for _, _, figure in over)), 1) if centered else 1


def long_rests(system: System, bar: Bar) -> list[tuple[float, float]]:
    """From where to where the signs go that may be a rest of many bars, in a bar without anything else."""
    row, space = system.rows[0], system.space
    level = [(q.x0, q.x1, q.y0, q.y1, q.name) for q in system.page.symbols]
    level = [s for s in level if bar.x0 < s[0] and s[1] < bar.x1 and on_staff(row, s[2], s[3])]
    found = [s[:4] for s in level if s[4].startswith("restHBar")]
    # The bar between its two ends can look like half rests.
    of_rest = (*BLOCKS, "restHBar", "restHalf") if found else BLOCKS
    if any(name.startswith(MUSIC) and not name.startswith(of_rest) for *_, name in level):
        return []
    for block in system.page.blocks:
        xs, ys = zip(*block.points, strict=True)
        thick = max(xs) - min(xs) > 3 * space and max(ys) - min(ys) < 1.2 * space
        if thick and not carries_stems(system.page, block, space):
            found.append((min(xs), max(xs), min(ys), max(ys)))
    found = [(x0, x1) for x0, x1, y0, y1 in found if bar.x0 < x0 and x1 < bar.x1 and at_middle(row, y0, y1)]
    blocks = [s for s in level if s[4] in BLOCKS]
    return found or [(s[0], s[1]) for s in blocks if any(s[4] == LONG_REST for s in blocks)]


def on_staff(row: Row, y0: float, y1: float) -> bool:
    return row.top - 0.5 * row.space < (y0 + y1) / 2 < row.bottom + 0.5 * row.space


def at_middle(row: Row, y0: float, y1: float) -> bool:
    return abs((y0 + y1) / 2 - row.middle) < 0.4 * row.space


# --- time signatures -------------------------------------------------------------


def place_times(system: System, bars: Sequence[Bar]) -> None:
    """Give each time signature to the bar that it stands before."""
    music = music_of(system)
    for row in system.rows:
        for x, time in times_of(system, row):
            i = next((i for i, b in enumerate(bars) if b.x0 <= x < b.x1), None)
            if i is None:
                continue  # printed again on the next line
            # After the last note stands the time of the next bar. A note of the next line may be near too.
            late = 2 * x > bars[i].x0 + bars[i].x1
            if late and any(bars[i].x0 < m < x for m in music):
                i += 1
            if i < len(bars) and not bars[i].times:
                bars[i].times.append((x, time))


def times_of(system: System, row: Row) -> Iterator[tuple[float, tuple[int, int]]]:
    """Two figures of one height, one over the other, that meet in the middle of the staff."""
    space = system.space
    upper, lower = [], []
    for name, x0, y0, x1, y1 in figures(system, row):
        if name in WHOLE_TIMES:
            yield x0, WHOLE_TIMES[name]
        elif abs(y1 - row.middle) < 0.5 * space:
            upper.append((x0, x1, y1 - y0, name))
        elif abs(y0 - row.middle) < 0.5 * space:
            lower.append((x0, x1, y1 - y0, name))
    for x0, x1, high, count in numbers(upper, space):
        for a0, a1, a_high, unit in numbers(lower, space):
            same = abs(x0 + x1 - a0 - a1) / 2 < 0.6 * space and abs(high - a_high) < 0.45 * high
            if same and count and unit in (1, 2, 4, 8, 16, 32, 64):
                yield min(x0, a0), (count, unit)


def figures(system: System, row: Row) -> Iterator[tuple[str, float, float, float, float]]:
    """Large figures on a staff, as signs of music or, in a few programs, as ordinary letters."""
    space = system.space
    top, bottom = row.top - 3 * space, row.bottom + 3 * space
    signs = [(q.name, q) for q in system.page.symbols if q.name in FIGURES or q.name in WHOLE_TIMES]
    if row.kind != "tab":
        signs += [(f"timeSig{q.text}", q) for q in system.page.letters if q.text in "0123456789"]
    for name, q in signs:
        on_staff = row.staff.x0 < q.x0 < row.staff.x1 and top < q.y0 and q.y1 < bottom
        if on_staff and q.y1 - q.y0 > 1.3 * space:
            yield name, q.x0, q.y0, q.x1, q.y1


def numbers(
    parts: list[tuple[float, float, float, str]], space: float
) -> list[tuple[float, float, float, int]]:
    """Figures side by side as numbers, with their place and height."""
    found: list[tuple[float, float, float, str]] = []
    for x0, x1, high, name in sorted(parts):
        if found and x0 - found[-1][1] < 0.5 * space:
            before = found.pop()
            found.append((before[0], x1, high, before[3] + FIGURES[name]))
        else:
            found.append((x0, x1, high, FIGURES[name]))
    return [(x0, x1, high, int(digits)) for x0, x1, high, digits in found]
