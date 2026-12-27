"""The words of a page: ink beside the staves in rows of letters, each row read by itself.

    for line in words_of(ink, staves, space, CLEARLY): ...

Words are looked for three times. What is CLEARLY text goes first, as its letters would be taken for
signs: dots, brackets, heads. Numbers and SHORT labels come when the signs are gone, and what is LEFT is
read last. A line of figures alone is read again by comparing them, because the model reads text and takes
a 0 for an o.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import replace
from functools import cache, lru_cache

import numpy as np

from .letters import (
    BOLD,
    CAPITAL,
    HANGING,
    Line,
    Print,
    leaning,
    placed,
    size_of,
    spaced,
    stroke,
    with_stops,
    without_note,
)
from .model import Heard, read
from .outlines import Shapes, fonts
from .pixels import Piece, pieces
from .rows import Rows

CLEARLY, SHORT, LEFT = "clearly", "short", "left"
# How high a letter may be, in staff spaces: from a full stop to a title.
LOWEST, HIGHEST = 0.12, 6.0
# How far one letter may be from the next, in heights of a capital, and how far a full stop.
HOLE, HOLE_DOT = 0.95, 0.75
# A piece that is lower than this share of the others is a full stop, a dash or the dot of an i.
LOW = 0.45
# One that is higher than this is no letter of the row, but the note of a tempo.
TALL = 1.75
# How much of its box even a thin letter fills.
THIN = 0.11
# How sure the model must be of a line each time, and how many letters it must have.
NEEDED = {CLEARLY: (0.85, 3), SHORT: (0.85, 2), LEFT: (0.55, 1)}
# How far over or under a staff the name before it may be, in spaces.
BESIDE_STAFF = 8
# A line of these alone is a number, and what a figure is compared with.
OF_NUMBERS = set("0123456789%./-–—+xXoOlI|() ")
FIGURES = "0123456789¼½¾"
# White above and below a line, against its height.
MARGINS = 0.13, 0.2, 0.04
# How many pixels high a figure is at least, and how badly it may fit.
LEAST = 5
WORST = 0.25


# Rows of pieces


def rows_in(pieces: Sequence[Piece], space: float) -> list[list[Piece]]:
    """Pieces that may be the letters of one line, from the left."""
    likely = sorted(
        (
            p
            for p in pieces
            if LOWEST * space < max(p.high, p.wide)
            and p.high < HIGHEST * space
            and p.wide < 2.5 * max(p.high, space)
            and not is_line(p, space)
        ),
        key=lambda p: p.x0,
    )
    row = list(range(len(likely)))

    def root(i: int) -> int:
        while row[i] != i:
            i = row[i]
        return i

    far = max((p.x1 - p.x0 for p in likely), default=0)
    for i, piece in enumerate(likely):
        for j in range(i - 1, -1, -1):
            if likely[j].x0 < piece.x0 - far - HOLE * HIGHEST * space:
                break
            if beside(likely[j], piece):
                row[root(i)] = root(j)
    rows: dict[int, list[Piece]] = {}
    for i, piece in enumerate(likely):
        rows.setdefault(root(i), []).append(piece)
    return [part for same in rows.values() for part in without_tall(same)]


def is_line(piece: Piece, space: float) -> bool:
    """A bend or a bracket fills little of its box, and no letter does so."""
    return min(piece.wide, piece.high) > 0.6 * space and piece.mask.mean() < THIN


def beside(a: Piece, b: Piece) -> bool:
    """May these be two letters of one line?"""
    low, high = sorted((a, b), key=lambda p: p.high)
    gap = max(a.x0, b.x0) - min(a.x1, b.x1)
    if low.high < LOW * high.high:
        middle = (low.y0 + low.y1) / 2
        inside = high.y0 - 0.25 * high.high < middle < high.y1 + 0.25 * high.high
        return inside and gap < HOLE_DOT * high.high
    shared = min(a.y1, b.y1) - max(a.y0, b.y0)
    return shared > 0.5 * low.high and gap < HOLE * high.high


def without_tall(row: Sequence[Piece]) -> Iterator[list[Piece]]:
    """The row in parts where something stands that is much higher than its letters."""
    highs = sorted(p.high for p in row)
    usual = highs[(3 * len(highs)) // 5]
    part: list[Piece] = []
    for piece in row:
        # The stroke of a fraction is higher than its figures, and stands between them.
        crossed = sum(min(o.x1, piece.x1) > max(o.x0, piece.x0) for o in row) > 1
        if piece.high > TALL * usual and len(row) > 2 and not crossed:
            if part:
                yield part
            part = []
        else:
            part.append(piece)
    if part:
        yield part


# Lines


def words_of(ink: np.ndarray, staves: Sequence[Rows], space: float, step: str) -> Iterator[Line]:
    """The lines of text that stand on no staff. ``step`` is one of the three above."""
    around = [q for p in pieces(ink > 0.3) if not on_staff(p, staves) for q in without_equals(p, space)]
    reader = Reader(ink)
    taken: set[int] = set()
    for row in rows_in(around, space):
        if line := reader.line(row, step):
            taken |= {id(p) for p in line.pieces}
            yield line
    if step == CLEARLY:
        yield from names_upwards(ink, [p for p in around if id(p) not in taken], staves, space)


def without_equals(piece: Piece, space: float) -> list[Piece]:
    """The note of a tempo and the equals sign behind it, which touch in some programs."""
    if piece.high < 1.5 * space or piece.wide < 0.6 * space:
        return [piece]
    edges_ = np.diff(np.pad(piece.mask, ((1, 1), (0, 0))).astype(np.int8), axis=0)
    two = ((edges_ == 1).sum(0) == 2) & (piece.mask.sum(0) < 0.4 * piece.high)
    same = ((piece.mask != piece.mask[:, -3:-2]).sum(0) < 3) & two
    start = piece.wide - int(np.argmin(same[::-1])) if not same.all() else 0
    if not 0.3 * space < piece.wide - start < piece.wide - 0.3 * space:
        return [piece]
    note = Piece(piece.x0, piece.y0, piece.x0 + start, piece.y1, piece.mask[:, :start])
    middle = piece.y0 + int(np.flatnonzero(piece.mask[:, -3]).mean())
    rows = np.flatnonzero(piece.mask[:, start:].any(1))
    found = [note]
    for part in (rows[rows + piece.y0 < middle], rows[rows + piece.y0 >= middle]):
        top, bottom = int(part[0]), int(part[-1]) + 1
        found.append(
            Piece(
                piece.x0 + start, piece.y0 + top, piece.x1, piece.y0 + bottom, piece.mask[top:bottom, start:]
            )
        )
    return found


def on_staff(piece: Piece, staves: Sequence[Rows]) -> bool:
    x, y = (piece.x0 + piece.x1) / 2, (piece.y0 + piece.y1) / 2
    return any(s.x0 - 1 < x < s.x1 + 1 and s.away(y) < 0.3 * s.gap for s in staves)


def before_staff(piece: Piece, staves: Sequence[Rows]) -> bool:
    """Is this to the left of the nearest staff? The first ones may begin further to the right, and the name of
    a piano stands in the middle between its two."""
    x, y = (piece.x0 + piece.x1) / 2, (piece.y0 + piece.y1) / 2
    nearest = min(staves, key=lambda s: s.away(y))
    return x < nearest.x0 and nearest.away(y) < BESIDE_STAFF * nearest.gap


def names_upwards(
    ink: np.ndarray, around: Sequence[Piece], staves: Sequence[Rows], space: float
) -> Iterator[Line]:
    """Names of tracks that are written from below upwards, to the left of their staves."""
    high = ink.shape[0]
    # The page is laid on its right side, and what is found is put back.
    laid = [
        Piece(high - p.y1, p.x0, high - p.y0, p.x1, np.rot90(p.mask, -1))
        for p in around
        if p.high < 3 * space and before_staff(p, staves)
    ]
    reader = Reader(np.rot90(ink, -1))
    for row in rows_in(laid, space):
        # A letter that is not read costs less than the name: where it stands says which staves are one track.
        if line := reader.line(row, CLEARLY) or (reader.line(row, SHORT) if len(row) > 2 else None):
            letters = [replace(q, x0=q.y0, x1=q.y1, y0=high - q.x1, y1=high - q.x0) for q in line.letters]
            back = [Piece(p.y0, high - p.x1, p.y1, high - p.x0, np.rot90(p.mask)) for p in line.pieces]
            yield replace(line, letters=tuple(letters), pieces=tuple(back), upwards=True)


class Reader:
    def __init__(self, ink: np.ndarray):
        self.ink = ink

    def line(self, row: Sequence[Piece], step: str) -> Line | None:
        """What a row of pieces says, when it is text."""
        left, top, _, _ = edges(row)
        picture = self.alone(row)
        heard = self.heard(picture, len(over_each_other(row)))
        if not any(h.text.strip() for h in heard):
            return None
        sure = float(np.mean([h.sure for h in heard if h.text.strip()]))
        letters = with_stops(placed(picture, heard), [moved(p, -left, -top) for p in row])
        numbers = set("".join(h.text for h in heard)) <= OF_NUMBERS and self.number(row)
        if numbers:
            letters, sure = (
                [replace(q, x0=q.x0 - left, x1=q.x1 - left, y0=q.y0 - top, y1=q.y1 - top) for q in numbers],
                1.0,
            )
        letters = without_note(letters)
        while letters and letters[-1].text in "-–—_":  # the first dashes of a line behind a word
            letters.pop()
        count = sum(q.text.isalnum() or q.text == "=" for q in letters)
        sure_enough, enough = NEEDED[step]
        if sure < sure_enough or count < (1 if numbers and step != CLEARLY else enough):
            return None
        base = float(np.median([q.y1 for q in letters if q.text not in HANGING] or [picture.shape[0]]))
        size = size_of(letters, base)
        bold = stroke(picture) > BOLD * CAPITAL * size
        letters = [
            replace(q, x0=q.x0 + left, x1=q.x1 + left, y0=q.y0 + top, y1=q.y1 + top)
            for q in spaced(letters, heard, size)
        ]
        start, stop = letters[0].x0 - 1, letters[-1].x1 + 1
        return Line(
            tuple(letters),
            base + top,
            size,
            bold,
            not numbers and leaning(picture),
            sure,
            tuple(p for p in row if start < p.x1 and p.x0 < stop),
        )

    def heard(self, picture: np.ndarray, count: int) -> Sequence[Heard]:
        """What the model says. When it leaves a letter out, it may see it in another size."""
        best, most = (), -1.0
        for margin in MARGINS:
            heard = read(picture, margin)
            words = [h.sure for h in heard if h.text.strip()]
            if len(words) == count:
                return heard
            if words and np.mean(words) > most:
                best, most = heard, float(np.mean(words))
        return best

    def alone(self, row: Sequence[Piece]) -> np.ndarray:
        """The ink of these pieces and nothing else."""
        x0, y0, x1, y1 = edges(row)
        picture = np.zeros((y1 - y0, x1 - x0), np.float32)
        for p in row:
            place = moved(p, -x0, -y0).place
            picture[place] = np.maximum(picture[place], self.ink[p.place] * p.mask)
        return picture

    def number(self, row: Sequence[Piece]) -> list[Print] | None:
        """The figures of a row, when all of it looks like some."""
        found = []
        highest = max(p.high for p in row)
        for group in over_each_other(row):
            x0, y0, x1, y1 = edges(group)
            low = y1 - y0 < 0.25 * highest
            if low and x1 - x0 > 1.5 * (y1 - y0):
                text = "-"
            elif low and found and y1 > found[-1].y1 - 0.15 * highest:
                text = "."
            elif y1 - y0 < LOW * highest:
                return None
            else:
                text = figure(self.alone(group))
            if text is None:
                return None
            found.append(Print(text, x0, y0, x1, y1))
        return found if any(q.text not in "-." for q in found) else None


def moved(piece: Piece, x: int, y: int) -> Piece:
    return Piece(piece.x0 + x, piece.y0 + y, piece.x1 + x, piece.y1 + y, piece.mask)


def over_each_other(row: Sequence[Piece]) -> list[list[Piece]]:
    """The pieces in groups that share no column: a fraction, or an i with its dot, is one."""
    groups: list[list[Piece]] = []
    for piece in sorted(row, key=lambda p: p.x0):
        if groups and piece.x0 < max(p.x1 for p in groups[-1]) - 1:
            groups[-1].append(piece)
        else:
            groups.append([piece])
    return groups


def edges(row: Sequence[Piece]) -> tuple[int, int, int, int]:
    return min(p.x0 for p in row), min(p.y0 for p in row), max(p.x1 for p in row), max(p.y1 for p in row)


@lru_cache(maxsize=64)
def figures(font: str, size: int) -> Shapes:
    """The figures of a font, in a size of so many quarters of a pixel."""
    return Shapes(font, size / 4)


@cache
def heights(font: str) -> dict[str, float]:
    boxes = Shapes(font, 1).boxes
    return {text: boxes[text][3] - boxes[text][1] for text in FIGURES}


def figure(ink: np.ndarray) -> str | None:
    """The figure or fraction that this ink looks like."""
    best, least = None, WORST
    high, wide = ink.shape
    if high < LEAST:
        return None
    alone = np.pad(ink, 2)
    known = np.ones_like(alone)
    for font in fonts("letters"):
        for text, tall in heights(font).items():
            shapes = figures(font, round(4 * (high - 0.7) / tall))
            x0, y0, x1, y1 = shapes.box(text, 0, 0)
            if abs(x1 - x0 - wide + 0.7) > 0.12 * shapes.space + 0.5:
                continue
            fit = shapes.settle(alone, known, text, (wide - x0 - x1) / 2 + 2, (high - y0 - y1) / 2 + 2)
            if fit.error < least:
                best, least = text, fit.error
    return best
