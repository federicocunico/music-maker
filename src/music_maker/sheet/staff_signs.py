"""Playing signs at the heads of a staff: notes in brackets, and where no tab says it, slides and slurs.

    brackets(group)              ghost notes, of drums above all
    beside(group, beat, x, y)    the notes an accent or a dot there is for
    read(group)                  slides, hammer-ons and pull-offs of a staff without a tab

A slur on a staff may also be a phrase. Only the strings tell, so ``stringing`` decides later.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from itertools import pairwise

from . import ties
from .beats import Beat, Group
from .drums import sound_of
from .heads import Head
from .page import Letter, Point, Slanted, Unknown

# A bracket is this much higher than wide, at most this wide, and this near to its head.
TALL, WIDEST, NEAR = 1.5, 0.7, 0.9
# What else a bracket is drawn with: signs of music, or letters.
BRACKETS = ("noteheadParenthesis", "accidentalParens", "(", ")")
# How far from a head a slide begins or ends, and how far beside it an arc.
AT_HEAD, AT_ARC = 1.2, 1.2
# A level slide is no longer than this: the lines of the staff are. A slide may be short and steep.
LONGEST, SHORTEST = 12, 0.7
HARMONIC = "A harmonic is written as an ordinary note where there is no tab."


def heads_of(group: Group) -> list[Head]:
    assert group.staff and group.notation
    staff = group.notation.staff_of(group.staff)
    return [h for h in group.notation.heads if h.staff is staff]


def notes_at(group: Group, head: Head) -> Iterator[tuple[dict, dict]]:
    """The note of a head, with its beat, in notes.json."""
    drum = sound_of(head, group.sounds) if group.staff and group.staff.staff["kind"] == "drums" else None
    for beat in group.beats:
        for entry in beat.entries:
            if abs(entry["x"] - head.x) > 1.3 * group.unit:
                continue
            for note in entry["notes"]:
                same = note["drum"] == drum[0] if drum and "drum" in note else note.get("pitch") == head.pitch
                if same and "string" not in note:
                    yield entry, note


def brackets(group: Group) -> None:
    """Mark the notes whose heads stand in brackets, which are bent strokes, signs or letters."""
    unit, sides = group.unit, []
    for curve in group.page.curves:
        xs, ys = zip(*curve.points, strict=True)
        wide, high = max(xs) - min(xs), max(ys) - min(ys)
        if curve.filled and wide < WIDEST * unit and high > max(TALL * wide, 0.6 * unit):
            sides.append((min(xs), max(xs), min(ys), max(ys), curve))
    for q in (*group.page.symbols, *group.page.unknown, *group.page.letters):
        name = q.text if isinstance(q, Letter) else q.nearest if isinstance(q, Unknown) else q.name
        if name and name.startswith(BRACKETS):
            sides.append((q.x0, q.x1, q.y0, q.y1, q))
    if not sides:
        return
    heads = heads_of(group)
    for head in heads:
        level = [s for s in sides if s[2] - 0.2 * unit < head.y < s[3] + 0.2 * unit]
        # Inside are its accidental, and the head beside it when the two are next to each other.
        inside = [h for h in heads if h.stem and h.stem is head.stem and abs(h.y - head.y) < 0.7 * unit]
        inside.append(head)
        start, stop = min(min(h.x0, h.left) for h in inside), max(h.x1 for h in inside)
        left = [s[4] for s in level if -0.2 * unit < start - s[1] < NEAR * unit]
        right = [s[4] for s in level if -0.2 * unit < s[0] - stop < NEAR * unit]
        group.taken.update(id(sign) for sign in (*left, *right) if left and right)
        if left and right and not head.tie:  # a note held over may be in brackets too
            for _, note in notes_at(group, head):
                note["ghost"] = True


def beside(group: Group, beat: Beat, x: float, y: float) -> list[dict]:
    """The notes that a sign over or under a beat is for. With two voices, it is nearer to its own."""
    voices = [entry for b in group.beats if abs(b.x - x) < 0.8 * group.unit for entry in b.entries]
    written = [entry for entry in voices if any("string" not in n for n in entry["notes"])]
    if len(written) < 2 or not group.staff:
        return beat.notes
    near: list[tuple[float, dict]] = []
    for head in (h for h in heads_of(group) if abs(h.x - x) < 1.3 * group.unit):
        ends = [head.y, *([head.stem.end] if head.stem else [])]
        near += [(min(abs(y - end) for end in ends), entry) for entry, _ in notes_at(group, head)]
    return min(near, key=lambda n: n[0])[1]["notes"] if near else beat.notes


# --- a staff without a tab -----------------------------------------------------------


def read(group: Group) -> None:
    if group.staff and group.staff.staff["kind"] == "staff":
        heads = heads_of(group)
        starts = starts_of(heads, group.unit)
        slides(group, heads, starts)
        slurs(group, heads, starts)
        diamonds(group, heads)


def starts_of(heads: Sequence[Head], unit: float) -> dict[int, float]:
    """Where the chord of each head begins, with all its accidentals, by the id of the head."""
    return {
        id(head): min(min(h.x0, h.left) for h in heads if abs(h.x - head.x) < 1.3 * unit) for head in heads
    }


def slides(group: Group, heads: Sequence[Head], starts: dict[int, float]) -> None:
    """Thin sloping lines from a head to the next, or beside one alone. From C to C sharp it is level."""
    unit = group.unit
    sloping = lines_near(group, heads)
    level = [
        Slanted(f.x0, f.y, f.x1, f.y, f.thick)
        for f in group.page.flats
        if f.x1 - f.x0 < LONGEST * unit and any(abs(f.y - h.y) < 0.3 * unit for h in heads)
    ]
    angles = bends(group, heads, sloping)
    for line in (*sloping, *level):
        ledger = line.y0 == line.y1 and any(line.x0 < h.x < line.x1 for h in heads)
        short = math.hypot(line.x1 - line.x0, line.y1 - line.y0) < SHORTEST * unit
        if short or ledger or id(line) in angles or is_bracket(group, line) or is_slash(heads, line):
            continue
        before = [h for h in heads if -0.2 < (line.x0 - h.x1) / unit < AT_HEAD and abs(line.y0 - h.y) < unit]
        after = [
            h
            for h in heads
            if -0.2 < (starts[id(h)] - line.x1) / unit < AT_HEAD and abs(line.y1 - h.y) < unit and not h.dead
        ]
        rises = line.y1 < line.y0
        if line.y0 == line.y1 and not (before and after):
            continue
        if before:
            head = min(before, key=lambda h: abs(line.y0 - h.y))
            name, value = "slide", "next" if after else "out_up" if rises else "out_down"
        elif after:
            head = min(after, key=lambda h: abs(line.y1 - h.y))
            name, value = "slide_in", "below" if rises else "above"
        else:
            continue
        for _, note in notes_at(group, head):
            note[name] = value


def lines_near(group: Group, heads: Sequence[Head]) -> list[Slanted]:
    """The sloping lines that lie where the heads are, and those of a bend over them."""
    top = min((h.y for h in heads), default=0) - 6 * group.unit
    bottom = max((h.y for h in heads), default=0) + 2 * group.unit
    return [q for q in group.page.slanted if top < min(q.y0, q.y1) < bottom]


def is_bracket(group: Group, line: Slanted) -> bool:
    """Half of the bracket of a tuplet, with its hook."""
    near = 0.15 * group.unit
    return any(
        abs(hook.x - x) < near and min(abs(hook.y0 - y), abs(hook.y1 - y)) < near
        for hook in group.page.uprights
        for x, y in ((line.x0, line.y0), (line.x1, line.y1))
        if hook.y1 - hook.y0 < 1.5 * group.unit
    )


def is_slash(heads: Sequence[Head], line: Slanted) -> bool:
    """The small line through the stem of a grace note."""
    return any(
        h.grace and h.stem and line.x0 < h.stem.x < line.x1 and h.stem.y0 < line.y0 < h.stem.y1 for h in heads
    )


def bends(group: Group, heads: Sequence[Head], lines: Sequence[Slanted]) -> set[int]:
    """The lines of the bends: an angle over a head. How far it goes only a tab tells for certain."""
    found: set[int] = set()
    unit = group.unit
    for first, second in ((a, b) for a in lines for b in lines if abs(a.x1 - b.x0) < 0.1 * unit):
        turns = (first.y1 < first.y0) != (second.y1 < second.y0)
        if not turns or abs(first.y1 - second.y0) > 0.1 * unit:
            continue
        at = [h for h in heads if abs(h.x1 - first.x0) < unit and abs(h.y - first.y0) < 1.5 * unit]
        if at:
            found |= {id(first), id(second)}
            group.doubts.append((at[0].x, "A bend was left out: without a tab its size is not certain."))
    return found


def slurs(group: Group, heads: Sequence[Head], starts: dict[int, float]) -> None:
    """Arcs over different pitches. One over a slide makes that a legato one."""
    row = group.row
    beats = [b for b in group.beats if b.notes]
    near = group.page, row.lines[0], row.lines[-1], row.space
    steep = ties.arcs_of(*near, steep=True)
    for arc in (*ties.arcs_of(*near), *steep):
        firsts, lasts = (at_end(heads, starts, arc, end, group.unit) for end in (arc.left, arc.right))
        if not firsts or not lasts or any(h.tie for h in lasts):
            continue
        if arc in steep and not (any(h.grace for h in firsts) and not any(h.grace for h in lasts)):
            continue  # half of the brackets around a note
        first, last = (min(beats, key=lambda b: abs(b.x - h[0].x)) for h in (firsts, lasts))
        for one, two in pairwise(beats[beats.index(first) : beats.index(last) + 1]):
            join(one.notes, two.notes)


def join(notes: Sequence[dict], targets: Sequence[dict]) -> None:
    """What a slur does to two chords under it."""
    sliding = [n for n in notes if n.get("slide") in ("next", "legato")]
    for note in sliding:
        note["slide"] = "legato"
    for note, target in zip(notes, targets, strict=False):
        dead = note.get("dead") or target.get("dead")
        if not sliding and not dead and note.get("pitch") != target.get("pitch"):
            note["legato"] = True


def at_end(
    heads: Sequence[Head], starts: dict[int, float], arc: ties.Arc, end: Point, unit: float
) -> list[Head]:
    """The heads that an arc may begin or end at: right there, or with their stem's end there."""
    level, reach = arc.level(end, unit), AT_ARC * unit
    return [
        h
        for h in heads
        if min(starts[id(h)], h.x) - reach < end[0] < h.x + reach
        and (
            min(abs(h.y - level), abs(h.y - end[1])) < reach or (h.stem and abs(h.stem.end - end[1]) < reach)
        )
    ]


def diamonds(group: Group, heads: Sequence[Head]) -> None:
    """A diamond is a harmonic. Without a tab nothing says on which string and how."""
    for head in heads:
        if head.shape == "diamond":
            group.doubts.append((head.x, HARMONIC))
