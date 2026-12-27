"""The signs and figures that a picture is compared with, drawn at the size of the page.

    shapes = Shapes("Bravura", space)
    missing, extra = shapes.compare(ink, known, "noteheadBlack", x, y)

``outlines.json`` holds the outlines, made by ``scripts/draw_symbols.py``. A sign is drawn with its
origin at any quarter of a pixel, with the same soft edges that a drawing program gives it, so its
picture and that of the page can be compared pixel by pixel.
"""

from __future__ import annotations

import base64
import json
import zlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from scipy import ndimage

from ..shapes import Box
from .pixels import AROUND, Seen, window

FILE = Path(__file__).with_name("outlines.json")
# The outlines are kept in whole numbers, this many to a staff space.
STEP = 250
# Every pixel is drawn as this many times this many points, and a sign starts at every fourth of one.
FINE, PLACES = 8, 4
# Two programs do not draw one edge equally dark. Less than this is no difference.
SOFT = 0.1
# Where less of a sign than this can be seen, nothing is said about it.
SEEN = 0.3
# A sign can only be where these many of its darkest pixels are dark, and most of its holes are not.
POINTS, HOLES = 20, 12
AT_ONCE = 4
# How far a sign may stand from its place, in staff spaces.
REACH = 0.15
# The font whose small figures Verovio takes for a font without them.
SPARE = "Leipzig"


def pack(lines: Iterable[Sequence[tuple[float, float]]]) -> str:
    """The closed lines of a sign as one short text."""
    whole = [np.rint(np.array(line) * STEP).astype(np.int64) for line in lines]
    counts = np.array([len(whole), *map(len, whole)])
    steps = np.concatenate([np.diff(line, axis=0, prepend=[[0, 0]]) for line in whole])
    numbers = np.concatenate([counts, steps.ravel()]).astype("<i2")
    return base64.b85encode(zlib.compress(numbers.tobytes(), 9)).decode("ascii")


def unpack(text: str) -> list[np.ndarray]:
    numbers = np.frombuffer(zlib.decompress(base64.b85decode(text)), "<i2").astype(np.int64)
    count = int(numbers[0])
    ends = np.cumsum(numbers[1 : count + 1])[:-1]
    steps = numbers[count + 1 :].reshape(-1, 2)
    return [np.cumsum(line, 0) / STEP for line in np.split(steps, ends)]


@dataclass(frozen=True)
class Drawn:
    """A sign in pixels, and where its first column and row lie from the pixel of its origin."""

    ink: np.ndarray
    left: int
    top: int
    total: float


@dataclass(frozen=True, order=True)
class Fit:
    """How badly a sign fits at a place: 0 when it is all there and nothing else is."""

    error: float
    missing: float
    extra: float
    x: float
    y: float


def filled(lines: Sequence[np.ndarray], wide: int, high: int) -> np.ndarray:
    """Which points of a grid lie inside the lines, given in steps of the grid."""
    a = np.concatenate(lines)
    b = np.concatenate([np.roll(line, -1, 0) for line in lines])
    # Every side changes, on the rows it crosses, how often the outline goes round what is to its right.
    first, last = (np.ceil(np.clip(q[:, 1], 0, high) - 0.5).astype(int) for q in (a, b))
    rows = np.abs(last - first)
    side = np.repeat(np.arange(len(a)), rows)
    row = np.arange(rows.sum()) - np.repeat(np.cumsum(rows) - rows, rows) + np.minimum(first, last)[side]
    slope = (b[side, 0] - a[side, 0]) / (b[side, 1] - a[side, 1])
    column = np.ceil(a[side, 0] + (row + 0.5 - a[side, 1]) * slope - 0.5).astype(int)
    turns = np.zeros((high, wide + 1), np.int32)
    np.add.at(turns, (row, np.clip(column, 0, wide)), np.where(last > first, 1, -1)[side])
    return np.cumsum(turns, 1)[:, :-1] != 0


def moved_out(lines: Sequence[np.ndarray], far: float) -> list[np.ndarray]:
    """The outline of a sign that is bolder by this much on every side."""
    if not far:
        return list(lines)
    areas = [
        float((line[:, 0] * np.roll(line[:, 1], -1) - np.roll(line[:, 0], -1) * line[:, 1]).sum())
        for line in lines
    ]
    # Holes run the other way round, so one side is outside for all of them.
    turn = np.sign(max(areas, key=abs))
    found = []
    for line in lines:
        line = line[np.any(line != np.roll(line, 1, 0), axis=1)]
        sides = np.roll(line, -1, 0) - line
        normals = np.stack([sides[:, 1], -sides[:, 0]], 1) / np.hypot(*sides.T)[:, None]
        corners = normals + np.roll(normals, 1, 0)
        long = np.maximum(np.hypot(*corners.T), 0.5)[:, None]
        found.append(line + turn * far * corners / long)
    return found


