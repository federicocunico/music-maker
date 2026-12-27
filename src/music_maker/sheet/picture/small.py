"""Dots, the small waves of a vibrato set side by side, and the brackets around a head.

A dot has no shape to compare, only a size, and what it means is told by where it stands. So all round
spots near a staff are kept. A wave is one sign again and again, as often as it goes into the length.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from .found import Found
from .free import TEMPO, Sign
from .pixels import Piece, pieces

# How wide a spot may be, in staff spaces: from a staccato in small print to a dot as large as a tab asks.
SMALLEST, LARGEST = 0.2, 0.82
# In a staff of notes something round that is larger is a small head.
LARGEST_BESIDE_HEADS = 0.68
# A round spot fills this share of its box.
ROUND = (0.62, 0.92)
# How high the brackets around a head are.
BRACKET = 0.45, 2.3
# How much around a dot may lie under something else.
HIDDEN = 0.35
WAVES = (
    "guitarVibratoStroke",
    "guitarWideVibratoStroke",
    "wiggleTrill",
    "wiggleSawtooth",
    "wiggleSawtoothNarrow",
)
# How much of each wave may be missing, and how far one is from the next against its width.
MISSING, STEP = 0.2, (0.5, 1.05)
# How much ink there may be against all these waves: a block would hide them all.
MOST = 1.35


def add_dots(found: Found) -> None:
    for sign in list(dots(found)):
        found.add(sign)


def dots(found: Found) -> Iterator[Sign]:
    space = found.space
    x0, y0, x1, y1 = found.shapes.boxes["augmentationDot"]

    def dot(x: float, y: float, wide: float) -> Sign:
        size = wide / (x1 - x0)
        across, down = ((a + b) / 2 * size * space for a, b in ((x0, x1), (y0, y1)))
        return Sign("augmentationDot", x - across, y - down, size, 0)

    for piece in pieces(found.ink.left > 0.35):
        ink = float((found.ink.left[piece.place] * piece.mask).sum())
        wide = 2 * np.sqrt(ink / np.pi) / space
        level = abs(piece.wide - piece.high) <= max(1, 0.12 * space)
        full = ink / (max(piece.wide - 0.6, 1) * max(piece.high - 0.6, 1))
        largest = LARGEST if on_tab(found, piece) else LARGEST_BESIDE_HEADS
        tempo = size_of_tempo(found, piece)
        smallest = SMALLEST * min(1, 1.5 * tempo)
        around = tuple(slice(max(0, at.start - 2), at.stop + 2) for at in piece.place)
        hidden = (found.ink.known[around] < 0.5).mean()
        if hidden > HIDDEN:
            continue  # it may be a part of something that was cut
        if hidden and not level and piece.wide < piece.high and near_staff(found, piece):
            # A short line ends in it, and took a part of its left side along.
            wide = (piece.high - 0.6) / space
            if SMALLEST < wide < largest and is_disc(found, piece):
                x, y = (piece.x0 + piece.x1) / 2, (piece.y0 + piece.y1) / 2
                yield dot(x, y, wide)
            continue
        if (
            level
            and smallest < wide < largest
            and ROUND[0] < full < (1.35 if tempo == 1 else 2.1)
            and near_staff(found, piece)
        ):
            yield dot(*centre(found.ink.left, piece), wide)


def size_of_tempo(found: Found, piece: Piece) -> float:
    """The size of the note of a tempo that this may be the dot of, or 1. It is as small as its text."""
    for note in found.named(*TEMPO):
        _, _, right, foot = found.box(note)
        near = 0.8 * note.size * found.space
        if 0 < piece.x0 - right < near and abs((piece.y0 + piece.y1) / 2 - foot) < near:
            return note.size
    return 1.0


def is_disc(found: Found, piece: Piece) -> bool:
    """Is there a black spot as wide as this piece is high, with paper around it as far as is known?"""
    radius = piece.high / 2
    x, y = (piece.x0 + piece.x1) / 2, (piece.y0 + piece.y1) / 2
    far = int(radius + 3)
    top, left = max(int(y) - far, 0), max(int(x) - far, 0)
    place = slice(top, int(y) + far + 1), slice(left, int(x) + far + 1)
    whole, known = found.ink.whole[place], found.ink.known[place]
    down, across = np.ogrid[: whole.shape[0], : whole.shape[1]]
    away = np.hypot(down + top + 0.5 - y, across + left + 0.5 - x)
    inside, outside = (
        whole[away < radius - 0.7],
        whole[(away > radius + 1) & (away < radius + 2) & (known > 0.5)],
    )
    return bool(inside.size and inside.min() > 0.5 and outside.size and outside.max() < 0.35)


def add_brackets(found: Found) -> None:
    """The two bends around a head: a note that a bend starts from or leads to."""
    space, left = found.space, found.ink.left
    bent = []
    for piece in pieces(left > 0.35):
        if BRACKET[0] * space < piece.high < BRACKET[1] * space and piece.wide < 0.7 * space:
            rows = np.arange(piece.wide) + piece.x0 + 0.5
            dark = left[piece.place] * piece.mask
            middle = (dark * rows).sum(1) / np.maximum(dark.sum(1), 1e-6)
            third = max(1, piece.high // 4)
            bulge = float(np.median(middle[third:-third])) - (float(middle[0]) + float(middle[-1])) / 2
            if abs(bulge) > 0.07 * space and dark.sum(1).max() < 0.4 * space:
                bent.append((piece, middle, bulge))
    for piece, middle, bulge in bent:
        for other, its_middle, its_bulge in bent:
            apart = other.x0 - piece.x1
            level = max(abs(other.y0 - piece.y0), abs(other.y1 - piece.y1)) < 0.2 * space + 1
            around = any(
                piece.x0 < (b := found.box(s))[0] and b[2] < other.x1 and b[1] < piece.y1 and piece.y0 < b[3]
                for s in found.signs
                if s.name.startswith("notehead")
            )
            if bulge < 0 < its_bulge and level and around and 0.6 * space < apart < 4 * space:
                for one, line in ((piece, middle), (other, its_middle)):
                    found.brackets.append(np.stack([line, np.arange(one.high) + one.y0 + 0.5], 1))
                    found.ink.wipe(one)


def centre(ink: np.ndarray, piece: Piece) -> tuple[float, float]:
    dark = ink[piece.place] * piece.mask
    total = dark.sum()
    x = (dark.sum(0) * (np.arange(piece.wide) + 0.5)).sum() / total
    y = (dark.sum(1) * (np.arange(piece.high) + 0.5)).sum() / total
    return piece.x0 + float(x), piece.y0 + float(y)


def on_tab(found: Found, piece: Piece) -> bool:
    staves = found.nearest((piece.x0 + piece.x1) / 2, piece.y0, piece.y1)
    return bool(staves) and staves[0].tab


def near_staff(found: Found, piece: Piece) -> bool:
    staves = found.nearest((piece.x0 + piece.x1) / 2, piece.y0, piece.y1)
    return bool(staves) and staves[0].away((piece.y0 + piece.y1) / 2) < 8 * staves[0].gap


def add_waves(found: Found) -> None:
    space = found.space
    names = [n for n in WAVES if n in found.shapes]
    low = min((found.shapes.boxes[n][3] - found.shapes.boxes[n][1] for n in names), default=0)
    for piece in list(pieces(found.ink.left > 0.35)):
        if (
            piece.wide < space
            or not 0.7 * low * space < piece.high < 1.6 * space
            or not near_staff(found, piece)
        ):
            continue
        rows = [row for name in names if (row := repeated(found, piece, name))]
        if rows:
            for sign in min(rows, key=lambda row: row[0].error):
                found.signs.append(sign)
            found.ink.left[piece.y0 : piece.y1, piece.x0 : piece.x1] = 0


def repeated(found: Found, piece: Piece, name: str) -> list[Sign]:
    """The wave as often as it fits into the length of a piece, when it fits everywhere."""
    space, shapes, ink = found.space, found.shapes, found.ink
    x0, y0, x1, y1 = (v * space for v in shapes.boxes[name])
    if abs(piece.high - (y1 - y0) - 0.6) > 0.16 * space + 1:
        return []
    free = piece.wide - 0.6 - (x1 - x0)
    best: list[Sign] = []
    y = (piece.y0 + piece.y1) / 2 - (y0 + y1) / 2
    for count in range(max(3, int(free / (STEP[1] * (x1 - x0)))), int(free / (STEP[0] * (x1 - x0))) + 2):
        step = free / (count - 1)
        for down in (-0.5, 0, 0.5):
            places = [piece.x0 + 0.3 - x0 + i * step for i in range(count)]
            missing = [shapes.compare(ink.left, ink.known, name, x, y + down)[0] for x in places]
            error = float(np.mean(missing))
            full = piece.mask.sum() < MOST * count * shapes.ink(name)
            if full and error < MISSING and (not best or error < best[0].error):
                best = [Sign(name, x, y + down, 1, error) for x in places]
    return best
