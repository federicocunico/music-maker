"""The signs over the cross of a hi-hat: a circle when it is open, a plus when it is closed.

Guitar Pro and alphaTab draw an open one with a head of its own, so no sheet of theirs has these signs.
"""

from __future__ import annotations

from collections.abc import Iterator

from .beats import Group
from .numbers import is_ring
from .shapes import box
from .words import words_of

CLOSED, OPEN = (42, 42), (46, 46)
# A circle and a plus go by the names of what else they stand for.
SIGNS = {"guitarOpenPedal": True, "fretboardO": True, "noteheadPlusBlack": False}
# Letters that stand alone, and are not a part of a word.
LETTERS = {"o": True, "O": True, "°": True, "+": False}
# How far such a sign may be over its head and beside it, and how large it is, in spaces.
OVER, BESIDE = 6, 0.8
SMALL, LARGE = 0.4, 1.7

# A place, whether it is a circle, and the sign.
Mark = tuple[float, float, bool, object]


def read(group: Group) -> None:
    """Open the hi-hats that have a circle over them."""
    row, unit = group.staff, group.unit
    if not row or row.staff["kind"] != "drums":
        return
    # Half a space over the first line, where the hi-hat is written.
    hat = row.lines[0] - 0.5 * unit
    for x, y, is_open, sign in marks(group):
        beat = group.nearest(x)
        if not beat or abs(beat.x - x) > BESIDE * unit or not 0.5 * unit < hat - y < OVER * unit:
            continue
        for note in beat.notes:
            if note.get("drum") == CLOSED[0]:
                group.taken.add(id(sign))
                if is_open:
                    note["drum"], note["percussion"] = OPEN


def marks(group: Group) -> Iterator[Mark]:
    for q in group.page.symbols:
        if q.name in SIGNS:
            yield (q.x0 + q.x1) / 2, (q.y0 + q.y1) / 2, SIGNS[q.name], q
    for word in words_of(group.page):
        if word.text in LETTERS:
            yield word.x, word.y, LETTERS[word.text], word
    for curve in group.page.curves:
        x0, y0, x1, y1 = box(curve.points)
        if is_ring(curve) and all(SMALL * group.unit < d < LARGE * group.unit for d in (x1 - x0, y1 - y0)):
            yield (x0 + x1) / 2, (y0 + y1) / 2, True, curve
