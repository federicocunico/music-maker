"""Runs of notes that go from one staff of a piano to the other on one beam.

Each staff then shows only a part of the bar, mostly without rests for the other part, so neither can tell
when its notes start. The two are counted together, and each keeps its own.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from .heads import Beat
from .lengths import bar_ticks
from .lines import Staff
from .notation import Notation, bar_at
from .reading import Row, Space
from .rhythm import numbers_of
from .solving import together
from .tuplets import Number
from .voices import Layout, has_two, in_one_voice, split


def across(
    notation: Notation, row: Row, bar: int, beats: Sequence[Beat], numbers: Sequence[Number]
) -> Layout | None:
    """The beats of a bar at the times that they have together with those of the staff beside it. None
    where no beam goes over, or where that does not add up either."""
    others, staff = beats_across(notation, row, bar, beats)
    if not others:
        return None
    theirs = [n for n in numbers_of(notation).of(staff) if bar_at(row, n.x) == bar]
    middle = (row.lines[0] + row.lines[-1]) / 2
    return lay_out_across(beats, others, [*numbers, *theirs], row.bars[bar], middle, row.space)


def beats_across(
    notation: Notation, row: Row, bar: int, beats: Sequence[Beat]
) -> tuple[list[Beat], Staff | None]:
    """The staff that shares a beam with this one in this bar, if any, and its beats."""
    here = notation.staff_of(row)
    shared = {id(block) for b in beats if b.stem for block in b.stem.beams}
    for staff in notation.written:
        if staff is here or not shared:
            continue
        others = [b for b in notation.beats(staff) if not b.grace and bar_at(row, b.x) == bar]
        if any(id(block) in shared for b in others if b.stem for block in b.stem.beams):
            return others, staff
    return [], None


def lay_out_across(
    beats: Sequence[Beat],
    others: Sequence[Beat],
    numbers: Sequence[Number],
    bar: Space,
    middle: float,
    space: float,
) -> Layout | None:
    """The beats of one staff at the times that both staves together give, or None when that does not fit."""
    full = bar_ticks(bar.time)
    own = [replace(b, side=0) for b in beats]
    # A silence of both hands is printed on each staff, and counts once.
    more = [b for b in others if not (b.rest and any(o.rest and together(o, b, space) for o in own))]
    both = sorted([*own, *(replace(b) for b in more)], key=lambda b: b.x)
    # The stems of such a run go up on one staff and down on the other, to the beam between them.
    run = in_run(both)
    if not has_two(both, space):
        layout = in_one_voice(both, numbers, full, bar.x1, space)
    else:
        for beat in both:
            beat.side = 1 if id(beat) in run else 2
        layout = split(both, numbers, full, bar.x1, middle, space, True)
    if layout.problem in ("full", "short"):
        return None
    for beat, placed in zip(beats, own, strict=True):
        beat.voice = placed.voice
    mine = {id(b) for b in own}
    kept = [[b for b in voice if id(b) in mine] for voice in layout.voices]
    return Layout([voice for voice in kept if voice], margin=layout.margin)


def in_run(beats: Sequence[Beat]) -> set[int]:
    """The beats whose beams reach stems that go both ways, or that share such a beam."""
    ways: dict[int, set[bool]] = {}
    for beat in (b for b in beats if b.stem):
        for block in beat.stem.beams:
            ways.setdefault(id(block), set()).add(beat.stem.up)
    crossing = {block for block, up in ways.items() if len(up) == 2}
    return {id(b) for b in beats if b.stem and any(id(block) in crossing for block in b.stem.beams)}
