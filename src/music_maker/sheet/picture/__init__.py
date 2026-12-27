"""Read a page of a sheet from its picture."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import numpy as np

from ..page import Page
from .arrows import arrows
from .beams import beams_of
from .bows import find_bows
from .compose import page_of
from .digits import Write, closed, figures_on, missed_on, write_of
from .found import Found
from .free import FreeSigns
from .ink import Ink
from .kinds import settled
from .long_rests import add_long_rests
from .look import Look, look_of, shapes_of, space_of, usual_look
from .pixels import NoStaff, Refused, darkness
from .refusals import refuse_dark, refuse_pale, refuse_small, refuse_unclean
from .rows import Rows, rows_of, without_cut
from .search import CLEFS, OTHERS, bars_at_clefs, fuller_heads, lengthen_rests, search_for
from .slashes import add_slashes
from .small import add_brackets, add_dots, add_waves
from .starts import braces, wipe_tips
from .stems import LIKE_ANOTHER, add_flags, add_heads, add_tremolos
from .straight import across_lines, dashes, hooks, joined, straight_lines
from .tempo import equals_signs, join_equals_signs, join_tempo_notes
from .traces import Tracer
from .tuplets import add_tuplet_numbers
from .uprights import thick_bars, uprights
from .words import CLEARLY, LEFT, SHORT, words_of

__all__ = ["MARGIN", "NoStaff", "PictureReader", "Refused", "read_picture", "space_of", "staves_of"]


# With fewer pixels than this between two lines of a staff a page can be read, but not as well.
SMALL = 11.0
# How much of the way from paper to ink the steepest edges take from one pixel to the next. Exports have 0.85
# and more, and those made twice as large less than 0.6. Below this signs begin to be lost.
SHARP = 0.65
# How many of the steepest edges are looked at, for each pixel of ink.
EDGES = 0.05


# So many pixels of paper are put around every picture, as a staff may reach to its edges.
MARGIN = 24
# Pages whose staves differ by less than this share are equally large, and only measured a little otherwise.
AS_LARGE = 0.015


class PictureReader:
    """Reads the pages of one sheet, which are all printed alike: the first one tells how.

    Their pictures may have different sizes all the same.
    """

    def __init__(self) -> None:
        self.look: Look | None = None  # the font and size of the signs
        self.write: Write | None = None  # those of the numbers of a tab
        self.staves: list[Rows] = []  # of the page that these two are for

    def read(self, pixels: np.ndarray, number: int, points: tuple[float, float]) -> Page:
        """What the picture of a page holds.

        ``pixels`` is grey or RGB, ``points`` the width and height of the page. Raises Refused, with the
        reason, when the picture cannot be read.
        """
        dark, staves, cut = staves_of(pixels, points)
        self.fit_to(staves)
        # A page with little more than numbers does not tell the font of the signs, but a later one may.
        self.look = self.look or look_of(dark, staves)
        found = find(dark, staves, self.look or usual_look(staves), self.write)
        self.write = self.write or found.write
        page = page_of(found, number, points, (pixels.shape[1], pixels.shape[0]), MARGIN)
        page.unsure += cut
        if sharpness(dark) < SHARP:
            page.unsure.insert(
                0,
                "This picture is blurred, as when a small one is made larger. Signs may be missing or wrong: "
                "export it again in its full size.",
            )
        if space_of(staves) < SMALL:
            page.unsure.insert(
                0,
                "This picture is small, so signs may be read wrongly. At 200 dots per inch it would be clear.",
            )
        return page

    def fit_to(self, staves: Sequence[Rows]) -> None:
        """Make what is known of the other pages as large as this one is."""
        share = larger(self.staves, staves) if self.staves else 1.0
        if share is None:  # how large signs are for a tab says nothing of those for a staff
            self.look, share = None, space_of(staves) / space_of(self.staves)
        elif self.staves and abs(share - 1) < AS_LARGE:
            return
        self.staves = list(staves)
        if self.look:
            self.look = replace(self.look, space=self.look.space * share)
        if self.write:
            self.write = replace(self.write, size=self.write.size * share)


def sharpness(dark: np.ndarray) -> float:
    """How steep the edges of the signs are, from 0 to 1.

    The steepest ones count, as many as a share of the ink: a page may be full or nearly empty.
    """
    ink = dark[dark > 0.2]
    if not len(ink):
        return 1.0
    count = max(1, int(EDGES * len(ink)))
    steps = (np.abs(np.diff(dark, axis=axis)).ravel() for axis in (0, 1))
    steepest = max(float(np.partition(s, -count)[-count]) for s in steps)
    return steepest / float(np.percentile(ink, 95))


def larger(before: Sequence[Rows], now: Sequence[Rows]) -> float | None:
    """How much larger these staves are than those, by one kind that is on both pages, or None."""
    then, there = ({kind: gaps_of(rows, kind) for kind in kinds_of(rows)} for rows in (before, now))
    both = sorted(then.keys() & there.keys())  # a staff before a tab
    return there[both[0]] / then[both[0]] if both else None


def kinds_of(staves: Sequence[Rows]) -> set[tuple[bool, int]]:
    return {(staff.tab, len(staff.ys)) for staff in staves}


def gaps_of(staves: Sequence[Rows], kind: tuple[bool, int]) -> float:
    return float(np.median([s.gap for s in staves if (s.tab, len(s.ys)) == kind]))


def staves_of(pixels: np.ndarray, points: tuple[float, float]) -> tuple[np.ndarray, list[Rows], list[str]]:
    """How dark each pixel is, with a MARGIN around them, the staves on it, and what to say of those that
    are cut off. Raises Refused when nothing can be read from them."""
    refuse_dark(pixels)
    refuse_pale(pixels)
    dark = darkness(pixels)
    refuse_unclean(dark)
    dark = np.pad(dark, MARGIN)
    scale = pixels.shape[1] / points[0]
    staves = settled(dark, rows_of(dark, scale))
    refuse_small(staves)
    whole, cut = without_cut(dark, staves, scale, MARGIN)
    return dark, whole, cut


def read_picture(pixels: np.ndarray, number: int, points: tuple[float, float]) -> Page:
    """One page by itself."""
    return PictureReader().read(pixels, number, points)


def find(dark: np.ndarray, staves: Sequence[Rows], look: Look, write: Write | None = None) -> Found:
    """Everything on a page, step by step: what is clear first, what touches it later."""
    found = Found(Ink(dark, staves, space_of(staves)), shapes_of(look))
    found.braces += braces(found.ink, found.space)
    search_for(found, CLEFS)
    bars_at_clefs(found)
    found.bars += thick_bars(found.ink.left, found.space, staves)
    wipe_tips(found.ink, found.bars, found.space)
    if found.tabs:
        found.write = write or write_of(found.ink, found.tabs)
    if found.write:
        found.figures = figures_on(found.ink, found.tabs, found.write)
    add_long_rests(found)
    add_words(found, CLEARLY)
    equals = [(q.x0, q.y0, q.x1, q.y1) for q in equals_signs(found)]
    for sign in list(FreeSigns(found.ink, found.shapes, free_names(found)).find(staves, equals)):
        found.add(sign)
    add_tuplet_numbers(found)
    add_waves(found)
    add_dots(found)
    if found.tabs:
        add_arrows(found)
    found.strokes = uprights(found.ink.left, found.space)
    add_slashes(found)
    found.beams = beams_of(found.ink, found.strokes, found.space)
    add_flags(found, first=True)
    add_heads(found)
    add_flags(found, first=False)
    add_tremolos(found)
    found.cover_stems()
    found.bars += thick_bars(found.ink.left, found.space, staves)  # that stood against a thin one
    search_for(found, OTHERS)
    lengthen_rests(found)
    fuller_heads(found)
    if found.write:
        found.figures += missed_on(found.ink, found.tabs, found.write, found.figures)
        found.figures = closed(found.figures, found.write)
    add_words(found, SHORT)
    add_lines(found)
    add_words(found, LEFT)
    add_dashes(found)
    join_equals_signs(found)
    join_tempo_notes(found)
    return found


def add_words(found: Found, step: str) -> None:
    for line in list(words_of(found.ink.left, found.ink.staves, found.space, step)):
        found.add_line(line)


def add_arrows(found: Found) -> None:
    for arrow in list(arrows(found.ink, found.shapes, found.space)):
        found.add(arrow.head)
        found.arrows.append(arrow)
        found.ink.rub(dense(arrow.line), ARROW * found.space)
        # Its first part lies along the line of the tab and is hardly seen.
        x, y = arrow.line[0]
        line = min((y for tab in found.tabs for y in tab.ys), key=lambda at: abs(at - y))
        if abs(line - y) < BEGINS[1] * found.space:
            way = np.array([[x - BEGINS[0] * found.space, line], [x, line]])
            found.ink.rub(dense(way), 2 * BEGINS[1] * found.space)


def add_lines(found: Found) -> None:
    """The thin lines: ties and slurs, and the straight ones."""
    ink, space = found.ink, found.space
    tracer = Tracer(ink, space)
    bows, others = find_bows(tracer, tracer.traces())
    straight, found.hooks = straight_lines(tracer, others)
    found.straight = joined(straight, space)
    for bow, trace in bows:
        found.bows.append(bow)
        xs = np.arange(bow.x0, bow.x1, 0.5)
        ink.rub(np.stack([xs, np.interp(xs, trace.x, trace.y)], 1), bow.thick)
    for line in found.straight:
        ink.rub(dense(np.array([[line.x0, line.y0], [line.x1, line.y1]])), line.thick)
    add_brackets(found)
    for line, bits in across_lines(ink, space):
        found.straight.append(line)
        for bit in bits:
            ink.wipe(bit)
    for hook in found.hooks:
        ink.cover(hook.x - hook.thick / 2 - 0.5, hook.x + hook.thick / 2 + 0.5, hook.y0, hook.y1)


def dense(points: np.ndarray) -> np.ndarray:
    """The same line with a point at least on every pixel."""
    steps = [max(2, int(2 * np.abs(b - a).max())) for a, b in zip(points, points[1:], strict=False)]
    parts = [np.linspace(a, b, n) for a, b, n in zip(points, points[1:], steps, strict=False)]
    return np.concatenate(parts)


def add_dashes(found: Found) -> None:
    for line, piece in list(dashes(found.ink.left, found.space)):
        found.straight.append(line)
        found.hooks += hooks(found.ink.left, [line], found.space)
        found.ink.wipe(piece)


# How thick the line of an arrow is at most, in staff spaces.
ARROW = 0.2
# How long and how high the part of it is that is hidden by the line that it begins on.
BEGINS = 2.5, 0.2
# A head has a stem, and is looked for beside it. These also stand alone: whole notes, and small heads that
# say where a bend goes.
ALONE = (
    "noteheadBlack",
    "noteheadXBlack",
    "noteheadDiamondBlack",
    "noteheadDiamondWhite",
    "noteheadParenthesis",
)
LEFT_OUT = (
    *("fingering", "guitarString", "fretboard", "brace", "wiggle"),
    *("guitarVib", "guitarWide", "augmentation", "repeatDot", "articStacc", "flag", "tremolo"),
)


def free_names(found: Found) -> list[str]:
    """The signs that are looked for as pieces that touch nothing."""
    return [
        name
        for name in found.shapes.outlines
        if not name.startswith(LEFT_OUT)
        and not name.endswith(LIKE_ANOTHER)
        and (not name.startswith("notehead") or name.startswith(ALONE) or name.endswith("Whole"))
    ]
