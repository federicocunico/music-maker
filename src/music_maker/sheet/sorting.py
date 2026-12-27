"""Tell apart what is drawn on a page: strokes, beams, curves, signs of music and ordinary letters.

``s`` is the distance between two lines of the staff at hand. Every size is in ``s``, because each
program draws in its own. A page where no staff is found keeps only its letters.
"""

from __future__ import annotations

import math
import unicodedata
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from itertools import combinations

import numpy as np

from .lines import Staff, at_start, cover, find_staves, settle_kinds
from .page import Block, Curve, Flat, Letter, Page, Point, Slanted, Symbol, Unknown, Upright
from .shapes import CAPITAL, Box, Drawing, Drawn, Glyph, Outline, Part, apart, area, box, corners, distance
from .symbols import CROSSES, NARROWEST, SAME_SHAPE, TALLEST, WIDEST, Guess, Symbols

# A stroke is thinner than this; a filled shape with straight sides that is thicker is a beam.
STROKE = 0.25
# What is smaller than this is dust, unless a pen drew it.
SHORT = 0.25
# A sign that has no name is reported when it is less than this far from a staff.
NEAR_STAFF = 4
# How large a head with straight sides is, in height and width: a diamond, a triangle or a slash.
HEAD = 0.7, 2.6
# The size of the signs of a tab that has no staff: its lines are farther apart than those of a staff.
TAB_LINES = 1.45
DIAMOND = "noteheadDiamondBlack"
# Two of these make a font a font of music, also when it writes them as ordinary letters. The others
# look like letters: a flat is a b, a whole note an o.
ONLY_MUSIC = (
    "gClef",
    "fClef",
    "cClef",
    "restQuarter",
    "rest8th",
    "rest16th",
    "rest32nd",
    "flag",
    "accidentalNatural",
)


def sort(drawn: Drawn, known: Symbols) -> Page:
    """The page with a name for everything on it."""
    return Sorter(drawn, known).sorted()


