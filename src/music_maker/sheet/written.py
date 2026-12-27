"""Read the notes of a staff, one system after the other: lengths, voices, ties, pitches and drums.

    state = State()                    for each staff, kept through the whole sheet
    bars = read_row(row, state)        one BarNotes for each bar of the row

``notation`` sorts a page, ``tuplets`` shares out the numbers, ``voices`` splits a bar in two,
``lengths`` counts, ``ties`` and ``pitches`` follow the heads.

A voice may have holes: where it is silent and no rest is printed, the next beat starts later than the
one before it ends.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction

from . import ties, voices
from .angles import bent
from .between import with_rests_between
from .crossing import across
from .drums import SOUNDS, UNSURE, Sounds, sound_of
from .heads import NO_NOTE, Beat, Head
from .lengths import bar_ticks, guesses, number, quarters, total
from .notation import bar_at, notation_of
from .pitches import Pitches, heads_that_sound
from .reading import BarNotes, Row
from .rhythm import beat_entry, measured, numbers_of
from .voices import Layout

# Another reading of a bar that costs so little more is as good as the one that was taken.
CLOSE = 0.2
HIGH_CROSS = "A cross this high is another cymbal in each program: it was taken for a second crash."
PARTLY_HELD = "Only some notes of this chord are held over from the one before, which has the others too."
ONLY_RHYTHM = "Only the rhythm is printed here and not the notes, so rests stand for them."


@dataclass
class State:
    """What goes on from one system to the next of the same staff."""

    pitches: Pitches = field(default_factory=Pitches)
    two_voices: bool = False  # somewhere before
    before: list[dict] = field(default_factory=list)  # the notes of the last beat, whichever its voice
    sounds: Sounds = field(default_factory=lambda: SOUNDS)  # what the heads of a drum staff stand for


def read_row(row: Row, state: State) -> list[BarNotes]:
    """The bars of a staff, of notes or of drums, in one system."""
    notation = notation_of(row.page)
    beats = beats_of(row, notation.beats(notation.staff_of(row)))
    drums = row.staff["kind"] == "drums"
    each = [[b for b in beats if b.bar == i] for i in range(len(row.bars))]
    two = {i for i, here in enumerate(each) if voices.in_two(here, row.bars[i], row.space)}
    state.two_voices |= bool(two)
    numbers = numbers_of(notation).of(notation.staff_of(row))
    layouts = []
    for i, here in enumerate(each):
        own = [n for n in numbers if bar_at(row, n.x) == i]
        here = each[i] = with_rests_between(notation, row, i, here, state.two_voices)
        lead_on(here)
        middle = (row.lines[0] + row.lines[-1]) / 2
        layout = voices.lay_out(here, own, row.bars[i], middle, row.space, state.two_voices)
        if layout.problem and not drums:
            layout = across(notation, row, i, [b for b in here if not b.grace], own) or layout
        layouts.append(layout)
    beats = [b for here in each for b in here]
    two = {i for i, layout in enumerate(layouts) if len(layout.voices) > 1}
    shown = [] if drums else beats_of(row, notation.shown(notation.staff_of(row)))
    if not drums:
        state.pitches.read(notation, row, sorted([*beats, *shown], key=lambda b: b.x))
    ties.join(beats, ties.arcs_of(row.page, row.lines[0], row.lines[-1], row.space), two, row.space)
    if not drums:
        heads = [head for beat in (*beats, *shown) for head in beat.heads]
        bent(heads, notation.angles, row.space)
        state.pitches.hold(beats, two)
    bars = []
    for i, (layout, bar) in enumerate(zip(layouts, row.bars, strict=True)):
        bars.append(written_bar(layout, bar_ticks(bar.time), state.sounds if drums else None))
        bars[-1].doubts += unclear(layout, each[i]) + [d for voice in layout.voices for d in guesses(voice)]
        for line in state.pitches.lines:
            if not drums and not line.found and bar_at(row, line.x0) == i:
                text = "This octave sign has no line, so it was taken to the end of the bar."
                bars[-1].doubts.append({"reason": "sign", "text": text})
        bars[-1].doubts += partly_held(bars[-1].voices, state)
    return bars


def beats_of(row: Row, printed: Sequence[Beat]) -> list[Beat]:
    """The beats of a row with the bar each is in. They are copies: the page keeps its own unchanged."""
    beats = []
    for beat in printed:
        if (bar := bar_at(row, beat.x)) < 0:
            continue
        for head in beat.heads:
            head.tie = head.from_before = head.finger = False
            head.accidental, head.left, head.pitch, head.bent_from = None, float("inf"), None, None
        beats.append(replace(beat, bar=bar, before=[]))
    return beats


def lead_on(beats: Sequence[Beat]) -> None:
    """Give the grace notes of a bar to the beats that they lead to."""
    counted = [b for b in beats if not b.grace]
    for grace in (b for b in beats if b.grace):
        if beat := leads_to(grace, counted):
            beat.before.append(grace)


# --- what is written -----------------------------------------------------------------


def written_bar(layout: Layout, full: Fraction, drums: Sounds | None) -> BarNotes:
    """One bar as notes.json has it, with what is doubtful in it."""
    bar = BarNotes()
    for voice in layout.voices:
        own = with_graces(voice)
        bar.voices.append(
            [
                beat_entry(
                    measured(b, full), [note(h, drums) for h in heads_that_sound(b) if h.shape != NO_NOTE]
                )
                for b in own
            ]
        )
        lasts = total(voice, full)
        if layout.problem in ("full", "short") and lasts != full:
            text = f"The notes last {quarters(lasts)} instead of {quarters(full)}."
            bar.doubts.append({"reason": "length", "text": text})
    if drums is not SOUNDS and any(
        n.get("drum") in UNSURE for v in bar.voices for b in v for n in b["notes"]
    ):
        bar.doubts.append({"reason": "drum", "text": HIGH_CROSS})
    if not layout.problem and layout.margin < CLOSE:
        text = "The notes of this bar fit in two ways that are nearly as good: when they start is a guess."
        bar.doubts.append({"reason": "length", "text": text})
    return bar


def unclear(layout: Layout, beats: Sequence[Beat]) -> list[dict]:
    """What was drawn in a bar but not understood."""
    doubts = [
        {"reason": "sign", "text": "A note has no stem: its length is a guess.", "start": number(beat.start)}
        for voice in layout.voices
        for beat in voice
        if beat.headless
    ]
    if any(h.shape == NO_NOTE for b in beats for h in b.heads):
        doubts.append({"reason": "sign", "text": ONLY_RHYTHM})
    led = {id(grace) for beat in beats for grace in beat.before}
    if any(b.grace and id(b) not in led for b in beats):
        doubts.append({"reason": "sign", "text": "A grace note leads to no note, so it was left out."})
    return doubts


def partly_held(voices: Sequence[Sequence[dict]], state: State) -> list[dict]:
    """Chords of which some notes are held over and others, which were in the chord before too, are not.

    A program that finds no room for every bow of a chord leaves some out.
    """
    doubts, last = [], []
    for voice in voices:
        before = state.before
        for beat in voice:
            again = {(n.get("pitch"), n.get("drum")) for n in before}
            free = [n for n in beat["notes"] if not n["tie"] and (n.get("pitch"), n.get("drum")) in again]
            if free and any(n["tie"] for n in beat["notes"]):
                doubts.append({"reason": "sign", "text": PARTLY_HELD, "start": beat["start"]})
            before = beat["notes"]
        last += before
    state.before = last
    return doubts


def with_graces(voice: Sequence[Beat]) -> list[Beat]:
    """The beats of a voice with the grace notes that lead to them."""
    found = []
    for beat in voice:
        found += [replace(grace, start=beat.start, voice=beat.voice) for grace in beat.before]
        found.append(beat)
    return found


def leads_to(grace: Beat, beats: Sequence[Beat]) -> Beat | None:
    """The beat after a grace note; of two in one column, the one whose heads are nearer."""
    after = [b for b in beats if b.x > grace.x and b.heads]
    if not after:
        return None
    column = [b for b in after if b.x - after[0].x < after[0].x1 - after[0].x0]
    return min(column, key=lambda b: min(abs(h.y - g.y) for h in b.heads for g in grace.heads))


def note(head: Head, drums: Sounds | None) -> dict:
    found: dict = {"tie": head.tie}
    if drums:
        sound = sound_of(head, drums)
        found |= (
            {"drum": sound[0], "percussion": sound[1]}
            if sound
            else {"place": head.place, "shape": head.shape}
        )
    else:
        found["pitch"] = head.pitch
        found |= {"dead": True} if head.dead else {}
        found |= {} if head.bent_from in (None, head.pitch) else {"bent_from": head.bent_from}
    return found
