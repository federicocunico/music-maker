"""What hangs on the stems: note heads on both sides, and flags at the far end.

    add_flags(found, first=True)
    add_heads(found)

A head beside a stem touches it, and often other heads, a beam or a slur, so it is no piece of its own.
But it can only be at a few places: against the stem, on a line or in the middle of a space. At
each of them all heads of the font are tried.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

import numpy as np

from .beams import hide
from .found import Found, Mass
from .free import Sign
from .outlines import Fit
from .pixels import Seen, stretches
from .rows import Rows
from .uprights import Stroke

# A note in front of another is this much smaller.
SMALL = 0.75
# A head may differ by this share of its ink from what is seen, and a small one by less.
WORST, WORST_SMALL, WORST_RARE = 0.27, 0.22, 0.12
CLEAR = 0.1
# A rare head may differ by this much when nothing of it is missing and it takes more ink than any other.
WORST_BEFORE_ALL, NOTHING, MUCH_MORE = 0.2, 0.03, 1.15
# And by this share before its place is settled.
ROUGH = 0.7
# Some programs draw a dead note as a small cross, which has the shape of a double sharp.
SMALL_CROSS = "accidentalDoubleSharp"
# These look as the one without that word, and are for longer notes.
LIKE_ANOTHER = ("CircleXHalf", "CircleXWhole")
# In a small size this one is the usual cross of another font.
HEAVY_CROSS = "noteheadHeavyX"
USUAL = ("noteheadBlack", "noteheadHalf", "noteheadXBlack", SMALL_CROSS)
ROUND = ("noteheadBlack", "noteheadHalf")
# How much ink that is too much counts, as something else may touch the head.
EXTRA = 0.6
# How much ink there must be beside a stem, in square staff spaces, before a head or a flag is tried.
HEAD_INK, FLAG_INK = 0.07, 0.06
# How far heads may stand off their stems, in staff spaces, and how many stems tell what is usual.
OFFS, ENOUGH = tuple(i / 10 for i in range(-3, 6)), 40
# Two heads on one side of a stem are at least this far apart.
APART = 0.84
# A flag is looked for twice: at first only a clear one, and once the heads are known a poorer one.
WORST_FLAG, WORST_FLAG_LATER = 0.25, 0.45
# Where its hooks are counted, from the stem on, and how thick one is there at least, in staff spaces.
BESIDE, HOOK = (0.22, 0.36), 0.15


@dataclass(frozen=True)
class Claim:
    """A head that a stem may have."""

    sign: Sign
    stem: int
    right: bool
    middle: float


def names_of(found: Found, start: str) -> list[str]:
    left_out = ("Parenthesis", "Slash", "noteheadDoubleWhole", "noteheadWhole", *LIKE_ANOTHER)
    return [n for n in found.shapes.outlines if n.startswith(start) and not any(w in n for w in left_out)]


# Heads


def add_heads(found: Found) -> None:
    """Find the heads of all stems. Of two stems that claim one place the better fit has it.

    The clear ones first: in a close chord each head is hard to tell while the next ones are there.
    """
    space = found.space
    kept: list[Claim] = []
    for limit in (CLEAR, 1.0):
        # A letter under a head may look like a stem as well, but the true one is longer.
        claims = HeadFinder(found, limit).claims()
        # The heads of a stem have one size: beside a large one, a small one is a part of a flag or a beam.
        large = {c.stem for c in (*kept, *claims) if c.sign.size == 1 and c.sign.name in ROUND}
        claims = [c for c in claims if c.sign.size == 1 or c.stem not in large or c.sign.name not in ROUND]
        for claim in sorted(claims, key=lambda c: (round(c.sign.error, 2), -found.strokes[c.stem].long)):
            x, y = claim.sign.x, claim.middle
            if not any(abs(x - o.sign.x) < 0.67 * space and abs(y - o.middle) < 0.43 * space for o in kept):
                kept.append(claim)
                found.add(claim.sign)
                found.headed.add(claim.stem)


@dataclass(frozen=True)
class Place:
    """Where a head may be: beside this stem, at this height."""

    stem: int
    right: bool
    edge: float  # the side of the head that is at the stem
    y: float


class HeadFinder:
    def __init__(self, found: Found, limit: float = 1.0):
        self.found, self.shapes, self.space, self.limit = found, found.shapes, found.space, limit
        self.left = found.ink.left
        self.names = [n for n in (*names_of(found, "notehead"), SMALL_CROSS) if limit == 1 or n in USUAL]
        self.known = found.ink.known.copy()
        for stem in found.strokes:
            blot_out(self.known, stem)
        for beam in found.beams:
            hide(self.known, beam)
        self.seen = Seen(self.left, self.known)
        self.places = list(self.find_places())

    def claims(self) -> list[Claim]:
        """The heads that fit, and of those at one side of a stem that overlap the best."""
        off = {right: self.usual_offs(right) for right in (True, False)}
        found: dict[tuple[int, bool], list[Claim]] = defaultdict(list)
        for claim in sorted(self.fitting(self.places, off), key=lambda c: c.sign.error):
            size, others = claim.sign.size, found[claim.stem, claim.right]
            least = [APART * self.space * (o.sign.size + size) / 2 for o in others]
            if all(abs(o.middle - claim.middle) > far for o, far in zip(others, least, strict=True)):
                others.append(claim)
        return [claim for claims in found.values() for claim in claims]

    def find_places(self) -> Iterator[Place]:
        """The heights of the lines and spaces along each stem, where there is ink beside it."""
        space, mass = self.space, Mass(self.left)
        for i, stem in enumerate(self.found.strokes):
            staves = self.found.nearest(stem.x, stem.y0, stem.y1, self.found.staves)[:2]
            for staff in staves:
                far, nearest = (max(s.top - stem.y1, stem.y0 - s.bottom, 0) for s in (staff, staves[0]))
                if far > min(9 * space, nearest + 1.7 * space):
                    break
                for y in self.steps(staff, stem):
                    for right in (True, False):
                        edge = stem.x + stem.thick / 2 * (1 if right else -1)
                        x0, x1 = (edge, edge + 0.9 * space) if right else (edge - 0.9 * space, edge)
                        if mass(x0, y - 0.39 * space, x1, y + 0.39 * space) > HEAD_INK * space**2:
                            yield Place(i, right, edge + stem.thick * (-1 if right else 1), y)

    def steps(self, staff: Rows, stem: Stroke) -> Iterator[float]:
        half = staff.gap / 2
        first = int(np.floor((stem.y0 - 0.75 * self.space - staff.top) / half))
        last = int(np.ceil((stem.y1 + 0.75 * self.space - staff.top) / half))
        return (staff.top + step * half for step in range(first, last + 1))

    def fitting(self, places: Sequence[Place], off: dict[bool, Sequence[float]]) -> Iterator[Claim]:
        """For each place the head that explains most of its ink, if one fits."""
        rough: dict[int, list[tuple[float, str, float, Fit]]] = defaultdict(list)
        for name in self.names:
            # A small rare head is only ever a part of a large one.
            for size in (1.0, SMALL) if name in (*USUAL, HEAVY_CROSS) else (1.0,):
                width = self.shapes.boxes[name][2] * size * self.space
                tries = [
                    (i, p.edge + (o if p.right else -o) * self.space - (0 if p.right else width), p.y)
                    for i, p in enumerate(places)
                    for o in off[p.right]
                ]
                which, x, y = (np.array(v) for v in zip(*tries, strict=True)) if tries else ([],) * 3
                may = self.shapes.may_be(self.seen, name, x, y, size) if tries else []
                for i in np.flatnonzero(may):
                    fit = self.shapes.fit(self.left, self.known, name, x[i], y[i], size, EXTRA)
                    rough[int(which[i])].append((self.explained(name, size, fit), name, size, fit))
        for i, tried in rough.items():
            if sign := self.best(tried):
                yield Claim(sign, places[i].stem, places[i].right, places[i].y)

    def best(self, tried: list[tuple[float, str, float, Fit]]) -> Sign | None:
        """A smaller head would often fit into the right one, so the one that takes most ink is it."""
        best, most, rare = None, 0.0, None
        for _, name, size, fit in sorted(tried, key=lambda t: -t[0])[:5]:
            if fit.error > ROUGH:  # a thin cross fits badly while it is a pixel off
                continue
            fit = self.shapes.settle(self.left, self.known, name, fit.x, fit.y, size, EXTRA)
            gain = self.explained(name, size, fit)
            if fit.error < min(worst_of(name, size), self.limit) and gain > most:
                best, most = Sign(name, fit.x, fit.y, size, fit.error), gain
            elif (
                name not in USUAL
                and fit.missing < NOTHING
                and fit.error < WORST_BEFORE_ALL
                and (not rare or gain > rare[1])
            ):
                rare = Sign(name, fit.x, fit.y, size, fit.error), gain
        # One that is not quite clear is taken where the usual heads are much farther from what is there.
        if best and rare and self.limit == 1 and rare[1] > MUCH_MORE * most:
            best = rare[0]
        if best and best.name == HEAVY_CROSS and best.size == SMALL:
            best = replace(best, name="noteheadXBlack", size=1.0)
        return best

    def explained(self, name: str, size: float, fit: Fit) -> float:
        """How much ink the head takes, less what is missing or too much."""
        return self.shapes.ink(name, size) * (1 - 5 * fit.missing - 0.5 * fit.extra)

    def usual_offs(self, right: bool) -> Sequence[float]:
        """How far the heads of this sheet stand off their stems. In most programs it is nothing."""
        places = [p for p in self.places if p.right == right]
        stems = sorted({p.stem for p in places})
        some = set(stems[:: 1 + len(stems) // ENOUGH])
        tried = [p for p in places if p.stem in some]
        seen: dict[str, Counter] = defaultdict(Counter)  # a program may set half notes another way
        for claim in self.fitting(tried, {True: OFFS, False: OFFS}):
            sign, stem = claim.sign, self.found.strokes[claim.stem]
            if sign.error < (0.2 if sign.name == SMALL_CROSS else 0.15) and sign.size == 1:
                x0, _, x1, _ = self.found.box(sign)
                near = x0 - stem.x if right else stem.x - x1
                seen[sign.name][round((near + stem.thick / 2) / self.space, 1)] += 1
        usual = {off for offs in seen.values() for off, n in offs.items() if n > 0.1 * offs.total()}
        return sorted(usual) or [0.0]


def worst_of(name: str, size: float) -> float:
    """How badly this head may fit. Most heads are black, half or a cross; a rare one must be clear."""
    if name == HEAVY_CROSS and size == SMALL:
        return WORST_BEFORE_ALL
    if name not in USUAL:
        return WORST_RARE
    return WORST if size == 1 else WORST_SMALL


def blot_out(known: np.ndarray, stem: Stroke) -> None:
    """Nobody can see what lies under a stroke."""
    half = stem.thick / 2
    columns = slice(max(0, int(stem.x - half + 0.2)), int(np.ceil(stem.x + half - 0.2)))
    known[max(0, int(stem.y0)) : int(np.ceil(stem.y1)), columns] = 0


# Flags


def add_flags(found: Found, first: bool) -> None:
    finder = FlagFinder(found, first)
    for i, stem in enumerate(found.strokes):
        if i not in found.flagged and (sign := finder.at(stem)):
            found.add(sign)
            found.flagged.add(i)
            # A flag begins where its stem ends, and may go on in its line.
            end = "y0" if sign.name.endswith("Up") else "y1"
            found.strokes[i] = replace(stem, **{end: sign.y})
            x0, y0, x1, y1 = found.box(sign)
            for k, other in enumerate(found.strokes):  # the straight sides of several flags look like one
                if x0 + 0.3 * found.space < other.x < x1 + 1 and y0 - 3 < other.y0 and other.y1 < y1 + 3:
                    found.no_stems.add(k)


class FlagFinder:
    def __init__(self, found: Found, first: bool):
        self.found, self.first, self.shapes, self.space = found, first, found.shapes, found.space
        self.left, self.known = found.ink.left, found.ink.known.copy()
        self.mass = Mass(self.left)
        self.names = [n for n in found.shapes.outlines if n.startswith("flag")]
        for beam in found.beams:
            hide(self.known, beam)

    def at(self, stem: Stroke) -> Sign | None:
        """The flag at the upper or lower end of a stem, whichever fits."""
        worst = WORST_FLAG if self.first else WORST_FLAG_LATER
        signs = [sign for up in (True, False) if (sign := self.at_end(stem, up))]
        best = min(signs, key=lambda s: s.error, default=None)
        if not best or best.error >= worst:
            return None
        return best if best.error < WORST_FLAG else self.counted(best, stem)

    def counted(self, sign: Sign, stem: Stroke) -> Sign:
        """Where a head hides the rest of a flag, its hooks beside the stem tell how many it has."""
        up, space = sign.name.endswith("Up"), self.space
        x = stem.x + stem.thick / 2 + np.array(BESIDE) * space
        start, stop = (stem.y0 - 0.1 * space, stem.y0 + 3 * space) if up else (0, stem.y1 + 0.1 * space)
        start = max(start, stem.y1 - 3 * space) if not up else start
        for head in self.found.named("notehead"):
            x0, y0, x1, y1 = self.found.box(head)
            if x0 < x[1] and x[0] < x1:
                rim = HOOK * space
                start, stop = (start, min(stop, y0 - rim)) if up else (max(start, y1 + rim), stop)
        ink = self.found.ink.clean[max(0, int(start)) : int(stop) + 1, int(x[0]) : int(x[1]) + 1]
        dark = ink.mean(1) > 0.5 if ink.size else np.zeros(1, bool)
        count = sum(b - a > HOOK * space for a, b in stretches(dark))
        name = f"flag{4 * 2**count}th{'Up' if up else 'Down'}"
        if count == 0 or name == sign.name or name not in self.shapes:
            return sign
        return replace(sign, name=name)

    def at_end(self, stem: Stroke, up: bool) -> Sign | None:
        space, end = self.space, stem.y0 if up else stem.y1
        edge = stem.x + stem.thick / 2
        top, bottom = (end - 0.05 * space, end + space) if up else (end - space, end + 0.05 * space)
        if self.mass(edge, top, edge + 0.36 * space, bottom) < FLAG_INK * space**2 or self.beamed(stem, end):
            return None
        rough = []
        for name in (n for n in self.names if n.endswith("Up") == up):
            for size in (1.0, SMALL):
                box = self.shapes.boxes[name]
                for off in (0, 0.13, 0.27, -0.13):
                    y = end - (box[1] * size - off) * space if up else end - (box[3] * size + off) * space
                    fit = self.shapes.fit(
                        self.left, self.known, name, stem.x - stem.thick / 2, y, size, EXTRA
                    )
                    rough.append((fit.error, name, size, fit))
        rough.sort(key=lambda r: r[0])
        best: Sign | None = None
        for _, name, size, fit in rough[:4]:
            fit = self.shapes.settle(self.left, self.known, name, fit.x, fit.y, size, EXTRA)
            error = min(fit.error, 0.1 + fit.missing) if fit.missing < 0.08 else fit.error
            if best is None or error < best.error:
                best = Sign(name, fit.x, fit.y, size, error)
        return best

    def beamed(self, stem: Stroke, end: float) -> bool:
        near = 0.25 * self.space
        return any(
            b.x1 - b.x0 > 1.7 * self.space
            and b.covers(stem.x, near)
            and abs(b.at(stem.x) - end) < b.thick / 2 + near
            for b in self.found.beams
        )


# Tremolos


def add_tremolos(found: Found) -> None:
    """The slanted bars across a stem that say how fast its note is repeated."""
    ink, shapes, space = found.ink, found.shapes, found.space
    mass, known = Mass(ink.left), ink.known.copy()
    for stem in found.strokes:
        blot_out(known, stem)
    names = [f"tremolo{i}" for i in (3, 2, 1) if f"tremolo{i}" in shapes]
    for i in found.headed:
        stem, best = found.strokes[i], None
        for name in names:
            x0, y0, x1, y1 = (v * space for v in shapes.boxes[name])
            for y in np.arange(stem.y0 - y0, stem.y1 - y1, space / 8):
                if any(b.covers(stem.x, 0.2 * space) and abs(b.at(stem.x) - y) < space for b in found.beams):
                    continue
                sides = (stem.x + x0, stem.x - space / 6), (stem.x + space / 6, stem.x + x1)
                if all(mass(a, y + y0, b, y + y1) > 0.25 * shapes.ink(name) for a, b in sides):
                    fit = shapes.settle(ink.left, known, name, stem.x - (x0 + x1) / 2, y, extra=EXTRA)
                    if fit.error < WORST_RARE and (best is None or fit.error < best.error):
                        best = Sign(name, fit.x, fit.y, 1, fit.error)
        if best:
            found.add(best)
