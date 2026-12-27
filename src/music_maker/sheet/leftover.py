"""What is printed in a system and was used by no rule: nothing of it may vanish without a word.

    not_used(groups, found)      adds a doubt to the groups for each sign that is left

Every rule notes the signs that it has given to something: heads and flags on their stems, rests, dots, keys
and accidentals in ``Notation.used``, playing signs in ``Group.taken``. What is left here is either one of the
few signs that change neither notes, nor lengths, nor sound, or a sign that was misread or has no rule.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from .beats import Group
from .figures import FIGURES, Number
from .notation import Notation, bar_at
from .numbers import is_around
from .octaves import labels_of
from .page import Point, Symbol, Unknown
from .reading import Row
from .rhythm import numbers_of
from .staff_signs import BRACKETS

# Signs that a tab can do without.
HARMLESS = (
    "dynamic",  # not read, as the proposal says
    "fingering",
    "guitarString",
    "keyboardPedal",
    "breathMark",
    "brace",
    "bracket",
    "arrowhead",  # the ends of bends and strokes, which have their own rules
    "metNote",
    "graceNoteSlash",  # a grace note is one without it too
    "6stringTabClef",
    "unpitchedPercussionClef",
)
# Signs that say where to go on, or that a note is held longer than written.
NO_PLACE = {
    "segno": "segno",
    "coda": "coda",
    "dalSegno": "D.S.",
    "daCapo": "D.C.",
    "fermata": "fermata",
    "caesura": "caesura",
}
NOT_USED = "There is a sign here that was not understood."
NOT_KNOWN = "There is a sign here that is not known."
NO_NUMBER = "There is a number on the lines here that was not understood."
IN_SILENCE = "Something is drawn in this bar, but no note was read in it."
# A stroke in a bar without notes that is longer than this, in spaces, may be a stem.
SHORT = 1.5
# How far over or under its staff a sign can be.
OVER = 9
# How far from the edge of its bar the dots of a repeat are.
AT_EDGE = 2.5
# A figure this high, in spaces, is no fingering.
HIGH = 1.3


def not_used(groups: Sequence[Group], found: dict[str, list]) -> None:
    """Add a doubt for each sign near the systems of a page that no rule has used."""
    notation = groups[0].notation
    assert notation
    numbers = numbers_of(notation).all
    used = notation.used | {i for group in groups for i in group.taken}
    for group in groups:
        used |= {i for row in group.rows for label in labels_of(row) for i in label.signs}
        used |= {i for number in of_tuplets(numbers, group, found) for i in number.signs}
        used |= {id(sign) for sign in group.page.symbols if is_number(sign, group) or is_repeat(sign, group)}
        used |= set(of_tempo(group))
        used |= set(reminders(group))
        group.doubts += [(x, IN_SILENCE) for x in in_silence(group, found)]
        group.doubts += [(x, NO_NUMBER) for x in no_numbers(group)]
    for sign in groups[0].page.unknown:
        if id(sign) not in used and (group := nearest(groups, sign)) and not is_ring(sign, group):
            group.doubts.append((middle(sign)[0], NOT_KNOWN))
    for sign in groups[0].page.symbols:
        if id(sign) in used or sign.name.startswith(HARMLESS) or in_chord_picture(sign, groups[0]):
            continue
        if is_covered(sign, notation):
            continue
        group = nearest(groups, sign)
        # The signs of a rest of many bars, which has been counted, are in no bar of a row.
        if not group or bar_at(group.row, middle(sign)[0]) < 0 or is_finger(sign, group):
            continue
        if group.row.staff["kind"] == "drums" and sign.name.startswith(("accidental", "gClef")):
            continue  # the key of the song, and the clef of other staves, which say nothing about drums
        place = next((said for name, said in NO_PLACE.items() if sign.name.startswith(name)), None)
        text = f"The tab has no place for this sign: {place}." if place else NOT_USED
        group.doubts.append((middle(sign)[0], text))


def is_covered(sign: Symbol, notation: Notation) -> bool:
    """Is this a dot that a head hides, so that nobody can see it?"""
    x, y = middle(sign)
    return sign.name == "augmentationDot" and any(
        h.kind == "black" and h.x0 < x < h.x1 and abs(h.y - y) < 0.4 * notation.space for h in notation.heads
    )


def in_chord_picture(sign: Symbol, group: Group) -> bool:
    """Is this a finger on a string, in the small picture of a chord over a staff?"""
    x, near = middle(sign)[0], 0.2 * group.unit
    return sign.name == "augmentationDot" and any(
        u.y0 < sign.y0 and sign.y1 < u.y1 and abs(u.x - x) < near for u in group.page.uprights
    )


def reminders(group: Group) -> Iterator[int]:
    """The brackets around an accidental, which say that it is there only to be sure."""
    accidentals = [
        q for q in group.page.symbols if q.name.startswith("accidental") and "Parens" not in q.name
    ]
    for sign in (*group.page.symbols, *group.page.unknown):
        name = (sign.nearest if isinstance(sign, Unknown) else sign.name) or ""
        x, y = middle(sign)
        if name.startswith(BRACKETS) and any(
            q.y0 < y < q.y1 and min(abs(q.x0 - x), abs(q.x1 - x)) < group.unit for q in accidentals
        ):
            yield id(sign)


def in_silence(group: Group, found: dict[str, list]) -> Iterator[float]:
    """Where the bars are in which something is drawn although not even a rest was read."""
    page, unit = group.page, group.unit
    for row in group.rows:
        top, bottom = row.lines[0], row.lines[-1]
        for bar in row.bars:
            if any("x" in beat for voice in found[row.staff["id"]][bar.index]["voices"] for beat in voice):
                continue
            left, right = bar.x0 + unit, bar.x1 - unit
            strokes = [(u.x, u.y0, u.y1) for u in page.uprights if u.y1 - u.y0 > SHORT * unit]
            shapes = [(xs[0], ys[0], ys[1]) for block in page.blocks for xs, ys in [sides(block.points)]]
            figures = [
                (q.x0, q.y0, q.y1) for q in page.letters if q.text.isdigit() and row.staff["kind"] == "tab"
            ]
            if any(
                left < x < right and min(y1, bottom) - max(y0, top) > 0.4 * (y1 - y0)
                for x, y0, y1 in (*strokes, *shapes, *figures)
            ):
                yield (bar.x0 + bar.x1) / 2


def no_numbers(group: Group) -> Iterator[float]:
    """Where figures stand on the lines of a tab that are neither its numbers nor a time signature."""
    tab, unit = group.tab, group.unit
    if not tab:
        return
    figures = [
        q
        for q in group.page.letters
        if q.text.isdigit()
        and tab.x0 < q.x0 < tab.x1
        and tab.lines[0] - 0.3 * tab.space < (q.y0 + q.y1) / 2 < tab.lines[-1] + 0.3 * tab.space
    ]
    for q in figures:
        x, y = (q.x0 + q.x1) / 2, (q.y0 + q.y1) / 2
        known = any(n.x0 - 0.1 < x < n.right + 0.1 and abs(n.y - y) < 0.7 * tab.space for n in group.numbers)
        # One figure right over the other, both larger than a fret.
        time = any(abs(o.x0 - q.x0) < unit and 0.6 < abs(o.y0 - q.y0) / (q.y1 - q.y0) < 1.3 for o in figures)
        if not known and not time:
            yield x


def sides(points: Sequence[Point]) -> tuple[tuple[float, float], tuple[float, float]]:
    xs, ys = zip(*points, strict=True)
    return (min(xs), max(xs)), (min(ys), max(ys))


def middle(sign: Symbol | Unknown) -> tuple[float, float]:
    return (sign.x0 + sign.x1) / 2, (sign.y0 + sign.y1) / 2


def nearest(groups: Sequence[Group], sign: Symbol | Unknown) -> Group | None:
    """The track that a sign stands at, unless it is far from all."""
    x, y = middle(sign)
    assert groups[0].notation
    if groups[0].notation.on_single_line(x, y):
        return None
    near = [
        (away(row, y), i)
        for i, group in enumerate(groups)
        for row in group.rows
        if row.x0 < x < row.x1 and away(row, y) < OVER * group.unit
    ]
    return groups[min(near)[1]] if near else None


def away(row: Row, y: float) -> float:
    return max(row.lines[0] - y, y - row.lines[-1], 0.0)


def of_tuplets(numbers: Sequence[Number], group: Group, found: dict[str, list]) -> Iterator[Number]:
    """The numbers of tuplets whose notes have become one."""
    for row in group.rows:
        for number in numbers:
            bar = bar_at(row, number.x)
            left, right = number.reach(row.space)
            entries = found[row.staff["id"]][row.bars[bar].index]["voices"] if bar >= 0 else ()
            if any(
                beat["tuplet"] == number.count and left - 6 * row.space < beat["x"] < right + 6 * row.space
                for voice in entries
                for beat in voice
                if "x" in beat
            ):
                yield number


def of_tempo(group: Group) -> Iterator[int]:
    """The note, and its dot, that stand before the sign = of a tempo."""
    equals = [q for q in group.page.letters if q.text in "=≈"]
    for sign in group.page.symbols:
        x, y = middle(sign)
        if any(0 < q.x0 - x < 4 * group.unit and abs((q.y0 + q.y1) / 2 - y) < 2 * group.unit for q in equals):
            yield id(sign)


def is_number(sign: Symbol, group: Group) -> bool:
    """Has this figure or cross on a tab become a number?"""
    x, y = middle(sign)
    return (
        is_ring(sign, group)
        or group.tab is not None
        and any(n.x0 - 0.1 < x < n.x1 + 0.1 and abs(n.y - y) < 0.5 * group.tab.space for n in group.numbers)
    )


def is_ring(sign: Symbol | Unknown, group: Group) -> bool:
    """Is this a circle around a number of a tab?"""
    return any(n.ring and is_around((sign.x0, sign.y0, sign.x1, sign.y1), n) for n in group.numbers)


def is_repeat(sign: Symbol, group: Group) -> bool:
    """Is this one of the two dots beside a bar line that repeat? On a tab they are as large as heads."""
    x, y = middle(sign)
    if sign.name not in ("augmentationDot", "repeatDots", "noteheadBlack"):
        return False
    for row in group.rows:
        edge = min((abs(x - at) for bar in row.bars for at in (bar.x0, bar.x1)), default=2 * group.unit)
        if not row.lines[0] < y < row.lines[-1] or edge > AT_EDGE * group.unit:
            continue
        if sign.name == "repeatDots":
            return True
        mirrored = row.lines[0] + row.lines[-1] - y
        others = [middle(q) for q in group.page.symbols if q.name == sign.name and q is not sign]
        near = 0.6 * group.unit
        if any(abs(a - x) < 0.2 * group.unit and abs(b - mirrored) < near for a, b in others):
            return True
    return False


def is_finger(sign: Symbol, group: Group) -> bool:
    """Is this the number of a finger, or that of a string? It is small and stands at a note of a staff."""
    return (
        group.staff is not None
        and sign.name in FIGURES
        and sign.y1 - sign.y0 < HIGH * group.unit
        and FIGURES[sign.name] <= 5
    )
