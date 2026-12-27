"""Name a sign of music by its shape, by comparing it with signs of several fonts.

``symbols.json`` holds the signs, drawn by ``scripts/draw_symbols.py``. Names are those of the SMuFL
standard. The code that a PDF gives for a letter is never asked: older fonts use the same codes for
other signs, and many programs store no letter at all. Whole numbers wherever something is compared,
so that every computer gives the same name.
"""

from __future__ import annotations

import base64
import json
import zlib
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from scipy import ndimage

from .shapes import Box

FILE = Path(__file__).with_name("symbols.json")
# A sign is compared as a picture of this many squares each way, whatever its size, and each square
# is looked at in this many places each way.
SIDE, FINE = 28, 4
FULL = 255
# Outlines that differ by less than this share of a staff space are one sign.
STEP = 100

# A sign has a name when it is this much like it, and the next best name is this far behind. The
# second pair is for shapes that nothing else resembles.
SURE = ((0.74, 0.012), (0.68, 0.1))
# What no sign of music is as large or as small as, in staff spaces.
NARROWEST, WIDEST, TALLEST = 0.15, 9.0, 12.0

# Signs with one shape. Where they stand tells them apart, and the rules know the place.
SAME_SHAPE = {
    "noteheadXOrnate": "noteheadXBlack",
    "noteheadDiamondBlackWide": "noteheadDiamondBlack",
    "noteheadDiamondWhiteWide": "noteheadDiamondWhite",
    "noteheadDiamondHalf": "noteheadDiamondWhite",
    "noteheadDiamondWhole": "noteheadDiamondWhite",
    "restHalf": "restWhole",
    "4stringTabClef": "6stringTabClef",
    "repeatDot": "augmentationDot",
    "articStaccatoAbove": "augmentationDot",
    "articStaccatoBelow": "augmentationDot",
    "articTenutoBelow": "articTenutoAbove",
    "articAccentBelow": "articAccentAbove",
    "articStaccatissimoBelow": "articStaccatissimoAbove",
    "articMarcatoBelow": "articMarcatoAbove",
    "fermataBelow": "fermataAbove",
    **{f"tuplet{i}": f"timeSig{i}" for i in range(10)},
    **{f"fingering{i}": f"timeSig{i}" for i in range(6)},
}
# An ornate cross on a stem is a head, and before a head it is a double sharp.
CROSSES = ("noteheadXBlack", "accidentalDoubleSharp")


@dataclass(frozen=True)
class Guess:
    """The sign that an outline is most like, sure or not."""

    name: str
    likeness: float
    lead: float  # how far behind the best of the other names is
    size: float  # 1 when it is as large as this sign is on a staff of this size
    box: Box  # of the sign in the font, in staff spaces: 0, 0 is the place where it stands
    read: bool  # one of the signs that the rules read; the others are there to be told from them
    cross: bool  # a cross that may be a head or a double sharp

    @property
    def sure(self) -> bool:
        return any(self.likeness > likeness and self.lead > lead for likeness, lead in SURE)


def sizes(name: str) -> tuple[float, float]:
    """The smallest and largest a sign can be, against its size in a font. A grace note is small."""
    if name.startswith("notehead"):
        return 0.62, 1.35
    if name.startswith("timeSig"):
        return 0.75, 1.45
    if name.startswith("tuplet"):
        return 0.5, 1.35
    return 0.5, 1.2


