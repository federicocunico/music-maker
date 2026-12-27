"""A short way to write music by hand, and the ``score.json`` of a sheet made from it.

Bars are divided by ``|`` and beats by spaces. ``%`` repeats the bar before, ``R`` is a rest for the
whole bar, and an empty bar is one without that voice. A beat is a length and its notes:

    8.:5/3+7/2[palm,slide=next]{stroke=up}

The length is a note value, its dots, ``t`` with a tuplet, ``g`` for a grace note; left out, it is that
of the beat before. Notes are joined by ``+``: fret/string on a guitar, counting strings from the
highest as players do, ``x`` for a dead note; a name like ``F#4`` on a piano; a word of ``DRUMS``.
``r`` is a rest, and ``~`` before a note holds the one before it. The signs of a note are in ``[]``,
those of the beat in ``{}``, with the names of sheet/FORMATS.md.
"""

from __future__ import annotations

import re
from copy import deepcopy
from fractions import Fraction
from itertools import accumulate

QUARTER = 12
IN_THE_TIME_OF = {0: 1, 3: 2, 5: 4, 6: 4, 7: 4, 9: 8}
BEAT = re.compile(r"(?:(\d+)(\.*)(?:t(\d))?(g?):)?([^{]+)(?:\{(.*)\})?")
NOTE = re.compile(r"(~?)([^\[]+)(?:\[(.*)\])?")
STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

GUITAR = (40, 45, 50, 55, 59, 64)
DROP_D = (38, 45, 50, 55, 59, 64)
SEVEN = (35, *GUITAR)
BASS = (28, 33, 38, 43)
FIVE = (23, *BASS)
# Guitar Pro's number of the sound, and the MIDI number it is heard with when that is another one.
DRUMS = {
    "kick": (36, 36),
    "kick2": (35, 35),
    "snare": (38, 38),
    "side": (37, 37),
    "rim": (91, 38),
    "hat": (42, 42),
    "half": (92, 46),
    "open": (46, 46),
    "pedal": (44, 44),
    "tom1": (50, 50),
    "tom2": (48, 48),
    "tom3": (47, 47),
    "tom4": (45, 45),
    "tom5": (43, 43),
    "ride": (51, 51),
    "bell": (53, 53),
    "crash": (49, 49),
    "crash2": (57, 57),
    "splash": (55, 55),
    "china": (52, 52),
    "cowbell": (56, 56),
}


def number(value: Fraction) -> int | float:
    return int(value) if value.denominator == 1 else round(float(value), 6)


def signs(text: str | None) -> dict:
    found = {}
    for sign in (text or "").split(","):
        name, _, value = sign.partition("=")
        if ":" in value:
            found[name] = [[int(n) for n in point.split(":")] for point in value.split(";")]
        elif name:
            found[name] = float(value) if "." in value else int(value) if value.isdigit() else value or True
    return found


def note_of(text: str, track: dict) -> dict:
    tie, head, found = NOTE.fullmatch(text).groups()
    note = {"tie": bool(tie), "confidence": 1}
    if track["percussion"]:
        note["drum"], note["percussion"] = DRUMS[head]
    elif track["strings"]:
        fret, string = head.split("/")
        note["string"] = len(track["strings"]) - int(string)
        note["fret"] = 0 if fret == "x" else int(fret)
        note["pitch"] = track["strings"][note["string"]] + track["capo"] + note["fret"]
        note |= {"dead": True} if fret == "x" else {}
    else:
        name, octave = head[:-1], int(head[-1])
        note["pitch"] = 12 * (octave + 1) + STEPS[name[0]] + name.count("#") - name.count("b")
    return note | signs(found)


