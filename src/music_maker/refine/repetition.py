"""Repeated bars, and what the repetitions say about a bar that differs.

Music repeats: a riff played seven times is the same seven times, and a
transcription error usually is not. Bars of one track are compared by their
notes, allowing each note to move by a sixteenth, because a single bar of the
sample song's bass riff rarely matches another exactly. Bars that are alike form
a group; a note that most of the group has and one bar lacks becomes a
suggestion for that bar. Real variations are common, so nothing is changed
without the user.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# A note may sit one sixteenth early or late and still be the same note.
TOLERANCE = 1.0
# Bars at least this alike repeat each other (2 x shared notes / all notes).
ALIKE = 0.6
# Fewer notes than this say too little about a bar.
MIN_NOTES = 3
# A group needs this many bars before it can outvote one of them.
MIN_GROUP = 3
# Share of the group's bars that must have a note for it to be expected.
COMMON = 0.6
# A note at most this many bars of the group have is a likely error.
RARE = 0.25
# A note of another part this close, in sixteenths, is the same note.
SAME_MOMENT = 0.5


@dataclass(frozen=True)
class Note:
    slot: float  # position in sixteenths from the start of the bar
    pitch: int
    length: float = field(default=1.0, compare=False)  # in sixteenths


Bar = list[Note]


def bars_of(track: dict, sixteenth: int = 3) -> list[Bar]:
    """The notes of a pitched track of score.json, bar by bar, without tied continuations."""
    return [
        [
            Note(beat["start"] / sixteenth, n["pitch"], beat["ticks"] / sixteenth)
            for beat in bar
            for n in beat["notes"]
            if not n.get("tie")
        ]
        for bar in track["bars"]
    ]


def shared(a: Bar, b: Bar) -> int:
    """Notes of ``a`` that ``b`` also has, at the same pitch and about the same place."""
    free = list(b)
    count = 0
    for note in sorted(a, key=lambda n: n.slot):
        near = [m for m in free if m.pitch == note.pitch and abs(m.slot - note.slot) <= TOLERANCE]
        if near:
            free.remove(min(near, key=lambda m: abs(m.slot - note.slot)))
            count += 1
    return count


def similarity(a: Bar, b: Bar) -> float:
    if not a or not b:
        return 0.0
    return 2 * shared(a, b) / (len(a) + len(b))


def groups(bars: list[Bar]) -> list[list[int]]:
    """Indexes of bars that repeat each other, largest groups first."""
    usable = [i for i, bar in enumerate(bars) if len(bar) >= MIN_NOTES]
    alike = {i: {j for j in usable if j != i and similarity(bars[i], bars[j]) >= ALIKE} for i in usable}
    free, found = set(usable), []
    while True:
        seed = max(sorted(free), key=lambda i: len(alike[i] & free), default=None)
        if seed is None:
            break
        group = sorted({seed} | (alike[seed] & free))
        if len(group) < MIN_GROUP:
            break
        found.append(group)
        free -= set(group)
    return found


@dataclass
class Slot:
    """One note of the repeated pattern, and the bars that have it."""

    pitch: int
    places: dict[int, float] = field(default_factory=dict)  # bar -> slot
    lengths: list[float] = field(default_factory=list)

    @property
    def slot(self) -> float:
        return sorted(self.places.values())[len(self.places) // 2]


def pattern(bars: list[Bar], group: list[int]) -> list[Slot]:
    slots: list[Slot] = []
    for index in group:
        for note in sorted(bars[index], key=lambda n: n.slot):
            near = [
                s
                for s in slots
                if s.pitch == note.pitch and index not in s.places and abs(s.slot - note.slot) <= TOLERANCE
            ]
            if near:
                slot = min(near, key=lambda s: abs(s.slot - note.slot))
                slot.places[index] = note.slot
                slot.lengths.append(note.length)
            else:
                slots.append(Slot(note.pitch, {index: note.slot}, [note.length]))
    return slots


@dataclass(frozen=True)
class Suggestion:
    bar: int  # index from 0
    slot: float
    pitch: int  # the pitch the repetitions have
    was: int | None  # the pitch written now; None when a note is missing
    support: int  # bars of the group that have the suggested note
    of: int  # bars in the group
    bars: tuple[int, ...]  # the bars that have it
    length: float = 1.0  # in sixteenths, as the repetitions play it

    @property
    def kind(self) -> str:
        return "add" if self.was is None else "change"


def suggest(bars: list[Bar]) -> list[Suggestion]:
    """Notes that most repetitions of a bar have and the bar lacks."""
    found = []
    for group in groups(bars):
        n = len(group)
        slots = pattern(bars, group)
        common = [s for s in slots if len(s.places) >= max(MIN_GROUP - 1, math.ceil(COMMON * n))]
        rare = {(s.pitch, index): s for s in slots if len(s.places) <= max(1, RARE * n) for index in s.places}
        for index in group:
            used: set[Note] = set()
            for slot in common:
                if index in slot.places or any(
                    note.pitch == slot.pitch and abs(note.slot - slot.slot) <= TOLERANCE
                    for note in bars[index]
                ):
                    continue
                here = [
                    note
                    for note in bars[index]
                    if note not in used
                    and abs(note.slot - slot.slot) <= TOLERANCE
                    and (note.pitch, index) in rare
                    and note.pitch != slot.pitch
                ]
                wrong = min(here, key=lambda note: abs(note.slot - slot.slot), default=None)
                if wrong:
                    used.add(wrong)
                found.append(
                    Suggestion(
                        index,
                        wrong.slot if wrong else round(slot.slot),
                        slot.pitch,
                        wrong.pitch if wrong else None,
                        len(slot.places),
                        n,
                        tuple(sorted(slot.places)),
                        sorted(slot.lengths)[len(slot.lengths) // 2],
                    )
                )
    return sorted(found, key=lambda s: (s.bar, s.slot, s.pitch))


def key(track: str, suggestion: Suggestion) -> str:
    """Names a suggestion across runs, so that a rejected one stays rejected."""
    return f"{track}:{suggestion.bar}:{suggestion.slot:g}:{suggestion.was}:{suggestion.pitch}"


def elsewhere(parts: dict[str, list[Bar]], own: str, s: Suggestion) -> dict | None:
    """The part that has a missing note at the same moment, and where in the bar."""
    if s.was is not None:
        return None
    near = [
        (abs(note.slot - s.slot), name, note.slot)
        for name, bars in parts.items()
        if name != own and s.bar < len(bars)
        for note in bars[s.bar]
        if note.pitch == s.pitch and abs(note.slot - s.slot) <= SAME_MOMENT
    ]
    if not near:
        return None
    _, name, slot = min(near)
    return {"track": name, "slot": slot}


def for_score(score: dict, rejected: set[str] = frozenset()) -> list[dict]:
    """Suggestions for every pitched track of score.json, as the studio shows them.

    ``elsewhere`` names the part where a missing note is written now, and its
    slot. Only those are likely: on songs with known notes 11 of 17 were right,
    against 35 of 230 other missing notes and 11 of 207 different ones, because
    musicians vary what they repeat.
    """
    found = []
    parts = {t["id"]: bars_of(t) for t in score["tracks"] if not t.get("percussion")}
    for track in score["tracks"]:
        if track.get("percussion"):
            continue
        for s in suggest(parts[track["id"]]):
            name = key(track["id"], s)
            if name not in rejected:
                found.append(
                    {
                        "id": name,
                        "track": track["id"],
                        "bar": s.bar,
                        "slot": s.slot,
                        "length": s.length,
                        "pitch": s.pitch,
                        "was": s.was,
                        "support": s.support,
                        "of": s.of,
                        "bars": list(s.bars),
                        "elsewhere": elsewhere(parts, track["id"], s),
                    }
                )
    return found
