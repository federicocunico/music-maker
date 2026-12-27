"""A page as numbers from 0 for paper to 1 for ink, and what is asked of them everywhere.

A pixel with the number i covers the places from i to i + 1, so its middle is at i + 0.5.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from ..vector import SheetError

# A paler pixel is paper with the traces that a compressed picture leaves around ink.
FAINT = 0.03
# Seen as ink, where a yes or no is needed.
DARK = 0.42
AROUND = np.ones((3, 3), bool)


class Refused(SheetError):
    """This picture cannot be read. The text says why, for whoever added it."""


class NoStaff(Refused):
    """Nothing in it looks like the lines of a staff, at least in the size that was expected."""


@dataclass(frozen=True)
class Piece:
    """Ink that hangs together: its box, and which pixels of the box belong to it."""

    x0: int
    y0: int
    x1: int
    y1: int
    mask: np.ndarray

    @property
    def wide(self) -> int:
        return self.x1 - self.x0

    @property
    def high(self) -> int:
        return self.y1 - self.y0

    @property
    def place(self) -> tuple[slice, slice]:
        return slice(self.y0, self.y1), slice(self.x0, self.x1)


class Seen:
    """Where a sign may be dark and where pale, as far as anything is known."""

    def __init__(self, ink: np.ndarray, known: np.ndarray):
        self.ink, self.known = ink, known
        self.dark, self.pale, self.near_dark = (np.zeros(ink.shape, bool) for _ in range(3))
        self.look_again(0, 0, *ink.shape[::-1])

    def look_again(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """A sign was taken from here."""
        part = tuple(slice(max(0, int(v0) - 3), max(0, int(v1) + 4)) for v0, v1 in ((y0, y1), (x0, x1)))
        hidden = self.known[part] < 0.5
        self.dark[part] = (self.ink[part] > 0.45) | hidden
        self.pale[part] = (self.ink[part] < 0.55) | hidden
        # A thin stroke may be a pixel off from where it is looked for.
        self.near_dark[part] = ndimage.maximum_filter(self.dark[part], 3)


def darkness(pixels: np.ndarray) -> np.ndarray:
    """How dark each pixel is, whatever the paper and the ink are. Colours count as their grey."""
    grey = pixels.astype(np.float32)
    if grey.ndim == 3:
        grey = grey[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)
    paper = float(np.percentile(grey[::3, ::3], 90))
    black = min(float(grey.min()), 0.4 * paper)
    dark = np.clip((paper - grey) / max(paper - black, 1), 0, 1)
    dark[dark < FAINT] = 0
    return dark


def runs(dark: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The unbroken stretches of ink in each column: the column, the first row and the row after the last."""
    edges = np.zeros((dark.shape[1], dark.shape[0] + 2), np.int8)
    edges[:, 1:-1] = dark.T
    turns = np.diff(edges, axis=1)
    column, start = np.nonzero(turns == 1)
    return column, start, np.nonzero(turns == -1)[1]


def painted(shape: tuple[int, int], column: np.ndarray, start: np.ndarray, stop: np.ndarray) -> np.ndarray:
    """The picture that holds only these stretches."""
    turns = np.zeros((shape[0] + 1, shape[1]), np.int32)
    np.add.at(turns, (start, column), 1)
    np.add.at(turns, (stop, column), -1)
    return np.cumsum(turns, 0)[:-1] > 0


def pieces(dark: np.ndarray) -> Iterator[Piece]:
    """Everything that hangs together, corners included."""
    labels, _ = ndimage.label(dark, AROUND)
    for i, (rows, columns) in enumerate(ndimage.find_objects(labels), 1):
        mask = labels[rows, columns] == i
        yield Piece(columns.start, rows.start, columns.stop, rows.stop, mask)


def window(picture: np.ndarray, x: int, y: int, wide: int, high: int, beyond: float = 0) -> np.ndarray:
    """A part of the picture, also over its edge, where everything is ``beyond``."""
    rows, columns = picture.shape
    if x >= 0 and y >= 0 and x + wide <= columns and y + high <= rows:
        return picture[y : y + high, x : x + wide]
    found = np.full((max(high, 0), max(wide, 0)), beyond, picture.dtype)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(columns, x + wide), min(rows, y + high)
    if x1 > x0 and y1 > y0:
        found[y0 - y : y1 - y, x0 - x : x1 - x] = picture[y0:y1, x0:x1]
    return found


def stretches(flags: np.ndarray) -> list[tuple[int, int]]:
    """Where a row of yes and no says yes: from here up to there."""
    turns = np.flatnonzero(np.diff(np.concatenate([[False], flags, [False]])))
    return list(zip(turns[::2].tolist(), turns[1::2].tolist(), strict=True))
