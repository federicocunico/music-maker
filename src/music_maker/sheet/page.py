"""What a page of a sheet holds, whoever read it: a PDF with strokes and letters, or a picture.

Places are in points from the top left of the page. The rules measure in staff spaces, never in
points, because every program draws in its own size.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

Point = tuple[float, float]
# Why nothing was read from a picture that shows something else, such as the cover of a book.
NO_STAFF = "There is no staff on this page."


@dataclass(frozen=True)
class Flat:
    """A level stroke: a line of a staff, a ledger line, the top of a bracket."""

    y: float
    x0: float
    x1: float
    thick: float


@dataclass(frozen=True)
class Upright:
    """An upright stroke: a bar line, a stem, the hook of a bracket."""

    x: float
    y0: float
    y1: float
    thick: float


@dataclass(frozen=True)
class Slanted:
    """A straight stroke that is neither level nor upright: a slide, half of a wedge."""

    x0: float
    y0: float
    x1: float
    y1: float
    thick: float


@dataclass(frozen=True)
class Block:
    """A filled shape with straight sides, thicker than a stroke: a beam."""

    points: tuple[Point, ...]


@dataclass(frozen=True)
class Curve:
    """A thin bent stroke or crescent, as the points along it: a tie, a slur, a bend."""

    points: tuple[Point, ...]
    filled: bool


@dataclass(frozen=True)
class Letter:
    """One letter of ordinary text. ``base`` is the line it is written on."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    base: float
    size: float
    font: str
    bold: bool = False
    italic: bool = False
    upright: bool = True


@dataclass(frozen=True)
class Symbol:
    """A sign of music by its name in the SMuFL standard, such as ``noteheadBlack``.

    ``y`` is where the sign stands: the middle of a head, the line that a clef names. ``size`` is
    1 for a sign as large as its staff asks, and less for a grace note.
    """

    name: str
    x0: float
    y0: float
    x1: float
    y1: float
    y: float
    size: float
    likeness: float


@dataclass(frozen=True)
class Unknown:
    """A sign that resembles none of the known ones closely enough, and what it is nearest to."""

    x0: float
    y0: float
    x1: float
    y1: float
    nearest: str | None
    likeness: float


@dataclass
class Page:
    number: int  # from 1
    width: float
    height: float
    flats: list[Flat] = field(default_factory=list)
    uprights: list[Upright] = field(default_factory=list)
    slanted: list[Slanted] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    curves: list[Curve] = field(default_factory=list)
    letters: list[Letter] = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    unknown: list[Unknown] = field(default_factory=list)
    # For the user, and only of a page that is a picture: why nothing was read from it, and what is unsure.
    unread: str = ""
    unsure: list[str] = field(default_factory=list)

    def as_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict) -> Page:
        def points(items: list[dict]) -> list[dict]:
            return [{**i, "points": tuple(tuple(p) for p in i["points"])} for i in items]

        return cls(
            data["number"],
            data["width"],
            data["height"],
            [Flat(**i) for i in data["flats"]],
            [Upright(**i) for i in data["uprights"]],
            [Slanted(**i) for i in data["slanted"]],
            [Block(**i) for i in points(data["blocks"])],
            [Curve(**i) for i in points(data["curves"])],
            [Letter(**i) for i in data["letters"]],
            [Symbol(**i) for i in data["symbols"]],
            [Unknown(**i) for i in data["unknown"]],
            data["unread"],
            data["unsure"],
        )
