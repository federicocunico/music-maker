"""Divide the notes of several guitars into parts.

Each note gets three features from the guitar stem at its harmonics: where it
sits between left and right, how bright it sounds, and its register. Notes are
grouped by those features into as many parts as the lineup has guitars; then
each note leans towards the part of its neighbours, so that phrases stay whole.

A division is proposed only when the groups sit in different places between left
and right, as mixes usually put two guitars. Guitars in the same place are left
to the user, and so are passages where panned guitars play the same notes, which
then sound in the middle.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

SR, HOP, LOW, BINS = 22050, 256, 24, 96
HARMONICS = (0, 12, 19, 24, 28, 31)
# Parts closer than this in stereo position (-1 left to 1 right) are not divided.
DIFFERENT_PAN = 0.25
# A division is kept only when the typical note clearly belongs to its part. On
# synthetic mixes clear divisions give 0.96, two alike guitars 0.46.
CLEAR = 0.7
# Notes whose stereo position is this close to the middle, while the parts are
# far apart, are both guitars playing together.
MIDDLE = 0.35
# Parts at least this far apart in stereo position count as panned.
PANNED = 0.6
# Notes this many seconds apart, and this many semitones, pull on each other.
NEAR_TIME, NEAR_PITCH = 1.0, 7.0


@dataclass
class Division:
    labels: list[int]  # part of each note, from 0; -1 for notes in an unclear passage
    sure: list[float]  # how clearly each note belongs to its part, 0..1
    passages: list[dict] = field(default_factory=list)  # {kind: doubled|unclear, start, end}
    centres: list[dict] = field(default_factory=list)  # pan, tone and register of each part


def features(notes: list[dict], audio: np.ndarray, rate: int) -> np.ndarray:
    """Per note: stereo position (-1 left, 1 right), brightness, pitch."""
    import librosa

    stereo = (
        audio
        if audio.ndim == 2 and audio.shape[1] == 2
        else np.repeat(audio.reshape(len(audio), -1)[:, :1], 2, 1)
    )
    spectra = []
    for channel in (0, 1):
        mono = librosa.resample(stereo[:, channel].astype(np.float32), orig_sr=rate, target_sr=SR)
        cqt = librosa.cqt(mono, sr=SR, hop_length=HOP, fmin=librosa.midi_to_hz(LOW), n_bins=BINS)
        spectra.append(np.abs(cqt) ** 2)
    left, right = spectra
    rows = []
    for note in notes:
        t = int(note["onset"] * SR / HOP)
        bins = [note["pitch"] - LOW + h for h in HARMONICS if 0 <= note["pitch"] - LOW + h < BINS]
        at = slice(t + 1, t + 5)
        on_left, on_right = left[bins, at].sum(1), right[bins, at].sum(1)
        both = on_left + on_right + 1e-12
        pan = float((on_right.sum() - on_left.sum()) / both.sum())
        low, high = both[:2].sum(), both[2:].sum()
        tone = float(np.log10((high + 1e-12) / (low + 1e-12)))
        rows.append([pan, tone, float(note["pitch"])])
    return np.array(rows).reshape(-1, 3)


def scaled(values: np.ndarray) -> np.ndarray:
    """Features on fixed scales, so that noise in one of them is not blown up.

    A third of the stereo field, a doubling of the upper harmonics, and two
    octaves weigh about the same.
    """
    return np.column_stack([values[:, 0] * 3.0, values[:, 1] / 0.3, (values[:, 2] - 60) / 24])


def kmeans(points: np.ndarray, k: int, seed: int = 0, rounds: int = 50) -> np.ndarray:
    """Labels of the best of a few k-means runs; centres start from distant points."""
    rng = np.random.default_rng(seed)
    best, best_cost = np.zeros(len(points), int), np.inf
    for _ in range(8):
        centres = [points[rng.integers(len(points))]]
        while len(centres) < k:
            far = np.min([((points - c) ** 2).sum(1) for c in centres], axis=0)
            centres.append(points[rng.choice(len(points), p=far / far.sum()) if far.sum() else 0])
        centres = np.array(centres)
        for _ in range(rounds):
            labels = np.argmin(((points[:, None] - centres[None]) ** 2).sum(2), 1)
            moved = np.array(
                [points[labels == j].mean(0) if np.any(labels == j) else centres[j] for j in range(k)]
            )
            if np.allclose(moved, centres):
                break
            centres = moved
        cost = ((points - centres[labels]) ** 2).sum()
        if cost < best_cost:
            best, best_cost = labels, cost
    return best


def divide(notes: list[dict], values: np.ndarray, parts: int) -> Division:
    """Group notes into ``parts`` guitars, leaving passages that cannot be divided."""
    n = len(notes)
    if parts < 2 or n < 2 * parts:
        return Division([0] * n, [1.0] * n)
    points = scaled(values)
    labels = kmeans(points, parts)
    centres = np.array([points[labels == j].mean(0) for j in range(parts)])
    pans = np.array([values[labels == j, 0].mean() for j in range(parts)])
    # Only a place in the stereo image is evidence enough. Register is not: one
    # guitar plays low chords and high lines too. Nor is brightness: in chords the
    # notes share harmonics, so two identical guitars measured 0.28 apart.
    apart = [abs(pans[a] - pans[b]) >= DIFFERENT_PAN for a in range(parts) for b in range(a + 1, parts)]
    if not all(apart):
        return unclear(notes)
    # Neighbours in time and pitch vote, so that a phrase is not split note by note.
    distance = ((points[:, None] - centres[None]) ** 2).sum(2)
    own = np.exp(-distance)
    own /= own.sum(1, keepdims=True)
    onsets = np.array([x["onset"] for x in notes])
    pitches = values[:, 2]
    votes = np.empty_like(own)
    for i in range(n):
        w = np.exp(
            -(((onsets - onsets[i]) / NEAR_TIME) ** 2) / 2 - ((pitches - pitches[i]) / NEAR_PITCH) ** 2 / 2
        )
        votes[i] = 0.5 * own[i] + 0.5 * (w @ own) / w.sum()
    labels = np.argmax(votes, 1)
    ordered = np.sort(votes, 1)
    sure = ordered[:, -1] - ordered[:, -2]
    # Features that differ only by chance give a division nobody can be sure of.
    if np.median(sure) < CLEAR:
        return unclear(notes)
    centres = [
        {
            "pan": round(float(values[labels == j, 0].mean()), 2) if np.any(labels == j) else 0.0,
            "tone": round(float(values[labels == j, 1].mean()), 2) if np.any(labels == j) else 0.0,
            "register": round(float(values[labels == j, 2].mean()), 1) if np.any(labels == j) else 0.0,
        }
        for j in range(parts)
    ]
    # Order the parts from left to right, so that guitar 1 is the left one.
    order = np.argsort(pans)
    rank = np.empty(parts, int)
    rank[order] = np.arange(parts)
    passages = doubled(notes, values[:, 0], np.sort(pans))
    return Division(
        [int(rank[x]) for x in labels],
        [round(float(s), 3) for s in sure],
        passages,
        [centres[j] for j in order],
    )


def unclear(notes: list[dict]) -> Division:
    whole = [{"kind": "unclear", "start": notes[0]["onset"], "end": notes[-1]["offset"]}]
    return Division([-1] * len(notes), [0.0] * len(notes), whole)


def doubled(notes: list[dict], pan: np.ndarray, pans: np.ndarray) -> list[dict]:
    """Stretches where the notes sit in the middle although the guitars are panned apart."""
    if pans[-1] - pans[0] < PANNED:
        return []
    middle = np.abs(pan - (pans[0] + pans[-1]) / 2) < MIDDLE
    found: list[dict] = []
    run: list[int] = []

    def close() -> None:
        if len(run) >= 4:
            found.append(
                {"kind": "doubled", "start": notes[run[0]]["onset"], "end": notes[run[-1]]["offset"]}
            )

    for i in range(len(notes)):
        if middle[i]:
            if run and notes[i]["onset"] - notes[run[-1]]["onset"] > 2.0:
                close()
                run = []
            run.append(i)
        elif run and notes[i]["onset"] - notes[run[-1]]["onset"] > 0.5:
            close()
            run = []
    close()
    return found
