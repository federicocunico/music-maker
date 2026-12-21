"""Synthetic plucked-string examples with known techniques, to measure the technique finder.

Each example is a short phrase played alone, as notes look after transcription:
a bend or slide is two notes, the second one starting halfway through the glide.
Synthetic strings are easier than real ones, so these figures are an upper bound.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from ..refine.techniques import TECHNIQUES, analyse

RATE = 44100
# The thresholds were chosen on the phrases of seed 7; reports use other phrases.
TUNED_ON = 7
HELD_OUT = 2027


@dataclass
class Example:
    name: str
    audio: np.ndarray
    notes: list[dict]
    truth: set[tuple[str, tuple[int, ...]]]
    fretted: bool = True


@dataclass
class Segment:
    """A stretch of one string: its pitch over time, and whether it starts with a pick."""

    start: float
    end: float
    pitch: object  # semitones, or a function of the time since the segment start
    picked: bool = True
    muted: bool = False


@dataclass
class Phrase:
    segments: list[Segment] = field(default_factory=list)

    def render(self, rng: np.random.Generator, length: float) -> np.ndarray:
        n = round(length * RATE)
        t = np.arange(n) / RATE
        out = np.zeros(n)
        pitch = np.full(n, np.nan)
        envelope = np.zeros(n)
        dark = np.zeros(n)
        level = 0.0
        for s in self.segments:
            a, b = round(s.start * RATE), round(s.end * RATE)
            local = t[a:b] - s.start
            pitch[a:b] = s.pitch(local) if callable(s.pitch) else s.pitch
            tau = 0.05 if s.muted else 0.9
            start_level = 1.0 if s.picked else level * 0.85
            envelope[a:b] = start_level * np.exp(-local / tau)
            dark[a:b] = 2.6 if s.muted else 1.2
            level = envelope[b - 1]
            if s.picked:
                burst = min(b - a, round(0.004 * RATE))
                out[a : a + burst] += rng.normal(0, 0.15, burst)
        sounding = ~np.isnan(pitch)
        hz = 440 * 2 ** ((np.nan_to_num(pitch, nan=60) - 69) / 12)
        phase = np.cumsum(2 * np.pi * hz / RATE)
        for k in range(1, 13):
            out += np.where(sounding, envelope * np.sin(k * phase) / k**dark, 0)
        out += rng.normal(0, 0.002, n)
        return (out / max(np.abs(out).max(), 1e-9) * 0.5).astype(np.float32)[:, None]


def glide(start: int, end: int, at: float, length: float, steps: bool):
    """A pitch from ``start`` to ``end`` beginning ``at`` seconds in; by frets if ``steps``."""

    def pitch(t: np.ndarray) -> np.ndarray:
        x = np.clip((t - at) / length, 0, 1)
        if steps:
            frets = abs(end - start)
            x = np.floor(x * frets + 0.5) / frets
        else:
            x = 0.5 - 0.5 * np.cos(np.pi * x)
        return start + (end - start) * x

    return pitch


def examples(seed: int = TUNED_ON, each: int = 12) -> list[Example]:
    rng = np.random.default_rng(seed)
    found = []

    def add(name, phrase, notes, truth, length, fretted=True):
        for i, n in enumerate(notes):
            n["id"] = i
        found.append(Example(name, phrase.render(rng, length), notes, truth, fretted))

    for _ in range(each):
        p = int(rng.integers(52, 72))
        d = int(rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5]))
        phrase = Phrase([Segment(0.1, 0.5, p), Segment(0.5, 0.9, p + d)])
        add("picked", phrase, [note(0.1, 0.5, p), note(0.5, 0.9, p + d)], set(), 1.0)

        d = int(rng.choice([1, 2, 2, 3]))
        rise, at = float(rng.uniform(0.06, 0.14)), 0.2
        phrase = Phrase([Segment(0.1, 0.8, glide(p, p + d, at, rise, False))])
        mid = 0.1 + at + rise / 2
        add("bend", phrase, [note(0.1, mid, p), note(mid, 0.8, p + d)], {("bend", (0, 1))}, 0.9)

        d = int(rng.choice([-7, -5, -4, -3, 3, 4, 5, 7]))
        span = float(rng.uniform(0.06, 0.12))
        phrase = Phrase([Segment(0.1, 0.8, glide(p, p + d, 0.25, span, True))])
        mid = 0.1 + 0.25 + span / 2
        add("slide", phrase, [note(0.1, mid, p), note(mid, 0.8, p + d)], {("slide", (0, 1))}, 0.9)

        d = int(rng.choice([1, 2, 3, 4]))
        up = bool(rng.integers(2))
        first, second = (p, p + d) if up else (p + d, p)
        phrase = Phrase([Segment(0.1, 0.4, first), Segment(0.4, 0.8, second, picked=False)])
        truth = {("hammer" if up else "pull", (0, 1))}
        add("hammer or pull", phrase, [note(0.1, 0.4, first), note(0.4, 0.8, second)], truth, 0.9)

        rate, depth = float(rng.uniform(4.5, 7.5)), float(rng.uniform(0.25, 0.5))
        phrase = Phrase(
            [
                Segment(
                    0.1,
                    0.9,
                    lambda t, p=p, r=rate, d=depth: (
                        p + d * np.sin(2 * np.pi * r * t) * np.clip(t / 0.15, 0, 1)
                    ),
                )
            ]
        )
        add("vibrato", phrase, [note(0.1, 0.9, p)], {("vibrato", (0,))}, 1.0)

        phrase = Phrase([Segment(0.1, 0.9, p)])
        add("held", phrase, [note(0.1, 0.9, p)], set(), 1.0)

        times = [0.1 + 0.25 * i for i in range(8)]
        muted = [i >= 4 for i in range(8)]
        pitches = [p + int(rng.integers(-2, 3)) for _ in times]
        phrase = Phrase(
            [Segment(t, t + 0.25, q, muted=m) for t, q, m in zip(times, pitches, muted, strict=True)]
        )
        notes = [note(t, t + 0.25, q) for t, q in zip(times, pitches, strict=True)]
        add("palm mute", phrase, notes, {("palm_mute", (i,)) for i in range(4, 8)}, 2.3)

        b = int(rng.integers(31, 43))
        d = int(rng.choice([-5, -3, 2, 3, 5]))
        phrase = Phrase([Segment(0.1, 0.9, glide(b, b + d, 0.3, 0.1, True))])
        add(
            "bass slide",
            phrase,
            [note(0.1, 0.45, b), note(0.45, 0.9, b + d)],
            {("slide", (0, 1))},
            1.0,
            False,
        )
    return found


def note(onset: float, offset: float, pitch: int) -> dict:
    return {"onset": onset, "offset": offset, "pitch": pitch}


@dataclass
class Score:
    right: int = 0
    wrong: int = 0
    missed: int = 0

    @property
    def precision(self) -> float:
        return self.right / (self.right + self.wrong) if self.right + self.wrong else 0.0

    @property
    def recall(self) -> float:
        return self.right / (self.right + self.missed) if self.right + self.missed else 0.0


def measure(found_examples: list[Example] | None = None) -> dict[str, Score]:
    """Precision and recall of each technique over the synthetic examples."""
    scores: dict[str, Score] = defaultdict(Score)
    for example in found_examples or examples():
        found = {(f.technique, f.notes) for f in analyse(example.audio, RATE, example.notes, example.fretted)}
        for item in found:
            if item in example.truth:
                scores[item[0]].right += 1
            else:
                scores[item[0]].wrong += 1
        for item in example.truth - found:
            scores[item[0]].missed += 1
    return {t: scores[t] for t in TECHNIQUES}
