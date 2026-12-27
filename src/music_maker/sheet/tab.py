"""Read one row of a tab: what is played at every beat, and how long.

    read_row(row, numbers, joined, state, unit)   its bars, as notes.json has them
    alone(bar, end, full)                         a bar without the staff over it, as score.json needs it

The lengths come from stems, or are guessed where the tab has none. The playing signs are added
later, by ``signs``, to the same notes: each number holds its own.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from . import estimate, rhythm
from .arcs import Joined
from .filling import rests_from
from .heads import Beat
from .lengths import bar_ticks, number, ticks_of
from .notation import notation_of
from .numbers import Number, Style, columns_of
from .reading import BarNotes, Row, Space
from .rhythm import Column, Measured
from .writable import is_without_length

# An arc ends this near to the beat it holds over, in spaces of the staves.
AT_END = 1.6
# With more notes than any row of usual lengths can hold, all get the longest of these that fits.
EQUAL = (4, 8, 16, 32, 64)


@dataclass
class State:
    """What is known of one tab from its other rows."""

    style: Style | None = None  # how it writes its numbers
    stems: bool = False  # does it show lengths?
    rings: bool = False  # does it draw a circle around the numbers of halves and wholes?
    arcs: bool = False  # does it draw the arcs of notes held over?
    last: dict[int, dict] = field(default_factory=dict)  # the note before, on each string


def read_row(
    row: Row, numbers: Sequence[Number], joined: Sequence[Joined], state: State, unit: float
) -> list[BarNotes]:
    """The bars of a row, from its numbers and the arcs that join them. ``unit`` is the space of the staves."""
    columns = columns_of(numbers)
    if state.stems:
        measured = [(bar.beats, bar.doubts) for bar in rhythm.lengths(row, columns, state.rings)]
    else:
        columns += held_places(row, columns, joined, unit)
        notation = notation_of(row.page)
        rests = [b for b in notation.beats(notation.staff_of(row)) if b.rest]
        measured = [(guessed(space, columns, rests), []) for space in row.bars]
    bars = []
    before: list[dict] = list(state.last.values())
    for beats, doubts in measured:
        voice = []
        for beat in beats:
            notes = [] if beat.rest else notes_of(beat, joined, state, before, unit, first=not voice)
            before = notes or before
            state.last |= {n["string"]: n for n in notes}
            voice.append(rhythm.beat_entry(beat, notes))
        bars.append(BarNotes([voice], estimated=not state.stems, doubts=list(doubts)))
    lost_arcs(row, joined, bars, unit)
    return bars


def lost_arcs(row: Row, joined: Sequence[Joined], bars: Sequence[BarNotes], unit: float) -> None:
    """A doubt for each arc that leads to a place where nothing was found."""
    for arc in (j.arc for j in joined if j.last is None and j.arc.x1 < row.x1 - AT_END * unit):
        beats = [beat for bar in bars for voice in bar.voices for beat in voice]
        if not any(abs(beat["x"] - arc.x1) < AT_END * unit for beat in beats):
            index = next((i for i, bar in enumerate(row.bars) if bar.x0 <= arc.x1 < bar.x1), len(bars) - 1)
            bars[index].doubts.append({"reason": "sign", "text": "An arc here leads to no note."})


# --- the notes of a beat -----------------------------------------------------------


def notes_of(
    beat: Measured, joined: Sequence[Joined], state: State, before: Sequence[dict], unit: float, first: bool
) -> list[dict]:
    """The numbers of a beat, and the notes that go on in it without being printed again."""
    numbers: Sequence[Number] = beat.column.things if beat.column else ()
    held = {j.string: j for j in joined if holds(j, beat, numbers, unit)}
    notes = []
    for shown in numbers:
        last = state.last.get(shown.string, {})
        same = last.get("fret") == shown.fret
        if shown.bracket == "(" and (shown.string in held or (first and same and not state.arcs)):
            shown.note["tie"] = True
            if last.get("dead"):  # held over, a dead note gets its fret back
                shown.note |= {"dead": True, "fret": last["fret"]}
        elif shown.bracket == "(":
            shown.note["ghost"] = True
        notes.append(shown.note)
    printed = {n.string for n in numbers}
    for string, arc in held.items():
        source = arc.first.note if arc.first else state.last.get(string)
        if string not in printed and source:
            notes.append(held_over(source))
    if not notes:
        # A stem without numbers and without arcs: the whole chord goes on, unless a staff knows better.
        notes = [{**held_over(note), "implied": True} for note in before]
    return sorted(notes, key=lambda n: n["string"])


def holds(joined: Joined, beat: Measured, numbers: Sequence[Number], unit: float) -> bool:
    """Does this arc hold a note over to this beat?"""
    if joined.last:
        return joined.last.bracket == "(" and any(n is joined.last for n in numbers)
    if joined.first and any(n is joined.first for n in numbers):
        return False
    return abs(joined.arc.x1 - beat.x) < AT_END * unit


def held_over(note: dict) -> dict:
    kept = {k: note[k] for k in ("string", "fret", "dead") if k in note}
    return {**kept, "tie": True}


# --- a tab without stems -------------------------------------------------------------


def held_places(row: Row, columns: Sequence[Column], joined: Sequence[Joined], unit: float) -> list[Column]:
    """Beats that show no number, because an arc that ends there holds the notes over."""
    places: list[Column] = []
    for arc in (j.arc for j in joined if j.last is None):
        taken = any(abs(c.x - arc.x1) < AT_END * unit for c in [*columns, *places] if not c.small)
        if arc.x1 < row.x1 - AT_END * unit and not taken:
            places.append(Column(arc.x1, arc.x1, arc.x1))
    return places


def guessed(space: Space, columns: Iterable[Column], rests: Iterable[Beat] = ()) -> list[Measured]:
    """The beats of a bar with lengths that follow from the distances between them.

    Some programs print the rests of a tab without stems: their length is known.
    """
    full = bar_ticks(space.time)
    mine = sorted((c for c in columns if space.x0 <= c.x < space.x1), key=lambda c: c.x)
    main: list[Column | Beat] = [c for c in mine if not c.small]
    if main:
        main = sorted([*main, *(b for b in rests if space.x0 <= b.x < space.x1)], key=lambda c: c.x)
    else:
        rest = Measured(space.x0, None, True, 1, 0, 0, Fraction(0), full)
        return [grace_note(c, Fraction(0)) for c in mine] + [rest]
    places = [c.x for c in main]
    printed = [(c.value, c.dots, 0) if isinstance(c, Beat) else None for c in main]
    shapes = shapes_of(places, space.x1, full, printed)
    beats, at = [], Fraction(0)
    waiting = [c for c in mine if c.small]
    for column, shape in zip(main, shapes, strict=True):
        while waiting and waiting[0].x < column.x:
            beats.append(grace_note(waiting.pop(0), at))
        ticks = ticks_of(*shape)
        silent = isinstance(column, Beat)
        beats.append(Measured(column.x, None if silent else column, silent, *shape, at, ticks))
        at += ticks
    for rest in rests_from(at, full):
        shape = rest["value"], rest["dots"], rest["tuplet"]
        beats.append(Measured(space.x1, None, True, *shape, at, ticks_of(*shape)))
        at += ticks_of(*shape)
    return beats


def shapes_of(
    places: Sequence[float], end: float, full: Fraction, printed: Sequence[estimate.Shape | None]
) -> list[estimate.Shape]:
    """The lengths that are guessed for the beats at these places. Those printed are kept if they can be."""
    return (
        estimate.guess(places, end, full, printed)
        or estimate.guess(places, end, full)
        or equal(len(places), full)
    )


def grace_note(column: Column, at: Fraction) -> Measured:
    return Measured(column.x, column, False, 8, 0, 0, at, Fraction(0), grace=True)


def equal(count: int, full: Fraction) -> list[tuple[int, int, int]]:
    """One length for all, when the bar has more notes than any row of usual lengths can hold."""
    value = next((v for v in EQUAL if count * ticks_of(v) <= full), EQUAL[-1])
    return [(value, 0, 0)] * count


# --- a tab whose staff is in another track -------------------------------------------


def alone(bar: dict, end: float, full: Fraction) -> list[list[dict]]:
    """The voices of a bar that ends at ``end``, when the staff over the tab does not go with it.

    A sign on a held note that only the staff shows has put a beat without a length on the tab. Where the
    lengths are a guess, they are guessed once more with it.
    """
    voices = [
        [{**beat, "notes": [dict(note) for note in beat["notes"]]} for beat in v] for v in bar["voices"]
    ]
    if not bar.get("estimated"):
        return voices
    return [
        guessed_again(voice, end, full) if any(map(is_without_length, voice)) else voice for voice in voices
    ]


def guessed_again(voice: Sequence[dict], end: float, full: Fraction) -> list[dict]:
    """The beats of a voice with new lengths. Rests that only filled its end are at ``end``, and go."""
    voice = [beat for beat in voice if beat["x"] < end]
    main = [beat for beat in voice if not beat.get("grace")]
    printed = [None if beat["notes"] else (beat["value"], beat["dots"], 0) for beat in main]
    shapes = iter(shapes_of([beat["x"] for beat in main], end, full, printed))
    at = Fraction(0)
    for beat in voice:
        beat["start"] = number(at)
        if not beat.get("grace"):
            beat["value"], beat["dots"], beat["tuplet"] = shape = next(shapes)
            beat["ticks"] = number(ticks_of(*shape))
            at += ticks_of(*shape)
    return voice + rests_from(at, full)
