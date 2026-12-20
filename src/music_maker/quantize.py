"""Turn note times into standard note values on the bar grid.

Positions are counted in ticks, twelve per beat, so that sixteenths (3) and
eighth-note triplets (4) are both whole numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .grid import Grid

TICKS = 12
# Costs in squared beats: triplets must explain the onsets clearly better.
TRIPLET_COST = 0.003
SWITCH_COST = 0.003
# A rest shorter than this is the player lifting a finger, not music.
SHORTEST_REST = 6
# Ticks -> (note value, dots, tuplet)
STRAIGHT = {
    48: (1, 0, 0),
    36: (2, 1, 0),
    24: (2, 0, 0),
    18: (4, 1, 0),
    12: (4, 0, 0),
    9: (8, 1, 0),
    6: (8, 0, 0),
    3: (16, 0, 0),
}
TRIPLET = {8: (4, 0, 3), 4: (8, 0, 3)}
VALUES = STRAIGHT | TRIPLET


@dataclass
class Event:
    """Notes starting together."""

    start: int
    end: int
    notes: list[dict] = field(default_factory=list)


def timing_shift(positions: np.ndarray) -> float:
    """Constant lead or lag against the sixteenth grid, at most a tenth of a beat."""
    if len(positions) < 20:
        return 0.0
    mean = np.exp(2j * np.pi * positions * 4).mean()
    return float(np.clip(np.angle(mean) / (2 * np.pi) / 4, -0.1, 0.1)) if abs(mean) > 0.2 else 0.0


def choose_divisions(positions: np.ndarray, beats: int) -> np.ndarray:
    """4 (sixteenths) or 3 (triplets) for each beat, by least timing error."""
    cost = np.zeros((beats, 2))
    cost[:, 1] = TRIPLET_COST
    for position in positions:
        beat = min(int(position), beats - 1)
        for k, division in enumerate((4, 3)):
            scaled = (position - beat) * division
            cost[beat, k] += ((scaled - round(scaled)) / division) ** 2
    best, back = cost[0].copy(), np.zeros((beats, 2), dtype=int)
    for b in range(1, beats):
        step = best[:, None] + SWITCH_COST * (1 - np.eye(2))
        back[b] = step.argmin(0)
        best = step.min(0) + cost[b]
    path = [int(best.argmin())]
    for b in range(beats - 1, 0, -1):
        path.append(int(back[b][path[-1]]))
    return np.array([(4, 3)[k] for k in reversed(path)])


def to_tick(position: float, divisions: np.ndarray) -> int:
    position = min(max(position, 0.0), len(divisions))
    beat = min(int(position), len(divisions) - 1)
    division = int(divisions[beat])
    return beat * TICKS + round((position - beat) * division) * (TICKS // division)


def make_events(
    notes: list[dict], grid: Grid, divisions: np.ndarray, shift: float, percussion: bool = False
) -> list[Event]:
    """Group notes by tick and give every group a length without overlaps."""
    total = grid.bar_count * grid.beats_per_bar * TICKS
    last_start = total - TICKS // int(divisions[-1])
    groups: dict[int, dict] = {}
    for note in notes:
        start = min(to_tick(float(grid.position(note["onset"])) - shift, divisions), last_start)
        key = note["piece"] if percussion else note["pitch"]
        group = groups.setdefault(start, {})
        if key not in group or note["confidence"] > group[key]["confidence"]:
            group[key] = note
    starts = sorted(groups)
    events = []
    for i, start in enumerate(starts):
        limit = starts[i + 1] if i + 1 < len(starts) else total
        members = list(groups[start].values())
        if percussion:
            end = min(limit, (start // TICKS + 1) * TICKS)
        else:
            release = float(np.median([float(grid.position(n["offset"])) for n in members])) - shift
            step = TICKS // int(divisions[start // TICKS])
            end = min(max(to_tick(release, divisions), start + step), limit)
            if limit - end < SHORTEST_REST:
                end = limit
        events.append(Event(start, end, members))
    return events


def split_length(start: int, end: int, divisions: np.ndarray, bar_ticks: int) -> list[tuple[int, int]]:
    """Cut a length into note values that respect beats, triplets and bar lines.

    Away from a beat, and inside a triplet beat, a value never crosses the next
    beat. On a beat, the longest value that fits the bar and ends either on a
    beat or inside a straight beat is used.
    """
    pieces = []
    while start < end:
        beat = start // TICKS
        in_beat = min(end, (beat + 1) * TICKS) - start
        if start % TICKS or in_beat < TICKS:
            length = in_beat
        else:
            room = min(end, (start // bar_ticks + 1) * bar_ticks) - start
            length = next(
                v for v in STRAIGHT
                if v <= room and (v % TICKS == 0 or divisions[(start + v) // TICKS] == 4)
            )  # fmt: skip
        pieces.append((start, length))
        start += length
    return pieces


def write_bars(
    events: list[Event], divisions: np.ndarray, bar_count: int, beats_per_bar: int
) -> list[list[dict]]:
    """Beats for every bar, with ties and rests. Each bar is exactly full."""
    bar_ticks = beats_per_bar * TICKS
    bars: list[list[dict]] = [[] for _ in range(bar_count)]

    def add(start: int, end: int, notes: list[dict]) -> None:
        for k, (at, length) in enumerate(split_length(start, end, divisions, bar_ticks)):
            value, dots, tuplet = VALUES[length]
            beat = {"start": at % bar_ticks, "ticks": length, "value": value, "dots": dots, "tuplet": tuplet}
            beat["notes"] = [{**n, "tie": k > 0} for n in notes]
            bars[at // bar_ticks].append(beat)

    cursor = 0
    for event in events:
        if event.start > cursor:
            add(cursor, event.start, [])
        add(event.start, event.end, event.notes)
        cursor = event.end
    add(cursor, bar_count * bar_ticks, [])
    return bars