class Sorter:
    def __init__(self, drawn: Drawn, known: Symbols):
        self.known = known
        self.drawings = drawn.drawings
        self.page = Page(drawn.number, drawn.width, drawn.height)
        self.staves: list[Staff] = []
        self.space = 0.0
        self.uprights: list[tuple[float, float, float, float]] = []  # left, right, top, bottom
        self.glyphs = drawn.glyphs
        self.outlines: list[Outline] = []  # of the letters that are signs
        self.letters: list[Letter] = []  # what was drawn as a shape and is a letter

    def sorted(self) -> Page:
        coded = [g for g in self.glyphs if not ordinary(g.text)]
        texts = [g for g in self.glyphs if ordinary(g.text)]
        self.staves = find_staves(long_strokes(self.drawings), cover(g.box() for g in self.glyphs))
        if self.staves:
            self.outlines = [g.on_page() for g in coded if g.outline]
            settle_kinds(self.staves, [(g.text, *center(g.box())) for g in texts], self.has_tab_sign)
            self.space = self.sign_space()
            music = self.music_fonts(texts)
            self.outlines += [g.on_page() for g in texts if g.font in music]
            texts = [g for g in texts if g.font not in music]
            self.uprights = sorted(upright_boxes(self.drawings, min(s.space for s in self.staves)))
            self.take_braces()
            for outline in self.outlines:
                self.name(outline)
            for drawing in self.drawings:
                self.sort_drawing(drawing)
            for g in coded:
                if not g.outline:  # the file does not say how this sign looks
                    self.put(None, g.box())
        self.page.letters = self.letters + [letter for g in texts for letter in letters_of(g)]
        return self.page

    # Staves and their size

    def has_tab_sign(self, staff: Staff) -> bool:
        shapes = [(outline_box(o), o, False) for o in self.outlines]
        shapes += [
            (d.box, outline_of(d), d.even_odd)
            for d in self.drawings
            if d.filled and len(d.parts[0].points) > 8 and at_start(staff, d.box)
        ]
        guesses = [
            self.known.guess(outline, staff.space, even_odd)
            for edges, outline, even_odd in shapes
            if at_start(staff, edges)
        ]
        return any(g and name_of(g) == "6stringTabClef" and g.likeness > 0.8 for g in guesses)

    def sign_space(self) -> float:
        """The usual space of the staves; under tabs alone, the one for which most signs have their size."""
        spaces = sorted(s.space for s in self.staves if s.kind == "staff")
        if spaces:
            return spaces[len(spaces) // 2]
        lines = min(s.space for s in self.staves)
        first = lines / TAB_LINES
        guesses = [self.known.guess(o, first) for o in self.outlines]
        guesses += [
            self.known.guess(outline_of(d), first, d.even_odd)
            for d in self.drawings
            if d.filled and (len(d.parts) > 1 or d.parts[0].bends or d.parts[0].sides > 4)
        ]
        found = sorted(
            g.size * first
            for g in guesses
            if g and g.read and g.likeness > 0.85 and g.lead > 0.05 and name_of(g) != "augmentationDot"
        )
        if not found:
            return lines / 1.5
        usual = max(found, key=lambda a: sum(abs(b / a - 1) < 0.06 for b in found))
        alike = [b for b in found if abs(b / usual - 1) < 0.06]
        return min(max(alike[len(alike) // 2], lines / 2.2), lines)

    def space_at(self, x: float, y: float) -> float:
        """The space of the signs at a place: staves of different sizes can share a page."""
        reach = 5 * self.space
        staffs = [s for s in self.staves if s.kind == "staff" and s.x0 - reach < x < s.x1 + reach]
        near = min(staffs, key=lambda s: s.away(y, y) * s.space, default=None)
        return near.space if near and near.away(y, y) < 8 else self.space

    def nearest(self, x0: float, x1: float, y0: float, y1: float) -> Staff | None:
        """The staff nearest to a thing that lies between its ends."""
        over = [s for s in self.staves if s.x0 < x0 and x1 < s.x1 + s.space]
        return min(over, key=lambda s: s.away(y0, y1) * s.space, default=None)

    def music_fonts(self, texts: list[Glyph]) -> set[str]:
        """Fonts that write signs of music as ordinary letters, as programs did before the standard."""
        kinds: dict[str, dict[str | None, Glyph]] = defaultdict(dict)
        for g in texts:
            if g.outline:
                kinds[g.font].setdefault(g.text, g)
        found = set()
        for font, glyphs in kinds.items():
            names = set()
            for g in glyphs.values():
                x, y = g.matrix[4], g.matrix[5]
                guess = self.known.guess(g.on_page(), self.space_at(x, y))
                if guess and guess.sure and guess.likeness > 0.8 and guess.name.startswith(ONLY_MUSIC):
                    names.add(guess.name)
            if len(names) > 1:
                found.add(font)
        return found

    # Signs

    def take_braces(self) -> None:
        """Put the braces on the page. Each is stretched to its staves, so its shape is no help."""
        things = [(outline_box(o), o, o) for o in self.outlines]
        things += [(d.box, d, None) for d in self.drawings if d.filled and any(p.bends for p in d.parts)]
        tall = [t for t in things if self.beside_staves(t[0])]
        groups: list[list] = []
        for thing in sorted(tall, key=lambda t: t[0]):
            last = groups[-1][-1][0] if groups else None
            # Some programs draw the upper and the lower half apart.
            joins = (
                last
                and thing[0][0] - last[0] < 0.3 * self.space
                and abs(thing[0][1] - last[3]) < 0.3 * self.space
            )
            if joins:
                groups[-1].append(thing)
            else:
                groups.append([thing])
        for group in groups:
            outline = [line for _, thing, shape in group for line in shape or outline_of(thing)]
            if self.is_brace(outline):
                edges = outline_box(outline)
                self.page.symbols.append(Symbol("brace", *edges, edges[3], 1.0, 1.0))
                taken = {id(thing) for _, thing, _ in group}
                self.outlines = [o for o in self.outlines if id(o) not in taken]
                self.drawings = [d for d in self.drawings if id(d) not in taken]

    def beside_staves(self, edges: Box) -> bool:
        """Is this tall and narrow, and at the left of the staves on its height?"""
        x0, y0, x1, y1 = edges
        if y1 - y0 < max(2 * self.space, 2 * (x1 - x0)):
            return False
        level = [s for s in self.staves if s.top < y1 and y0 < s.bottom]
        return bool(level) and all(s.x0 - 5 * s.space < x0 and x1 < s.x0 + 0.5 * s.space for s in level)

    def is_brace(self, outline: Sequence[np.ndarray]) -> bool:
        """A brace holds two staves or more, and only its middle is at its left end."""
        x0, y0, x1, y1 = outline_box(outline)
        # Some programs begin it in the middle of the first staff.
        held = [s for s in self.staves if y0 < s.bottom - s.space and s.top + s.space < y1]
        points = np.concatenate(outline)
        left = points[points[:, 0] < x0 + 0.1 * (x1 - x0), 1]
        return len(held) > 1 and bool(np.abs(left - (y0 + y1) / 2).max() < 0.15 * (y1 - y0))

    def name(self, outline: Outline, even_odd: bool = False) -> None:
        """Put a sign on the page, with its name if it has one."""
        edges = outline_box(outline)
        if len(outline) != 1 or not self.is_letter([(float(x), float(y)) for x, y in outline[0]], edges):
            self.put(self.guess(outline, edges, even_odd), edges)

    def guess(self, outline: Outline, edges: Box, even_odd: bool) -> Guess | None:
        x0, y0, x1, y1 = edges
        return self.known.guess(outline, self.space_at((x0 + x1) / 2, (y0 + y1) / 2), even_odd)

    def put(self, guess: Guess | None, edges: Box) -> None:
        x0, y0, x1, y1 = edges
        space = self.space_at((x0 + x1) / 2, (y0 + y1) / 2)
        if guess is None or not guess.sure:
            beside = [s for s in self.staves if s.x0 - 3 * space < x1 and x0 < s.x1 + 3 * space]
            if min((s.away(y0, y1) for s in beside), default=NEAR_STAFF) < NEAR_STAFF:
                nearest, likeness = (name_of(guess), guess.likeness) if guess else (None, 0.0)
                self.page.unknown.append(Unknown(x0, y0, x1, y1, nearest, likeness))
            return
        name = self.settle_name(guess, edges, space)
        middle = name.startswith("notehead") and "Parenthesis" not in name and name != "noteheadHeavyXHat"
        if name in ("restWhole", "restHalf"):
            y = y0 if name == "restWhole" else y1
        elif middle or name == "augmentationDot" or name.startswith("artic"):
            y = (y0 + y1) / 2
        else:
            y = y0 - guess.box[1] * guess.size * space
        self.page.symbols.append(Symbol(name, x0, y0, x1, y1, y, guess.size, guess.likeness))

    def settle_name(self, guess: Guess, edges: Box, space: float) -> str:
        """The name of a sign when its place has a say in it."""
        x0, y0, x1, y1 = edges
        name = name_of(guess)
        if name == "restWhole":
            return self.rest_block(edges) or guess.name
        if guess.cross or name == "accidentalDoubleSharp":
            return CROSSES[0] if self.touches_stem(edges, space) else CROSSES[1]
        if name == "noteheadBlack" and abs(math.log((x1 - x0) / max(y1 - y0, 1e-6))) < 0.07:
            staff = self.nearest(x0, x1, y0, y1)
            # A tab has no heads: a disc there is a dot, however large.
            if staff and staff.kind == "tab" and x1 - x0 < 0.6 * staff.space:
                return "augmentationDot"
        return name

    def touches_stem(self, edges: Box, space: float) -> bool:
        x0, y0, x1, y1 = edges
        y = (y0 + y1) / 2
        return any(
            top - 0.7 * space < y < bottom + 0.7 * space
            and min(abs(left - x0), abs(right - x0), abs(left - x1), abs(right - x1)) < 0.25 * space
            for left, right, top, bottom in self.uprights_from(x0 - 0.6 * space, x1 + 0.6 * space)
        )

    def uprights_from(self, x0: float, x1: float) -> Sequence[tuple[float, float, float, float]]:
        return self.uprights[bisect_left(self.uprights, (x0,)) : bisect_right(self.uprights, (x1,))]

    def rest_block(self, edges: Box) -> str | None:
        """A block that hangs from a line is a whole rest, and one that lies on a line a half rest."""
        x0, y0, x1, y1 = edges
        staff = self.nearest(x0, x1, y0, y1)
        if staff is None or staff.away(y0, y1) > 6:
            return None
        top, bottom = (abs(d - round(d)) for d in ((y - staff.top) / staff.space for y in (y0, y1)))
        if min(top, bottom) > 0.22:
            return None
        return "restWhole" if top < bottom else "restHalf"

    def in_beam(self, edges: Box, space: float) -> bool:
        """Does a stem stand at one end of this block? Then it is a piece of beam, not a rest."""
        x0, y0, x1, y1 = edges
        y = (y0 + y1) / 2
        return any(
            left - 0.12 * space < x < right + 0.12 * space and top - 0.15 * space < y < bottom + 0.15 * space
            for left, right, top, bottom in self.uprights_from(x0 - 0.6 * space, x1 + 0.6 * space)
            for x in (x0, x1)
        )

    # Drawings

    def sort_drawing(self, drawing: Drawing) -> None:
        x0, y0, x1, y1 = drawing.box
        space = self.space_at((x0 + x1) / 2, (y0 + y1) / 2)
        width, height = (x1 - x0) / space, (y1 - y0) / space
        if not drawing.filled:
            self.strokes(drawing, space)
        elif not (width < WIDEST and height < TALLEST):
            # Too large for a sign, or many signs that a program drew in one go.
            groups = apart(drawing.parts) if len(drawing.parts) > 1 else []
            if len(groups) > 1:
                for parts in groups:
                    self.sort_drawing(Drawing(parts, 0.0, drawing.even_odd))
            else:
                self.strokes(drawing, space)
        elif len(drawing.parts) == 1 and self.sort_single(drawing.parts[0], drawing.box, space):
            pass
        elif width < NARROWEST or height < NARROWEST:
            self.strokes(drawing, space)
        else:
            self.sort_sign(drawing, space)

    def sort_single(self, part: Part, edges: Box, space: float) -> bool:
        """Sort a filled shape of one part, if it is no sign or a rest that is a plain block."""
        width, height = (edges[2] - edges[0]) / space, (edges[3] - edges[1]) / space
        if HEAD[0] < min(width, height) and max(width, height) < HEAD[1] and self.sort_corners(part, edges):
            return True
        if plain(part):
            rest = 0.8 < width < 1.7 and 0.3 < height < 0.75 and not self.in_beam(edges, space)
            if rest and part.sides == 4 and (name := self.rest_block(edges)):
                y = edges[1] if name == "restWhole" else edges[3]
                self.page.symbols.append(Symbol(name, *edges, y, 1.0, 1.0))
            else:
                self.straight(part.points, space)
            return True
        if 1 <= part.bends <= 4 and width > 0.4 and is_arc(part.points, space):
            self.page.curves.append(Curve(part.points, True))
            return True
        return False

    def sort_corners(self, part: Part, edges: Box) -> bool:
        """Heads that have three or four straight sides, as a beam has, and a T that was drawn as a shape."""
        if part.bends:
            return False
        if self.is_letter(part.points, edges):
            return True
        if not plain(part):
            return False
        guess = self.guess((np.array(part.points),), edges, False)
        if guess and is_diamond(part.points):
            size = guess.size if name_of(guess) == DIAMOND else 1.0
            self.page.symbols.append(Symbol(DIAMOND, *edges, (edges[1] + edges[3]) / 2, size, 1.0))
            return True
        # A piece of a beam has upright sides, which no such head has, and the point of an arrow no stem.
        sides = zip(part.points, [*part.points[1:], part.points[0]], strict=True)
        beam = any(is_upright(a, b, self.space) for a, b in sides)
        staff = self.nearest(edges[0], edges[2], edges[1], edges[3])
        on_tab = staff is not None and staff.kind == "tab"
        arrow = part.sides == 3 and (on_tab or not self.touches_stem(edges, self.space))
        if guess and guess.sure and guess.name.startswith("notehead") and not beam and not arrow:
            self.put(guess, edges)
            return True
        return False

    def is_letter(self, points: Sequence[Point], edges: Box) -> bool:
        """Put a T on the page that is a sign and no text: some programs write tapping so."""
        if len(points) > 40 or not is_t(corners(list(points), True)):
            return False
        y0, y1 = edges[1], edges[3]
        self.letters.append(Letter("T", *edges, y1, (y1 - y0) / CAPITAL, "drawn"))
        return True

    def sort_sign(self, drawing: Drawing, space: float) -> None:
        outline = outline_of(drawing)
        guess = self.guess(outline, drawing.box, drawing.even_odd)
        if (guess is None or not guess.sure) and len(drawing.parts) > 1:
            if all(plain(p) for p in drawing.parts):  # two beams, or ledger lines, in one go
                self.strokes(drawing, space)
                return
            # Signs that were drawn without lifting the pen: each by itself, if all of them are sure.
            groups = [Drawing(parts, 0.0, drawing.even_odd) for parts in apart(drawing.parts)]
            guesses = [self.guess(outline_of(g), g.box, g.even_odd) for g in groups]
            if len(groups) > 1 and all(g and g.likeness > 0.8 and g.lead > 0.012 for g in guesses):
                for one, its_guess in zip(groups, guesses, strict=True):
                    self.put(its_guess, one.box)
                return
        self.put(guess, drawing.box)

    # Strokes

    def strokes(self, drawing: Drawing, space: float) -> None:
        for part in drawing.parts:
            if part.bends:
                self.page.curves.append(Curve(part.points, drawing.filled))
            elif drawing.filled:
                self.straight(part.points, space)
            else:
                ends = [*part.points[1:], part.points[0]] if part.closed else part.points[1:]
                for a, b in zip(part.points, ends, strict=False):
                    self.stroke(a, b, drawing.thick, space)

    def straight(self, points: Sequence[Point], space: float) -> None:
        """A filled shape with straight sides."""
        x0, y0, x1, y1 = box(points)
        width, height = x1 - x0, y1 - y0
        if max(width, height) < SHORT * space:
            return
        if len(points) == 4:
            a, b, thick = axis(points)
            if thick < STROKE * space or self.is_bar_line(a, b, thick, space):
                self.stroke(a, b, thick, space)
                return
        elif min(width, height) < STROKE * space:
            level = width > height
            middle = ((x0 + x1) / 2, (y0 + y1) / 2)
            a, b = ((x0, middle[1]), (x1, middle[1])) if level else ((middle[0], y0), (middle[0], y1))
            self.stroke(a, b, min(width, height), space)
            return
        self.page.blocks.append(Block(tuple(points)))

    def is_bar_line(self, a: Point, b: Point, thick: float, space: float) -> bool:
        length = distance(a, b)
        return is_upright(a, b, space) and thick < 1.2 * space and length > 2 * max(thick, 0.3 * space)

    def stroke(self, a: Point, b: Point, thick: float, space: float) -> None:
        """A straight line of a pen from one point to another."""
        if thick > 2 * distance(a, b):  # drawn across: a wide pen that hardly moves
            (x, y), half = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), thick / 2
            across = is_upright(a, b, space)
            thick = distance(a, b)
            a, b = ((x - half, y), (x + half, y)) if across else ((x, y - half), (x, y + half))
        a, b = sorted((a, b))
        if is_upright(a, b, space) and (thick < STROKE * space or self.is_bar_line(a, b, thick, space)):
            top, bottom = sorted((a[1], b[1]))
            self.page.uprights.append(Upright((a[0] + b[0]) / 2, top, bottom, thick))
        elif thick >= STROKE * space:
            self.page.blocks.append(Block(rectangle(a, b, thick)))
        elif is_level(a, b, space):
            self.page.flats.append(Flat((a[1] + b[1]) / 2, a[0], b[0], thick))
        else:
            self.page.slanted.append(Slanted(*a, *b, thick))


# Letters


def ordinary(text: str | None) -> bool:
    """Is this a letter as people write them? Codes that programs give to their own signs are not."""
    return bool(text) and text != "\ufffd" and unicodedata.category(text[0]) not in ("Co", "Cc", "Cn")


def letters_of(glyph: Glyph) -> Iterator[Letter]:
    """A glyph as letters. Two that are drawn as one, such as fi, share its width."""
    text = glyph.text or ""
    if "\ufb00" <= text[:1] <= "\ufb06":
        text = unicodedata.normalize("NFKC", text)
    x0, y0, x1, y1 = glyph.box()
    each = (x1 - x0) / len(text)
    for i, character in enumerate(text):
        yield Letter(
            character,
            x0 + i * each,
            y0,
            x0 + (i + 1) * each,
            y1,
            glyph.base,
            glyph.size,
            glyph.font,
            glyph.bold,
            glyph.italic,
            glyph.upright,
        )


# Shapes


def long_strokes(drawings: Iterable[Drawing]) -> list[Flat]:
    """What may be a piece of a staff line, before anything on the page has a size."""
    flats = []
    for part in (p for d in drawings for p in d.parts if not p.bends):
        x0, y0, x1, y1 = box(part.points)
        if x1 - x0 > 0.8 and y1 - y0 <= min(2.5, (x1 - x0) / 6):
            flats.append(Flat((y0 + y1) / 2, x0, x1, y1 - y0))
    return flats


def upright_boxes(drawings: Iterable[Drawing], lines: float) -> Iterator[tuple[float, float, float, float]]:
    """Left, right, top and bottom of what may be a stem. ``lines`` is the space of the narrowest staff."""
    for part in (p for d in drawings for p in d.parts if not p.bends):
        x0, y0, x1, y1 = box(part.points)
        if y1 - y0 > 0.8 * lines and x1 - x0 < 0.3 * lines:
            yield x0, x1, y0, y1


def plain(part: Part) -> bool:
    return not part.bends and part.sides <= 4


def is_diamond(points: Sequence[Point]) -> bool:
    """Do the four corners lie in the middle of the sides of their box?"""
    x0, y0, x1, y1 = box(points)
    middle = (x0 + x1) / 2, (y0 + y1) / 2
    near = 0.1 * (x1 - x0), 0.1 * (y1 - y0)
    corners = ((x0, middle[1]), (middle[0], y0), (x1, middle[1]), (middle[0], y1))
    return len(points) == 4 and all(
        any(abs(x - a) < near[0] and abs(y - b) < near[1] for x, y in points) for a, b in corners
    )


def is_t(points: Sequence[Point]) -> bool:
    """Is this the letter T: a level bar on the middle of an upright one?"""
    if len(points) != 8:
        return False
    x0, y0, x1, y1 = box(points)
    wide, high = x1 - x0, y1 - y0
    low = sorted(x for x, y in points if y > y1 - 0.02 * high)
    bar = [x for x, y in points if y < y0 + 0.3 * high]
    return (
        len(low) == 2
        and len(bar) == 6
        and 0.6 < wide / high < 1.1
        and low[1] - low[0] < 0.3 * wide
        and abs(sum(low) - x0 - x1) < 0.1 * wide
    )


def name_of(guess: Guess) -> str:
    return SAME_SHAPE.get(guess.name, guess.name)


def outline_of(drawing: Drawing) -> Outline:
    return tuple(np.array(p.points) for p in drawing.parts if len(p.points) > 2)


def outline_box(outline: Sequence[np.ndarray]) -> Box:
    points = np.concatenate(outline)
    return (*points.min(0).tolist(), *points.max(0).tolist())


def center(edges: Box) -> Point:
    return (edges[0] + edges[2]) / 2, (edges[1] + edges[3]) / 2


def is_level(a: Point, b: Point, space: float) -> bool:
    return abs(b[1] - a[1]) < 0.02 * abs(b[0] - a[0]) + 0.01 * space


def is_upright(a: Point, b: Point, space: float) -> bool:
    return abs(b[0] - a[0]) < 0.02 * abs(b[1] - a[1]) + 0.01 * space


def is_arc(points: Sequence[Point], space: float) -> bool:
    """Is this closed shape a thin bow, all on one side of the line between its ends?"""
    # A steep bow does not end at its left and right, and a short one is not longest between its ends.
    steep = max(combinations(points, 2), key=lambda ends: distance(*ends))
    return any(on_one_side(points, *ends, space) for ends in ((min(points), max(points)), steep))


def on_one_side(points: Sequence[Point], a: Point, b: Point, space: float) -> bool:
    length = distance(a, b)
    if length < 0.4 * space or area(points) / length > 0.6 * space:
        return False
    side = [((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / length for p in points]
    return max(side) < 0.12 * space or min(side) > -0.12 * space


def axis(points: Sequence[Point]) -> tuple[Point, Point, float]:
    """The line along the middle of a shape with four corners, and how thick the shape is."""
    p, q, r, s = points
    along = (middle(p, q), middle(r, s)), (middle(q, r), middle(s, p))
    a, b = max(along, key=lambda ends: distance(*ends))
    return a, b, area(points) / max(distance(a, b), 1e-6)


def middle(a: Point, b: Point) -> Point:
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


def rectangle(a: Point, b: Point, thick: float) -> tuple[Point, ...]:
    """The corners of a straight line of a pen."""
    length = max(distance(a, b), 1e-6)
    x, y = (b[1] - a[1]) / length * thick / 2, (a[0] - b[0]) / length * thick / 2
    return (a[0] - x, a[1] - y), (b[0] - x, b[1] - y), (b[0] + x, b[1] + y), (a[0] + x, a[1] + y)
