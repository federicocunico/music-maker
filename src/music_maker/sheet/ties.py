"""Ties: arcs from a head to one of the same place in the next chord."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .heads import Beat, Head
from .page import Curve, Page, Point

# How far a head sits inside the bow: half a space in one program, a fifth in another.
INSIDE = 0.35
# How far from there it may be, and how far when the bow has to pass over a stem.
OFF, OFF_AT_STEM = 0.55, 0.9


@dataclass(frozen=True)
class Arc:
    left: Point
    right: Point
    over: bool  # its middle is higher than its ends
    curve: Curve

    def level(self, end: Point, space: float) -> float:
        """The height of the head at this end."""
        return end[1] + (INSIDE if self.over else -INSIDE) * space


def arcs_of(page: Page, top: float, bottom: float, space: float, steep: bool = False) -> list[Arc]:
    """The arcs of a page that could be ties of this staff. ``steep``: only those that cannot be, and that
    lead from a grace note down to the end of a stem."""
    arcs = []
    for curve in page.curves:
        left, right = min(curve.points), max(curve.points)
        high, low = min(y for _, y in curve.points), max(y for _, y in curve.points)
        near = top - 14 * space < low and high < bottom + 14 * space
        width, height = right[0] - left[0], low - high
        # The brackets around a note are bows that stand upright. A tie may be as narrow, but it is level.
        upright = width < height and abs(left[1] - right[1]) > 0.25 * height
        if near and width >= 0.05 * space and height <= max(6 * space, width / 2) and upright == steep:
            arcs.append(Arc(left, right, low - right[1] <= right[1] - high, curve))
    return arcs


def join(beats: Sequence[Beat], arcs: Sequence[Arc], two: set[int], space: float) -> None:
    """Mark every head that an arc holds over. ``two`` are the bars with two voices."""
    chords = [b for b in beats if b.heads]
    pairs: list[tuple[float, int, Head, bool]] = []
    beside: list[tuple[float, int, Head, Beat]] = []
    for n, arc in enumerate(arcs):
        for i, beat in enumerate(chords):
            # The bow stops before the signs of the note it reaches.
            start = min([beat.x0, *(h.left for h in beat.heads)])
            if not start - 1.6 * space < arc.right[0] < beat.x1:
                continue
            before = chords[:i]
            sources = sources_of(beat, before, arc, two, space)
            first = not any(b.x < beat.x - 1.3 * space for b in before)
            for head in beat.heads:
                away = abs(arc.level(arc.right, space) - head.y)
                at_stem = two and head.stem and head.stem.up == arc.over
                close = away <= (OFF_AT_STEM if at_stem else OFF) * space
                # The bow keeps off a ledger line and a dot. A slur would too, but that begins over its head.
                at_ledger = head.place > 9 if arc.over else head.place < -1
                lifted = at_ledger or any(source.dots for source in sources)
                if away > OFF_AT_STEM * space or arc.right[0] > head.x0 + 0.8 * space:
                    continue
                if any(starts_at(arc, source, head, not close, space) for source in sources):
                    if close or lifted:
                        pairs.append((away, n, head, False))
                    else:
                        beside.append((away, n, head, beat))
                elif first and close:
                    pairs.append((away, n, head, True))
    used: set[int] = set()
    for _, n, head, from_before in sorted(pairs, key=lambda p: p[0]):
        if n not in used and not head.tie:
            used.add(n)
            head.tie, head.from_before = True, from_before
    # One that is too far off is a tie all the same when the rest of the chord has its own.
    for _, n, head, beat in sorted(beside, key=lambda p: p[0]):
        if n not in used and not head.tie and any(h.tie for h in beat.heads):
            used.add(n)
            head.tie = True


def sources_of(beat: Beat, before: Sequence[Beat], arc: Arc, two: set[int], space: float) -> Sequence[Beat]:
    """The chords that a tie to this beat can come from."""
    if two:
        return [b for b in before if arc.left[0] - 3 * space < b.x < arc.left[0] + 0.5 * space]
    last = next((b for b in reversed(before) if beat.grace or not b.grace), None)
    return [last] if last else []


def starts_at(arc: Arc, beat: Beat, held: Head, after: bool, space: float) -> bool:
    """Does this arc begin at a head of this beat that ``held`` goes on? ``after``: only right of it. After
    another clef the same note stands elsewhere, and only the letter tells. Drums have no letters."""
    return any(
        head.letter == held.letter
        and (head.letter or head.place == held.place)
        and abs(arc.level(arc.left, space) - head.y) < 0.8 * space
        and arc.left[0] - (head.x1 if after else head.x0) > (0 if after else -0.8 * space)
        and arc.left[0] < beat.x1 + (1.6 + bool(beat.dots)) * space
        for head in beat.heads
    )
