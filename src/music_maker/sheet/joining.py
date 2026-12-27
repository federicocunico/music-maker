"""A staff and the tab under it, joined: lengths and ties from the one, strings and frets from the other.

    joining = Joining(strings, shift)                 for each track, kept through the whole sheet
    voices, doubts = joining.bar(staff, tab, unit)    for each bar, both as notes.json has them

The two are matched by where they stand and checked by their pitch at every beat. Where they differ the
tab is right, and the beat is marked with both readings.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field

from .stringing import name_of

# Two that belong together stand this near, in spaces of the staves. The next is what it costs to leave
# one alone, and the last what it costs to join two that share no pitch.
NEAR, ALONE, OTHER = 2.0, 1.5, 0.9
OCTAVE = 12
# Two numbers of a tab this near lie over each other.
OVERLAP = 0.6
# What the staff may write higher than the string sounds by itself.
MOVED = ("harmonic", "bend")
OWN = ("string", "fret", "pitch", "bent_from", "tie", "dead", "ghost", "place", "shape", "implied")
SHAPE = ("value", "dots", "tuplet", "start", "ticks", "x", "notes", "grace")


@dataclass
class Moment:
    """What starts together on the staff, in one voice or in more."""

    x: float
    grace: bool
    entries: list[dict] = field(default_factory=list)

    @property
    def notes(self) -> list[dict]:
        return [note for entry in self.entries for note in entry["notes"]]


@dataclass
class Joining:
    strings: Sequence[int]  # the open ones as they sound, with the capo
    shift: int  # from what is written on the staff to what sounds
    last: dict[int, dict] = field(default_factory=dict)  # the last note at each written pitch
    muted: list[dict] = field(default_factory=list)  # the dead notes of the beat before
    before: list[dict] = field(default_factory=list)  # all the notes of that beat

    def bar(self, staff: dict, tab: dict, unit: float) -> tuple[list[list[dict]], list[dict]]:
        """The voices of one bar, and the doubts about the beats where the two differ."""
        voices = [
            [{**entry, "notes": [dict(n) for n in entry["notes"]]} for entry in v] for v in staff["voices"]
        ]
        moments = moments_of(voices)
        numbers = together([e for voice in tab["voices"] for e in voice if e["notes"]], unit)
        partner = self.matched(moments, numbers, unit)
        doubts: list[dict] = []
        for moment in moments:
            here = partner.get(id(moment))
            problems = self.beat(moment, here)
            doubts += [doubt(moment.entries[0]["start"], text) for text in problems]
        used = {id(entry) for entry in partner.values()}
        for entry in numbers:
            if id(entry) not in used:
                before = [m for m in moments if m.x <= entry["x"]]
                start = before[-1].entries[0]["start"] if before else 0
                doubts.append(
                    doubt(start, f"The tab has {self.said(entry['notes'])} here and the staff nothing.")
                )
        return voices, doubts

    # --- which belong together -----------------------------------------------------

    def matched(self, moments: Sequence[Moment], numbers: Sequence[dict], unit: float) -> dict[int, dict]:
        """The entry of the tab for each moment, by its id: the cheapest way to pair them in their order."""
        rows, columns = len(moments), len(numbers)
        costs = [[(ALONE * (i + j), 0) for j in range(columns + 1)] for i in range(rows + 1)]
        for i in range(1, rows + 1):
            for j in range(1, columns + 1):
                pair = self.cost(moments[i - 1], numbers[j - 1], unit)
                costs[i][j] = min(
                    (costs[i - 1][j - 1][0] + pair, 1),
                    (costs[i - 1][j][0] + ALONE, 2),
                    (costs[i][j - 1][0] + ALONE, 3),
                )
        found, i, j = {}, rows, columns
        while i and j:
            step = costs[i][j][1]
            if step == 1:
                found[id(moments[i - 1])] = numbers[j - 1]
            i, j = i - (step != 3), j - (step != 2)
        # Two voices of a bar that does not add up seem to start apart, and share their numbers all the same.
        for moment in moments:
            if id(moment) not in found and (beside := self.beside(moment, numbers, unit)):
                found[id(moment)] = beside
        return found

    def cost(self, moment: Moment, entry: dict, unit: float) -> float:
        away = abs(moment.x - entry["x"]) / unit
        if away > NEAR or moment.grace != bool(entry.get("grace")):
            return 2 * ALONE + 1
        written = {fingered(n) + self.shift for n in moment.notes if not n.get("dead")}
        same = any(n.get("dead") or self.sound(n) in written for n in entry["notes"])
        return away / NEAR + (0 if same or not written else OTHER)

    def beside(self, moment: Moment, numbers: Sequence[dict], unit: float) -> dict | None:
        near = [e for e in numbers if self.cost(moment, e, unit) < 0.6]
        return min(near, key=lambda e: abs(e["x"] - moment.x), default=None)

    # --- one beat ------------------------------------------------------------------

    def sound(self, note: dict) -> int:
        return self.strings[note["string"]] + note["fret"]

    def beat(self, moment: Moment, entry: dict | None) -> list[str]:
        """Write the strings and frets of the tab on the beats of the staff. Returns what differs."""
        left = list(entry["notes"]) if entry else []
        beats = [(e, list(e["notes"])) for e in moment.entries]
        problems = list(self.brackets(left, moment.notes))
        for e, _ in beats:
            e["notes"] = []
            e |= {k: v for k, v in (entry or {}).items() if k not in SHAPE}
        for e, heads in beats:
            self.exact(e, heads, left)
        for e, heads in beats:
            self.held(e, heads)
        problems += self.others(beats, left)
        self.remember(moment)
        return problems

    def brackets(self, left: Sequence[dict], heads: Sequence[dict]) -> Iterator[str]:
        """A number in brackets at the start of a bar that seems held over, though the staff shows no tie."""
        if any(h["tie"] for h in heads) and sum(n["tie"] for n in left) >= len(heads):
            for head in heads:  # brackets on both, and an arc over the chord: all of it is held
                head["tie"] = True
                head.pop("ghost", None)
        for number in (n for n in left if n["tie"] and "implied" not in n):
            same = [h for h in heads if not h.get("dead") and h["pitch"] + self.shift == self.sound(number)]
            if same and not number.get("dead") and not any(h["tie"] or h.get("ghost") for h in same):
                same[0]["tie"] = True
                name = name_of(self.sound(number))
                yield f"The tab has {name} in brackets, as if held over, and the staff shows no tie."

    def exact(self, beat: dict, heads: list[dict], left: list[dict]) -> None:
        """Heads whose pitch or cross the tab has too."""
        for head in list(heads):
            for number in left:
                if head.get("dead") or number.get("dead"):
                    same = bool(head.get("dead")) == bool(number.get("dead"))
                else:
                    same = self.sound(number) == fingered(head) + self.shift
                if same:
                    write(beat, number, head)
                    drop(heads, head)
                    drop(left, number)
                    break

    def held(self, beat: dict, heads: list[dict]) -> None:
        """Tied heads that the tab does not print again keep the string they had."""
        taken = {n["string"] for n in beat["notes"]}
        for head in list(heads):
            if head.get("dead"):
                known = next((n for n in self.muted if n["string"] not in taken), None)
            else:
                known = self.last.get(head["pitch"]) if head["tie"] else None
            if known and known["string"] not in taken:
                kept = {k: known[k] for k in ("string", "fret", "dead") if k in known}
                write(beat, kept, {**head, "tie": True})
                taken.add(known["string"])
                drop(heads, head)

    def others(self, beats: Sequence[tuple[dict, list[dict]]], left: list[dict]) -> list[str]:
        """What only one of the two has, or both with another pitch. A bend, a dive or a harmonic is no
        difference."""
        problems = []
        for beat, heads in beats:
            moved = [
                n
                for n in left
                if "bar" in beat or any(sign in n for sign in MOVED) or (n["tie"] and self.is_bent(n))
            ]
            for number in moved[: len(heads)]:
                head = min(heads, key=lambda h: abs(h.get("pitch", 0) + self.shift - self.sound(number)))
                # The staff writes where the string is bent to, so it cannot show that the note is the same.
                write(beat, number, {**head, "tie": head["tie"] or number["tie"]})
                drop(heads, head)
                drop(left, number)
        double = {n["pitch"] for beat, _ in beats for n in beat["notes"] if "pitch" in n}
        for beat, heads in beats:
            for head in [h for h in heads if h.get("pitch") in double and len(beats) > 1]:
                self.share(beat, beats, head)
                drop(heads, head)
        # What the tab only implies, because a stem there has no numbers, the staff knows better.
        left[:] = [n for n in left if "implied" not in n]
        missing = [h for _, heads in beats for h in heads]
        if left or missing:
            problems.append(self.difference(left, missing))
        for beat, heads in beats:
            for number in left[: len(heads) or len(left)] if heads or beat is beats[-1][0] else []:
                write(beat, number, {"tie": number["tie"]})
                drop(left, number)
            if not beat["notes"]:
                # The tab has nothing at all here: what the staff has gets its strings later.
                beat["notes"] = [{**head, "unplaced": True} for head in heads]
        return problems

    def is_bent(self, number: dict) -> bool:
        """Is this number that is held over still bent? The staff then shows the pitch it is bent to."""
        return any(n["string"] == number["string"] and "bend" in n for n in self.before)

    def share(self, beat: dict, beats: Sequence[tuple[dict, list[dict]]], head: dict) -> None:
        """Two voices that play one note have it on one string, which is printed once."""
        other = next(n for b, _ in beats for n in b["notes"] if n.get("pitch") == head["pitch"])
        write(beat, {**other}, head)

    def difference(self, left: Sequence[dict], missing: Sequence[dict]) -> str:
        written = " and ".join(
            name_of(h["pitch"] + self.shift) if not h.get("dead") else "a dead note" for h in missing
        )
        if not left:
            return f"The staff has {written} here and the tab does not."
        if not missing:
            return f"The tab has {self.said(left)} here and the staff does not."
        return f"The tab has {self.said(left)} here and the staff {written}."

    def said(self, notes: Iterable[dict]) -> str:
        return " and ".join("a dead note" if n.get("dead") else name_of(self.sound(n)) for n in notes)

    def remember(self, moment: Moment) -> None:
        notes = [n for n in moment.notes if "string" in n]
        self.muted = [n for n in notes if n.get("dead")]
        self.before = notes
        self.last |= {n.get("pitch", self.sound(n) - self.shift): n for n in notes if not n.get("dead")}


def fingered(head: dict) -> int:
    """The pitch that a string has by itself where the staff writes the one it is bent to."""
    return head.get("bent_from", head.get("pitch"))


def write(beat: dict, number: dict, head: dict) -> None:
    """One note of the score, still with the pitch of the staff. The staff knows what is held over."""
    note = {k: v for k, v in head.items() if k not in OWN} | {
        k: v for k, v in number.items() if k not in ("tie", "implied")
    }
    note["tie"] = bool(head["tie"])
    if note["tie"]:
        note.pop("ghost", None)  # the brackets only say that it is held over
    elif head.get("ghost") or number.get("tie"):
        note["ghost"] = True  # a number in brackets, which only the staff could explain
    if "pitch" in head:
        note["pitch"] = head["pitch"]
    beat["notes"].append(note)


def drop(items: list[dict], item: dict) -> None:
    items[:] = [other for other in items if other is not item]


def together(entries: Iterable[dict], unit: float) -> list[dict]:
    """The entries of a tab from the left. Numbers over each other are one: a chord that no hand can play."""
    found: list[dict] = []
    for entry in sorted(entries, key=lambda e: e["x"]):
        before = found[-1] if found else None
        if before and entry["x"] - before["x"] < OVERLAP * unit and entry.get("grace") == before.get("grace"):
            found[-1] = {**entry, **before, "notes": [*before["notes"], *entry["notes"]]}
        else:
            found.append(entry)
    return found


def moments_of(voices: Sequence[Sequence[dict]]) -> list[Moment]:
    """The beats of a bar that start together, from the left. Rests are left out."""
    found: dict[object, Moment] = {}
    for number, voice in enumerate(voices):
        for i, entry in enumerate(voice):
            if entry["notes"]:
                grace = bool(entry.get("grace"))
                key = (number, i) if grace else entry["start"]
                found.setdefault(key, Moment(entry["x"], grace)).entries.append(entry)
    return sorted(found.values(), key=lambda m: m.x)


def shift_of(
    staff: Iterable[dict | None],
    tab: Iterable[dict | None],
    open_strings: Sequence[int],
    units: Iterable[float],
) -> int:
    """How far what is written on a staff is from what its tab sounds, which most of the beats agree on.

    A guitar is written an octave higher, or as it sounds, or as it is fingered with a capo, and a wind
    instrument may be written in its own key. ``units`` are the spaces of the staves in every bar.
    """
    counts = {-OCTAVE: 0}  # the first of equals
    for written, numbers, unit in zip(staff, tab, units, strict=True):
        if not written or not numbers:
            continue
        entries = [e for voice in numbers["voices"] for e in voice if e["notes"]]
        for moment in moments_of(written["voices"]):
            here = min(entries, key=lambda e: abs(e["x"] - moment.x), default=None)
            if here is None or abs(here["x"] - moment.x) > NEAR * unit:
                continue
            sounds = sorted(open_strings[n["string"]] + n["fret"] for n in here["notes"] if not n.get("dead"))
            heads = sorted(n["pitch"] for n in moment.notes if not n.get("dead"))
            if len(sounds) == len(heads):
                for sound, head in zip(sounds, heads, strict=True):
                    counts[sound - head] = counts.get(sound - head, 0) + 1
    return max(counts, key=lambda shift: counts[shift])


def doubt(start: float, text: str) -> dict:
    return {"start": start, "reason": "disagree", "text": text}
