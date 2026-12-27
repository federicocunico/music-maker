"""The letters of a line that was read: where each stands, and the size and style of them all."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from ..shapes import Box
from .model import Heard
from .pixels import Piece

# Height of a capital or a figure, in sizes of the letters.
CAPITAL = 0.71
# How much of a letter its strokes are when it is bold, and how much an italic one leans.
BOLD, LEANS = 0.185, 0.2
# Between two letters in sizes: what stands beside each of them, and what is a space for the rules.
BESIDE, SPACE = 0.08, 0.15
# These may end in a small piece of their own.
STOPS = set(".,:;!?…=%")
HANGING = set("gjpqy,;()[]|/Q")


@dataclass(frozen=True)
class Print:
    """A letter in pixels."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass(frozen=True)
class Line:
    """A row of letters in one style. ``sure`` is from 0 to 1."""

    letters: tuple[Print, ...]
    base: float
    size: float
    bold: bool
    italic: bool
    sure: float
    pieces: tuple[Piece, ...]
    upwards: bool = False

    @property
    def text(self) -> str:
        return "".join(q.text for q in self.letters)

    def has_stop(self, dot: Box) -> bool:
        """Is this spot a full stop between or behind these letters?"""
        x0, y0, x1, y1 = dot
        low = abs(y1 - self.base) < 0.12 * self.size and x1 - x0 < 0.3 * self.size and not self.upwards
        return low and any(0 < x0 - q.x1 + 0.1 * self.size < 0.5 * self.size for q in self.letters)

    def with_stops(self, dots: Sequence[Box]) -> Line:
        if not dots:
            return self
        stops = [Print(".", *dot) for dot in dots]
        return replace(self, letters=tuple(sorted([*self.letters, *stops], key=lambda q: q.x0)))


def placed(picture: np.ndarray, heard: Sequence[Heard]) -> list[Print]:
    """Each letter with its own ink: two are parted where there is least of it between their middles."""
    words = [h for h in heard if h.text.strip()]
    ink = picture.sum(0)
    cuts = [0]
    for a, b in zip(words, words[1:], strict=False):
        first = max(cuts[-1] + 1, min(int(a.x), len(ink) - 1))
        between = ink[first : max(first + 1, int(b.x) + 1)]
        least = np.flatnonzero(between < between.min() + 0.05) if len(between) else np.zeros(1, int)
        middle = (a.x + b.x) / 2 - first
        cuts.append(first + int(least[np.argmin(np.abs(least - middle))]))
    found = []
    for h, x0, x1 in zip(words, cuts, [*cuts[1:], len(ink)], strict=True):
        own = picture[:, x0:x1] > 0.3
        columns, rows = np.flatnonzero(own.any(0)), np.flatnonzero(own.any(1))
        if len(columns):
            text = h.text
            found.append(
                Print(text, x0 + columns[0], float(rows[0]), x0 + columns[-1] + 1.0, float(rows[-1]) + 1)
            )
    return found


def with_stops(letters: Sequence[Print], row: Sequence[Piece]) -> list[Print]:
    """The letters with the full stops that the model did not say: each is a small piece of its own."""
    found = []
    for q in letters:
        own = [p for p in row if q.x0 <= (p.x0 + p.x1) / 2 <= q.x1]
        high = q.y1 - q.y0
        stops = [p for p in own if p.high < 0.3 * high and p.y1 > q.y1 - 0.15 * high and p.wide < 0.4 * high]
        rest = [p for p in own if p not in stops]
        last = max(stops, key=lambda p: p.x0, default=None)
        if last and rest and last.x0 >= max(p.x1 for p in rest) - 1 and q.text not in STOPS:
            found.append(replace(q, x1=float(max(p.x1 for p in rest))))
            found.append(Print(".", last.x0, last.y0, last.x1, last.y1))
        else:
            found.append(q)
    return found


def without_note(letters: Sequence[Print]) -> list[Print]:
    """A tempo without the note in front of it, which the model takes for a letter."""
    text = "".join(q.text for q in letters)
    equals = text.find("=")
    return list(letters[equals:] if 0 < equals < 4 and text[equals + 1 :][:2].isdigit() else letters)


def size_of(letters: Sequence[Print], base: float) -> float:
    """The size of the letters, from the height of capitals and figures, or from that of small letters."""
    high = [base - q.y0 for q in letters if q.text.isdigit() or q.text.isupper() or q.text in "bdfhkl½¼¾"]
    low = [(base - q.y0) * CAPITAL / 0.5 for q in letters if q.text in "acemnorsuvwxz"]
    return max(float(np.median(high or low or [max(q.y1 - q.y0 for q in letters)])) / CAPITAL, 1.0)


def spaced(letters: Sequence[Print], heard: Sequence[Heard], size: float) -> tuple[Print, ...]:
    """The letters as wide as a font has them: only where there is a space they do not touch."""
    text = "".join(h.text for h in heard).strip()
    same = text.replace(" ", "") == "".join(q.text for q in letters)
    spaces = set()
    if same:
        count = 0
        for character in text:
            if character == " ":
                spaces.add(count)
            else:
                count += 1
    found = list(letters)
    for i in range(1, len(found)):
        a, b = found[i - 1], found[i]
        gap = b.x0 - a.x1
        add = (gap - SPACE * size) / 2 if i in spaces else gap / 2
        add = max(0.0, min(add, BESIDE * size))
        found[i - 1], found[i] = replace(a, x1=a.x1 + add), replace(b, x0=b.x0 - add)
    return tuple(found)


# Style


def stroke(picture: np.ndarray) -> float:
    """How thick the strokes of the letters are."""
    dark = picture > 0.5
    across = np.diff(np.pad(dark, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    lengths = np.nonzero(across == -1)[1] - np.nonzero(across == 1)[1]
    return float(np.percentile(lengths, 40)) if len(lengths) else 0.0


def leaning(picture: np.ndarray) -> bool:
    """Do the letters lean? Then there is more white between them once they are set upright."""
    high = picture.shape[0]
    sharp = []
    for lean in (0, LEANS):
        shift = np.round((np.arange(high) - high / 2) * lean).astype(int)
        columns = np.arange(picture.shape[1])
        moved = np.zeros(picture.shape[1] + high)
        for row, by in enumerate(shift):
            np.add.at(moved, columns + by + high // 2, picture[row])
        sharp.append(float((moved**2).sum()))
    return sharp[1] > 1.08 * sharp[0]
