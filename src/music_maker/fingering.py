"""Choose strings and frets with little hand movement (a shortest path)."""

from __future__ import annotations

import itertools

import numpy as np

from .types import MAX_FRET

MAX_SPAN = 4
# Frets are closer together up the neck: between these frets a hand can reach one
# more, which is used only for chords that cannot be played otherwise.
WIDE_FROM, WIDE_TO = 5, 15
# When a chord cannot be played, the notes to keep are chosen among this many.
MAX_CHOICE = 9
# Beats around a chord that tell which of its notes to keep when not all fit.
NEARBY = 2.0
MAX_SHAPES = 48
Shape = tuple[tuple[int, int], ...]  # (string, fret) per note; string 0 is the lowest


def shapes(pitches: list[int], strings: tuple[int, ...]) -> list[Shape]:
    """Playable ways to hold all pitches at once, easiest first."""
    return reach(pitches, strings, MAX_SPAN) or reach(pitches, strings, MAX_SPAN + 1, WIDE_FROM, WIDE_TO)


def reach(
    pitches: list[int], strings: tuple[int, ...], span: int, lowest: int = 1, highest: int = MAX_FRET
) -> list[Shape]:
    """Ways to hold the pitches within ``span`` frets, all pressed from ``lowest`` to ``highest``."""
    options = [[(s, p - low) for s, low in enumerate(strings) if 0 <= p - low <= MAX_FRET] for p in pitches]
    if len(pitches) > len(strings) or not all(options):
        return []
    found: list[Shape] = []

    def extend(i: int, chosen: list[tuple[int, int]], low: int, high: int) -> None:
        if i == len(options):
            found.append(tuple(chosen))
            return
        for string, fret in options[i]:
            if any(string == s for s, _ in chosen):
                continue
            if fret and not lowest <= fret <= highest:
                continue
            a, b = (min(low, fret), max(high, fret)) if fret else (low, high)
            if b - a <= span:
                extend(i + 1, [*chosen, (string, fret)], a, b)

    extend(0, [], 99, 0)
    return sorted(found, key=effort)[:MAX_SHAPES]


def effort(shape: Shape) -> float:
    fretted = [f for _, f in shape if f]
    if not fretted:
        return 0.0
    used = [s for s, _ in shape]
    skipped = max(used) - min(used) + 1 - len(used)
    span = max(fretted) - min(fretted)
    # An open string sounds and reads oddly inside a chord held far from it.
    far = (len(shape) - len(fretted)) * max(0, min(fretted) - 4)
    return 0.4 * span + 0.12 * min(fretted) + 0.5 * max(0, max(fretted) - 15) + 0.2 * skipped + 0.2 * far


def position(shape: Shape) -> int | None:
    fretted = [f for _, f in shape if f]
    return min(fretted) if fretted else None


def movement(a: Shape, b: Shape, gap: float) -> float:
    """Cost of going from one shape to the next, lower when there is time."""
    pa, pb = position(a), position(b)
    shift = 0 if pa is None or pb is None else max(0, abs(pa - pb) - 1)
    strings = abs(sum(s for s, _ in a) / len(a) - sum(s for s, _ in b) / len(b))
    return shift * 0.8 / (1 + gap) + 0.15 * strings


def assign(
    chords: list[list[dict]], gaps: list[float], strings: tuple[int, ...]
) -> tuple[list[list[dict]], list[dict]]:
    """Add ``string`` and ``fret`` to the notes of each chord.

    ``gaps[i]`` is the time in beats since the previous chord. Notes that cannot
    be played are left out and returned with the reason; none is transposed.
    """
    problems: list[dict] = []
    kept, choices = [], []

    def refuse(note: dict, problem: str) -> None:
        problems.append(
            {"id": note["id"], "pitch": note["pitch"], "onset": note["onset"], "problem": problem}
        )

    trust = trusted(chords, gaps)
    for heard, chord in zip(trust, chords, strict=True):
        notes = []
        for note in chord:
            if strings[0] <= note["pitch"] <= strings[-1] + MAX_FRET:
                notes.append(note)
            else:
                refuse(note, "out of range")
        options = shapes([n["pitch"] for n in notes], strings) if notes else []
        if notes and not options:
            notes, dropped = largest_playable(notes, strings, heard)
            for note in dropped:
                refuse(note, "unplayable chord")
            options = shapes([n["pitch"] for n in notes], strings)
        kept.append(notes)
        choices.append(options)

    solid = [i for i, options in enumerate(choices) if options]
    picked: dict[int, Shape] = {}
    if solid:
        best = np.array([effort(s) for s in choices[solid[0]]])
        back: list[np.ndarray] = []
        for before, now in itertools.pairwise(solid):
            gap = sum(gaps[before + 1 : now + 1])
            step = best[:, None] + np.array(
                [[movement(a, b, gap) for b in choices[now]] for a in choices[before]]
            )
            back.append(step.argmin(0))
            best = step.min(0) + np.array([effort(s) for s in choices[now]])
        k = int(best.argmin())
        for n in range(len(solid) - 1, -1, -1):
            picked[solid[n]] = choices[solid[n]][k]
            if n:
                k = int(back[n - 1][k])
    result = [
        [{**note, "string": s, "fret": f} for note, (s, f) in zip(notes, picked.get(i, ()), strict=True)]
        for i, notes in enumerate(kept)
    ]
    return result, problems


def trusted(chords: list[list[dict]], gaps: list[float]) -> list[dict[int, float]]:
    """For each chord, how much each of its pitches was heard in the beats around it.

    Judging a chord alone would leave out a different note at every repetition.
    """
    times = np.cumsum(gaps)
    heard: dict[int, list[tuple[float, float]]] = {}
    for time, chord in zip(times, chords, strict=False):
        for note in chord:
            heard.setdefault(note["pitch"], []).append((time, note["confidence"]))
    return [
        {note["pitch"]: sum(c for t, c in heard[note["pitch"]] if abs(t - time) <= NEARBY) for note in chord}
        for time, chord in zip(times, chords, strict=False)
    ]


def largest_playable(
    notes: list[dict], strings: tuple[int, ...], trust: dict[int, float]
) -> tuple[list[dict], list[dict]]:
    """Keep the playable notes that say most about the chord.

    Every different note name counts first, as much as it was heard; octaves of
    a name already there only decide between equals.
    """
    pool = sorted(notes, key=lambda n: -trust[n["pitch"]])[:MAX_CHOICE]
    names: dict[int, float] = {}
    for note in pool:
        names.setdefault(note["pitch"] % 12, trust[note["pitch"]])
    best: tuple[dict, ...] = ()
    most = (0.0, 0.0)
    for size in range(1, min(len(pool), len(strings)) + 1):
        for some in itertools.combinations(pool, size):
            pitches = [n["pitch"] for n in some]
            value = (sum(names[name] for name in {p % 12 for p in pitches}), sum(trust[p] for p in pitches))
            if value > most and shapes(pitches, strings):
                best, most = some, value
    ids = {id(n) for n in best}
    return [n for n in notes if id(n) in ids], [n for n in notes if id(n) not in ids]
