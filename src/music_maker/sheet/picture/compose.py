"""Put what was found in a picture on a ``Page``, with the names and places that the rules expect.

The rules must not notice where a page comes from, so all that depends on the place of a sign is
settled here as ``sorting.py`` does it for a page with strokes.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from itertools import pairwise

import numpy as np

from ..page import Block, Curve, Flat, Letter, Page, Slanted, Symbol, Unknown, Upright
from ..symbols import CROSSES, SAME_SHAPE
from .beams import Beam
from .found import Found
from .free import Sign
from .letters import Line
from .outlines import Shapes
from .pixels import Piece, pieces
from .rows import Rows
from .uprights import Stroke

# A bow is given with so many points from end to end.
POINTS = 9
# Ink that nothing explains is a doubt when it is this near to a staff and this much, in staff spaces.
NEAR, MUCH = 4.0, 0.16
# On a line of a tab, where a number may be cut in two, less is enough. How high half a number is.
MUCH_ON_STRING, HALF = 0.05, 0.25
# A stroke of which this much is still unexplained at the end is one of its own.
OWN = 0.7
# How far a short line under a head reaches beside it.
TIP = 0.2
FONT = "picture"
# How sure a word must be that may change the music.
SURE = 0.8


def page_of(
    found: Found, number: int, points: tuple[float, float], pixels: tuple[int, int], margin: int = 0
) -> Page:
    """``points`` is the width and height of the page, and ``pixels`` those of the picture without the
    ``margin`` that was put around it."""
    return Composer(found, number, points, pixels, margin).page()


class Composer:
    def __init__(
        self, found: Found, number: int, points: tuple[float, float], pixels: tuple[int, int], margin: int = 0
    ):
        self.found, self.space, self.margin = found, found.space, margin
        self.scale = points[0] / pixels[0], points[1] / pixels[1]
        self.done = Page(number, *points)

    def page(self) -> Page:
        page = self.done
        page.flats = list(self.flats())
        page.uprights = [self.upright(s) for s in self.strokes()]
        page.blocks = [
            Block(tuple(self.at(*p) for p in part.corners()))
            for beam in self.found.beams
            for part in self.between_stems(beam)
        ]
        page.slanted = [
            Slanted(*self.at(s.x0, s.y0), *self.at(s.x1, s.y1), s.thick * self.scale[1])
            for s in self.found.straight
            if not s.level
        ]
        page.curves = list(self.curves())
        page.symbols = [symbol for sign in self.found.signs if (symbol := self.symbol(sign))]
        page.symbols += [
            Symbol(name, *(b := self.box(*box)), b[3], 1.0, 1.0) for name, box in self.found.tempo_notes
        ]
        page.symbols += [Symbol("brace", *(b := self.box(*box)), b[3], 1.0, 1.0) for box in self.found.braces]
        page.symbols += self.long_rests()
        page.letters = [*self.figures(), *self.letters()]
        page.unknown = list(self.unknown())
        page.unsure = [
            f'"{line.text}" could not be read with certainty, so it was left out.'
            for line in self.found.lines
            if is_guess(line)
        ]
        return page

    def at(self, x: float, y: float) -> tuple[float, float]:
        return float((x - self.margin) * self.scale[0]), float((y - self.margin) * self.scale[1])

    def box(self, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        return (*self.at(x0, y0), *self.at(x1, y1))

    # Strokes

    def flats(self) -> Iterator[Flat]:
        ink = self.found.ink
        ends = {y: (s.x0, s.x1) for s in ink.staves for y in s.ys}
        for line in ink.lines + ink.short:
            # The lines of a staff begin and end together.
            x0, x1 = ends.get(line.y, (line.x0, line.x1))
            yield self.flat(x0, x1, line.y, float(line.rows.sum()))
        for line in self.found.straight:
            if line.level:
                yield self.flat(line.x0, line.x1, (line.y0 + line.y1) / 2, line.thick)
        for x0, x1, y in self.under_heads():
            yield self.flat(x0, x1, y, 1.0)

    def under_heads(self) -> Iterator[tuple[float, float, float]]:
        """The short lines that lead to a head and are covered by it and the next one, but for their ends."""
        lines, seen = [(s.y, s.x0, s.x1) for s in self.found.ink.short], set()
        for head in self.found.named("notehead"):
            left, _, right, _ = self.found.box(head)
            for staff in self.found.nearest(head.x, head.y, head.y)[:2]:
                if staff.tab:
                    continue
                edge, step = (staff.top, -staff.gap) if head.y < staff.top else (staff.bottom, staff.gap)
                count = int((head.y - edge) / step + 0.3)
                hidden = [
                    y
                    for y in (edge + k * step for k in range(1, count + 1))
                    if not any(abs(at - y) < 0.2 * staff.gap and x0 < head.x < x1 for at, x0, x1 in lines)
                ]
                # All of them or none: they go on from the staff to the head.
                if all(self.sticks_out(y, left, -1) and self.sticks_out(y, right, 1) for y in hidden):
                    for y in hidden:
                        if (place := (round(left), round(y))) not in seen:
                            seen.add(place)
                            yield left - 0.2 * self.space, right + 0.2 * self.space, y

    def sticks_out(self, y: float, x: float, side: int) -> bool:
        """Does a thin level line end a little beside this edge of a head?"""
        whole, space = self.found.ink.whole, self.space
        a, b = sorted((x + side * 0.08 * space, x + side * TIP * space))
        rows, columns = range(int(y - 0.35 * space), int(y + 0.35 * space) + 1), slice(int(a), int(b) + 1)
        if rows.start < 0 or rows.stop > whole.shape[0] or columns.start < 0:
            return False
        dark = whole[rows.start : rows.stop, columns].mean(1)
        middle = abs(np.arange(rows.start, rows.stop) + 0.5 - y) < max(1.5, 0.12 * space)
        return bool(dark[middle].max() > 0.3 and dark[~middle].min() < 0.15)

    def flat(self, x0: float, x1: float, y: float, thick: float) -> Flat:
        (left, high), (right, _) = self.at(x0, y), self.at(x1, y)
        return Flat(high, left, right, thick * self.scale[1])

    def strokes(self) -> list[Stroke]:
        """The upright strokes that are no part of a sign or a letter."""
        found = self.found
        own = [
            s if i in found.headed or i in found.flagged else self.on_staves(s)
            for i, s in enumerate(found.strokes)
            if found.is_stem(i) or self.is_left(s)
        ]
        lines = [arrow.line for arrow in found.arrows if arrow.straight]
        arrows = [Stroke(float(at[:, 0].mean()), at[:, 1].min(), at[:, 1].max(), 1.0) for at in lines]
        return own + found.bars + found.hooks + arrows

    def between_stems(self, beam: Beam) -> Iterator[Beam]:
        """A beam from each stem to the next, as programs draw it that do so note by note."""
        near = 0.2 * self.space
        stems = [
            s.x
            for s in self.found.strokes
            if s.y0 - near < beam.at(s.x) < s.y1 + near and beam.covers(s.x, -near)
        ]
        ends = sorted([beam.x0, *stems, beam.x1])
        for x0, x1 in pairwise(ends):
            if x1 - x0 > near:
                yield replace(beam, x0=x0, x1=x1, y0=beam.at(x0), y1=beam.at(x1))

    def on_staves(self, stroke: Stroke) -> Stroke:
        """A bar line begins and ends with its staff, also where a bow touches its end."""
        for staff in self.found.ink.staves:
            # One that ends well inside the staff is a stem, whose head may stand a little off.
            near, inside = 0.6 * staff.gap, 0.3 * staff.gap
            if (
                stroke.y0 < staff.top + inside
                and stroke.y1 > staff.bottom - inside
                and staff.spans(stroke.x, near)
            ):
                y0 = staff.top if abs(stroke.y0 - staff.top) < near else stroke.y0
                y1 = staff.bottom if abs(stroke.y1 - staff.bottom) < near else stroke.y1
                stroke = replace(stroke, y0=y0, y1=y1)
        return stroke

    def is_left(self, stroke: Stroke) -> bool:
        half = max(0.5, stroke.thick / 2)
        place = (
            slice(max(0, int(stroke.y0)), int(np.ceil(stroke.y1))),
            slice(max(0, int(stroke.x - half)), int(np.ceil(stroke.x + half))),
        )
        dark = self.found.ink.left[place]
        if not dark.size or (dark.max(1) > 0.4).mean() < OWN:
            return False
        dark[:] = 0
        return True

    def upright(self, stroke: Stroke) -> Upright:
        (x, top), (_, bottom) = self.at(stroke.x, stroke.y0), self.at(stroke.x, stroke.y1)
        return Upright(x, top, bottom, stroke.thick * self.scale[0])

    def curves(self) -> Iterator[Curve]:
        for bow in self.found.bows:
            xs = np.linspace(bow.x0, bow.x1, POINTS)
            yield Curve(tuple(self.at(x, y) for x, y in zip(xs, bow.at(xs), strict=True)), True)
        for points in self.found.brackets:
            yield Curve(tuple(self.at(x, y) for x, y in points), True)
        for arrow in self.found.arrows:
            if not arrow.straight:
                yield Curve(tuple(self.at(x, y) for x, y in arrow.line), False)

    # Signs

    def symbol(self, sign: Sign) -> Symbol | None:
        x0, y0, x1, y1 = self.found.box(sign)
        name = self.settled(sign)
        middle = name.startswith("notehead") and "Parenthesis" not in name and name != "noteheadHeavyXHat"
        if name in ("restWhole", "restHalf"):
            y = y0 if name == "restWhole" else y1
        elif middle or name == "augmentationDot" or name.startswith("artic"):
            y = (y0 + y1) / 2
        else:
            y = sign.y
        size = sign.size * self.space / self.space_at((x0 + x1) / 2, (y0 + y1) / 2)
        return Symbol(name, *self.box(x0, y0, x1, y1), self.at(0, y)[1], size, 1 - sign.error)

    def settled(self, sign: Sign) -> str:
        """The name of a sign when its place has a say in it."""
        name = SAME_SHAPE.get(sign.name, sign.name)
        if name == "restWhole":
            return self.block_of(sign)
        if name in CROSSES:
            head = self.found.on_drums(sign) or (
                self.found.has_stem(sign) and not self.found.is_before_head(sign)
            )
            return CROSSES[0] if head else CROSSES[1]
        return name

    def block_of(self, sign: Sign) -> str:
        """A block that hangs from a line is a whole rest, and one that lies on a line a half rest."""
        x0, y0, x1, y1 = self.found.box(sign)
        near = self.found.nearest((x0 + x1) / 2, y0, y1)
        if not near:
            return sign.name
        top, bottom = (abs(d - round(d)) for d in ((y - near[0].top) / near[0].gap for y in (y0, y1)))
        return "restWhole" if top < bottom else "restHalf"

    def space_at(self, x: float, y: float) -> float:
        """The space of the signs here. Under tabs alone it is that of the signs themselves."""
        near = self.found.nearest(x, y, y, self.found.staves)
        return near[0].gap if near and near[0].away(y) < 8 * near[0].gap else self.space

    def long_rests(self) -> Iterator[Symbol]:
        """The two ends of a rest of many bars, which fonts draw as signs of their own."""
        for x0, y0, x1, y1 in self.found.long_rests:
            for name, left, right in (("Left", x0, (x0 + x1) / 2), ("Right", (x0 + x1) / 2, x1)):
                box = self.box(left, y0, right, y1)
                yield Symbol(f"restHBar{name}", *box, (box[1] + box[3]) / 2, 1.0, 1.0)

    # Text

    def figures(self) -> Iterator[Letter]:
        """The numbers of the tabs."""
        write = self.found.write
        if not write:
            return
        shapes = Shapes(write.font, write.size, write.bolder)
        for figure in self.found.figures:
            x0, y0, x1, y1 = shapes.box(figure.text, figure.x, figure.y, figure.size)
            right = x1 + max(0.0, x0 - figure.x)  # as much white as on its left
            yield Letter(
                figure.text,
                *self.box(figure.x, y0, right, y1),
                self.at(0, figure.y)[1],
                figure.size * write.size * self.scale[1],
                FONT,
            )

    def letters(self) -> Iterator[Letter]:
        for line in self.found.lines:
            if is_guess(line):
                continue
            for q in line.letters:
                yield Letter(
                    q.text,
                    *self.box(q.x0, q.y0, q.x1, q.y1),
                    self.at(0, q.y1 if line.upwards else line.base)[1],
                    line.size * self.scale[1],
                    FONT,
                    line.bold,
                    line.italic,
                    not line.upwards,
                )

    # Doubts

    def unknown(self) -> Iterator[Unknown]:
        """What nothing explains, and what could as well be something else."""
        for piece in pieces(self.found.ink.left > 0.35):
            ink = float((self.found.ink.left[piece.place] * piece.mask).sum())
            least = MUCH_ON_STRING if self.on_string(piece) else MUCH
            if ink > least * self.space**2 and self.is_near(piece.x0, piece.x1, piece.y0, piece.y1):
                yield Unknown(*self.box(piece.x0, piece.y0, piece.x1, piece.y1), None, 0.0)
        for figure in self.found.figures:
            if figure.doubt and self.found.write:
                size = figure.size * self.found.write.size
                x, y = figure.x + 0.25 * size, figure.y - 0.35 * size
                yield Unknown(*self.box(x - 1, y - 1, x + 1, y + 1), figure.doubt, 1 - figure.error)
        for line in self.found.lines:
            if is_guess(line):
                q = line.letters[0]
                if self.is_near(q.x0, line.letters[-1].x1, q.y0, q.y1):
                    yield Unknown(*self.box(q.x0, q.y0, q.x1, q.y1), None, line.sure)

    def on_string(self, piece: Piece) -> bool:
        """Does it stand on a line of a tab, like half of a number that the line went through?"""
        for tab in self.found.tabs:
            if tab.spans((piece.x0 + piece.x1) / 2, 0) and piece.high > HALF * tab.gap:
                near = HALF * tab.gap
                return any(piece.y0 - near < y < piece.y1 + near for y in tab.ys)
        return False

    def is_near(self, x0: float, x1: float, y0: float, y1: float) -> bool:
        def away(staff: Rows) -> float:
            return max(staff.top - y1, y0 - staff.bottom, 0) / staff.gap

        beside = [s for s in self.found.ink.staves if s.spans((x0 + x1) / 2, 3 * self.space)]
        return min((away(s) for s in beside), default=NEAR) < NEAR


def is_guess(line: Line) -> bool:
    """Is this a tempo or a tuning that was not read with certainty? Then it is a doubt, and no word."""
    changes = any(q.text.isdigit() or q.text == "=" for q in line.letters) or "tuning" in line.text.lower()
    return changes and line.sure < SURE
