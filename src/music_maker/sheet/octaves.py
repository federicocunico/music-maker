"""Octave lines: 8va, 8vb and 15ma over or under a staff, and how far each one reaches.

A line that no hook ends at the end of a system goes on in the next one, where its label may stand again
or not. So what is open is kept in ``Pitches`` from one row to the next.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

from .page import Flat, Page, Symbol
from .reading import Row
from .words import Word, words_of

# By how many octaves each sign moves the notes. A plain 8 is up over the staff, and down under it.
SIGNS = {
    "ottava": None,
    "ottavaAlta": 1,
    "ottavaBassa": -1,
    "ottavaBassaBa": -1,
    "ottavaBassaVb": -1,
    "quindicesima": None,
    "quindicesimaAlta": 2,
}
WRITTEN = re.compile(r"\(?(8|15) ?(va|vb|ma|mb|v)?( ?(alta|bassa|b\.))?\)?[ .\-–—_]*$", re.IGNORECASE)
# The figures of a label without letters.
EIGHTS = ("timeSig8", "timeSig1", "timeSig5")
# How far a line may begin after its label, and how wide the holes between its dashes are.
HOLE = 2.5
# A dash is shorter than this.
DASH = 3


@dataclass(frozen=True)
class OctaveLine:
    x0: float
    x1: float
    octaves: int
    ends: bool = True  # False when it goes on in the next system
    found: bool = True  # False for a label without a line: how far it reaches is a guess


@dataclass(frozen=True)
class Label:
    x0: float
    x1: float
    y0: float
    y1: float
    octaves: int
    signs: tuple[int, ...] = ()  # those of music that it is made of, by their id


def octave_lines(row: Row, first: float, open_before: OctaveLine | None) -> list[OctaveLine]:
    """The octave lines of a row, from the left. ``first`` is where its first note begins, and
    ``open_before`` the line that the row above left open."""
    labels = sorted(labels_of(row), key=lambda q: q.x0)
    lines = [line_of(row, label) for label in labels]
    if open_before and not (lines and lines[0].x0 < first):
        over = open_before.octaves > 0
        if dashes := dashes_from(row, row.x0 - row.space, first, over):
            end = dashes[-1].x1
            goes_on = open_at_end(row, end, dashes[-1].y)
            lines.insert(0, OctaveLine(row.x0, end, open_before.octaves, not goes_on))
    # A line ends where the next one begins.
    return [
        replace(line, x1=min(line.x1, lines[i + 1].x0)) if i + 1 < len(lines) else line
        for i, line in enumerate(lines)
    ]


def plain_eights(page: Page, space: float) -> Iterator[tuple[float, float, float, float, int, list[Symbol]]]:
    """The figures 8 and 15 that begin a line, and that no letters follow: their box, by how many octaves
    they move the notes, and what they are drawn with. The number of a tuplet has a line on its left too."""
    figures = sorted((q for q in page.symbols if q.name in EIGHTS), key=lambda q: q.x0)
    for last in (q for q in figures if q.name in ("timeSig8", "timeSig5")):
        before = [
            q for q in figures if abs(q.y0 - last.y0) < 0.2 * space and -space < q.x1 - last.x0 < space / 2
        ]
        before = [q for q in before if q is not last]
        if [q.name for q in before] != (["timeSig1"] if last.name == "timeSig5" else []):
            continue
        parts = [*before, last]
        x0, y0, x1, y1 = parts[0].x0, last.y0, last.x1, last.y1
        level = [f for f in page.flats if y0 - 0.5 * space < f.y < y1 + 0.5 * space]
        dashes = [f for f in level if not is_ledger(page, f, space)]
        on_left = any(-0.3 * space < x0 - f.x1 < HOLE * space and f.x0 < x0 for f in level)
        on_right = dashes_in(dashes, x1 - 0.5 * space, x1 + HOLE * space, space, space)
        if on_right and not on_left:
            yield x0, y0, x1, y1, len(parts), parts


def labels_of(row: Row) -> Iterator[Label]:
    top, bottom = row.lines[0], row.lines[-1]

    def label(sign: object, octaves: int | None, count: int) -> Label | None:
        """Only what is over or under the staff, and nearer to it than to the next one."""
        y = (sign.y0 + sign.y1) / 2
        inside = row.x0 - row.space < sign.x0 < row.x1
        if not inside or not (
            row.top < y < top - 0.5 * row.space or bottom + 0.5 * row.space < y < row.bottom
        ):
            return None
        moved = octaves if octaves is not None else count if y < top else -count
        return Label(sign.x0, sign.x1, sign.y0, sign.y1, moved)

    for q in row.page.symbols:
        if q.name in SIGNS:
            found = label(q, SIGNS[q.name], 2 if q.name.startswith("quin") else 1)
            if found:
                yield replace(found, signs=(id(q),))
    for x0, y0, x1, y1, count, parts in plain_eights(row.page, row.space):
        if found := label(Label(x0, x1, y0, y1, 0), None, count):
            yield replace(found, signs=tuple(id(q) for q in parts))
    words = words_of(row.page)
    for word in words:
        # The letters after the 8 may be smaller and higher, as words of their own.
        after = [w for w in words if -0.1 * word.size < w.x0 - word.x1 < 0.4 * word.size and w is not word]
        beside = min((w for w in after if abs(w.y - word.y) < word.size), key=lambda w: w.x0, default=None)
        small = beside if beside and word.text.strip("( ") in ("8", "15") else None
        text = word.text + (small.text if small else "")
        match = WRITTEN.match(text.strip())
        if not match or not (match[2] or match[3] or begins_line(row, word)):
            continue
        count = 2 if match[1] == "15" else 1
        down = (match[2] or "").lower() in ("vb", "mb") or (match[4] or "").lower() in ("bassa", "b.")
        up = (match[4] or "").lower() == "alta"
        found = label(word, -count if down else count if up else None, count)
        if found:
            yield replace(found, x1=max(word.x1, small.x1 if small else word.x1))


def is_ledger(page: Page, flat: Flat, space: float) -> bool:
    """Is there a head on this line, or another line of the same length right over or under it?"""
    near = 0.6 * space
    heads = (q for q in page.symbols if q.name.startswith("notehead") and abs(q.y - flat.y) < near)
    alike = (f for f in page.flats if 0 < abs(f.y - flat.y) < 1.1 * space)
    return any(flat.x0 < (q.x0 + q.x1) / 2 < flat.x1 for q in heads) or any(
        abs(f.x0 - flat.x0) + abs(f.x1 - flat.x1) < 0.2 * space for f in alike
    )


def begins_line(row: Row, word: Word) -> bool:
    """Do dashes follow this number, and nothing lead to it?"""
    space = row.space
    # The lines of a staff are drawn in pieces too, and the number of a bar stands right over them.
    level = [f for f in row.page.flats if word.y0 < f.y < word.y1]
    short = [f for f in level if f.x1 - f.x0 < DASH * space and not is_ledger(row.page, f, space)]
    dashes = dashes_in(short, word.x1 - 0.5 * space, word.x1 + HOLE * space, space, 2 * space)
    return len(dashes) > 1 and not any(-0.3 * space < word.x0 - f.x1 < HOLE * space for f in level)


def line_of(row: Row, label: Label) -> OctaveLine:
    dashes = dashes_from(
        row, label.x1 - 0.5 * row.space, label.x1 + HOLE * row.space, label.octaves > 0, label
    )
    if not dashes:
        # Without a line only the bar that it stands in is sure.
        bar = next((b for b in row.bars if b.x0 <= label.x0 < b.x1), row.bars[-1])
        return OctaveLine(label.x0, bar.x1, label.octaves, True, False)
    end = dashes[-1].x1
    return OctaveLine(label.x0, end, label.octaves, not open_at_end(row, end, dashes[-1].y))


def dashes_from(row: Row, left: float, right: float, over: bool, label: Label | None = None) -> list[Flat]:
    """The dashes of one line, or a line in one piece, of which the first begins between two places."""
    space = row.space
    if label:
        top, bottom = label.y0 - 0.5 * space, label.y1 + 0.5 * space
    else:
        top, bottom = (row.top, row.lines[0] - space) if over else (row.lines[-1] + space, row.bottom)
    level = [f for f in row.page.flats if top < f.y < bottom]
    # Ledger lines and the bracket of a tuplet are short, and stand alone.
    return dashes_in(level, left, right, space, (1 if label else 6) * space)


def dashes_in(flats: Sequence[Flat], left: float, right: float, space: float, longer: float) -> list[Flat]:
    """The farthest line that begins between two places and is longer than this."""
    level = sorted((f for f in flats if f.x1 > left), key=lambda f: f.x0)
    best: list[Flat] = []
    for first in (f for f in level if left <= f.x0 <= right):
        line = [first]
        for flat in level:
            beside = 0 <= flat.x0 - line[-1].x1 < HOLE * space
            if beside and abs(flat.y - first.y) < 0.15 * space:
                line.append(flat)
        if line[-1].x1 - first.x0 > longer and line[-1].x1 > (best[-1].x1 if best else 0.0):
            best = line
    return best


def open_at_end(row: Row, end: float, y: float) -> bool:
    """Does a line go on in the next system? Then it reaches the last bar line and has no hook."""
    space = row.space
    hook = any(
        abs(u.x - end) < 0.5 * space
        and u.y0 - 0.3 * space < y < u.y1 + 0.3 * space
        and u.y1 - u.y0 < 3 * space
        for u in row.page.uprights
    )
    return not hook and end > row.bars[-1].x1 - 2 * space


def octaves_at(lines: Sequence[OctaveLine], x: float, space: float) -> int:
    """By how many octaves a head at this place is moved. The label may begin a little after its head."""
    return next((q.octaves for q in lines if q.x0 - space < x < q.x1 + 0.5 * space), 0)