def bar_of(text: str, track: dict, full: Fraction, length: list) -> list[dict]:
    """The beats of a bar. ``length`` is that of the beat before, and is changed for the next bar."""
    if text == "R":
        return [{"value": 1, "dots": 0, "tuplet": 0, "start": 0, "ticks": number(full), "notes": []}]
    beats, at = [], Fraction(0)
    for word in text.split():
        *own, notes, found = BEAT.fullmatch(word).groups()
        length[:] = own if own[0] else length
        value, dots, tuplet, grace = int(length[0]), len(length[1]), int(length[2] or 0), bool(length[3])
        ticks = Fraction(4 * QUARTER, value) * (2 - Fraction(1, 2**dots))
        ticks *= Fraction(IN_THE_TIME_OF[tuplet], tuplet or 1) * (not grace)
        beat = {"value": value, "dots": dots, "tuplet": tuplet, "start": number(at), "ticks": number(ticks)}
        beat |= {"grace": True} if grace else {}
        beat |= signs(found)
        beat["notes"] = [] if notes == "r" else [note_of(note, track) for note in notes.split("+")]
        beats.append(beat)
        at += ticks
    if beats and at != full:
        raise ValueError(f"The bar lasts {number(at)} instead of {number(full)}: {text}")
    return beats


def bars_of(text: str, track: dict, lengths: list[Fraction]) -> list[list[dict]]:
    texts, bars, length = [bar.strip() for bar in text.split("|")], [], ["4", "", None, ""]
    if len(texts) != len(lengths):
        raise ValueError(f"{len(texts)} bars instead of {len(lengths)}")
    for bar, full in zip(texts, lengths, strict=True):
        bars.append(deepcopy(bars[-1]) if bar == "%" else bar_of(bar, track, full, length))
    return bars


def each_bar(changes: dict, count: int) -> list:
    """A value for each bar from the bars where it changes, counted from 0."""
    return [changes[max(at for at in changes if at <= bar)] for bar in range(count)]


def track(kind: str, name: str, program: int, bars: str, strings=None, **more) -> dict:
    """A track with its music still as text. ``more``: capo, voices, clefs, and lower with the same."""
    return {"kind": kind, "name": name, "program": program, "strings": strings, "bars": bars, **more}


def staff_of(data: dict, track: dict, lengths: list[Fraction]) -> dict:
    staff = {"bars": bars_of(data["bars"], track, lengths)}
    if "voices" in data:
        staff["voices"] = [bars_of(voice, track, lengths) for voice in data["voices"]]
    if "clefs" in data:
        staff["clefs"] = each_bar(data["clefs"], len(lengths))
    return staff


def track_of(data: dict, index: int, lengths: list[Fraction]) -> dict:
    track = {
        "id": f"t{index + 1}",
        "kind": data["kind"],
        "name": data["name"],
        "program": data["program"],
        "percussion": data["kind"] == "drums",
        "strings": list(data["strings"]) if data["strings"] else None,
        "capo": data.get("capo", 0),
    }
    track |= staff_of(data, track, lengths)
    if "lower" in data:
        track["lower"] = staff_of(data["lower"], track, lengths)
    return track


def score_of(title: str, tracks: list[dict], times: dict, tempos: dict, marks=(), keys=None) -> dict:
    """The score of a piece. Times, tempos and keys are given where they change."""
    count = tracks[0]["bars"].count("|") + 1
    times, tempos = each_bar(times, count), each_bar(tempos, count)
    lengths = [Fraction(4 * QUARTER * beats, unit) for beats, unit in times]
    seconds = [float(length) / QUARTER * 60 / tempo for length, tempo in zip(lengths, tempos, strict=True)]
    score = {
        "source": "sheet",
        "title": title,
        "beats_per_bar": number(lengths[0] / QUARTER),
        "times": [list(time) for time in times],
        "tempos": tempos,
        "keys": each_bar(keys or {0: 0}, count),
        "bar_times": [round(at, 6) for at in accumulate(seconds, initial=0)],
        "marks": [{"bar": bar, **found} for bar, found in sorted(dict(marks).items())],
        "tracks": [track_of(data, i, lengths) for i, data in enumerate(tracks)],
    }
    for n, note in enumerate(notes_in(score)):
        note["id"] = n
    return score


def notes_in(score: dict) -> list[dict]:
    staves = [staff for t in score["tracks"] for staff in (t, t.get("lower")) if staff]
    voices = [voice for staff in staves for voice in [staff["bars"], *staff.get("voices", [])]]
    return [note for voice in voices for bar in voice for beat in bar for note in beat["notes"]]
