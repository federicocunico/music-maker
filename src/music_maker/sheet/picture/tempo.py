"""What of a tempo was taken for something else.

join_equals_signs(found)    an equals sign that was found as two lines
join_tempo_notes(found)     a note that touches its equals sign, found as a head with a stem
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from itertools import combinations

from .found import Found
from .free import Sign
from .letters import Line, Print
from .straight import Straight
from .uprights import Stroke

# The whole note for a head, with a flag and without.
NAMES = {
    ("noteheadBlack", False): "metNoteQuarterUp",
    ("noteheadBlack", True): "metNote8thUp",
    ("noteheadHalf", False): "metNoteHalfUp",
}
# How far the note may be from the sign, in staff spaces.
BESIDE = 1.6
# The two lines of an equals sign: how long they are, how far apart, and how exactly alike.
LONG, APART, ALIKE = (0.4, 1.6), (0.15, 0.7), 0.15


def join_equals_signs(found: Found) -> None:
    space = found.space
    short = [s for s in found.straight if s.level and LONG[0] * space < s.long < LONG[1] * space]
    for one, other in combinations(sorted(short, key=lambda s: s.y0), 2):
        ends = max(abs(one.x0 - other.x0), abs(one.x1 - other.x1))
        if ends < ALIKE * space and APART[0] * space < other.y0 - one.y0 < APART[1] * space:
            line = next((line for line in found.lines if is_number_after(line, one, other, space)), None)
            if line:
                sign = Print("=", one.x0, one.y0 - one.thick / 2, one.x1, other.y0 + other.thick / 2)
                found.lines[found.lines.index(line)] = replace(line, letters=(sign, *line.letters))
                found.straight = [s for s in found.straight if s is not one and s is not other]


def is_number_after(line: Line, one: Straight, other: Straight, space: float) -> bool:
    first = line.letters[0]
    return (
        first.text.isdigit()
        and 0 < first.x0 - one.x1 < BESIDE * space
        and first.y0 < one.y0 < first.y1 > other.y0
    )


def join_tempo_notes(found: Found) -> None:
    for equals in list(equals_signs(found)):
        for head in [s for s in found.signs if is_before(found, s, equals)]:
            x0, y0, x1, y1 = found.box(head)
            stems = [i for i, s in enumerate(found.strokes) if is_stem_of(s, (x0, y0, x1, y1), found.space)]
            if not stems:
                continue
            stem = found.strokes[stems[0]]
            flags = [
                s
                for s in found.signs
                if s.name.startswith("flag")
                and abs(s.x - stem.x) < 0.3 * found.space
                and abs(s.y - stem.y0) < found.space
            ]
            name = NAMES.get((head.name, bool(flags)))
            if name:
                gone = {id(head), *map(id, flags)}
                found.signs = [s for s in found.signs if id(s) not in gone]
                right = max(x1, stem.x + stem.thick / 2, *(found.box(s)[2] for s in flags), 0)
                found.tempo_notes.append((name, (x0, stem.y0, right, y1)))
                found.no_stems.update(stems)


def equals_signs(found: Found) -> Iterator[Print]:
    return (letter for line in found.lines for letter in line.letters if letter.text in "=≈")


def is_before(found: Found, head: Sign, equals: Print) -> bool:
    if not head.name.startswith("notehead"):
        return False
    x0, y0, x1, y1 = found.box(head)
    middle = (equals.y0 + equals.y1) / 2
    return -0.3 * found.space < equals.x0 - x1 < BESIDE * found.space and y0 - found.space < middle < y1


def is_stem_of(stroke: Stroke, head: tuple[float, float, float, float], space: float) -> bool:
    x0, y0, x1, y1 = head
    return (
        x0 < stroke.x < x1 + 0.3 * space
        and stroke.y0 < y0 - space
        and y0 - 0.3 * space < stroke.y1 < y1 + 0.3 * space
    )
