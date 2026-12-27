"""Make the bars of a track such that a Guitar Pro file can hold them, and say what that took.

    tidy(voice, times, main)   for each voice, all its bars; returns doubts with bar, start, reason, text

What is missing is filled with rests, and nothing is cut. A tie, a hammer-on or a slide needs the note
at its other end: without it the sign goes, and is marked.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from fractions import Fraction

from .filling import bar_rest, rests_from
from .lengths import bar_ticks, number, quarters, ticks_of

Voice = list[list[dict]]
# Guitar Pro looks for the note that a tie comes from in this many bars at most.
REACH = 3
# The tuplets a Guitar Pro file can be given.
TUPLETS = (0, 3, 5, 6, 7, 9)
TO_NEXT = {"legato": "hammer-on or pull-off", "slide": "slide"}


def tidy(voice: Voice, times: Sequence[tuple[int, int]], main: bool) -> list[dict]:
    """``main`` is the first voice, which has something in every bar. A further one may be silent."""
    doubts = []
    for index, time in enumerate(times):
        full = bar_ticks(time)
        for beat in voice[index]:
            doubts += [{"bar": index, "start": beat["start"], **d} for d in single(beat)]
        voice[index], lasts = filled(voice[index], full, main)
        if lasts != full and main:
            text = f"The notes last {quarters(lasts)} instead of {quarters(full)}."
            doubts.append({"bar": index, "reason": "length", "text": text})
    doubts += ends(voice)
    return doubts


# --- one beat ----------------------------------------------------------------------


def single(beat: dict) -> Iterator[dict]:
    """Take out of a beat what cannot be written, and what is there twice."""
    kept: dict[object, dict] = {}
    for note in beat["notes"]:
        note.pop("bent_from", None)  # said to the join of a staff and its tab, and to nobody after it
        if "place" in note:
            yield {"reason": "drum", "text": "A head here stands for no drum that is known."}
        elif (key := key_of(note)) not in kept:
            kept[key] = note
        elif kept[key].get("fret") == note.get("fret"):
            kept[key]["tie"] = kept[key]["tie"] and note["tie"]
        else:
            frets = f"{kept[key]['fret']} and {note['fret']}"
            yield {
                "reason": "string",
                "text": f"One string has frets {frets} at once here, so one was left out.",
            }
    beat["notes"] = list(kept.values())
    if beat["tuplet"] not in TUPLETS:
        yield {
            "reason": "length",
            "text": f"A group of {beat['tuplet']} cannot be written, so it is without its number.",
        }
        beat["tuplet"] = 0
        beat["ticks"] = number(ticks_of(beat["value"], beat["dots"]))


def key_of(note: dict) -> tuple:
    """What there can be once at a time: a string, a drum, or a key of the piano."""
    return next((name, note[name]) for name in ("string", "drum", "pitch") if name in note)


# --- one bar -----------------------------------------------------------------------


def filled(beats: Sequence[dict], full: Fraction, main: bool) -> tuple[list[dict], Fraction]:
    """A bar with rests where nothing is printed, and how long what is printed lasts."""
    if not any(beat["notes"] for beat in beats):
        # Printed rests that fill the bar stay as they are; else the bar is silent all the same.
        whole = beats and sum(exact(beat["ticks"]) for beat in beats) == full
        return (list(beats) if whole else [bar_rest(full)]) if main else [], full
    found: list[dict] = []
    at, silent = Fraction(0), Fraction(0)
    for beat in beats:
        start = exact(beat["start"])
        if start > at:
            silent += start - at
            found += rests_from(at, start)
            at = start
        beat["start"] = number(at)
        found.append(beat)
        at += exact(beat["ticks"])
    lasts = at - silent if at <= full else at
    return found + rests_from(at, full), lasts if main else full


def exact(ticks: float) -> Fraction:
    """The fraction that was rounded to be written."""
    return Fraction(ticks).limit_denominator(5 * 7 * 9 * 64)


# --- both ends --------------------------------------------------------------------


def ends(voice: Voice) -> Iterator[dict]:
    """Ties without the note they come from, and signs that lead to a note that is not there."""
    last: dict[tuple, tuple[int, dict]] = {}
    for index, beats in enumerate(voice):
        for beat in beats:
            for note in beat["notes"]:
                key = key_of(note)
                bar, before = last.get(key, (-REACH - 1, {}))
                near = index - bar <= REACH
                if note["tie"] and not (near and before.get("fret") == note.get("fret")):
                    note["tie"] = False
                    text = "The note that this one is tied to was not found."
                    yield {"bar": index, "start": beat["start"], "reason": "sign", "text": text}
                last[key] = index, note
    # A slide is lost in the file when its note is neither in the bar nor the first of the next one.
    for index, beats in enumerate(voice):
        after = voice[index + 1][:1] if index + 1 < len(voice) else []
        following = {key_of(note) for beat in after for note in beat["notes"]}
        for beat in reversed(beats):
            for note in beat["notes"]:
                key = key_of(note)
                for sign, name in TO_NEXT.items():
                    if note.get(sign) in (True, "next", "legato") and key not in following:
                        del note[sign]
                        text = f"The note that this {name} leads to was not found."
                        yield {"bar": index, "start": beat["start"], "reason": "sign", "text": text}
            following |= {key_of(note) for note in beat["notes"]}
