"""Estimate tempo, meter and first downbeat, and say where they are uncertain."""

from __future__ import annotations

from collections import Counter

import numpy as np

from ..audio import read_audio, write_audio
from ..grid import Grid, build_grid, grid_to_json
from ..models import beats as beat_model
from ..pipeline import PROPOSAL, Context
from ..storage import read_json, write_json

# How far a detected beat may be from the grid and still agree with it.
TOLERANCE = 0.07


def run(ctx: Context) -> None:
    ctx.report(0.0, "beats")
    beats, downbeats = beat_model.detect(ctx.project.mix)
    stems = read_json(ctx.stage("separate") / "stems.json")["stems"]
    ctx.report(0.5, "tempo")
    source = ctx.stage("separate") / "drums.wav" if stems["drums"]["active"] else ctx.project.mix
    onsets = drum_onsets(source)
    start = min((d["ranges"][0][0] for d in stems.values() if d["ranges"]), default=0.0)
    duration = ctx.project.info["duration"]
    proposal = propose(beats, downbeats, onsets, duration, start)
    write_json(ctx.out / PROPOSAL, proposal)
    write_json(
        ctx.out / "detected.json",
        {"beats": beats.tolist(), "downbeats": downbeats.tolist(), "music_start": start},
    )
    write_click(ctx.project.mix, build_grid(proposal["value"], duration, start), ctx.out / "click.wav")


def run_grid(ctx: Context) -> None:
    start = read_json(ctx.stage("rhythm") / "detected.json")["music_start"]
    grid = build_grid(ctx.decisions["rhythm"], ctx.project.info["duration"], start)
    write_json(ctx.out / "grid.json", grid_to_json(grid))
    write_click(ctx.project.mix, grid, ctx.out / "click.wav")


def drum_onsets(path) -> np.ndarray:
    import librosa

    audio, rate = read_audio(path)
    envelope = librosa.onset.onset_strength(y=audio.mean(1), sr=rate, hop_length=128)
    return librosa.onset.onset_detect(onset_envelope=envelope, sr=rate, hop_length=128, units="time")


def alignment(times: np.ndarray, period: float) -> complex:
    """Magnitude 1 when all times share one phase of ``period``, 0 when spread."""
    return np.exp(2j * np.pi * times / period).mean() if len(times) else 0j


def propose(
    beats: np.ndarray, downbeats: np.ndarray, onsets: np.ndarray, duration: float, music_start: float
) -> dict:
    if len(beats) < 8:
        value = {
            "tempo": "constant",
            "bpm": 120.0,
            "beats_per_bar": 4,
            "first_downbeat": round(float(music_start), 3),
        }
        return {
            "value": value,
            "alternatives": alternatives(value),
            "uncertain": [
                {"about": "tempo", "reason": "No steady beat was found; 120 BPM is a placeholder."}
            ],
        }

    per_bar = meter(beats, downbeats)
    bpm, offset, fits = constant_tempo(beats, onsets)
    if fits:
        value = {"tempo": "constant", "bpm": bpm, "beats_per_bar": per_bar}
        grid = offset + np.arange(int(np.ceil(duration * bpm / 60)) + 1) * 60 / bpm
    else:
        grid = clean_beats(beats)
        value = {
            "tempo": "variable",
            "bpm": round(60 / float(np.median(np.diff(grid))), 2),
            "beats_per_bar": per_bar,
            "beats": [round(float(b), 4) for b in grid],
        }
    phase, share = downbeat_phase(grid, downbeats, per_bar)
    value["first_downbeat"] = round(float(grid[phase]), 4)

    uncertain = [
        {
            "about": "bar lines",
            "from": a,
            "to": b,
            "reason": "Detected bar starts disagree with the grid here.",
            "listen": ["stages/rhythm/click.wav"],
        }
        for a, b in disagreements(build_grid(value, duration, music_start), downbeats, duration)
    ]
    if share < 0.6:
        uncertain.append(
            {
                "about": "first downbeat",
                "reason": f"Only {share:.0%} of detected bar starts agree on beat one.",
                "listen": ["stages/rhythm/click.wav"],
            }
        )
    return {"value": value, "alternatives": alternatives(value), "uncertain": uncertain}


def meter(beats: np.ndarray, downbeats: np.ndarray) -> int:
    index = np.searchsorted(beats, downbeats - 0.01)
    counts = Counter(int(n) for n in np.diff(index) if 2 <= n <= 7)
    return counts.most_common(1)[0][0] if counts else 4


def constant_tempo(beats: np.ndarray, onsets: np.ndarray) -> tuple[float, float, bool]:
    """Best single tempo, the time of one of its beats, and whether it fits."""
    guess = 60 / float(np.median(np.diff(beats)))
    # Beat times are coarse (20 ms), so onsets refine the tempo when there are enough.
    times = onsets if len(onsets) >= 50 else beats
    division = 4 if len(onsets) >= 50 else 1
    span = max(times[-1] - times[0], 1.0)
    # Fine enough that the phase cannot slip between two steps over the song.
    coarse = np.arange(guess * 0.96, guess * 1.04, 60 / (span * division * 8))
    best = max(coarse, key=lambda b: abs(alignment(times, 60 / b / division)) + abs(alignment(beats, 60 / b)))
    step = coarse[1] - coarse[0]
    bpm = max(
        np.linspace(best - step, best + step, 201), key=lambda b: abs(alignment(times, 60 / b / division))
    )
    # Most recordings follow a click at a round tempo. A slightly better fit at an
    # odd value usually means an edit moved part of the song by a few milliseconds.
    score = abs(alignment(times, 60 / bpm / division))
    for digits, share in ((0, 0.9), (1, 0.98), (3, 0)):
        rounded = round(float(bpm), digits)
        if abs(alignment(times, 60 / rounded / division)) >= share * score:
            bpm = rounded
            break
    period = 60 / bpm
    offset = np.angle(alignment(beats, period)) / (2 * np.pi) * period
    if division > 1:
        fine = np.angle(alignment(times, period / division)) / (2 * np.pi) * period / division
        offset = fine + round((offset - fine) / (period / division)) * period / division
    offset %= period
    error = np.abs((beats - offset + period / 2) % period - period / 2)
    return bpm, float(offset), bool((error < TOLERANCE).mean() >= 0.85)


