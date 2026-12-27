"""The numbers of a tab, read by laying the figures of a few usual fonts over them.

    write = write_of(ink, tabs)          the font and the size, once for a sheet
    for figure in figures_on(ink, tabs, write): ...

A general reader of text takes a 0 for an o and a 1 for an l. On the lines of a tab there are only
figures, crosses and brackets, nearly all of one size, and each is compared with the picture itself.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

import numpy as np

from ..numbers import HALF_FIGURE
from .ink import Ink
from .outlines import Fit, Shapes, fonts
from .pixels import Piece, Seen, pieces
from .rows import Rows

FIGURES, CROSSES, BRACKETS = "0123456789", "Xx", "()[]<>"
# How high a figure is, in spaces of the tab.
LOWEST, HIGHEST = 0.42, 1.25
# How far its middle may be from the line, and that of a bracket or a cross, which stand on the foot of a
# figure or hang below it.
OFF, OFF_OTHER = 0.17, 0.3
# How badly a figure may fit, how badly one of another size, and how much worse the next best must be.
WORST, WORST_SMALL, SURE = 0.36, 0.26, 0.05
# So many figures tell the font. Their sizes are tried in steps of this share around the usual one.
TOLD_BY, STEPS = 16, (0.94, 0.97, 1.0, 1.03, 1.06)
# Figures of one height are as many of all as this share at least, and fit this well.
OFTEN, LIKE = 0.05, 0.2
# A grace note and what stands behind a number are smaller, down to this share of the usual size.
SMALLEST = 0.55
SMALL_SIZES = (0.857, 0.78, 0.7)
# How much of a figure may be missing where it touches something, and how much too much there may be beside
# those that are easily found in other things.
MISSING, TOO_MUCH = 0.12, {"1": 0.25, "x": 0.3, "X": 0.3, "7": 0.4}
# So many of the figures that fit best in one place are compared exactly.
RIVALS = 6
# Two figures of a number stand at most this far apart, in sizes, and a figure and its bracket this far.
BESIDE, BESIDE_BRACKET = 0.12, 0.2
PAIRS = {"(": ")", "[": "]", "<": ">"}


@dataclass(frozen=True)
class Write:
    """How the numbers of a sheet are written. ``size`` is the size of the letters in pixels."""

    font: str
    size: float
    bolder: float = 0


@dataclass(frozen=True)
class Figure:
    """A figure where it stands. ``y`` is its foot. ``doubt`` is another figure that fits as well."""

    text: str
    x: float
    y: float
    size: float  # against the usual one
    error: float
    doubt: str | None = None


def near_lines(ink: Ink, tab: Rows) -> list[tuple[Piece, float]]:
    """The pieces of ink that have the height of a figure and stand on a line, and that line."""
    found = []
    x0, x1 = max(0, int(tab.x0) - 2), int(tab.x1) + 2
    y0, y1 = max(0, int(tab.top - tab.gap)), int(tab.bottom + tab.gap)
    for piece in pieces(ink.left[y0:y1, x0:x1] > 0.3):
        high = (piece.high - 0.6) / tab.gap
        if not LOWEST * SMALLEST < high < HIGHEST + 0.3:
            continue
        piece = Piece(piece.x0 + x0, piece.y0 + y0, piece.x1 + x0, piece.y1 + y0, piece.mask)
        middle = (piece.y0 + piece.y1) / 2
        line = min(tab.ys, key=lambda y: abs(y - middle))
        if abs(line - middle) < OFF_OTHER * tab.gap:
            found.append((piece, line))
    return found


# Which font


def write_of(ink: Ink, tabs: Sequence[Rows]) -> Write | None:
    """The font and the size that most of the figures fit best."""
    alone = [
        (piece, line, tab.gap)
        for tab in tabs
        for piece, line in near_lines(ink, tab)
        if abs((piece.y0 + piece.y1) / 2 - line) < 0.2 * tab.gap and piece.wide < 1.1 * piece.high
    ]
    alone = [a for a in alone if LOWEST < a[0].high / a[2] < HIGHEST]
    if not alone:
        return None
    highs = np.array([piece.high for piece, _, _ in alone])
    counts = {high: int((np.abs(highs - high) <= 1).sum()) for high in sorted(set(highs.tolist()))}
    # Small figures before a beat may be more than the others, so the largest that are figures count.
    best = None
    for high in sorted(counts, reverse=True):
        most = counts[high] == max(counts[h] for h in counts if abs(h - high) <= 2)
        if most and counts[high] >= max(2, OFTEN * len(alone)):
            same = [piece for piece, _, _ in alone if abs(piece.high - high) <= 1]
            error, write = written_like(ink, same)
            if best is None or error < best[0]:
                best = error, write
            if error < LIKE:
                break
    return best[1] if best else None


def written_like(ink: Ink, same: Sequence[Piece]) -> tuple[float, Write]:
    """The font and size for figures of one height, and how badly they fit."""
    told = same[:: max(1, len(same) // TOLD_BY)][:TOLD_BY]
    high = float(np.mean([p.high for p in same])) - 0.8
    tried = [
        (unlike(ink, told, write), i, write)
        for i, write in enumerate(
            Write(font, high / figure_height(font) * step) for font in fonts("letters") for step in STEPS
        )
    ]
    error, _, write = min(tried)
    return error, write


def figure_height(font: str) -> float:
    boxes = Shapes(font, 1).boxes
    return float(np.median([boxes[d][3] - boxes[d][1] for d in FIGURES]))


def unlike(ink: Ink, told: Sequence[Piece], write: Write) -> float:
    shapes = Shapes(write.font, write.size, write.bolder)
    return float(np.mean([min(1, best_errors(ink, shapes, piece)[0][0].error) for piece in told]))


def best_errors(ink: Ink, shapes: Shapes, piece: Piece) -> list[tuple[Fit, str]]:
    """All figures laid over a piece, the best first."""
    found = []
    for text in FIGURES:
        x0, y0, x1, y1 = (v * shapes.space for v in shapes.boxes[text])
        if abs((x1 - x0) - piece.wide + 0.8) < 0.18 * shapes.space:
            x, y = (piece.x0 + piece.x1 - x0 - x1) / 2, (piece.y0 + piece.y1 - y0 - y1) / 2
            found.append((shapes.settle(ink.left, ink.known, text, x, y), text))
    return sorted(found) or [(Fit(9, 9, 9, 0, 0), "")]


# The figures


class Reader:
    """Reads what stands on the lines of the tabs of a page."""

    def __init__(self, ink: Ink, write: Write):
        self.ink, self.write = ink, write
        self.shapes = Shapes(write.font, write.size, write.bolder)
        self.high = figure_height(write.font)

    def figures(self, tabs: Sequence[Rows]) -> list[Figure]:
        found = []
        for tab in tabs:
            for piece, line in near_lines(self.ink, tab):
                found += [
                    f for f in self.read(piece, line, tab) if not any(self.is_same(f, o) for o in found)
                ]
        return found

    def is_same(self, one: Figure, other: Figure) -> bool:
        """Do both stand in one place? Where a line went through a figure, it is in two pieces."""
        near = 0.2 * self.write.size
        return abs(one.x - other.x) < near and abs(self.middle(one) - self.middle(other)) < near

    def read(self, piece: Piece, line: float, tab: Rows) -> list[Figure]:
        """The figures that a piece consists of, or nothing when one of them is no figure."""
        size = self.size_of(piece)
        found: list[Figure] = []
        start = float(piece.x0) + 0.3
        while start < piece.x1 - 0.12 * self.write.size * size:
            figure = self.at(start, piece, line, tab, size)
            if figure is None or len(found) == 4:
                return []
            found.append(figure)
            start = self.right(figure)
        return found

    def size_of(self, piece: Piece) -> float:
        """The size of a small figure is told by its height. The others all have one size."""
        size = (piece.high - 0.6) / (self.high * self.write.size)
        return 1.0 if size > 0.93 or size < SMALLEST else round(size * 20) / 20

    def take(self, figure: Figure) -> None:
        self.ink.erase(self.shapes, figure.text, figure.x, figure.y, figure.size)

    def right(self, figure: Figure) -> float:
        return figure.x + self.shapes.boxes[figure.text][2] * figure.size * self.write.size

    def at(self, start: float, piece: Piece, line: float, tab: Rows, size: float) -> Figure | None:
        """The figure whose left edge is here."""
        full, rough = self.write.size, []
        for text in FIGURES + CROSSES + BRACKETS:
            for own in (1.0,) if size == 1 else (size, 1.0):
                x0, y0, x1, y1 = (v * own * full for v in self.shapes.boxes[text])
                if x1 - x0 > piece.x1 - start + 0.12 * full + 0.5:
                    continue
                foot = line + HALF_FIGURE * own * full
                for y in ((piece.y0 + piece.y1 - y0 - y1) / 2, piece.y0 + 0.3 - y0, foot):
                    fit = self.shapes.fit(self.ink.left, self.ink.known, text, start - x0, y, own, 0.8)
                    rough.append((fit.error, text, own, fit))
        tried = []
        for _, text, own, fit in sorted(rough, key=lambda r: r[0])[:RIVALS]:
            fit = self.settled(text, fit.x, fit.y, own)
            foot = line + HALF_FIGURE * own * full
            off = OFF if text in FIGURES else OFF_OTHER
            if abs(fit.y - foot) < off * tab.gap + 1 and fit.error < (WORST if own == 1 else WORST_SMALL):
                tried.append((fit.error, text, own, fit))
        tried.sort(key=lambda t: t[0])
        if not tried:
            return None
        error, text, own, fit = tried[0]
        others = [t for t in tried[1:] if t[1].lower() != text.lower() and t[0] < error + SURE]
        doubt = others[0][1] if others and error > 0.1 else None
        return Figure(text, fit.x, fit.y, own, error, doubt)

    def settled(self, text: str, x: float, y: float, size: float) -> Fit:
        """The best place near here. Something else may follow on the right, so ink there does not count."""
        ink = self.ink
        fit = self.shapes.settle(ink.left, ink.known, text, x, y, size, 0.8, 1.0, 2)
        return self.shapes.settle(ink.left, ink.known, text, fit.x, fit.y, size, 0.8, 0.5, 2)

    # Those that touch something

    def missed(self, tabs: Sequence[Rows], found: Sequence[Figure]) -> Iterator[Figure]:
        """The figures that hang together with a bow, a slide or the number of the next string.

        They are looked for all along the lines, at the height where the others stand.
        """
        seen = Seen(self.ink.left, self.ink.known)
        for tab in tabs:
            here = [
                f for f in found if tab.x0 < f.x < tab.x1 and tab.top - tab.gap < f.y < tab.bottom + tab.gap
            ]
            high = [f.y - min(tab.ys, key=lambda y: abs(self.middle(f) - y)) for f in here if f.size == 1]
            foot = float(np.median(high)) if high else HALF_FIGURE * self.write.size
            for line in tab.ys:
                for figure in self.along(seen, tab, line + foot):
                    if self.belongs(figure, here):
                        here.append(figure)
                        yield figure
                        # Whoever got it has taken it from the ink.
                        seen.look_again(*self.shapes.box(figure.text, figure.x, figure.y, figure.size))

    def middle(self, figure: Figure) -> float:
        return figure.y - HALF_FIGURE * figure.size * self.write.size

    def along(self, seen: Seen, tab: Rows, foot: float) -> list[Figure]:
        """What may stand on a line, the best first. Of two in one place only the better one is there."""
        full, kept = self.write.size, []
        rough = sorted(self.rough(seen, tab, foot), key=lambda r: -r[0])
        for i, (_, _, x, size) in enumerate(rough):
            if any(x0 - full / 4 < x + 0.25 * full * size < x1 for x0, x1 in map(self.ends, kept)):
                continue
            # Which figure it is shows only when each stands exactly right.
            rivals = [r for r in rough[i:] if abs(r[2] - x) < 0.15 * full][:RIVALS]
            tried = [(self.settled(t, x_, self.foot(foot, z), z), t, z) for _, t, x_, z in rivals]
            fits = [
                (self.gain(t, z, fit), fit, t, z)
                for fit, t, z in tried
                if fit.missing < MISSING and fit.extra < TOO_MUCH.get(t, 0.6)
            ]
            if fits:
                _, fit, text, size = max(fits, key=lambda f: f[0])
                others = [
                    t for _, o, t, _ in fits if t.lower() != text.lower() and o.error < fit.error + 2 * SURE
                ]
                doubt = others[0] if others and fit.error > 0.1 else None
                figure = Figure(text, fit.x, fit.y, size, fit.error, doubt)
                x0, x1 = self.ends(figure)
                if all(min(x1, b) - max(x0, a) < BESIDE * full for a, b in map(self.ends, kept)):
                    kept.append(figure)
        return sorted(kept, key=lambda f: f.text in BRACKETS)

    def rough(self, seen: Seen, tab: Rows, foot: float) -> Iterator[tuple[float, str, float, float]]:
        """What fits more or less: how much ink it explains, the figure, its place and its size."""
        ink = self.ink
        xs = np.arange(int(tab.x0), int(tab.x1), dtype=float)
        for text in FIGURES + CROSSES + BRACKETS:
            for size in (1.0, *SMALL_SIZES):
                ys = np.full(len(xs), self.foot(foot, size))
                last = -9.0
                for x in xs[self.shapes.may_be(seen, text, xs, ys, size)]:
                    fit = self.shapes.fit(ink.left, ink.known, text, x, ys[0], size)
                    gain = self.gain(text, size, fit)
                    if fit.missing < 3 * MISSING and gain > 0 and x > last + 1:
                        last = x
                        yield gain, text, x, size

    def foot(self, foot: float, size: float) -> float:
        """Where a smaller figure stands, as its middle is as high as that of the others."""
        return foot - HALF_FIGURE * self.write.size * (1 - size)

    def gain(self, text: str, size: float, fit: Fit) -> float:
        return self.shapes.ink(text, size) * (1 - 3 * fit.missing - 0.5 * fit.extra)

    def ends(self, figure: Figure) -> tuple[float, float]:
        box = self.shapes.boxes[figure.text]
        return tuple(figure.x + v * figure.size * self.write.size for v in (box[0], box[2]))

    def belongs(self, figure: Figure, others: Sequence[Figure]) -> bool:
        """A bracket is one only beside a figure."""
        if figure.text not in BRACKETS:
            return True
        x0, x1 = self.ends(figure)
        near = 0.25 * self.write.size
        level = (
            o for o in others if o.text not in BRACKETS and abs(self.middle(o) - self.middle(figure)) < near
        )
        opens = figure.text in "([<"
        return any(abs(a - x1 if opens else x0 - b) < near for a, b in map(self.ends, level))


def figures_on(ink: Ink, tabs: Sequence[Rows], write: Write) -> list[Figure]:
    """The figures on these tabs. Each is taken from the ink."""
    reader = Reader(ink, write)
    found = reader.figures(tabs)
    for figure in found:
        reader.take(figure)
    return found


def closed(figures: Sequence[Figure], write: Write) -> list[Figure]:
    """The figures with both brackets around each number that has one.

    Where a stem touches a closing bracket, it looks like a 1, and a 1 with a foot looks like a square one.
    """
    boxes = Shapes(write.font, write.size, write.bolder).boxes

    def left(figure: Figure) -> float:
        return figure.x + boxes[figure.text][0] * figure.size * write.size

    result = []
    for number in numbers_in(figures, write, boxes):
        text = "".join(f.text for f in number)
        if len(text) > 2 and text[0] in PAIRS and text[1:].isdigit() and text[-1] == "1":
            last, bracket = number[-1], PAIRS[text[0]]
            x = left(last) - boxes[bracket][0] * last.size * write.size
            number[-1] = replace(last, text=bracket, x=x)
        elif ("[" in text) != ("]" in text):
            number = [replace(f, text="1", doubt=f.text) if f.text in "[]" else f for f in number]
        result += number
    return result


def numbers_in(figures: Sequence[Figure], write: Write, boxes: dict) -> Iterator[list[Figure]]:
    """The figures that stand close together on one line, with their brackets, from left to right."""
    level: list[list[Figure]] = []
    for figure in sorted(figures, key=lambda f: f.y):
        if not level or figure.y - level[-1][-1].y > 0.3 * write.size:
            level.append([])
        level[-1].append(figure)
    for line in level:
        group: list[Figure] = []
        for figure in sorted(line, key=lambda f: f.x):
            last = group[-1] if group else figure
            hole = figure.x - last.x - boxes[last.text][2] * last.size * write.size
            if group and not -0.3 < hole / write.size < BESIDE_BRACKET:
                yield group
                group = []
            group.append(figure)
        yield group


def missed_on(ink: Ink, tabs: Sequence[Rows], write: Write, found: Sequence[Figure]) -> Iterator[Figure]:
    """The others, once stems, bar lines and signs are gone. Each is taken from the ink."""
    reader = Reader(ink, write)
    for figure in reader.missed(tabs, found):
        reader.take(figure)
        yield figure
