"""What no file can hold is left out of a track, with a doubt: one such place must not cost the whole song.

left_out(bars, heard)   the doubts; ``heard`` gives the pitch of a note, or None for a drum
endings(marks)          the same for the numbers of the endings
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence

from .lengths import number, ticks_of
from .stringing import Voices

# A Guitar Pro file has room for this many voices in a staff, and a MIDI file for these pitches.
VOICES = 4
PITCHES = range(128)
# How often a repeat can be played with an ending of its own, and the shortest note and most dots there are.
ENDINGS = 8
SHORTEST, DOTS = 64, 2

TOO_MANY = f"More than {VOICES} voices play here, so the others were left out."
NO_PITCH = "A note here is too high or too low to be written, so it was left out."
NO_LENGTH = "A note that is held here has a sign, and nothing shows its length, so it was left out."
NO_ENDING = f"An ending can be for the first {ENDINGS} times only, so its other numbers were left out."
TURNS = {
    "bend": "This bend has more turns than a file can hold, so it was written simpler.",
    "bar": "The whammy bar has more turns here than a file can hold, so it was written simpler.",
}


def left_out(bars: Sequence[Voices], heard: Callable[[dict], int | None]) -> Iterator[dict]:
    for index, voices in enumerate(bars):
        if any(beat["notes"] for voice in voices[VOICES:] for beat in voice):
            yield {"bar": index, "reason": "sign", "text": TOO_MANY}
        del voices[VOICES:]
        for voice in voices:
            for beat in voice:
                kept = [note for note in beat["notes"] if heard(note) is None or heard(note) in PITCHES]
                if len(kept) < len(beat["notes"]):
                    yield {"bar": index, "start": beat["start"], "reason": "sign", "text": NO_PITCH}
                    beat["notes"] = kept
                if is_without_length(beat):
                    yield {"bar": index, "start": beat["start"], "reason": "sign", "text": NO_LENGTH}
                for sign, holder in [("bar", beat), *(("bend", note) for note in beat["notes"])]:
                    if sign in holder and (simple := simpler(sign, holder[sign])):
                        holder[sign] = simple
                        yield {"bar": index, "start": beat["start"], "reason": "sign", "text": TURNS[sign]}
            voice[:] = [part for beat in voice if not is_without_length(beat) for part in with_few_dots(beat)]


def is_without_length(beat: dict) -> bool:
    """A sign on a held note that only the staff shows puts such a beat on the tab."""
    return not beat["ticks"] and not beat.get("grace")


def endings(marks: Sequence[dict]) -> Iterator[dict]:
    for mark in marks:
        if any(ending > ENDINGS for ending in mark.get("endings", ())):
            mark["endings"] = [ending for ending in mark["endings"] if ending <= ENDINGS]
            yield {"bar": mark["bar"], "reason": "sign", "text": NO_ENDING}


def simpler(sign: str, curve: Sequence[Sequence[float]]) -> list[list[float]] | None:
    """A bend with one turn at most, where a file cannot hold it as it is, and None where it can.

    A file has a height for the start, one for the middle and one for the end, and alphaTab keeps the one
    in the middle only where the bar turns, or where a string is bent farther than at both ends.
    """
    heights = [height for _, height in curve]
    while len(heights) > 2 and heights[-1] == heights[-2]:
        heights.pop()
    while len(heights) > 2 and heights[0] == heights[1]:
        heights.pop(0)
    first, *between, last = heights if len(heights) > 1 else heights * 2
    low, high = min(first, last), max(first, last)
    if sign == "bend":
        turns = [height for height in between if height > high and first <= last]
    else:
        turns = [height for height in between if not low <= height <= high]
    even = len(between) == 1 and 2 * between[0] == first + last
    if not between or even or (turns and len(between) < 3 and len(set(between)) == 1):
        return None
    turn = max(turns, key=lambda h: abs(h - first) + abs(h - last), default=None)
    return [[0, first], *([[30, turn]] if turn is not None else []), [60, last]]


def with_few_dots(beat: dict) -> list[dict]:
    """A beat with three dots is one with two, tied to a short one: a file has no third dot."""
    if beat["dots"] <= DOTS or beat["value"] * 2 ** (DOTS + 1) > SHORTEST:
        return [beat]
    value = beat["value"] * 2 ** (DOTS + 1)
    short, whole = ticks_of(value, 0, beat["tuplet"]), ticks_of(beat["value"], DOTS, beat["tuplet"])
    sounding = [note for note in beat["notes"] if "drum" not in note and not note.get("dead")]
    held = [
        {k: note[k] for k in ("string", "fret", "pitch") if k in note} | {"tie": True} for note in sounding
    ]
    rest = {"value": value, "dots": 0, "tuplet": beat["tuplet"], "ticks": number(short), "notes": held}
    return [
        beat | {"dots": DOTS, "ticks": number(whole)},
        rest | {"start": beat["start"] + number(whole)},
    ]
