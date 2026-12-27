"""One bar in one voice or two: which beats belong to which, and when each starts.

``split`` reads a bar with two voices, ``in_one_voice`` one where a beat follows the other.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction

from .heads import Beat
from .lengths import QUARTER, bar_ticks, fills, place, settle, ticks_of, total
from .reading import Space
from .solving import FINE, UNSURE, Bar, Laid, columns_of, fine, together, voice_of
from .tuplets import Number, beside_beam, give_numbers, without_bracket


@dataclass
class Layout:
    """A bar laid out: its voices with every beat in its place, and what is doubtful."""

    voices: list[list[Beat]] = field(default_factory=list)
    problem: str = ""  # full, short or nothing
    # Something starts after a silence without a rest, and no beat of the other voice tells when.
    hole: bool = False
    margin: float = UNSURE  # how much worse the next best reading is
    cost: float = 0.0  # how unlikely this one is


# --- one voice or two ------------------------------------------------------------------


def has_two(beats: Sequence[Beat], space: float) -> bool:
    """Do two beats start together? Then the bar is written in two voices."""
    return any(len(column) > 1 for column in columns_of([b for b in beats if not b.grace], space))


def in_two(beats: Sequence[Beat], bar: Space, space: float) -> bool:
    counted = [b for b in beats if not b.grace]
    return beside_silence(counted, bar_ticks(bar.time)) is not None or has_two(counted, space)


def lay_out(
    beats: Sequence[Beat],
    numbers: Sequence[Number],
    bar: Space,
    middle: float,
    space: float,
    elsewhere: bool,
) -> Layout:
    """Give the beats of a bar their voices, tuplets, lengths and starts. ``middle`` is that of the staff,
    and ``elsewhere`` says that it has two voices in other bars."""
    full = bar_ticks(bar.time)
    counted = [b for b in beats if not b.grace]
    if not counted:
        return Layout()
    plain = Layout(problem="full")
    if not has_two(counted, space):
        plain = in_one_voice([replace(b) for b in counted], numbers, full, bar.x1, space)
        both_ways = len({b.stem.up for b in counted if b.stem}) > 1
        silent = beside_silence(counted, full) is not None
        # Two voices may never start together, where the rests of one are not printed.
        too_long = plain.problem == "full" and (both_ways or elsewhere)
        if not (too_long or plain.problem and (silent or both_ways and elsewhere)):
            return plain
    layout = split(counted, numbers, full, bar.x1, middle, space, elsewhere)
    better = not plain.voices or not layout.problem
    return layout if better or (plain.problem, layout.problem) == ("full", "short") else plain


# --- numbers ---------------------------------------------------------------------------


def number_beats(
    numbers: Sequence[Number], beats: Sequence[Beat], middle: float, space: float
) -> dict[int, int]:
    """Give the beats their tuplets. Returns the numbers that may count for a beat, by its id: when stems
    go both ways under one bracket, those of the other voice and the rests are not sure."""
    maybe = {}
    for number in numbers:
        left, right = number.reach(space)
        side = side_of(number, beats, middle, space)
        if number.bracket:
            under = [b for b in beats if left < b.x < right]
            own = of_voice(under, side, space)
            others = [b for b in under if not any(b is o for o in own)]
            if fills(own, number.count) and others and not fills(others, number.count):
                under = own
        else:
            own = of_voice(beats, side, space)
            under = without_bracket(number, own, [], space) or [b for b in beats if left < b.x < right]
        both = len({b.stem.up for b in under if b.stem}) > 1
        for beat in under:
            # A whole note or a rest over the notes of a tuplet is of the other voice.
            aside = beat.stem is None and any(b.stem and together(b, beat, space) for b in under)
            if aside or (both and voice_of(beat) != side):
                maybe[id(beat)] = number.count
            else:
                beat.tuplet = number.count
    return maybe


def of_voice(beats: Sequence[Beat], voice: int, space: float) -> list[Beat]:
    """The beats of one voice. What has no stem counts, unless the voice has something else just there."""
    found = [b for b in beats if voice_of(b) == voice]
    for beat in (b for b in beats if b.stem is None):
        beside = [b for b in beats if b is not beat and abs(b.x - beat.x) < space]
        higher = [b for b in beside if b.stem is None and (b.y < beat.y) == (voice == 1)]
        if not higher and not any(voice_of(b) == voice for b in beside):
            found.append(beat)
    return sorted(found, key=lambda b: b.x)


def side_of(number: Number, beats: Sequence[Beat], middle: float, space: float) -> int:
    """A number stands over the stems of the first voice, or under those of the second."""
    if not number.bracket and (found := beside_beam(number, beats, space)):
        return voice_of(found[1][0])  # its notes may all be farther away than one of the other voice
    left, right = number.reach(space)
    near = [b for b in beats if left < b.x < right and b.stem]
    ends = {
        voice: min((abs(b.stem.end - number.y) for b in near if voice_of(b) == voice), default=None)
        for voice in (1, 2)
    }
    if ends[1] is None and ends[2] is None:
        return 1 if number.y < middle else 2
    if ends[1] is None or ends[2] is None:
        return 1 if ends[2] is None else 2
    return 1 if ends[1] < ends[2] else 2


# --- a bar ---------------------------------------------------------------------------


def in_one_voice(
    beats: Sequence[Beat], numbers: Sequence[Number], full: Fraction, end: float, space: float
) -> Layout:
    """One beat after the other."""
    give_numbers(numbers, beats, space)
    settle(beats, full, end, staff=True)
    place(beats, full)
    lasts = total(beats, full)
    return Layout([list(beats)], "" if lasts == full else "short" if lasts < full else "full")


def beside_silence(beats: Sequence[Beat], full: Fraction) -> Beat | None:
    """The rest of a voice that is silent through a bar where the other one plays.

    It stands in the middle of the bar, and there it would be too long for what follows it.
    """
    if full > 4 * QUARTER or len(beats) < 2:
        return None
    return next((b for b in beats if b.rest and b.value == 1), None)


def split(
    beats: Sequence[Beat],
    numbers: Sequence[Number],
    full: Fraction,
    end: float,
    middle: float,
    space: float,
    two_elsewhere: bool,
) -> Layout:
    """Lay out one bar without its grace notes. ``middle`` is that of the staff, ``end`` the bar line."""
    if rest := beside_silence(beats, full):
        return beside(rest, [b for b in beats if b is not rest], numbers, full, end, space)
    maybe = number_beats(numbers, beats, middle, space)
    both_ways = two_elsewhere and len({b.stem.up for b in beats if b.stem}) > 1
    best = Bar(beats, maybe, full, end, middle, space).best(both_ways)
    if best is None:
        return in_order(beats)
    voices: dict[int, list[Beat]] = {1: [], 2: []}
    ends = {1: 0, 2: 0}
    for beat, reading, start in best.laid:
        beat.value, beat.tuplet, beat.voice = reading.value, reading.tuplet, reading.voices[0]
        beat.start = Fraction(start, FINE)
        for voice, part in zip(reading.voices, parts_of(beat, len(reading.voices)), strict=True):
            ends[voice] = start + fine(ticks_of(beat.value, beat.dots, beat.tuplet))
            voices[voice].append(part)
    # When one voice fills the bar the other may end before it: its rests are often left out.
    # Where nothing at all sounds and no rest is printed, something is missing.
    problem = "short" if max(ends.values()) < fine(full) or silent(best.laid) else ""
    found = [voices[v] for v in (1, 2) if voices[v]]
    return Layout(found, problem, after_silence(best.laid), best.margin, best.cost)


def silent(laid: Sequence[Laid]) -> bool:
    """Is there a time at which neither voice has a note or a rest?"""
    end = 0
    for beat, reading, start in sorted(laid, key=lambda one: one[2]):
        if start > end:
            return True
        end = max(end, start + fine(ticks_of(reading.value, beat.dots, reading.tuplet)))
    return False


def after_silence(laid: Sequence[Laid]) -> bool:
    """Does something start after a silence without a rest, with no beat of the other voice to tell when?"""
    ends = {1: 0, 2: 0}
    for start in sorted({start for _, _, start in laid}):
        here = [(beat, reading) for beat, reading, at in laid if at == start]
        if not any(ends[voice] == start for _, reading in here for voice in reading.voices):
            return True
        for beat, reading in here:
            lasts = fine(ticks_of(reading.value, beat.dots, reading.tuplet))
            ends |= {voice: start + lasts for voice in reading.voices}
    return False


def beside(
    rest: Beat, others: Sequence[Beat], numbers: Sequence[Number], full: Fraction, end: float, space: float
) -> Layout:
    """One voice is silent and the other plays."""
    up = sum(1 if b.stem.up else -1 for b in others if b.stem)
    rest.voice, rest.whole_bar, rest.start = 2 if up > 0 else 1, True, Fraction(0)
    for beat in others:
        beat.voice = 3 - rest.voice
    give_numbers(numbers, others, space)
    settle(others, full, end, staff=True)
    place(others, full)
    lasts = total(others, full)
    problem = "" if lasts == full else "short" if lasts < full else "full"
    return Layout([[rest], list(others)] if rest.voice == 1 else [list(others), [rest]], problem)


def parts_of(beat: Beat, voices: int) -> list[Beat]:
    """A beat for each voice. Of whole notes that both voices share the lowest is the second one's."""
    if voices == 1:
        return [beat]
    heads = sorted(beat.heads, key=lambda h: h.y)
    if len(heads) < 2:
        return [beat, replace(beat, heads=[], rest=True, voice=2, before=[])]
    return [replace(beat, heads=heads[:-1]), replace(beat, heads=heads[-1:], voice=2, before=[])]


def in_order(beats: Sequence[Beat]) -> Layout:
    """As printed, one after the other: more than the bar can hold, or beats that cannot be put in order."""
    voices: dict[int, list[Beat]] = {1: [], 2: []}
    for beat in beats:
        beat.voice = voice_of(beat) or 1
        voices[beat.voice].append(beat)
    for voice in voices.values():
        at = Fraction(0)
        for beat in voice:
            beat.start = at
            at += ticks_of(beat.value, beat.dots, beat.tuplet)
    return Layout([v for v in voices.values() if v], "full")