def drawn(lines: Sequence[np.ndarray], across: int = 0, down: int = 0) -> Drawn:
    """The sign with soft edges, moved right and down by some of the PLACES in a pixel.

    The lines are in pixels, with 0, 0 as the origin.
    """
    points = np.concatenate(lines)
    left, top = np.floor(points.min(0)).astype(int) - 1
    right, bottom = np.ceil(points.max(0)).astype(int) + 2
    start = np.array([left - across / PLACES, top - down / PLACES])
    fine = filled([(line - start) * FINE for line in lines], (right - left) * FINE, (bottom - top) * FINE)
    ink = fine.reshape(bottom - top, FINE, right - left, FINE).mean((1, 3)).astype(np.float32)
    rows, columns = np.flatnonzero(ink.max(1) > 0.02), np.flatnonzero(ink.max(0) > 0.02)
    ink = ink[rows[0] : rows[-1] + 1, columns[0] : columns[-1] + 1]
    return Drawn(ink, int(left + columns[0]), int(top + rows[0]), float(ink.sum()))


def thinned(some: np.ndarray, most: int) -> np.ndarray:
    """At most so many of these pixels, spread evenly."""
    places = np.flatnonzero(some)
    kept = places[np.unique(np.linspace(0, len(places) - 1, most).astype(int))] if len(places) else places
    found = np.zeros(some.size, bool)
    found[kept] = True
    return found.reshape(some.shape)


@cache
def stored() -> dict[str, dict[str, list[np.ndarray]]]:
    """The outlines by font and name, in staff spaces; those of letters in sizes of the letter."""
    data = json.loads(FILE.read_text(encoding="utf-8"))
    fonts: dict[str, dict[str, list[np.ndarray]]] = {}
    for sign in data["signs"] + data["letters"]:
        fonts.setdefault(sign["font"], {})[sign["name"]] = unpack(sign["outline"])
    return fonts


@cache
def fonts(what: str = "signs") -> tuple[str, ...]:
    """The names of the fonts of signs, or of those of letters, the most usual one first."""
    data = json.loads(FILE.read_text(encoding="utf-8"))
    return tuple(dict.fromkeys(sign["font"] for sign in data[what]))


@cache
def largest_part(font: str, name: str) -> Box:
    """The edges of the largest piece of a sign, in staff spaces: some consist of several."""
    fine = 20
    lines = stored()[font][name]
    low = np.concatenate(lines).min(0)
    wide, high = (int(v) + 2 for v in (np.concatenate(lines).max(0) - low) * fine)
    labels, count = ndimage.label(filled([(line - low) * fine for line in lines], wide, high), AROUND)
    if count < 2:
        return edges(lines)
    rows, columns = ndimage.find_objects(labels)[int(np.argmax(np.bincount(labels.ravel())[1:]))]
    x0, y0, x1, y1 = columns.start / fine, rows.start / fine, columns.stop / fine, rows.stop / fine
    return x0 + low[0], y0 + low[1], x1 + low[0], y1 + low[1]


def edges(lines: Sequence[np.ndarray]) -> Box:
    points = np.concatenate(lines)
    return (*points.min(0).tolist(), *points.max(0).tolist())


