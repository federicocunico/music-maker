"""Slides, hammer-ons and pull-offs: thin sloping lines and arcs between the numbers of a tab.

    read(group)   written on the notes they start from, or on the one a slide leads into

Distances along the tab are in spaces of the staves, and up and down in spaces of its lines.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from .arcs import Joined
from .beats import Beat, Group
from .numbers import Number
from .page import Slanted

# How long a slide is at least, and how much it climbs. A shorter one is squeezed between two numbers.
SHORTEST, FLATTEST, STEEPEST = 0.4, 0.12, 1.3
SQUEEZED, TOUCHING = 0.15, 0.3
# How near it comes to its string, and to the numbers at its ends.
ON_STRING = 0.3
TO_NEXT, FROM_LAST, FROM_FAR = 0.7, 0.75, 2.2
# A line this long leads to the next note, also when it ends well before it or at the end of the system.
GOES_ON = 1.6
# From this length on a slide can be too flat to be told from a level line.
LONG = 5


@dataclass(eq=False)
class Slide:
    stroke: Slanted
    string: int
    rises: bool
    before: Number | None
    after: Number | None
    off: float  # from the number before it to its start, and from its end to the one after
    short: float


def read(group: Group) -> None:
    for slide in slides_of(group):
        group.taken.add(id(slide.stroke))
        give(group, slide)
    for joined in group.joined:
        slurred(group, joined)


# --- slides ------------------------------------------------------------------------


def slides_of(group: Group) -> list[Slide]:
    """The sloping lines that lie on a string of the tab."""
    row = group.tab
    assert row
    unit, space = group.unit, row.space
    found = []
    for stroke in group.page.slanted:
        high = abs(stroke.y1 - stroke.y0)
        line = ((stroke.y0 + stroke.y1) / 2 - row.lines[0]) / space
        string = len(row.lines) - 1 - round(line)
        level = 0 <= string < len(row.lines) and abs(line - round(line)) < ON_STRING
        long = (stroke.x1 - stroke.x0) / unit
        if not (level and long > SQUEEZED and FLATTEST * space < high < STEEPEST * space):
            continue
        if not row.x0 < stroke.x0 < row.x1:
            continue
        numbers = group.on_string(string)
        before = next((n for n in reversed(numbers) if n.x < stroke.x0), None)
        after = next((n for n in numbers if n.x > stroke.x1), None)
        # A chord is as wide as its widest number, and the lines of all its strings begin behind that.
        off = stroke.x0 - max(group.beat_of(before).x1, before.right) if before else float("inf")
        short = after.x0 - stroke.x1 if after else float("inf")
        if long < SHORTEST and not (off < FROM_LAST * unit and short < TOUCHING * unit):
            continue
        rises = stroke.y1 < stroke.y0
        found.append(Slide(stroke, string, rises, before, after, off / unit, short / unit))
    return found + level_slides(group)


def level_slides(group: Group) -> list[Slide]:
    """A very long slide is so flat that it looks like a second, thinner line on its string."""
    row, unit = group.row, group.unit
    found = []
    for string in range(len(row.lines)):
        y, numbers = row.lines[len(row.lines) - 1 - string], group.on_string(string)
        lines = [f for f in group.page.flats if abs(f.y - y) < 0.1 * row.space]
        for before, after in pairwise(numbers):
            between = [f for f in lines if f.x0 > before.x and f.x1 < after.x and f.x1 - f.x0 > LONG * unit]
            thick = max((f.thick for f in between), default=0)
            thin = [f for f in between if f.thick < 0.95 * thick]
            if thin and before.fret != after.fret:
                stroke = Slanted(thin[0].x0, y, thin[0].x1, y, thin[0].thick)
                off, short = (stroke.x0 - before.right) / unit, (after.x0 - stroke.x1) / unit
                found.append(Slide(stroke, string, after.fret > before.fret, before, after, off, short))
    return found


def give(group: Group, slide: Slide) -> None:
    """Say what a slide is, on the note it starts from or on the one it leads into."""
    reaches = slide.short <= TO_NEXT
    starts = slide.off <= FROM_LAST or (slide.off <= FROM_FAR and (not reaches or slide.short <= TOUCHING))
    same = slide.before and slide.after and slide.before.fret == slide.after.fret
    if same:
        # Between two equal frets a slide leaves the one or leads into the other.
        starts, reaches = starts and slide.off <= slide.short, reaches and slide.off > slide.short
    note = slide.before.note if starts and slide.before else None
    if not starts and not reaches:
        note = held_before(group, slide)
        if note is None:
            group.doubts.append((slide.stroke.x0, "There is no note at this slide."))
            return
    if note is None:
        assert slide.after
        slide.after.note["slide_in"] = "below" if slide.rises else "above"
    elif reaches or (
        slide.stroke.x1 - slide.stroke.x0 > GOES_ON * group.unit and not same and leads(group, slide)
    ):
        note["slide"] = "next"
    else:
        note["slide"] = "out_up" if slide.rises else "out_down"


def leads(group: Group, slide: Slide) -> bool:
    """Whether what is played next is on the string of a slide, or stands in the next system."""
    following = next((b for b in group.beats if b.x > slide.stroke.x1), None)
    return following is None or any(n.string == slide.string for n in following.numbers)


def held_before(group: Group, slide: Slide) -> dict | None:
    """The note at a slide that no number touches: one held over, which the tab does not print again."""
    x = slide.stroke.x0
    near = [b for b in group.beats if 0 < x - b.x < FROM_FAR * group.unit]
    if not near or not slide.before:
        return None
    beat = near[-1]
    if any(n.string == slide.string for n in beat.numbers):
        return None
    return group.held_note(beat, slide.string, slide.before.fret)


# --- arcs --------------------------------------------------------------------------


def slurred(group: Group, joined: Joined) -> None:
    """An arc over two frets is a hammer-on or a pull-off, and over a slide it makes that a legato one."""
    first, last = joined.first, joined.last
    group.taken.add(id(joined.arc.curve))
    if last is None or (last.bracket == "(" and not last.small):
        return  # it holds a note over, which the lengths have dealt with
    if first is None:
        if joined.arc.x0 > group.row.x0 + 6 * group.unit:
            group.doubts.append((joined.arc.x0, "There is an arc here that joins no two notes."))
        return
    beats = group.beats[group.beats.index(group.beat_of(first)) : group.beats.index(group.beat_of(last)) + 1]
    pairs = {string: pairs_on(beats, string) for string in range(len(group.row.lines))}
    sliding = [a for own in pairs.values() for a, _ in own if a.note.get("slide") in ("next", "legato")]
    for number in sliding:
        number.note["slide"] = "legato"
    any_joined = bool(sliding)
    for string, own in pairs.items():
        if sliding and string != joined.string:
            continue  # one arc is drawn for a whole chord, and here it is that of the slide
        for a, b in own:
            whole = a in beats[0].numbers and b in beats[-1].numbers
            free = not (a.dead or b.dead or a.fret == b.fret or "slide" in a.note)
            if free and (string == joined.string or whole):
                a.note["legato"] = True
                any_joined = True
    if not any_joined:
        group.doubts.append((joined.arc.x0, "There is an arc here that joins no two notes."))


def pairs_on(beats: Sequence[Beat], string: int) -> list[tuple[Number, Number]]:
    numbers = [n for beat in beats for n in beat.numbers if n.string == string]
    return list(zip(numbers, numbers[1:], strict=False))
