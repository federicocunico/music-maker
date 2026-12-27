"""Signs of a staff that touch something, looked for at all the places where they may stand.

    search_for(found, CLEFS)
    search_for(found, OTHERS)

A sign of the staff stands on a line or in the middle of a space, and some only on one of them. All
places along the staff are looked at. The sign that explains most ink is taken first, and what it
leaves is compared again.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

import numpy as np

from .found import Found
from .free import Sign
from .outlines import Fit
from .pixels import Seen
from .rows import Rows
from .stems import LIKE_ANOTHER
from .uprights import Stroke

# How far over and under a staff its notes and rests may stand, in line distances.
BEYOND = 6
# How far the figures of a time are from the middle of a tab, in its line distances.
ON_TAB = 0.695
# A clef is within this many staff spaces from the start.
START = 4

# A small sign is found in other things more easily, so it must fit this much better.
STRICTER = 0.5
# How much of a treble clef may be missing: nothing else is like it, and a small one is as bold as a large one.
G_CLEF = 0.16
# The heads of drums that have a line more than this one.
FULLER = {
    "noteheadCircleSlash": ("noteheadCircleX",),
    "noteheadBlack": ("noteheadSlashedBlack1", "noteheadSlashedBlack2"),
}
# The line is so thin that no two fonts have it at the same place. Where there is none, the fit is worse by
# more than twice this.
THIN = 0.06
# The rest with one hook more, and how much of what can be seen of it may be missing.
LONGER = {"rest8th": "rest16th", "rest16th": "rest32nd"}
HIDDEN_REST = 0.12

Places = Callable[[Rows, float], Iterable[float]]


def half_steps(staff: Rows, beyond: float = BEYOND) -> np.ndarray:
    """The heights of all lines and spaces, also over and under the staff."""
    return staff.top + staff.gap / 2 * np.arange(-2 * beyond, 2 * (len(staff.ys) - 1 + beyond) + 1)


def two_halves(staff: Rows, space: float) -> list[float]:
    """Where the figures of a time stand, one over the other. On a tab, whose lines are wider, they may
    be as far apart as on a staff, and signs that are larger than their staff may keep its places."""
    away = [space, ON_TAB * staff.gap] if staff.tab else sorted({space, staff.gap})
    return [staff.middle + side * off for off in away for side in (-1, 1)]


@dataclass(frozen=True)
class Kind:
    """Signs with one start of their name: where they may stand, and how badly they may fit."""

    start: str
    places: Places
    missing: float
    extra: float
    first: bool = False  # only at the start of a staff
    tab: bool = False


def anywhere(staff: Rows, space: float) -> np.ndarray:
    return half_steps(staff)


def on_lines(*lines: int) -> Places:
    return lambda staff, space: [staff.ys[i] for i in lines if i < len(staff.ys)]


def in_middle(staff: Rows, space: float) -> list[float]:
    return [staff.middle]


ACCIDENTALS = ("accidentalSharp", "accidentalFlat", "accidentalNatural", "accidentalDoubleFlat")
# A rest that is a block may be a part of anything black, so it is only found where nothing touches it.
RESTS = ("restQuarter", "rest8th", "rest16th", "rest32nd", "rest64th", "rest128th")

# Heads without a stem. Those of drums are the same as for shorter notes.
WHOLES = ("noteheadWhole", "noteheadHeavyX", "noteheadCircleX", "noteheadCircleSlash")

# Clefs come first: their straight parts look like stems.
CLEFS = (
    Kind("gClef", on_lines(3), G_CLEF, 0.6),
    Kind("fClef", on_lines(1), 0.08, 0.6),
    Kind("cClef", on_lines(1, 2), 0.08, 0.6),
    Kind("unpitched", in_middle, 0.05, 0.3, first=True),
    Kind("6stringTabClef", in_middle, 0.1, 0.6, first=True, tab=True),
    Kind("4stringTabClef", in_middle, 0.1, 0.6, first=True, tab=True),
)
OTHERS = (
    *(Kind(name, anywhere, 0.1, 0.4) for name in RESTS),
    Kind("timeSig", two_halves, 0.12, 0.6),
    Kind("timeSig", two_halves, 0.12, 0.6, tab=True),
    *(Kind(name, anywhere, 0.1, 0.45) for name in WHOLES),
    *(Kind(name, anywhere, 0.08, 0.35) for name in ACCIDENTALS),
    Kind("accidentalDoubleSharp", anywhere, 0.05, 0.15),
    Kind("noteheadBlack", anywhere, 0.1, 0.8),
    Kind("noteheadXBlack", anywhere, 0.1, 0.3),
)


def search_for(found: Found, kinds: Iterable[Kind]) -> None:
    """Add every sign of these kinds that is there."""
    seen = Seen(found.ink.left, found.ink.known)
    for staff in found.ink.staves:
        own = [kind for kind in kinds if kind.tab == staff.tab]
        signs = [sign for kind in own for sign in candidates(found, seen, staff, kind)]
        limits = {kind.start: kind for kind in kinds}
        for _, sign in sorted(signs, key=lambda s: -s[0]):
            kind = next(k for start, k in limits.items() if sign.name.startswith(start))
            fit = fitted(found, sign)
            share = STRICTER if sign.size < 0.85 and sign.name != "gClef" else 1
            if fit.missing < share * kind.missing and fit.extra < share * kind.extra:
                sign = Sign(sign.name, fit.x, fit.y, sign.size, fit.error)
                found.add(sign)
                seen.look_again(*found.box(sign))


def fuller_heads(found: Found) -> None:
    """Some heads of drums have all of another one and a thin line more. Those are compared on the whole ink."""
    if not any(found.named("unpitchedPercussion")):
        return
    ink, known, shapes = found.ink.clean, np.ones_like(found.ink.known), found.shapes
    for i, sign in enumerate(found.signs):
        if sign.name not in FULLER or sign.size < 0.9:
            continue
        own = shapes.settle(ink, known, sign.name, sign.x, sign.y, sign.size)
        for name in (n for n in FULLER[sign.name] if n in shapes):
            a, b = shapes.boxes[sign.name], shapes.boxes[name]
            x = sign.x + ((a[0] + a[2]) - (b[0] + b[2])) / 2 * found.space * sign.size
            other = shapes.settle(ink, known, name, x, sign.y, sign.size)
            if other.error < own.error + THIN:
                own = other
                found.signs[i] = Sign(name, other.x, other.y, sign.size, other.error)


def lengthen_rests(found: Found) -> None:
    """Where the foot of a rest is hidden by the head of another voice, a rest with fewer hooks fits as well.

    So the next one with a hook more is tried on what can be seen of it.
    """
    ink, space = found.ink, found.space
    heads = [found.box(head) for head in found.named("notehead")]
    for i, sign in enumerate(found.signs):
        longer = LONGER.get(sign.name)
        if longer is None or longer not in found.shapes:
            continue
        x0, y0, x1, y1 = found.shapes.box(longer, sign.x, sign.y, sign.size)
        left, top = max(0, int(x0 - space)), max(0, int(y0 - space))
        place = slice(top, int(y1 + space)), slice(left, int(x1 + space))
        over = [h for h in heads if h[0] < x1 and x0 < h[2] and h[1] < y1 and y0 < h[3]]
        if not over:
            continue
        seen, known = ink.clean[place], np.ones(ink.clean[place].shape, bool)
        for line in ink.lines:
            known[max(0, line.first - top) : max(0, line.first + len(line.rows) - top)] = False
        for a, b, c, d in over:
            known[max(0, int(b) - top) : int(d) + 2 - top, max(0, int(a) - left) : int(c) + 2 - left] = False
        tries = (
            found.shapes.settle(seen, known, longer, sign.x - left + dx * space, sign.y - top, sign.size, 0.5)
            for dx in (-0.4, -0.2, 0, 0.2, 0.4)
        )
        fit = min(tries, key=lambda t: t.error)
        if fit.missing < HIDDEN_REST and fit.extra < 0.4:
            found.signs[i] = Sign(longer, fit.x + left, fit.y + top, sign.size, fit.error)


def bars_at_clefs(found: Found) -> None:
    """The bar lines of which a clef leaves only the edge to be seen: where it changes, it may touch them."""
    whole = found.ink.whole
    for sign in found.signs:
        x0, y0, _, y1 = found.box(sign)
        near = found.nearest(x0, y0, y1)
        if near and x0 > near[0].x0 + START * found.space:
            staff, column = near[0], int(x0 + 0.3) - 1
            if (whole[int(staff.top) : int(staff.bottom), column] > 0.5).mean() > 0.95:
                found.bars.append(Stroke(column + 0.5, staff.top, staff.bottom, 1.0))


def candidates(found: Found, seen: Seen, staff: Rows, kind: Kind) -> Iterator[tuple[float, Sign]]:
    """Each sign where it fits, with how much ink it explains."""
    ink, shapes, space = found.ink, found.shapes, found.space
    end = staff.x0 + START * space if kind.first else staff.x1
    ys = np.array([y for y in kind.places(staff, space) if 0 < y < ink.left.shape[0]])
    for name in (n for n in shapes.outlines if n.startswith(kind.start) and not n.endswith(LIKE_ANOTHER)):
        for size in sizes_of(name):
            total = shapes.ink(name, size)
            xs = np.arange(int(staff.x0), int(end))
            across, down = (v.ravel() for v in np.meshgrid(xs, ys))
            may = shapes.may_be(seen, name, across, down, size)
            for x, y in zip(across[may].tolist(), down[may].tolist(), strict=True):
                fit = shapes.fit(ink.left, ink.known, name, x, y, size, 0.5)
                if fit.missing < 0.3 and fit.extra < 1:
                    gain = total * (1 - 3 * fit.missing - 0.3 * fit.extra)
                    if gain > 0:
                        yield gain, Sign(name, x, y, size, fit.error)


def sizes_of(name: str) -> tuple[float, ...]:
    if name == "noteheadBlack":
        return (0.75,)  # where a bend goes: a line begins at it, and it has no stem
    if "Clef" in name and "String" not in name and "unpitched" not in name:
        return (1.0, 0.88, 0.8)  # smaller where the clef changes
    return (1.0, 0.75) if name.startswith("accidental") else (1.0,)


def fitted(found: Found, sign: Sign) -> Fit:
    ink = found.ink
    fit = Fit(sign.error, 0, 0, sign.x, sign.y)
    for step in (1, 0.5, 0.25):
        fit = found.shapes.settle(ink.left, ink.known, sign.name, fit.x, fit.y, sign.size, 0.5, step)
    return fit
