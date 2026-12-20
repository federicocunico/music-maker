"""The bar grid: maps seconds to musical positions and back."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Music starting this little before a bar line belongs to that bar.
EARLY = 0.1


@dataclass(frozen=True)
class Grid:
    """Beat times from the first bar line to the last, both included."""

    beats: np.ndarray
    beats_per_bar: int

    @property
    def bar_count(self) -> int:
        return (len(self.beats) - 1) // self.beats_per_bar

    @property
    def bar_times(self) -> np.ndarray:
        """Start of each bar, plus the end of the last one."""
        return self.beats[:: self.beats_per_bar]

    def position(self, seconds: np.ndarray | float) -> np.ndarray:
        """Position in beats from the first bar line."""
        return np.interp(seconds, self.beats, np.arange(len(self.beats)))

    def bar_of(self, seconds: float) -> int:
        """Bar number starting from 1."""
        return int(np.clip(self.position(seconds) // self.beats_per_bar, 0, self.bar_count - 1)) + 1

    def bar_range(self, first: int, last: int) -> tuple[float, float]:
        """Seconds covered by bars ``first`` to ``last``, both included."""
        return float(self.bar_times[first - 1]), float(self.bar_times[last])

    def tempos(self) -> list[float]:
        return [60 * self.beats_per_bar / float(d) for d in np.diff(self.bar_times)]


def build_grid(rhythm: dict, duration: float, music_start: float = 0.0) -> Grid:
    """Build the grid from a rhythm decision, covering the whole song.

    The first bar may start before zero when the song opens with a pickup.
    """
    per_bar = int(rhythm["beats_per_bar"])
    anchor = float(rhythm["first_downbeat"])
    if rhythm["tempo"] == "constant":
        beat = 60 / float(rhythm["bpm"])
        start = anchor + np.floor((music_start + EARLY - anchor) / (beat * per_bar)) * beat * per_bar
        bars = int(np.ceil((duration - start) / (beat * per_bar) - 1e-6))
        return Grid(start + np.arange(bars * per_bar + 1) * beat, per_bar)

    beats = np.asarray(rhythm["beats"], dtype=float)
    first = int(np.argmin(np.abs(beats - anchor)))
    head, tail = beats[1] - beats[0], beats[-1] - beats[-2]
    while beats[0] > music_start + EARLY or first % per_bar:
        beats, first = np.insert(beats, 0, beats[0] - head), first + 1
    while beats[-1] < duration or (len(beats) - 1) % per_bar:
        beats = np.append(beats, beats[-1] + tail)
    # Drop empty bars before the music starts.
    skip = 0
    while skip + per_bar < len(beats) and beats[skip + per_bar] <= music_start + EARLY:
        skip += per_bar
    return Grid(beats[skip:], per_bar)


def grid_to_json(grid: Grid) -> dict:
    return {"beats": [round(float(b), 5) for b in grid.beats], "beats_per_bar": grid.beats_per_bar}


def grid_from_json(data: dict) -> Grid:
    return Grid(np.asarray(data["beats"], dtype=float), int(data["beats_per_bar"]))
