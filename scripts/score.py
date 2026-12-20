"""Score transcriptions made by scripts/benchmark.py against the exact notes.

Usage: uv run python scripts/score.py data/slakh/babyslakh_16k data/bench

Two questions are answered separately for every family of instruments:
- notes: right pitch within 50 ms, whatever the track;
- rhythm: right pitch written on the right sixteenth of the bar grid.
"""

import sys
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

import mido
import numpy as np
from benchmark import LENGTH, START

from music_maker.grid import grid_from_json
from music_maker.stages.arrange import played_hits
from music_maker.stages.consensus import DRUM_PITCHES, family_of
from music_maker.storage import read_json

TICKS = 12  # per beat, as in quantize.py


def truth(file: Path) -> list[dict]:
    """Notes of the excerpt with seconds, beats and family."""
    midi = mido.MidiFile(file)
    changes = sorted(
        {(0, 500000)}
        | {(t, m.tempo) for t, m in absolute(mido.merge_tracks(midi.tracks)) if m.type == "set_tempo"}
    )
    ticks, seconds = [0], [0.0]
    tempos = [changes[0][1]]
    for tick, tempo in changes:
        if tick == ticks[-1]:
            tempos[-1] = tempo
            continue
        seconds.append(seconds[-1] + (tick - ticks[-1]) * tempos[-1] / 1e6 / midi.ticks_per_beat)
        ticks.append(tick)
        tempos.append(tempo)

    def clock(tick: int) -> float:
        i = bisect_right(ticks, tick) - 1
        return seconds[i] + (tick - ticks[i]) * tempos[i] / 1e6 / midi.ticks_per_beat

    notes = []
    for track in midi.tracks:
        programs, open_notes = defaultdict(int), defaultdict(list)
        for tick, m in absolute(track):
            if m.type == "program_change":
                programs[m.channel] = m.program
            elif m.type == "note_on" and m.velocity:
                open_notes[m.channel, m.note].append(tick)
            elif m.type in ("note_on", "note_off") and open_notes[m.channel, m.note]:
                start = open_notes[m.channel, m.note].pop(0)
                onset = clock(start) - START
                if -4 <= onset < LENGTH + 4:
                    program = programs[m.channel]
                    family = "drums" if m.channel == 9 else "bass" if 32 <= program < 40 else "other"
                    notes.append({
                        "onset": onset, "offset": clock(tick) - START, "beat": start / midi.ticks_per_beat,
                        "pitch": m.note, "family": family,
                    })  # fmt: skip
    return sorted(notes, key=lambda n: n["onset"])


def reference(dataset: Path, root: Path) -> list[dict] | None:
    """The exact notes of one excerpt, or None when the song's audio and MIDI do not match.

    Some songs start late by a constant time, and in a few the two files are not
    the same performance. Kick and snare tell: they are nearly always found.
    """
    notes = truth(dataset / read_json(root / "project.json")["title"] / "all_src.mid")
    hits = [h for h in read_json(root / "stages/consensus/notes.json")["drums"] if h["accepted"]]
    best = (0.0, 0.0)
    for delay in sorted(np.arange(-300, 301) / 100, key=abs):
        found = []
        for piece, pitches in (("kick", (35, 36)), ("snare", (37, 38, 39, 40))):
            real = (
                np.array([n["onset"] for n in notes if n["family"] == "drums" and n["pitch"] in pitches])
                + delay
            )
            mine = np.array([h["onset"] for h in hits if h["piece"] == piece])
            if len(real) and len(mine):
                found += list(np.abs(mine[:, None] - real[None]).min(1) < 0.025)
        if found and np.mean(found) > best[0] + 0.02:
            best = (float(np.mean(found)), delay)
    if best[0] < 0.6:
        print(f"{root.name} left out: its audio and MIDI do not match")
        return None
    moved = [{**n, "onset": n["onset"] + best[1], "offset": n["offset"] + best[1]} for n in notes]
    return [n for n in moved if -0.03 <= n["onset"] < LENGTH]


def absolute(track):
    now = 0
    for m in track:
        now += m.time
        yield now, m


