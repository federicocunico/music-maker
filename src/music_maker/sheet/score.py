"""The tab of a sheet, for the tracks as the user confirmed them, and the report of what is in doubt.

    arrange(staves, notes, answer, title)   score.json and report.json, as FORMATS.md describes them

A track is a staff, a tab, a staff with its tab, or the two staves of a piano. Everything that
depends on the answer is decided here, so that another tuning or a staff given to another track does
not read the sheet again.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
from itertools import accumulate, count

from ..types import KINDS
from . import stringing
from .drums import drum_of
from .filling import bar_rest
from .joining import OCTAVE, Joining, shift_of
from .lengths import QUARTER, bar_ticks, number
from .stringing import Voices
from .systems import TAB_LINES
from .tab import alone
from .tidy import tidy
from .writable import endings, left_out

MARKS = ("repeat_start", "repeat_end", "endings", "double", "section")
NOT_IN_A_BEAT = ("x", "notes")
ESTIMATED = "The tab shows no lengths, so those of this bar are an estimate."
TOO_MANY_LINES = "A number here stands on a line that is no string of this instrument, so it was left out."
PICKUP = "They were taken for a pickup, with rests before them."
NO_SLIDE = "A slide can be written only for an instrument with strings, so it was left out."
PITCHED = ("string", "fret", "pitch", "implied")
# Many of these are written in another key than they sound in, and so than the other instruments.
IN_OTHER_KEYS = ("winds", "trumpet", "sax")


def arrange(staves: dict, notes: dict, answer: dict, title: str) -> tuple[dict, dict]:
    """The score with the tracks of the answer, and what was read and doubted."""
    times = [tuple(bar["time"]) for bar in staves["bars"]]
    tempos = tempos_of(staves["bars"], answer["tempo"])
    lengths = [float(bar_ticks(time)) / QUARTER for time in times]
    seconds = [60 / tempo * quarters for tempo, quarters in zip(tempos, lengths, strict=True)]
    ids = count(1)
    tracks, doubts = [], []
    late = silence_before(notes, answer, times)
    for entry in answer["tracks"]:
        track = Track(entry, staves, notes, times, late)
        tracks.append(track.written(ids))
        doubts += track.doubts
    marks = [
        {"bar": i, **{k: bar[k] for k in MARKS if bar.get(k)}}
        for i, bar in enumerate(staves["bars"])
        if any(bar.get(k) for k in MARKS)
    ]
    doubts += [{"track": tracks[0]["id"], **doubt} for doubt in endings(marks)]
    score = {
        "source": "sheet",
        "title": title,
        "beats_per_bar": number(bar_ticks(times[0]) / QUARTER),
        "times": [list(time) for time in times],
        "tempos": tempos,
        "bar_times": [round(at, 6) for at in accumulate(seconds, initial=0)],
        "marks": marks,
        **keys_of(notes, answer),
        "tracks": tracks,
    }
    report = {
        "tracks": len(tracks),
        "bars": len(times),
        "notes": sum(len(beat["notes"]) for track in tracks for beat in beats_of(track)),
        "doubtful": len(doubts),
        "assumed": [],
        "doubts": [{"id": f"d{i}", **doubt} for i, doubt in enumerate(doubts, 1)],
        "repeats": any("repeat_end" in mark for mark in score["marks"]),
    }
    return score, report


def silence_before(notes: dict, answer: dict, times: Sequence[tuple[int, int]]) -> float:
    """The ticks before a pickup: what is played in a first bar that all staves leave short ends with it."""
    ends = set()
    for bar in (notes["staves"][staff][0] for entry in answer["tracks"] for staff in entry["staves"]):
        played = [voice for voice in bar["voices"] if has_notes(voice)] if bar else []
        if played and not bar.get("estimated"):
            # Notes of a tuplet can end between two ticks.
            ends.add(
                round(float(max(beat["start"] + beat["ticks"] for voice in played for beat in voice)), 3)
            )
    full = float(bar_ticks(times[0]))
    if len(times) == 1 or len(ends) != 1 or not 0 < min(ends) < full:
        return 0
    before = round(full - ends.pop(), 3)
    return int(before) if before.is_integer() else before


def tempos_of(bars: Sequence[dict], answered: float) -> list[float]:
    """The tempo of every bar. The answer stands for the first one printed, and holds from the beginning."""
    tempos, tempo, first = [], answered, True
    for bar in bars:
        if bar.get("tempo"):
            tempo, first = answered if first else bar["tempo"], False
        tempos.append(tempo)
    return tempos


def keys_of(notes: dict, answer: dict) -> dict:
    """The key of every bar, which a score has once for all tracks: the one that most staves show."""
    known = notes.get("keys", {})
    all_staves = [
        (entry["kind"], known[s]) for entry in answer["tracks"] for s in entry["staves"] if s in known
    ]
    staves = [own for kind, own in all_staves if kind not in IN_OTHER_KEYS] or [own for _, own in all_staves]
    if not staves:
        return {}
    shown = [Counter(key for key in bar if key is not None) for bar in zip(*staves, strict=True)]
    return {"keys": filled([votes.most_common(1)[0][0] if votes else None for votes in shown])}


def filled(values: Sequence) -> list:
    """Where nothing is known what was before holds, and at the start what comes first."""
    now, found = next((v for v in values if v is not None), None), []
    for value in values:
        now = now if value is None else value
        found.append(now)
    return found


def beats_of(track: dict) -> Iterator[dict]:
    for staff in (track, track.get("lower")):
        if staff:
            for voice in (staff["bars"], *staff.get("voices", ())):
                for bar in voice:
                    yield from bar


def has_notes(voice: Sequence[dict]) -> bool:
    return any(beat["notes"] for beat in voice)


class Track:
    """One track of the answer, made from the staves it names."""

    def __init__(
        self, entry: dict, staves: dict, notes: dict, times: Sequence[tuple[int, int]], late: float = 0
    ):
        """``late`` is the silence before a pickup, in ticks."""
        self.entry, self.staves, self.notes, self.times, self.late = entry, staves, notes, times, late
        self.kind = KINDS[entry["kind"]]
        self.drums = entry["kind"] == "drums"
        self.kinds = {staff["id"]: staff["kind"] for staff in staves["staves"]}
        self.tab = next((s for s in entry["staves"] if self.kinds[s] == "tab"), None)
        self.written_staves = [s for s in entry["staves"] if s != self.tab]
        self.capo = entry["capo"]
        self.strings = None if self.drums else entry["strings"]
        self.open = [string + self.capo for string in self.strings or ()]
        self.doubts: list[dict] = self.given_doubts()

    def given_doubts(self) -> list[dict]:
        """What reading its staves left in doubt. Where a staff has the lengths, those of the tab do not count."""
        found = []
        for doubt in [*self.staves["doubts"], *self.notes["doubts"]]:
            mine = doubt["staff"] in self.entry["staves"]
            if mine and doubt["reason"] == "length" and self.silent(doubt["bar"]):
                continue
            of_tab = doubt["staff"] == self.tab and self.written_staves and doubt["reason"] == "length"
            if not mine or (of_tab and self.shown(self.written_staves[0], doubt["bar"])):
                continue
            kept = {k: v for k, v in doubt.items() if k not in ("id", "staff")}
            if kept not in found:
                found.append(kept)
        return found

    def silent(self, bar: int) -> bool:
        """Is nothing played in a bar? Then its rests may be of any length."""
        shown = [voices["voices"] for staff in self.entry["staves"] if (voices := self.shown(staff, bar))]
        return not any(has_notes(voice) for voices in shown for voice in voices)

    def shown(self, staff: str | None, bar: int) -> dict | None:
        """What a staff has in a bar, or None where it is hidden."""
        return self.notes["staves"][staff][bar] if staff else None

    def written(self, ids: Iterator[int]) -> dict:
        """The track as it stands in the score."""
        track = {
            "id": self.entry["id"],
            "kind": self.entry["kind"],
            "name": self.entry["name"],
            "program": self.kind.program,
            "percussion": self.drums,
            "strings": self.strings,
            "capo": self.capo,
        }
        staves = [self.with_strings()] if self.strings else [self.plain(s) for s in self.written_staves]
        for doubt in (d for d in self.doubts if self.late and d["bar"] == 0 and "start" in d):
            doubt["start"] += self.late
        track |= self.staff(staves[0], ids) | self.clefs(0)
        if len(staves) > 1:
            track["lower"] = self.staff(staves[1], ids) | self.clefs(1)
        for doubt in (d for d in self.doubts if self.late and d["bar"] == 0 and d["reason"] == "length"):
            doubt["text"] += f" {PICKUP}"
        self.doubts = [
            {"track": track["id"], **doubt}
            for doubt in sorted(self.doubts, key=lambda d: (d["bar"], d.get("start", -1)))
        ]
        return track

    def clefs(self, index: int) -> dict:
        """The clef of every bar of a staff, where the sheet has one."""
        known = self.notes.get("clefs", {}).get(self.written_staves[index]) if self.written_staves else None
        return {"clefs": filled(known)} if known else {}

    def staff(self, bars: Sequence[Voices], ids: Iterator[int]) -> dict:
        """One staff of the score: its first voice and the further ones."""
        for beat in (beat for voice in bars[0] if has_notes(voice) for beat in voice):
            beat["start"] += self.late
        self.doubts += left_out(bars, self.heard)
        voices = []
        for v in range(max(1, *(len(bar) for bar in bars))):
            voice = [list(bar[v]) if v < len(bar) else [] for bar in bars]
            known = {doubt["bar"] for doubt in self.doubts if doubt["reason"] == "length"}
            self.doubts += [
                doubt
                for doubt in tidy(voice, self.times, main=v == 0)
                if doubt["reason"] != "length" or doubt["bar"] not in known
            ]
            voices.append([[self.finished(beat, ids) for beat in beats] for beats in voice])
        first, *further = voices
        further = [voice for voice in further if any(voice)]
        return {"bars": first} | ({"voices": further} if further else {})

    def finished(self, beat: dict, ids: Iterator[int]) -> dict:
        """A beat with the fields of the score only."""
        notes = []
        for note in beat["notes"]:
            made = {k: v for k, v in note.items() if k not in PITCHED}
            if not self.drums:
                made["pitch"] = self.heard(note)
            if "string" in note:
                made |= {"string": note["string"], "fret": note["fret"]}
            notes.append({"id": next(ids), **made, "confidence": 1})
        return {**{k: v for k, v in beat.items() if k not in NOT_IN_A_BEAT}, "notes": notes}

    def heard(self, note: dict) -> int | None:
        """The pitch that sounds, which a drum does not have."""
        if "string" in note:
            return self.open[note["string"]] + note["fret"]
        return note.get("pitch")

    # --- where the notes come from ------------------------------------------------

    def plain(self, staff: str) -> list[Voices]:
        """A staff without strings, as it is printed. A slur there is no hammer-on, and a slide from one
        note to the next needs a string."""
        bars = [self.copied(self.shown(staff, i), i) for i in range(len(self.times))]
        if self.drums and self.kinds[staff] == "staff":
            self.make_drums(staff, bars)
        beats = [(i, beat) for i, voices in enumerate(bars) for voice in voices for beat in voice]
        for bar, beat in beats:
            for note in beat["notes"]:
                note.pop("legato", None)
                if note.get("slide") in ("next", "legato"):
                    del note["slide"]
                    self.doubts.append(
                        {"bar": bar, "start": beat["start"], "reason": "sign", "text": NO_SLIDE}
                    )
        return bars

    def make_drums(self, staff: str, bars: Sequence[Voices]) -> None:
        """The user says that a staff with the clef of notes is one of drums."""
        clefs = self.notes.get("clefs", {}).get(staff) or [None] * len(bars)
        octave = self.notes.get("octaves", {}).get(staff, 0)
        for voices, clef in zip(bars, filled(clefs), strict=True):
            for beat in (beat for voice in voices for beat in voice):
                beat["notes"] = [drum_of(note, clef, octave) for note in beat["notes"]]

    def copied(self, bar: dict | None, index: int) -> Voices:
        if bar is None:
            return [[bar_rest(bar_ticks(self.times[index]))]]
        return [
            [
                {**beat, "notes": [dict(n) for n in beat["notes"] if n.get("pitch", 0) is not None]}
                for beat in v
            ]
            for v in bar["voices"]
        ]

    def with_strings(self) -> list[Voices]:
        """The tab, the staff or both. Notes that no tab gives a string to get one here."""
        staff = self.written_staves[0] if self.written_staves else None
        shift = self.shift(staff)
        joining = Joining(self.open, shift)
        bars = []
        for i in range(len(self.times)):
            written, numbers = self.shown(staff, i), self.shown(self.tab, i)
            if numbers and self.take_strings_away(numbers):
                self.doubts.append({"bar": i, "reason": "string", "text": TOO_MANY_LINES})
            if written and numbers:
                voices, doubts = joining.bar(written, numbers, self.unit(i))
                self.doubts += [{"bar": i, **doubt} for doubt in doubts]
            elif numbers:
                end = self.staves["bars"][i]["x1"]
                voices = alone(numbers, end, bar_ticks(self.times[i]))
                if numbers.get("estimated") and any(map(has_notes, voices)):
                    self.doubts.append({"bar": i, "reason": "estimated", "text": ESTIMATED})
            else:
                voices = self.copied(written, i)
            # Another staff of the same instrument is played by the same hands.
            others = [self.shown(other, i) for other in self.written_staves[1:]]
            voices = voices + [v for bar in others if bar for v in self.copied(bar, i) if has_notes(v)]
            bars.append(voices)
        self.sounding(bars, shift)
        lengths = [float(bar_ticks(time)) / QUARTER for time in self.times]
        starts = [0, *accumulate(lengths)][:-1]
        for chord, text in stringing.place(bars, starts, self.open, alone=self.tab is None):
            self.doubts.append({"bar": chord.bar, "start": chord.start, "reason": "string", "text": text})
        for beat in (beat for voices in bars for voice in voices for beat in voice):
            beat["notes"] = [n for n in beat["notes"] if "string" in n]
        return bars

    def take_strings_away(self, bar: dict) -> bool:
        """Leave out what stands on more lines than the instrument has strings, and say whether there is any."""
        found = False
        for beat in (beat for voice in bar["voices"] for beat in voice):
            left = [n for n in beat["notes"] if n.get("string", 0) < len(self.open)]
            found |= len(left) < len(beat["notes"])
            beat["notes"] = left
        return found

    def sounding(self, bars: Sequence[Voices], shift: int) -> None:
        """From here on every pitch is the sounding one."""
        for note in (n for voices in bars for voice in voices for beat in voice for n in beat["notes"]):
            if "string" in note:
                note["pitch"] = self.open[note["string"]] + note["fret"]
            else:
                # Held on after a bend it is printed where it sounds, but its string is still where it was.
                note["pitch"] = note.pop("bent_from", note["pitch"]) + shift

    def shift(self, staff: str | None) -> int:
        """From what the staff has to what sounds. A tab beside it tells, else the clef and the instrument."""
        if staff is None:
            return 0
        bars = self.notes["staves"]
        if self.tab:
            units = [self.unit(i) for i in range(len(self.times))]
            return shift_of(bars[staff], bars[self.tab], self.open, units)
        clef = self.notes.get("octaves", {}).get(staff, 0)
        return -OCTAVE if self.kind.fretted and not clef else 0

    def unit(self, bar: int) -> float:
        """The space of the staves in the system of a bar, which distances are measured with."""
        system = self.staves["systems"][self.staves["bars"][bar]["system"]]
        for staff in (*self.written_staves, self.tab):
            lines = system["staves"].get(staff, {}).get("lines") if staff else None
            if lines:
                space = (lines[-1] - lines[0]) / (len(lines) - 1)
                return space / TAB_LINES if staff == self.tab else space
        return 1.0
