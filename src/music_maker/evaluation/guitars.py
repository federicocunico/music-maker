"""Synthetic two-guitar recordings whose true division is known.

A rhythm part strums low chords and a lead part plays a higher line. Each case
places them differently in the stereo image, as mixes do:

- panned: rhythm on the left, lead on the right;
- slightly panned: the same, closer to the middle;
- centred: both in the middle with a different sound and register;
- doubled: panned, then both play the same riff together for a while;
- alike: both in the middle with the same sound and a similar register.

Notes come as a transcription would give them: one note for a unison pair.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..refine.guitars import divide, features

RATE = 44100


@dataclass
class Case:
    name: str
    audio: np.ndarray  # stereo
    notes: list[dict]
    # Part of each note: 0 rhythm, 1 lead, 2 both (doubled).
    truth: list[int]


def tone(pitch: int, seconds: float, bright: float) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    hz = 440 * 2 ** ((pitch - 69) / 12)
    out = sum(np.sin(2 * np.pi * k * hz * t) / k**bright * np.exp(-t * (1.5 + 0.4 * k)) for k in range(1, 14))
    return out * np.exp(-t * 2.0)


def place(out: np.ndarray, start: float, sound: np.ndarray, pan: float) -> None:
    """Add a sound at ``pan`` from -1 (left) to 1 (right), with constant power."""
    angle = (pan + 1) * np.pi / 4
    a = round(start * RATE)
    b = min(len(out), a + len(sound))
    out[a:b, 0] += np.cos(angle) * sound[: b - a]
    out[a:b, 1] += np.sin(angle) * sound[: b - a]


RHYTHM = [(40, 47, 52), (45, 52, 57), (43, 50, 55), (38, 45, 50)]
LEAD = [64, 67, 69, 71, 72, 71, 69, 67]


def case(
    name: str,
    rhythm_pan: float,
    lead_pan: float,
    rhythm_bright: float,
    lead_bright: float,
    lead_shift: int = 0,
    doubled_from: float | None = None,
    seconds: float = 16.0,
    seed: int = 0,
) -> Case:
    rng = np.random.default_rng(seed)
    out = np.zeros((round(seconds * RATE), 2))
    notes, truth = [], []
    beat = 0.5
    for i in range(int(seconds / beat)):
        t = i * beat
        together = doubled_from is not None and t >= doubled_from
        chord = RHYTHM[(i // 4) % len(RHYTHM)]
        if together:
            # Both guitars play the same riff, one on each side.
            pitch = chord[0] + (0, 7, 12, 7)[i % 4]
            for pan, bright in ((rhythm_pan, rhythm_bright), (lead_pan, lead_bright)):
                place(out, t, tone(pitch, beat, bright) * 0.5, pan)
            notes.append({"onset": t, "offset": t + beat, "pitch": pitch})
            truth.append(2)
            continue
        if i % 2 == 0:
            for p in chord:
                place(out, t + 0.01 * rng.random(), tone(p, beat * 2, rhythm_bright) * 0.35, rhythm_pan)
                notes.append({"onset": t, "offset": t + beat * 2, "pitch": p})
                truth.append(0)
        lead = LEAD[i % len(LEAD)] + lead_shift
        place(out, t + beat / 2, tone(lead, beat / 2, lead_bright) * 0.5, lead_pan)
        notes.append({"onset": t + beat / 2, "offset": t + beat, "pitch": lead})
        truth.append(1)
    out += rng.normal(0, 0.001, out.shape)
    order = np.argsort([n["onset"] for n in notes], kind="stable")
    notes = [notes[i] for i in order]
    truth = [truth[i] for i in order]
    for i, n in enumerate(notes):
        n["id"] = i
    return Case(name, (out / np.abs(out).max() * 0.6).astype(np.float32), notes, truth)


def cases() -> list[Case]:
    return [
        case("panned", -0.7, 0.7, 1.0, 1.0),
        case("slightly panned", -0.3, 0.3, 1.0, 1.0),
        case("centred", 0.0, 0.0, 0.9, 2.2),
        case("doubled", -0.8, 0.8, 1.2, 1.2, doubled_from=10.0),
        case("alike", 0.0, 0.0, 1.2, 1.2, lead_shift=-17),
    ]


@dataclass
class Outcome:
    name: str
    right: float  # share of single-guitar notes in the right part
    doubled_found: float  # share of doubled notes inside a passage reported as doubled
    unclear: bool  # the whole recording was reported as not dividable

    def line(self) -> str:
        return (
            f"{self.name}: {self.right:.0%} of the notes in the right part, "
            f"{self.doubled_found:.0%} of the doubled notes found, "
            f"{'reported as not dividable' if self.unclear else 'divided'}"
        )


def outcome(c: Case) -> Outcome:
    values = features(c.notes, c.audio, RATE)
    division = divide(c.notes, values, 2)
    single = [i for i, t in enumerate(c.truth) if t < 2]
    labels = np.array(division.labels)
    truth = np.array(c.truth)
    # In the middle, which guitar is "1" is a matter of naming: count the better way.
    same = np.mean(labels[single] == truth[single]) if single else 0.0
    swapped = np.mean(labels[single] == 1 - truth[single]) if single else 0.0
    together = [i for i, t in enumerate(c.truth) if t == 2]
    inside = [
        i
        for i in together
        if any(
            p["kind"] == "doubled" and p["start"] <= c.notes[i]["onset"] <= p["end"]
            for p in division.passages
        )
    ]
    return Outcome(
        c.name,
        float(max(same, swapped)),
        len(inside) / len(together) if together else 0.0,
        any(p["kind"] == "unclear" for p in division.passages),
    )