def unique(pairs: list[tuple[float, int]], gap: float) -> list[tuple[float, int]]:
    """Two instruments in unison are one audible note."""
    kept, last = [], {}
    for t, p in sorted(pairs):
        if t - last.get(p, -9) > gap:
            kept.append((t, p))
            last[p] = t
    return kept


def f1(
    found: list[tuple[float, int]], real: list[tuple[float, int]], tolerance: float
) -> tuple[float, float, float]:
    by_pitch = defaultdict(list)
    for t, p in real:
        by_pitch[p].append(t)
    hits = 0
    for t, p in found:
        near = [r for r in by_pitch[p] if abs(r - t) <= tolerance]
        if near:
            by_pitch[p].remove(min(near, key=lambda r: abs(r - t)))
            hits += 1
    precision, recall = hits / max(len(found), 1), hits / max(len(real), 1)
    return precision, recall, 2 * precision * recall / max(precision + recall, 1e-9)


def detected(notes: list[dict], real: list[dict]) -> tuple[float, float, float]:
    """Pitched notes at their detected time, after removing a constant delay."""
    found = unique([(n["onset"], n["pitch"]) for n in notes], 0.05)
    target = unique([(n["onset"], n["pitch"]) for n in real if n["family"] != "drums"], 0.05)
    return max(
        (f1([(t - d, p) for t, p in found], target, 0.05) for d in (-0.02, -0.01, 0, 0.01, 0.02)),
        key=lambda r: r[2],
    )


def written(score: dict, real: list[dict], grid: dict) -> tuple[float, float, float]:
    """Pitched notes at their written position. The grid may start on any beat."""
    per_bar, found = score["beats_per_bar"], []
    for track in score["tracks"]:
        if not track["percussion"]:
            for i, bar in enumerate(track["bars"]):
                found += [
                    (i * per_bar + x["start"] / TICKS, n["pitch"])
                    for x in bar
                    for n in x["notes"]
                    if not n["tie"]
                ]
    found = unique(found, 0.1)
    beats = np.asarray(grid["beats"])
    target = unique([(n["beat"], n["pitch"]) for n in real if n["family"] != "drums"], 0.1)
    # The same music counted from another beat is still the same rhythm.
    guess = np.median([np.interp(n["onset"], beats, np.arange(len(beats))) - n["beat"] for n in real])
    return max(
        (
            f1([(t - o, p) for t, p in found], target, 0.13)
            for o in np.round(guess * 4) / 4 + np.arange(-4, 5) / 4
        ),
        key=lambda r: r[2],
    )


def drums(hits: list[dict], real: list[dict]) -> tuple[float, float, float]:
    kinds = {p: family_of(piece) for p, piece in DRUM_PITCHES.items()}
    target = [(n["onset"], kinds[n["pitch"]]) for n in real if n["family"] == "drums" and n["pitch"] in kinds]
    return f1([(h["onset"], family_of(h["piece"])) for h in hits], unique(target, 0.03), 0.05)


def show(label: str, rows: list[tuple[float, float, float]]) -> None:
    mean = np.mean(rows, axis=0)
    songs = " ".join(f"{r[2]:.2f}" for r in rows)
    print(f"{label:22} P {mean[0]:.3f}  R {mean[1]:.3f}  F1 {mean[2]:.3f}   {songs}")


def main(dataset: Path, workspace: Path) -> None:
    table = defaultdict(list)
    for root in sorted(p for p in workspace.iterdir() if (p / "stages/arrange/score.json").exists()):
        real = reference(dataset, root)
        if real is None:
            continue
        found = read_json(root / "stages/consensus/notes.json")
        score, grid = read_json(root / "stages/arrange/score.json"), read_json(root / "stages/grid/grid.json")
        table["notes"].append(detected([n for n in found["notes"] if n["accepted"]], real))
        hits = played_hits(found["drums"], grid_from_json(grid))
        table["drums"].append(drums(hits, real))
        table["written rhythm"].append(written(score, real, grid))
    for label, rows in table.items():
        show(label, rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
