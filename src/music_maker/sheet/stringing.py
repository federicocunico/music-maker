"""Strings and frets for notes that only a staff shows, chosen as for a recording.

    place(bars, starts, strings, alone)   writes them on the notes, and returns those that no string can play

``fingering`` takes the way through the whole track with the least effort. What only a sheet knows is
that a note that is held over stays on its string.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise

from .. import fingering
from ..types import MAX_FRET
from .lengths import QUARTER

Voices = list[list[dict]]
Key = tuple[int, int]  # a pitch, and how many of the same there are before it
Place = tuple[int, int]  # string and fret
# How many frets a hammer-on can span.
HAMMER = 5
OUT_OF_RANGE = {
    "out of range": "No string can play {name}.",
    "unplayable chord": "No hand can hold this chord, so {name} was left out.",
}


@dataclass
class Chord:
    """What starts together in all voices of a track."""

    bar: int
    start: float
    at: float  # in quarters from the beginning
    beats: list[list[dict]]  # of each voice

    @property
    def notes(self) -> list[dict]:
        return [note for beat in self.beats for note in beat]

    @property
    def new(self) -> list[dict]:
        return [n for n in self.notes if "string" not in n]

    def by_pitch(self, placed: bool) -> dict[Key, list[dict]]:
        """The notes that have a string, or those that have none, by pitch. Two voices share a string for
        the same one, but in one voice a pitch that is there twice is on two strings, and counted."""
        found: dict[Key, list[dict]] = {}
        for beat in self.beats:
            seen: list[int] = []
            for note in (n for n in beat if ("string" in n) == placed and not (placed and n.get("dead"))):
                found.setdefault((note["pitch"], seen.count(note["pitch"])), []).append(note)
                seen.append(note["pitch"])
        return dict(sorted(found.items()))


def place(
    bars: Sequence[Voices], starts: Sequence[float], strings: Sequence[int], alone: bool
) -> list[tuple[Chord, str]]:
    """Give every note without a string one. ``starts`` are the bars' in quarters, and ``strings`` the open
    ones as they sound. ``alone`` says that no tab gives any. Returns the chord and the reason for each note
    that is left out."""
    chords = list(chords_of(bars, starts))
    given = {id(n) for c in chords for n in c.notes if "string" in n}
    for chord in chords:
        mute(chord, strings)
    asked = list(played(chords))
    heard = [
        [{"id": key, "pitch": key[0], "onset": c.at, "confidence": 1} for key in c.by_pitch(placed=False)]
        for c in asked
    ]
    # Two voices of a bar that does not add up may seem to go back.
    gaps = [0.0] + [max(b.at - a.at, 0.0) for a, b in pairwise(asked)]
    found, problems = fingering.assign(heard, gaps[: len(asked)], tuple(strings))
    for chord, placed in zip(asked, found, strict=True):
        notes = chord.by_pitch(placed=False)
        for one in placed:
            for note in notes[one["id"]]:
                note["string"], note["fret"] = one["string"], one["fret"]
    if alone:
        lead_on(chords, strings)
    at = {chord.at: chord for chord in reversed(asked)}
    left_out = [
        (at[p["onset"]], OUT_OF_RANGE[p["problem"]].format(name=name_of(p["pitch"]))) for p in problems
    ]
    left_out += list(hold(chords, strings, given))
    for chord in chords:
        make_way(chord, strings, given)
    said = {id(chord) for chord, _ in left_out}
    left_out += [
        (chord, f"{name_of(note['pitch'])} has no string here, so it was left out.")
        for chord in chords
        if id(chord) not in said
        for note in chord.new
    ]
    return left_out


def played(chords: Sequence[Chord]) -> Iterator[Chord]:
    """The chords that a hand moves for. One that is only held over needs none, if what it holds was there."""
    before: set[int] = set()
    for chord in chords:
        if any(not note["tie"] or note["pitch"] not in before for note in chord.new):
            yield chord
        before |= {note["pitch"] for note in chord.notes if "pitch" in note}


def chords_of(bars: Sequence[Voices], starts: Sequence[float]) -> Iterator[Chord]:
    for number, (voices, begins) in enumerate(zip(bars, starts, strict=True)):
        together: dict[object, Chord] = {}
        for v, voice in enumerate(voices):
            for i, beat in enumerate(voice):
                # Grace notes come one after the other, before what starts at the same time.
                key = (beat["start"], 0, i, v) if beat.get("grace") else (beat["start"], 1, 0, 0)
                at = begins + beat["start"] / QUARTER
                together.setdefault(key, Chord(number, beat["start"], at, [])).beats.append(beat["notes"])
        yield from (together[key] for key in sorted(together) if together[key].notes)


def hold(chords: Sequence[Chord], strings: Sequence[int], given: set[int]) -> Iterator[tuple[Chord, str]]:
    """Let every note that is held over stay on its string, and move the others of its chord away.

    ``given`` are the notes that the tab has put on their string, by their id: these never move.
    """
    last: dict[int, list[Place]] = {}
    for chord in chords:
        used = {n["string"] for n in chord.notes if "string" in n}
        for (pitch, which), own in chord.by_pitch(placed=False).items():
            # A chord that is only held over. In others a note without a string is one that no finger is left for.
            if which < len(last.get(pitch, [])) and last[pitch][which][0] not in used:
                for note in own:
                    note["string"], note["fret"] = last[pitch][which]
        notes = chord.by_pitch(placed=True)
        now = {key: (own[0]["string"], own[0]["fret"]) for key, own in notes.items()}
        fixed = {key: now[key] for key, own in notes.items() if id(own[0]) in given}
        for key, own in notes.items():
            before = last.get(key[0], [])
            if own[0]["tie"] and key not in fixed and key[1] < len(before):
                fixed[key] = before[key[1]]
        for key, place in moved(now, fixed, strings).items():
            for note in notes[key]:
                note["string"], note["fret"] = place
        for note in (n for own in notes.values() for n in own if n["tie"]):
            if (note["string"], note["fret"]) not in last.get(note["pitch"], []):
                note["tie"] = False
                yield chord, f"{name_of(note['pitch'])} cannot be held here, so it is played again."
        last |= {
            pitch: [(own[0]["string"], own[0]["fret"]) for key, own in notes.items() if key[0] == pitch]
            for pitch, _ in notes
        }


def moved(now: dict[Key, Place], fixed: dict[Key, Place], strings: Sequence[int]) -> dict[Key, Place]:
    """The places of a chord with some of them fixed, or as they are now when no hand can hold that."""
    wanted = now | fixed
    if len({string for string, _ in wanted.values()}) == len(wanted):
        return wanted
    for shape in fingering.shapes([pitch for pitch, _ in wanted], tuple(strings)):
        places = dict(zip(wanted, shape, strict=True))
        if all(places[key] == place for key, place in fixed.items()):
            return places
    return now


def lead_on(chords: Sequence[Chord], strings: Sequence[int]) -> None:
    """Two notes joined by a slide or a hammer-on are on one string: one of them goes where the other is.

    Where it cannot, a slide goes on as it was printed, but a slur was only a phrase.
    """
    for chord, after in pairwise(chords):
        for note, target in zip(chord.notes, after.notes, strict=False):
            slides = note.get("slide") in ("next", "legato")
            if "string" not in note or "string" not in target or not (slides or note.get("legato")):
                continue
            widest = MAX_FRET if slides else HAMMER
            if note["string"] != target["string"] and not (
                (not target["tie"] and move(target, note, after, strings, widest))
                or (not note["tie"] and move(note, target, chord, strings, widest))
            ):
                note.pop("legato", None)
            if note["pitch"] == target["pitch"]:
                note.pop("legato", None)
    for note in chords[-1].notes if chords else ():
        note.pop("legato", None)


def move(note: dict, beside: dict, chord: Chord, strings: Sequence[int], widest: int) -> bool:
    """Put a note on the string of another one, if a finger can reach it and nothing else is there."""
    fret = note["pitch"] - strings[beside["string"]]
    free = all(n is note or n.get("string") != beside["string"] for n in chord.notes)
    if not (free and 0 <= fret <= MAX_FRET and abs(fret - beside["fret"]) <= widest):
        return False
    note["string"], note["fret"] = beside["string"], fret
    return True


def mute(chord: Chord, strings: Sequence[int]) -> None:
    """A dead note is written where its open string is."""
    free = [s for s in range(len(strings)) if all(n.get("string") != s for n in chord.notes)]
    for note in chord.new:
        if note.get("dead") and free:
            string = min(free, key=lambda s: abs(strings[s] - note["pitch"]))
            free.remove(string)
            note["string"], note["fret"] = string, 0


def make_way(chord: Chord, strings: Sequence[int], given: set[int]) -> None:
    """A dead note moves to the nearest string that is free when a note that sounds needs its own."""
    for note in (n for n in chord.notes if n.get("dead") and "string" in n and id(n) not in given):
        used = {n["string"] for n in chord.notes if n is not note and "string" in n}
        free = [s for s in range(len(strings)) if s not in used]
        if note["string"] in used and free:
            note["string"] = min(free, key=lambda s: abs(s - note["string"]))


def name_of(pitch: int) -> str:
    names = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
    return f"{names[pitch % 12]}{pitch // 12 - 1}"