class Shapes:
    """The signs of one font for one size of staff. ``space`` is the staff space in pixels.

    Some programs draw a line around every sign, which makes it ``bolder`` by a share of a staff space.
    """

    def __init__(self, font: str, space: float, bolder: float = 0):
        self.font, self.space, self.bolder = font, space, bolder
        spare = {k: v for k, v in stored().get(SPARE, {}).items() if k.startswith("tuplet")}
        self.outlines = {n: moved_out(lines, bolder) for n, lines in {**spare, **stored()[font]}.items()}
        self.boxes = {n: edges(lines) for n, lines in self.outlines.items()}
        self.pictures: dict[tuple[str, float, int, int], Drawn] = {}
        self.marks: dict[tuple[str, float], tuple[np.ndarray, np.ndarray, bool]] = {}

    def __contains__(self, name: str) -> bool:
        return name in self.outlines

    def home(self, name: str) -> str:
        """The font that this sign is from."""
        return self.font if name in stored()[self.font] else SPARE

    def box(self, name: str, x: float, y: float, size: float = 1) -> Box:
        """The edges of a sign that stands here, in pixels."""
        x0, y0, x1, y1 = (v * size * self.space for v in self.boxes[name])
        return x + x0, y + y0, x + x1, y + y1

    def ink(self, name: str, size: float = 1) -> float:
        """How many pixels the sign fills."""
        return self.at(name, 0, 0, size)[0].total

    def at(self, name: str, x: float, y: float, size: float = 1) -> tuple[Drawn, int, int]:
        """The sign with its origin nearly here, and its first column and row on the page."""
        across, down = round(x * PLACES), round(y * PLACES)
        key = name, size, across % PLACES, down % PLACES
        if key not in self.pictures:
            lines = [line * size * self.space for line in self.outlines[name]]
            self.pictures[key] = drawn(lines, *key[2:])
        found = self.pictures[key]
        return found, across // PLACES + found.left, down // PLACES + found.top

    def points(self, name: str, size: float = 1) -> tuple[np.ndarray, np.ndarray, bool]:
        """Some pixels inside the sign and some outside, wherever in a pixel its origin is.

        They are rows and columns from the pixel of the origin. The third says whether it is thin.
        """
        if (name, size) not in self.marks:
            last = 1 - 1 / PLACES
            four = [self.at(name, x, y, size) for x in (0, last) for y in (0, last)]
            left, top = (min(sign[i] for sign in four) - 1 for i in (1, 2))
            high, wide = (max(v) + 3 for v in zip(*(sign[0].ink.shape for sign in four), strict=True))
            alone = np.stack([window(s.ink, left - x, top - y, wide, high) for s, x, y in four])
            corner = np.array([[top], [left]])
            sure = alone.min(0)
            # A thin sign has no pixel that is black in all four.
            least = next((v for v in (0.95, 0.6, 0.35) if (sure > v).sum() > POINTS / 2), 0.2)
            places = [
                np.array(np.nonzero(thinned(some, most))) + corner
                for some, most in ((sure > least, POINTS), (alone.max(0) < 0.02, HOLES))
            ]
            self.marks[name, size] = *places, least < 0.95
        return self.marks[name, size]

    def may_be(self, seen: Seen, name: str, x: np.ndarray, y: np.ndarray, size: float = 1) -> np.ndarray:
        """At which of these places a sign is worth comparing."""
        inside, outside, thin = self.points(name, size)
        rows, columns = seen.dark.shape
        dark = seen.near_dark if thin else seen.dark
        x, y = np.floor(x).astype(int), np.floor(y).astype(int)
        kept = np.arange(len(x))
        for points, picture, least in ((inside, dark, 0.9), (outside, seen.pale, 0.6)):
            count = points.shape[1]
            may_miss = sum((count - n) / count >= least for n in range(1, count + 1)) if count else 0
            missed = np.zeros(len(kept), int)
            # Nearly all places are paper, which a few of the points tell.
            for start in range(0, count, AT_ONCE):
                some = points[:, start : start + AT_ONCE]
                row = np.clip(some[0] + y[kept][:, None], 0, rows - 1)
                column = np.clip(some[1] + x[kept][:, None], 0, columns - 1)
                missed += (~picture[row, column]).sum(1)
                near = missed <= may_miss
                kept, missed = kept[near], missed[near]
        found = np.zeros(len(x), bool)
        found[kept] = True
        return found

    def compare(
        self, ink: np.ndarray, known: np.ndarray, name: str, x: float, y: float, size: float = 1
    ) -> tuple[float, float]:
        """How much of the sign is missing on the page, and how much ink its box has too much.

        Both are shares of the ink of the sign. What is not ``known`` counts for neither.
        """
        sign, left, top = self.at(name, x, y, size)
        high, wide = sign.ink.shape
        there, seen = window(ink, left, top, wide, high), window(known, left, top, wide, high)
        missing, extra = np.maximum(sign.ink - there - SOFT, 0), np.maximum(there - sign.ink - SOFT, 0)
        if seen.all():
            return float(missing.sum()) / sign.total, float(extra.sum()) / sign.total
        total = float((sign.ink * seen).sum())
        if total < SEEN * sign.total:
            return 9.0, 9.0
        return float((missing * seen).sum()) / total, float((extra * seen).sum()) / total

    def fit(
        self,
        ink: np.ndarray,
        known: np.ndarray,
        name: str,
        x: float,
        y: float,
        size: float = 1,
        extra: float = 1,
    ) -> Fit:
        """``extra`` says how much ink beside the sign counts: less where something else may touch it."""
        missing, more = self.compare(ink, known, name, x, y, size)
        return Fit(missing + extra * more, missing, more, x, y)

    def settle(
        self,
        ink: np.ndarray,
        known: np.ndarray,
        name: str,
        x: float,
        y: float,
        size: float = 1,
        extra: float = 1,
        step: float = 0.5,
        worst: float = 1.2,
    ) -> Fit:
        """The best place near here. Programs round the places of the signs, each in its own way.

        It is approached in steps of this many pixels, up to REACH from where it was looked for.
        """
        best = self.fit(ink, known, name, x, y, size, extra)
        reach = max(1.0, REACH * self.space)
        moved = best.error <= worst
        while moved:
            moved = False
            for across, down in ((-step, 0), (step, 0), (0, -step), (0, step)):
                there = best.x + across, best.y + down
                if abs(there[0] - x) <= reach and abs(there[1] - y) <= reach:
                    fit = self.fit(ink, known, name, *there, size, extra)
                    if fit < best:
                        best, moved = fit, True
        return best
