"""Which font the signs of a sheet are in, and how large and bold they are.

    look = look_of(dark, staves)

Every program prints a sheet in one font of signs. Pieces that touch nothing are compared with the signs
of all fonts, each drawn as large as the piece is, which gives a few looks to try. The one with
which most ink is found to be signs is chosen. The size of the signs mostly follows from the
staves, but not where there are only tabs.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cache, lru_cache

import numpy as np

from .free import FreeSigns
from .ink import Ink
from .outlines import Shapes, drawn, fonts, largest_part, moved_out, stored
from .pixels import Piece, pieces, window
from .rows import Rows

# The lines of a tab stand further apart than those of a staff: mostly this much.
TAB = 1.45
# How large signs may be for their staff, and how small for a tab whose staff size nobody knows.
SMALLEST, LARGEST, SMALLEST_TAB = 0.66, 1.3, 0.62
# How much bolder than in the font: a browser may draw a thin line around every sign.
BOLDER = (0.0, 0.04)
# A piece is compared when it is as wide as high as the sign, within this share.
STRETCHED = 0.12
# Sizes that differ by less than this share are one.
SAME_SIZE = 0.05
# So many systems and pieces tell enough, and so many looks are worth trying.
STAVES, PIECES, TRIED = 6, 50, 5
# How much ink must be found to be signs before it tells the look, in square staff spaces.
TOLD = 4.0
# A sign that differs by more than this share of its ink is another one.
WORST = 0.3
# Signs with a shape of their own. A block or a dot is the same in all fonts.
TELLING = ("timeSig", "rest", "accidental", "gClef", "fClef", "cClef", "notehead", "6string", "flag")
BLOCKS = ("restWhole", "restHalf", "restDoubleWhole")


@dataclass(frozen=True)
class Look:
    font: str
    space: float  # the staff space that the signs are made for, in pixels
    bolder: float = 0


@dataclass(frozen=True)
class Match:
    look: Look
    gain: float


def look_of(dark: np.ndarray, staves: Sequence[Rows]) -> Look | None:
    """The look of the signs on a page, or None when too little on it tells."""
    space = space_of(staves)
    ink = Ink(dark, staves, space)
    alone = free_pieces(ink, space)
    found = defaultdict(list)
    for piece in alone:
        for match in matches(ink, piece, space):
            found[match.look.font, match.look.bolder].append(match)
    likely = sorted((usual(same) for same in found.values()), key=lambda m: -m.gain)[:TRIED]
    tried = [sharper(ink, m.look, alone, space) for m in likely]
    best = max(tried, key=lambda m: m.gain, default=None)
    return best.look if best and best.gain > TOLD * space**2 else None


def usual_look(staves: Sequence[Rows]) -> Look:
    return Look(fonts()[0], space_of(staves))


def space_of(staves: Sequence[Rows]) -> float:
    """The space between the lines of a staff, in pixels, also where there are only tabs."""
    five = [s.gap for s in staves if not s.tab]
    return float(np.median(five)) if five else float(np.median([s.gap for s in staves])) / TAB


def sharper(ink: Ink, look: Look, alone: Sequence[Piece], space: float) -> Match:
    """The same look in the size that explains most, looked for in steps of a hundredth or two."""
    size = look.space
    # Signs that are nearly as large as the staff asks are mostly exactly as large.
    sizes = [space] if abs(np.log(size / space)) < 1.4 * SAME_SIZE else [size]
    best = Match(look, -1)
    for step in (0.02, 0.01):
        for size in sizes:
            other = Look(look.font, size, look.bolder)
            best = max(best, Match(other, gain(ink, other, alone)), key=lambda m: m.gain)
        sizes = [best.look.space * (1 - step), best.look.space * (1 + step)]
        if best.look.space == space:
            break
    return best


def gain(ink: Ink, look: Look, alone: Sequence[Piece]) -> float:
    """How much of this ink is explained by signs with this look."""
    shapes = shapes_of(look)
    signs = FreeSigns(ink, shapes, [name for name in shapes.outlines if name.startswith(TELLING)])
    return sum((1 - sign.error / WORST) * piece.mask.sum() for piece in alone if (sign := signs.name(piece)))


def usual(found: Sequence[Match]) -> Match:
    """The size that most of the ink is for, among sizes that are nearly equal, and how much ink that is."""
    sizes, gains = np.array([m.look.space for m in found]), np.array([m.gain for m in found])
    weight = [gains[np.abs(np.log(sizes / size)) < SAME_SIZE].sum() for size in sizes]
    near = np.abs(np.log(sizes / sizes[int(np.argmax(weight))])) < SAME_SIZE
    size = float((sizes[near] * gains[near]).sum() / gains[near].sum())
    return Match(Look(found[0].look.font, size, found[0].look.bolder), float(max(weight)))


def free_pieces(ink: Ink, space: float) -> list[Piece]:
    """What stands on or close to the first staves and may be a whole sign, the largest first."""
    found = []
    for piece in pieces(ink.clean > 0.35):
        x, y = (piece.x0 + piece.x1) / 2, (piece.y0 + piece.y1) / 2
        near = [s for s in ink.staves[:STAVES] if s.spans(x, 0) and s.away(y) < space]
        if near and 0.9 * space < piece.high < 9 * space and 0.4 * space < piece.wide < 6 * space:
            found.append(piece)
            if abs(y - near[0].middle) < 0.4 * space and 2.4 * space < piece.high:
                found += halves(piece)
    return sorted(found, key=lambda p: -int(p.mask.sum()))[:PIECES]


def halves(piece: Piece) -> tuple[Piece, Piece]:
    """The two figures of a time that touch each other."""
    middle = piece.high // 2
    upper = Piece(piece.x0, piece.y0, piece.x1, piece.y0 + middle, piece.mask[:middle])
    return upper, Piece(piece.x0, piece.y0 + middle, piece.x1, piece.y1, piece.mask[middle:])


@cache
def telling(font: str) -> tuple[tuple[str, ...], np.ndarray]:
    """The signs of a font that tell something, and how wide and high their largest pieces are."""
    names = tuple(n for n in stored()[font] if n.startswith(TELLING) and n not in BLOCKS)
    boxes = np.array([largest_part(font, name) for name in names])
    return names, boxes[:, 2:] - boxes[:, :2]


def matches(ink: Ink, piece: Piece, space: float) -> Iterator[Match]:
    """The best sign of each font for a piece, in the size of the piece."""
    alone = ink.clean[piece.place] * piece.mask
    known = ink.known[piece.place]
    total = float(alone.sum())
    smallest = SMALLEST_TAB if all(s.tab for s in ink.staves) else SMALLEST
    for font in fonts():
        names, sizes = telling(font)
        for bolder in BOLDER:
            # The soft edges add about half a pixel all around.
            wide, high = (v - 0.6 - 2 * bolder * space for v in (piece.wide, piece.high))
            size = np.sqrt((wide / sizes[:, 0]) * (high / sizes[:, 1]))
            stretched = np.abs(np.log((wide / sizes[:, 0]) / (high / sizes[:, 1])))
            fits = (stretched < STRETCHED + 1.5 / min(wide, high)) & (size > smallest * space)
            likely = np.flatnonzero(fits & (size < LARGEST * space))
            looks = {i: Look(font, float(size[i]), bolder) for i in likely}
            worst, i = min(((unlike(looks[i], names[i], alone, known), i) for i in likely), default=(9, 0))
            if worst < WORST:
                yield Match(looks[i], total * (1 - worst / WORST))


def unlike(look: Look, name: str, ink: np.ndarray, known: np.ndarray) -> float:
    """How much of the ink differs when the sign is laid over a piece, edge on edge."""
    x0, y0, _, _ = largest_part(look.font, name)
    sign = drawn([line * look.space for line in moved_out(stored()[look.font][name], look.bolder)])
    high, wide = ink.shape
    left, top = (round((v - look.bolder) * look.space - 0.3) for v in (x0, y0))
    own = window(sign.ink, left - sign.left, top - sign.top, wide, high)
    return float((np.abs(own - ink) * known).sum()) / max(float((own * known).sum()), 1e-6)


@lru_cache(maxsize=1)
def shapes_of(look: Look) -> Shapes:
    """The signs in this look. Those of the last one are kept, as the next page has the same."""
    return Shapes(look.font, look.space, look.bolder)
