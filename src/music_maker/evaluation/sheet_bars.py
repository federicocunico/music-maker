"""One bar as it was read from a sheet, compared with what the sheet is known to hold.

A bar is a list of voices, and a voice is a list of beats in the form of score.json. A note is right when
its place in the bar, length, tie, voice, and its string and fret, its pitch or its drum are.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

from ..sheet.drums import SOUNDS, USUAL

ELEMENTS = ("notes", "rests", "tuplets", "ties", "pitches", "strings", "drums", "signs")
NOTE_SIGNS = (
    *("palm", "ring", "slide", "slide_in", "legato", "bend", "vibrato", "harmonic"),
    *("ghost", "staccato", "accent", "tap"),
)
BEAT_SIGNS = ("slap", "pop", "stroke", "brush", "tremolo", "fade", "bar")
SIGNS = (*NOTE_SIGNS, *BEAT_SIGNS)
# Written over the whole beat, also when only one of its notes is played like this.
OVER_THE_BEAT = ("palm", "ring")
# Printed at the heads of a staff, never at the numbers of a tab.
ONLY_ON_A_STAFF = frozenset(("staccato", "accent"))
HEADS = {drum: head for head, (drum, _) in SOUNDS.items()}  # where a drum is drawn, and its shape
CROSSES = ("x", "heavy x", "heavy x hat")
CURVES = ("bend", "bar")  # known by their shape, which a page shows only roughly

Voices = list[list[dict]]
Counts = dict[str, Counter]


@dataclass(frozen=True)
class Shown:
    """What the page shows of a track, and so what can be asked of its reading."""

    staff: bool
    tab: bool
    drums: bool = False
    lengths: bool = True  # False where they are not on the page, and only their order is
    left_out: frozenset[str] = frozenset()  # signs that this sheet does not print
    plain_crosses: bool = False  # it prints every cymbal with one cross, so only the place tells which

    def place(self, note: dict) -> tuple:
        """What says which note this is."""
        if self.drums:
            return HEADS.get(note.get("drum"), (note.get("place"), note.get("shape")))
        return string_of(note) if self.tab else (pitch_of(note),)


@dataclass
class Compared:
    counts: dict[str, list[int]]  # of each element: right, missed, invented
    reason: str | None  # what is wrong in the bar


def compare(known: Voices, read: Voices, shown: Shown) -> Compared:
    if shown.drums and shown.plain_crosses:
        known = with_plain_crosses(known)
    voices = max(len(known), len(read)) > 1
    want, have = (list(placed(side, shown.lengths, voices)) for side in (known, read))
    a, b = elements_of(want, shown), elements_of(have, shown)
    silent = not any(beat["notes"] for _, beat in [*want, *have])
    unseen = {at[0] for at, beat in want if beat.get("hidden")}
    for side in (a, b):
        side["rests"] = only(side["rests"], unseen)
        if silent:  # a silent bar is the same however its rests are written
            side["rests"] = side["tuplets"] = Counter()
    counts = {
        name: [(a[name] & b[name]).total(), (a[name] - b[name]).total(), (b[name] - a[name]).total()]
        for name in ELEMENTS
    }
    if whole(want, shown) == whole(have, shown):
        return Compared(counts, None)
    wrong = [name for name in ELEMENTS if name not in ("rests", "signs") and a[name] != b[name]]
    return Compared(counts, ", ".join(wrong) or "voices")


def with_plain_crosses(voices: Voices) -> Voices:
    """The drums that a sheet with one cross for every cymbal can only mean: a crash on the first ledger line
    over the staff, and so on. A china cymbal or a splash cannot be told from it."""

    def meant(note: dict) -> dict:
        place, shape = HEADS.get(note.get("drum"), (None, None))
        sound = USUAL.get((place, "x")) if shape in CROSSES else None
        return {**note, "drum": sound[0]} if sound else note

    return [
        [{**beat, "notes": [meant(note) for note in beat["notes"]]} for beat in voice] for voice in voices
    ]


def only(rests: Counter, unseen: set) -> Counter:
    """Without the rests of a voice in which some are not printed: how they divide is not known."""
    return Counter({key: count for key, count in rests.items() if key[0][0] not in unseen})


def placed(side: Voices, lengths: bool, voices: bool) -> Iterator[tuple[tuple, dict]]:
    """Every beat with its voice and its place: when it starts, and how many grace notes later."""
    beats = []
    for i, voice in enumerate(side):
        graces = 0
        for beat in reversed(voice):
            graces = graces + 1 if beat.get("grace") else 0
            # Whole notes have no stem that says whose they are.
            own = i if voices and lengths and beat["value"] != 1 else None
            beats.append((own, (beat["start"], -graces), beat))
    if not lengths:
        beats = [b for b in beats if b[2]["notes"]]
        order = {place: i for i, place in enumerate(sorted({place for _, place, _ in beats}))}
        beats = [(own, order[place], beat) for own, place, beat in beats]
    for own, place, beat in beats:
        yield (own, place), beat


def elements_of(beats: list[tuple[tuple, dict]], shown: Shown) -> Counts:
    counts: Counts = {name: Counter() for name in ELEMENTS}
    for at, beat in beats:
        length = (beat["value"], beat["dots"]) if shown.lengths else ()
        if not beat["notes"]:
            counts["rests"][at, length] += 1
        if beat["tuplet"] and shown.lengths:
            counts["tuplets"][at, beat["tuplet"]] += 1
        for note in beat["notes"]:
            counts["notes"][at, length] += 1
            counts["ties"][at[1], shown.place(note)] += bool(note["tie"])
            if shown.drums:
                counts["drums"][at[1], shown.place(note)] += 1
                continue
            if shown.staff:
                counts["pitches"][at[1], pitch_of(note)] += 1
            if shown.tab:
                counts["strings"][at[1], string_of(note)] += 1
        for sign in signs_of(beat, shown):
            counts["signs"][at[1], sign] = 1
    return {name: +count for name, count in counts.items()}


def whole(beats: list[tuple[tuple, dict]], shown: Shown) -> Counter:
    """Every note with all that has to be right."""
    found: Counter = Counter()
    for at, beat in beats:
        length = (beat["value"], beat["dots"], beat["tuplet"]) if shown.lengths else ()
        found.update((at, length, shown.place(note), bool(note["tie"])) for note in beat["notes"])
    return found


def signs_of(beat: dict, shown: Shown) -> Iterator[tuple]:
    absent = shown.left_out if shown.staff else shown.left_out | ONLY_ON_A_STAFF
    for note in beat["notes"]:
        for name in NOTE_SIGNS:
            # A note held over may show the signs of the one before again, or not.
            if name in absent or not note.get(name) or note["tie"] and name != "bend":
                continue
            string = note.get("string") if shown.tab and name not in OVER_THE_BEAT else None
            yield name, name in CURVES or note[name], string
    for name in BEAT_SIGNS:
        if name not in absent and beat.get(name):
            yield name, name in CURVES or beat[name], None


def string_of(note: dict) -> tuple:
    return note.get("string"), "dead" if note.get("dead") else note.get("fret")


def pitch_of(note: dict) -> int | str | None:
    return "dead" if note.get("dead") else note.get("pitch")