def clean_beats(beats: np.ndarray) -> np.ndarray:
    """Remove doubled beats and fill gaps left by the detector."""
    kept = [float(beats[0])]
    for i in range(1, len(beats)):
        local = float(np.median(np.diff(beats[max(0, i - 8) : i + 8])))
        gap = beats[i] - kept[-1]
        if gap < 0.6 * local:
            continue
        missing = max(int(round(gap / local)), 1)
        kept += [kept[-1] + gap * k / missing for k in range(1, missing + 1)]
    return np.array(kept)


def downbeat_phase(grid: np.ndarray, downbeats: np.ndarray, per_bar: int) -> tuple[int, float]:
    """Which beat of the grid starts a bar, by vote of the regular passages."""
    regular = [
        d for i, d in enumerate(downbeats)
        if any(abs(abs(downbeats[j] - d) - per_bar * np.median(np.diff(grid))) < TOLERANCE for j in (i - 1, i + 1) if 0 <= j < len(downbeats))
    ]  # fmt: skip
    votes = Counter(
        int(np.argmin(np.abs(grid - d))) % per_bar
        for d in (regular or downbeats)
        if np.abs(grid - d).min() < TOLERANCE
    )
    if not votes:
        return 0, 0.0
    phase, count = votes.most_common(1)[0]
    return phase, count / sum(votes.values())


def disagreements(grid: Grid, downbeats: np.ndarray, duration: float) -> list[tuple[float, float]]:
    """Ranges where at least two neighbouring bars are not confirmed."""
    bars = grid.bar_times
    ranges: list[list[float]] = []
    run_length = 0
    for start, end in zip(bars[:-1], bars[1:], strict=True):
        near = len(downbeats) > 0 and np.abs(downbeats - start).min() < TOLERANCE
        extra = np.any((downbeats > start + TOLERANCE) & (downbeats < end - TOLERANCE))
        if near and not extra:
            run_length = 0
            continue
        run_length += 1
        if run_length == 1:
            ranges.append([start, end])
        else:
            ranges[-1][1] = end
    return [
        (round(max(a, 0), 2), round(min(b, duration), 2))
        for a, b in ranges
        if b - a > 1.5 * (bars[1] - bars[0])
    ]


def scale_tempo(value: dict, factor: float) -> dict:
    """The same rhythm counted at half (0.5) or double (2) tempo."""
    scaled = {**value, "bpm": round(value["bpm"] * factor, 3)}
    if value["tempo"] == "variable":
        beats = np.asarray(value["beats"])
        if factor == 2:
            scaled["beats"] = np.sort(np.concatenate([beats, (beats[:-1] + beats[1:]) / 2])).round(4).tolist()
        else:
            first = int(np.argmin(np.abs(beats - value["first_downbeat"])))
            scaled["beats"] = beats[first % 2 :: 2].tolist()
    return scaled


def alternatives(value: dict) -> list[dict]:
    return [
        {"label": "half tempo", "value": scale_tempo(value, 0.5)},
        {"label": "double tempo", "value": scale_tempo(value, 2)},
    ]


def check(value: dict, proposal: dict) -> str | None:
    try:
        bpm, per_bar, first = float(value["bpm"]), int(value["beats_per_bar"]), float(value["first_downbeat"])
        if value["tempo"] not in ("constant", "variable") or (
            value["tempo"] == "variable" and len(value["beats"]) < 2
        ):
            return "The tempo must be constant, or variable with a list of beats."
    except (KeyError, TypeError, ValueError):
        return "The rhythm needs tempo, bpm, beats_per_bar and first_downbeat."
    if not 20 <= bpm <= 400:
        return "The tempo must be between 20 and 400 BPM."
    if not 1 <= per_bar <= 12:
        return "A bar must have between 1 and 12 beats."
    if not np.isfinite(first):
        return "The first downbeat must be a time in seconds."
    return None


def write_click(mix_path, grid: Grid, path) -> None:
    """The song with a click on every beat, higher on bar lines."""
    mix, rate = read_audio(mix_path)
    mix = mix * 0.6
    t = np.arange(int(0.03 * rate)) / rate
    for i, beat in enumerate(grid.beats):
        first = i % grid.beats_per_bar == 0
        click = (
            np.sin(2 * np.pi * (1760 if first else 1175) * t) * np.exp(-t * 150) * (0.6 if first else 0.35)
        )
        at = int(round(beat * rate))
        if 0 <= at < len(mix) - len(click):
            mix[at : at + len(click)] += click[:, None].astype(np.float32)
    write_audio(path, mix, rate)
