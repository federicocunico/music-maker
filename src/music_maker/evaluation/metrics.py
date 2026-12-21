"""How many notes are right: precision, recall and F1 against known notes.

A note is right when its pitch is within half a semitone and its onset within
50 ms of a reference note, as in MIREX. Offsets are ignored: a tab writes note
lengths on a grid, and players disagree about them anyway.

Notes are dicts with ``onset``, ``offset``, ``pitch`` and ``track``. The track
is an instrument class (see ``CLASSES``), so that a piano heard as an organ is
still on the right track. Drum hits use ``track`` "drums" and one pitch per
family of pieces; they get their own row and stay out of the totals, where
their pitches would mix with low bass notes.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import mir_eval
import numpy as np

TOLERANCE = 0.05
# The shortest note mir_eval accepts; offsets are not scored.
MIN_LENGTH = 0.01

# Lineup kinds and the instrument class they are scored as.
CLASSES = {
    "guitar": "guitar",
    "bass": "bass",
    "drums": "drums",
    "voice": "voice",
    "backing_voice": "voice",
    "winds": "winds",
    "trumpet": "winds",
    "trombone": "winds",
    "sax": "winds",
    "piano": "keys",
    "organ": "keys",
    "synth": "keys",
    "strings": "strings",
}
# One pitch for each family of drum pieces.
DRUM_FAMILIES = {"kick": 36, "snare": 38, "hihat": 42, "toms": 45, "cymbal": 49}


def class_of_program(program: int, percussion: bool = False) -> str:
    """The instrument class of a General MIDI program."""
    if percussion:
        return "drums"
    for top, name in (
        (24, "keys"),  # pianos, chromatic percussion, organs
        (32, "guitar"),
        (40, "bass"),
        (52, "strings"),
        (55, "voice"),  # choir and voice
        (56, "strings"),  # orchestra hit
        (80, "winds"),  # brass, reeds, pipes
        (104, "keys"),  # synths
        (112, "guitar"),  # sitar, banjo, shamisen, koto, kalimba
    ):
        if program < top:
            return name
    return "other"


@dataclass
class Counts:
    reference: int = 0
    found: int = 0
    right: int = 0

    def add(self, other: Counts) -> None:
        self.reference += other.reference
        self.found += other.found
        self.right += other.right

    @property
    def precision(self) -> float:
        return self.right / self.found if self.found else 0.0

    @property
    def recall(self) -> float:
        return self.right / self.reference if self.reference else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    def as_json(self) -> dict:
        return {
            "reference": self.reference,
            "found": self.found,
            "right": self.right,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
        }


@dataclass
class Result:
    tracks: dict[str, Counts] = field(default_factory=dict)
    # Pitched notes, right only when on the right track.
    with_tracks: Counts = field(default_factory=Counts)
    # Pitched notes, wherever they are written.
    without_tracks: Counts = field(default_factory=Counts)
    # Pitched notes that are wrong only by one or more octaves.
    octave_errors: int = 0

    def add(self, other: Result) -> None:
        for name, counts in other.tracks.items():
            self.tracks.setdefault(name, Counts()).add(counts)
        self.with_tracks.add(other.with_tracks)
        self.without_tracks.add(other.without_tracks)
        self.octave_errors += other.octave_errors

    @property
    def octave_share(self) -> float:
        """Octave errors among the notes found."""
        return self.octave_errors / self.without_tracks.found if self.without_tracks.found else 0.0

    def as_json(self) -> dict:
        return {
            "tracks": {name: c.as_json() for name, c in sorted(self.tracks.items())},
            "with_tracks": self.with_tracks.as_json(),
            "without_tracks": self.without_tracks.as_json(),
            "octave_errors": self.octave_errors,
        }


def matches(reference: list[dict], found: list[dict], shift: int = 0) -> list[tuple[int, int]]:
    """Pairs of (reference, found) indexes, each note used once."""
    if not reference or not found:
        return []

    def arrays(notes: list[dict], transpose: int = 0) -> tuple[np.ndarray, np.ndarray]:
        onsets = np.array([n["onset"] for n in notes], dtype=float)
        offsets = np.maximum(np.array([n["offset"] for n in notes], dtype=float), onsets + MIN_LENGTH)
        pitches = np.array([n["pitch"] + transpose for n in notes], dtype=float)
        return np.stack([onsets, offsets], axis=1), mir_eval.util.midi_to_hz(pitches)

    ref_intervals, ref_pitches = arrays(reference)
    found_intervals, found_pitches = arrays(found, shift)
    return mir_eval.transcription.match_notes(
        ref_intervals,
        ref_pitches,
        found_intervals,
        found_pitches,
        onset_tolerance=TOLERANCE,
        offset_ratio=None,
    )


def count(reference: list[dict], found: list[dict]) -> Counts:
    return Counts(len(reference), len(found), len(matches(reference, found)))


def octave_errors(reference: list[dict], found: list[dict]) -> int:
    """Found notes that match no reference note, but would one or two octaves away."""
    paired = matches(reference, found)
    reference = [n for i, n in enumerate(reference) if i not in {r for r, _ in paired}]
    found = [n for i, n in enumerate(found) if i not in {f for _, f in paired}]
    errors = 0
    for shift in (12, -12, 24, -24):
        paired = matches(reference, found, shift)
        errors += len(paired)
        reference = [n for i, n in enumerate(reference) if i not in {r for r, _ in paired}]
        found = [n for i, n in enumerate(found) if i not in {f for _, f in paired}]
    return errors


def unisons(notes: list[dict]) -> list[dict]:
    """The notes, with those of the same pitch that start together written once."""
    kept: list[dict] = []
    latest: dict[int, float] = {}
    for note in sorted(notes, key=lambda n: (n["onset"], n["pitch"])):
        if note["onset"] - latest.get(note["pitch"], -1e9) > TOLERANCE:
            latest[note["pitch"]] = note["onset"]
            kept.append(note)
    return kept


def score(reference: list[dict], found: list[dict], elsewhere: list[dict] | None = None) -> Result:
    """Compare found notes with the reference, track by track and all together.

    When the reference covers only some tracks, ``elsewhere`` holds the notes
    found on the others. They count only without tracks, and only when they
    match: a right note written on the wrong track is still a right note, but
    the reference cannot tell whether the rest of those tracks is right.
    """
    by_track: dict[str, tuple[list[dict], list[dict]]] = defaultdict(lambda: ([], []))
    for note in reference:
        by_track[note["track"]][0].append(note)
    for note in found:
        by_track[note["track"]][1].append(note)
    result = Result()
    for name, (mine, theirs) in sorted(by_track.items()):
        result.tracks[name] = count(mine, theirs)
        if name != "drums":
            result.with_tracks.add(result.tracks[name])
    # Without tracks, a note that several instruments play together is one note.
    pitched_reference = unisons([n for n in reference if n["track"] != "drums"])
    pitched = unisons([n for n in found if n["track"] != "drums"])
    others = unisons([n for n in elsewhere or [] if n["track"] != "drums"])
    paired = matches(pitched_reference, pitched + others)
    used_elsewhere = int(sum(j >= len(pitched) for _, j in paired))
    result.without_tracks = Counts(len(pitched_reference), len(pitched) + used_elsewhere, len(paired))
    result.octave_errors = octave_errors(pitched_reference, pitched)
    return result
