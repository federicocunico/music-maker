"""Audio reading, writing and loudness over time."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

ACTIVITY_HOP = 0.1  # seconds
AUDIBLE_DB = -50.0


def read_audio(path: Path) -> tuple[np.ndarray, int]:
    """Samples of shape (frames, channels)."""
    audio, rate = sf.read(str(path), dtype="float32", always_2d=True)
    return audio, rate


def write_audio(path: Path, audio: np.ndarray, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(audio, -1, 1), rate, subtype="PCM_16")


def loudness(audio: np.ndarray, rate: int, hop: float = ACTIVITY_HOP) -> np.ndarray:
    """RMS level in dB for each hop."""
    size = int(rate * hop)
    count = int(np.ceil(len(audio) / size))
    padded = np.pad(audio, ((0, count * size - len(audio)), (0, 0)))
    power = (padded.reshape(count, -1) ** 2).mean(1)
    return 10 * np.log10(power + 1e-12)


def active_ranges(
    audio: np.ndarray, rate: int, threshold: float = AUDIBLE_DB, join: float = 0.5
) -> list[list[float]]:
    """Time ranges louder than the threshold, joining gaps shorter than ``join``."""
    loud = np.flatnonzero(loudness(audio, rate) > threshold)
    ranges: list[list[float]] = []
    for i in loud:
        start, end = round(float(i) * ACTIVITY_HOP, 3), round(float(i + 1) * ACTIVITY_HOP, 3)
        if ranges and start - ranges[-1][1] <= join:
            ranges[-1][1] = end
        else:
            ranges.append([start, end])
    return ranges


def in_ranges(time: float, ranges: list[list[float]], margin: float = 0.1) -> bool:
    return any(start - margin <= time <= end + margin for start, end in ranges)


def total(ranges: list[list[float]]) -> float:
    return sum(end - start for start, end in ranges)