def picture(outline: Sequence[np.ndarray], even_odd: bool = False) -> np.ndarray:
    """The filled shape as SIDE x SIDE numbers from 0 to 255, slightly blurred, holes left open."""
    points = np.concatenate(outline)
    low = points.min(0)
    grid = SIDE * FINE
    scale = grid / np.maximum(points.max(0) - low, 1e-6)
    a = np.concatenate([(p - low) * scale for p in outline])
    b = np.concatenate([(np.roll(p, -1, 0) - low) * scale for p in outline])
    # Every side changes, on the rows it crosses, how often the outline goes round what is to its right.
    first, last = (np.ceil(np.clip(q[:, 1], 0, grid) - 0.5).astype(int) for q in (a, b))
    rows = np.abs(last - first)
    side = np.repeat(np.arange(len(a)), rows)
    row = np.arange(rows.sum()) - np.repeat(np.cumsum(rows) - rows, rows) + np.minimum(first, last)[side]
    slope = (b[side, 0] - a[side, 0]) / (b[side, 1] - a[side, 1])
    column = np.ceil(a[side, 0] + (row + 0.5 - a[side, 1]) * slope - 0.5).astype(int)
    turns = np.zeros((grid, grid + 1), np.int32)
    np.add.at(turns, (row, np.clip(column, 0, grid)), np.where(last > first, 1, -1)[side])
    turns = np.cumsum(turns, 1)[:, :-1]
    ink = (turns % 2 if even_odd else turns != 0).reshape(SIDE, FINE, SIDE, FINE).sum((1, 3))
    for _ in range(2):  # once down, once across
        wide = np.pad(ink, ((1, 1), (0, 0)), mode="edge")
        ink = (wide[:-2] + 2 * wide[1:-1] + wide[2:]).T
    return np.minimum(ink * FULL // (16 * FINE**2), FULL).astype(np.uint8)


def has_hole(image: np.ndarray) -> bool:
    """A head with a hole is never a filled one, in any font."""
    dark = image > FULL // 2
    whole = ndimage.binary_fill_holes(dark)
    return bool((whole & ~dark).sum() > 0.04 * max(whole.sum(), 1))


def is_bar(image: np.ndarray) -> bool:
    """A rest or a square head fills its box; an oval head that lies level comes near, but does not."""
    return bool(image.mean() > 0.9 * FULL)


def pack(image: np.ndarray) -> str:
    return base64.b85encode(zlib.compress(image.astype(np.uint8).tobytes(), 9)).decode("ascii")


def unpack(text: str) -> np.ndarray:
    return np.frombuffer(zlib.decompress(base64.b85decode(text)), np.uint8).reshape(SIDE, SIDE)


class Symbols:
    """The known signs. ``without`` leaves out a font, to measure what a new one would give."""

    def __init__(self, without: str | None = None):
        data = json.loads(FILE.read_text(encoding="utf-8"))
        known = [s for s in data["symbols"] if s["font"] != without]
        images = np.array([unpack(s["picture"]) for s in known])
        self.names = [s["name"] for s in known]
        self.groups = np.array([SAME_SHAPE.get(name, name) for name in self.names])
        self.read = [s["read"] for s in known]
        self.boxes = np.array([s["box"] for s in known])
        self.images = images.reshape(len(known), -1).astype(np.int32)
        self.ink = self.images.sum(1)
        self.width = self.boxes[:, 2] - self.boxes[:, 0]
        self.height = self.boxes[:, 3] - self.boxes[:, 1]
        self.smallest, self.largest = np.array(
            [sizes(s["name"]) if s["read"] else (0.4, 1.4) for s in known]
        ).T
        self.open = np.array([has_hole(image) for image in images])
        self.bars = np.array([is_bar(image) for image in images])
        self.round = np.array(
            [name.startswith("notehead") or name == "augmentationDot" for name in self.names]
        )
        self.seen: dict[Hashable, Guess | None] = {}

    def guess(self, outline: Sequence[np.ndarray], space: float, even_odd: bool = False) -> Guess | None:
        """What an outline is most like, on a staff with this much space between its lines.

        None when it is too large or too small for a sign.
        """
        if not outline:
            return None
        low = np.min([p.min(0) for p in outline], 0)
        # From here on only these whole numbers count, so equal signs get one name wherever they are.
        whole = [np.rint((p - low) / space * STEP).astype(np.int32) for p in outline]
        width, height = np.max([p.max(0) for p in whole], 0) / STEP
        if not (NARROWEST < width < WIDEST and NARROWEST < height < TALLEST):
            return None
        key = (even_odd, *((len(p), p.tobytes()) for p in whole))
        if key not in self.seen:
            self.seen[key] = self.compare(picture(whole, even_odd), width, height)
        return self.seen[key]

    def compare(self, image: np.ndarray, width: float, height: float) -> Guess:
        dark = image.ravel().astype(np.int32)
        alike = 1 - np.abs(self.images - dark).sum(1) / (self.ink + dark.sum())
        size = np.sqrt((width / self.width) * (height / self.height))
        stretched = np.abs(np.log((width / self.width) / (height / self.height)))
        score = alike - 0.35 * np.maximum(stretched - 0.06, 0)
        score -= 1.2 * np.maximum(np.log(self.smallest / size), 0)
        score -= 0.6 * np.maximum(np.log(size / self.largest), 0)
        score -= 0.02 * np.abs(np.log(size))
        score -= 0.15 * (self.round & (self.open != has_hole(image)))
        score -= 0.15 * (self.bars != is_bar(image))
        # Two computers may differ in the last digit of a logarithm.
        score = np.round(score, 4)
        best = int(score.argmax())
        group = self.groups[best]
        others = self.groups != group
        cross = False
        if group in CROSSES:
            twin = self.groups == CROSSES[group == CROSSES[0]]
            others &= ~twin
            cross = bool(score[best] - score[twin].max(initial=-9) < 0.06)
        return Guess(
            name=self.names[best],
            likeness=float(score[best]),
            lead=round(float(score[best] - score[others].max(initial=-9)), 4),
            size=round(float(size[best]), 3),
            box=tuple(self.boxes[best].tolist()),
            read=self.read[best],
            cross=cross,
        )


@cache
def symbols(without: str | None = None) -> Symbols:
    """The known signs, read once for each run."""
    return Symbols(without)
