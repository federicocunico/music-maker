"""Heads, stems and beats: what the notes of a staff are made of, and which staff each head is on."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from .lines import Staff
from .page import Block, Flat, Symbol

# Shape and kind of every head. A program may draw a shape in one way for a quarter, a half and a whole.
HEADS = {
    "noteheadBlack": ("round", "black"),
    "noteheadHalf": ("round", "half"),
    "noteheadWhole": ("round", "whole"),
    "noteheadDoubleWhole": ("round", "whole"),
    "noteheadDoubleWholeSquare": ("round", "whole"),
    "noteheadXBlack": ("x", "black"),
    "noteheadXHalf": ("x", "half"),
    "noteheadXWhole": ("x", "whole"),
    "noteheadHalfWithX": ("x", "half"),
    "noteheadWholeWithX": ("x", "whole"),
    "noteheadCircleX": ("circle x", "black"),
    "noteheadCircleXHalf": ("circle x", "half"),
    "noteheadCircleXWhole": ("circle x", "whole"),
    "noteheadDiamondBlack": ("diamond", "black"),
    "noteheadDiamondWhite": ("diamond", "half"),
    "noteheadSlashedBlack1": ("slash", "black"),
    "noteheadSlashedBlack2": ("slash", "black"),
    "noteheadSlashedHalf1": ("slash", "half"),
    "noteheadSlashedHalf2": ("slash", "half"),
    "noteheadCircleSlash": ("circle slash", "black"),
    "noteheadHeavyX": ("heavy x", "black"),
    "noteheadHeavyXHat": ("heavy x hat", "black"),
    "noteheadTriangleUpBlack": ("triangle", "black"),
    "noteheadTriangleUpHalf": ("triangle", "half"),
    "noteheadTriangleUpWhole": ("triangle", "whole"),
    "noteheadTriangleDownBlack": ("triangle down", "black"),
    "noteheadTriangleDownHalf": ("triangle down", "half"),
    "noteheadTriangleDownWhole": ("triangle down", "whole"),
    "noteheadPlusBlack": ("plus", "black"),
    "noteheadPlusHalf": ("plus", "half"),
    "noteheadPlusWhole": ("plus", "whole"),
    "noteheadSquareBlack": ("square", "black"),
    "noteheadSquareWhite": ("square", "half"),
    "noteheadCircledBlack": ("circled", "black"),
    "noteheadCircledHalf": ("circled", "half"),
    "noteheadCircledWhole": ("circled", "whole"),
    "noteheadSlashHorizontalEnds": ("rhythm", "black"),
    "noteheadSlashWhiteHalf": ("rhythm", "half"),
    "noteheadSlashWhiteWhole": ("rhythm", "whole"),
}
# A long slash through the staff: when to play, but not what.
NO_NOTE = "rhythm"
# Shapes that many programs draw the same for a quarter, a half and a whole.
ALIKE = {"x", "circle x", "circle slash", "heavy x", "heavy x hat", "diamond", "slash", NO_NOTE}
DEAD = {"x", "circle x", "heavy x", "heavy x hat", "circle slash"}
RESTS = {
    "restDoubleWhole": 1,
    "restWhole": 1,
    "restHalf": 2,
    "restQuarter": 4,
    "rest8th": 8,
    "rest16th": 16,
    "rest32nd": 32,
    "rest64th": 64,
}
# A head this much smaller than the usual one of its shape is that of a grace note.
SMALL = 0.86


@dataclass(eq=False)
class Stem:
    x: float
    y0: float
    y1: float
    heads: list[Head] = field(default_factory=list)
    up: bool = True
    beams: list[Block] = field(default_factory=list)
    tails: int = 0  # beams or flags at the free end
    strokes: list[Block] = field(default_factory=list)  # short ones across its middle: a tremolo

    @property
    def end(self) -> float:
        """The free end, away from the heads."""
        return self.y0 if self.up else self.y1


@dataclass(eq=False)
class Head:
    x0: float
    x1: float
    y: float
    shape: str
    kind: str  # black, half or whole
    size: float
    staff: Staff
    stem: Stem | None = None
    grace: bool = False
    # What ``pitches`` and ``ties`` find out.
    accidental: int | None = None  # semitones, when one is printed before it
    left: float = float("inf")  # where that accidental begins
    letter: int = 0  # C is a multiple of 7
    pitch: int | None = None
    tie: bool = False
    from_before: bool = False  # the tie comes from the line, or page, before
    bent_from: int | None = None  # the pitch of its string before the bend that leads here
    finger: bool = False  # it only tells where the finger is, under a diamond that sounds

    @property
    def x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def place(self) -> int:
        """One for each line and space, 0 on the last line."""
        return round(2 * (self.staff.bottom - self.y) / self.staff.space)

    @property
    def dead(self) -> bool:
        return self.shape in DEAD


@dataclass(eq=False)
class Beat:
    """What starts at one moment in one voice: heads on a stem, a rest, or a column of a tab."""

    x: float
    x0: float
    x1: float
    value: int
    heads: list[Head] = field(default_factory=list)
    stem: Stem | None = None
    rest: bool = False
    y: float = 0.0  # of a rest
    between: bool = False  # a rest that may be of the staff over or under this one
    grace: bool = False
    dots: int = 0
    tuplet: int = 0
    column: object = None  # of a tab
    # The value is a guess that the length of the bar may change: a quarter that may be a half.
    alike: bool = False
    guessed: bool = False  # it was read as a half, and another beat could be it as well
    headless: bool = False  # a black head without a stem
    before: list[Beat] = field(default_factory=list)  # the grace notes that lead to it
    bar: int = 0
    voice: int = 1  # stems up are the first, stems down the second
    side: int = 0  # the voice, where the stem does not tell it
    start: Fraction = Fraction(0)  # from the start of the bar
    whole_bar: bool = False  # a whole rest alone lasts as long as its bar


def column_of(beat: Beat) -> tuple[float, float]:
    """From where to where the heads of a beat stand that are on the usual side of its stem."""
    usual = [h for h in beat.heads if beat.stem and (h.x < beat.stem.x) == beat.stem.up]
    return min((h.x0 for h in usual), default=beat.x0), max((h.x1 for h in usual), default=beat.x1)


def settle_staff(stem: Stem) -> None:
    """Heads on one stem are on one staff: that of most of them. Only a chord for both hands of a piano has
    heads right on two staves."""
    staves = {id(h.staff): h.staff for h in stem.heads}
    if all(any(h.staff is s and s.away(h.y, h.y) < 0.8 for h in stem.heads) for s in staves.values()):
        return
    staff = Counter(id(h.staff) for h in stem.heads).most_common(1)[0][0]
    owner = next(h.staff for h in stem.heads if id(h.staff) == staff)
    for head in stem.heads:
        head.staff = owner


def stand_together(group: Sequence[Head], head: Head) -> bool:
    """Are heads without a stem, side by side, one chord?"""
    first = group[0]
    near = head.x0 - max(h.x1 for h in group) < 0.3 * head.staff.space
    alike = head.kind == first.kind or "whole" in (head.kind, first.kind)
    return near and (alike or head.shape in ALIKE or first.shape in ALIKE)


def on_stem(stem: Stem, heads: list[Head]) -> Beat:
    """What a stem plays on one staff: ``heads`` are those of its heads that are there."""
    # A cross or a diamond may look the same for every length: the heads beside it tell.
    telling = [h for h in stem.heads if h.shape not in ALIKE] or stem.heads
    white = any(h.kind != "black" for h in telling)
    value = 2 if white and not stem.tails else 4 * 2**stem.tails
    # All heads of a chord touch the stem, so the widest, such as that of a cymbal, is the one whose middle is
    # where the beat stands. A head pushed to the other side of the stem does not count.
    usual = [h for h in heads if (h.x < stem.x) == stem.up] or heads
    return Beat(
        max(usual, key=lambda h: (round(h.x1 - h.x0, 1), -h.y)).x,
        min(h.x0 for h in heads),
        max(h.x1 for h in heads),
        value,
        heads,
        stem,
        grace=all(h.grace for h in heads),
        alike=value == 4 and all(h.shape in ALIKE for h in heads),
    )


def without_stem(heads: list[Head]) -> Beat:
    whole = any(h.kind == "whole" or h.shape in ALIKE for h in heads)
    places = [round(h.x, 1) for h in heads]
    return Beat(
        max(sorted(set(places)), key=places.count),
        min(h.x0 for h in heads),
        max(h.x1 for h in heads),
        1 if whole else 4,
        heads,
        headless=not whole,
    )


# --- the staff of a head -------------------------------------------------------------


class Ledgers:
    """Short level strokes, which lead from a staff to the heads over and under it."""

    def __init__(self, written: Sequence[Staff], flats: Sequence[Flat], space: float):
        self.staves = written
        short = [f for f in flats if f.x1 - f.x0 < 6 * space]
        self.strokes = sorted((f.y, f.x0, f.x1) for f in short)
        self.heights = [y for y, _, _ in self.strokes]

    def owner(self, x: float, y: float) -> Staff | None:
        """The staff a head belongs to: the one it is on, or the one whose ledger lines reach it."""
        staves = [s for s in self.staves if s.x0 - 0.8 * s.space < x < s.x1 + 0.8 * s.space]
        for staff in staves:
            # An unbroken ladder of two lines or more, even if it ends on another staff.
            if staff.away(y, y) + 0.3 >= 2 and self.missing(staff, x, y) == 0 and staff.away(y, y) < 16:
                return staff
        for staff in staves:
            if staff.away(y, y) < 0.8:
                return staff
        over = max((s for s in staves if s.bottom < y), key=lambda s: s.bottom, default=None)
        under = min((s for s in staves if s.top > y), key=lambda s: s.top, default=None)
        near = [s for s in (over, under) if s and s.away(y, y) < 22]
        for allowed in (0, 1):
            reached = [s for s in near if self.reaches(s, x, y, allowed)]
            if reached:
                return min(reached, key=lambda s: s.away(y, y) * s.space)
        return None

    def reaches(self, staff: Staff, x: float, y: float, allowed: int) -> bool:
        lines = self.count(staff, y)
        return lines == 0 or lines - self.missing(staff, x, y) >= max(1, lines - allowed)

    def count(self, staff: Staff, y: float) -> int:
        """How many ledger lines a head at this height has."""
        return int(staff.away(y, y) + 0.3)

    def missing(self, staff: Staff, x: float, y: float) -> int:
        """How many of the ledger lines between a staff and a head are not drawn."""
        space, near = staff.space, 0.2 * staff.space
        edge, step = (staff.top, -space) if y < staff.top else (staff.bottom, space)
        count = 0
        for k in range(1, self.count(staff, y) + 1):
            at = edge + k * step
            strokes = self.strokes[
                bisect_right(self.heights, at - near) : bisect_left(self.heights, at + near)
            ]
            count += not any(x0 - near < x < x1 + near for _, x0, x1 in strokes)
        return count


# --- small signs ---------------------------------------------------------------------


def sizes[Sign: (Head, Symbol)](signs: Iterable[Sign], key: Callable[[Sign], str]) -> dict[int, bool | None]:
    """Which signs are clearly smaller than others of their shape on the page.

    Where all of a shape are equally small beside the rest, the font may draw it so: None, and
    something else must tell.
    """
    signs = list(signs)
    counts: dict[str, Counter] = defaultdict(Counter)
    for sign in signs:
        counts[key(sign)][rounded(sign.size)] += 1
    common = usual_size(max(counts.values(), key=lambda c: c.total(), default=Counter()))
    found: dict[int, bool | None] = {}
    for sign in signs:
        own = usual_size(counts[key(sign)])
        if sign.size < SMALL * own or sign.size < 0.6 * common:
            found[id(sign)] = True
        else:
            found[id(sign)] = False if sign.size >= SMALL * common else None
    return found


def rounded(size: float) -> float:
    return round(4 * size, 1) / 4


def usual_size(counts: Counter) -> float:
    """The largest size that is not rare."""
    most = max(counts.values(), default=0)
    return max((size for size, count in counts.items() if count >= 0.2 * most), default=1.0)
