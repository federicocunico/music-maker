"""Compare what two installations made of the same songs, step by step.

    uv run python scripts/compare_workspaces.py workspace other/workspace [SONG ...]

Both arguments are workspaces. Songs are paired by folder name; all the songs
that both have are compared when none is named. The first step that differs is
named, because everything after it may differ for that reason alone. The exit
code is 0 when every note is the same, 1 when some differ, 2 when there is
nothing to compare.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from music_maker.audio import read_audio
from music_maker.pipeline import MANIFEST
from music_maker.project import Project
from music_maker.song import make_pipeline
from music_maker.storage import read_json, sha256_file

# Notes closer than this are the same note, heard at another moment.
MOVED = 0.05
# Rounding in the files; a smaller difference is none.
SAME = 0.0015


@dataclass
class Row:
    step: str
    same: bool
    detail: str
    # Only a difference in notes fails the comparison: audio may differ inaudibly.
    notes: bool = False


def notes_of(stage: str, folder: Path) -> list[tuple] | None:
    """The notes of a step as (instrument, pitch, onset); None when it has none."""
    if stage.startswith("notes_"):
        return [(n["label"], n["pitch"], n["onset"]) for n in read_json(folder / "notes.json")["notes"]]
    if stage == "drum_hits":
        data = read_json(folder / "hits.json")
        return [(str(h.get("piece", h.get("pitch"))), 0, h["onset"]) for hits in data.values() for h in hits]
    if stage == "consensus":
        data = read_json(folder / "notes.json")
        kept = [(n["family"], n["pitch"], n["onset"]) for n in data["notes"] if n["accepted"]]
        return kept + [(h["piece"], 0, h["onset"]) for h in data["drums"] if h["accepted"]]
    if stage == "arrange":
        score = read_json(folder / "score.json")
        bar = 12 * score["beats_per_bar"]
        times = score["bar_times"]
        return [
            (
                f"{track['id']} string {note.get('string')}",
                note.get("percussion", note.get("pitch")),
                times[i] + beat["start"] / bar * (times[i + 1] - times[i]),
            )
            for track in score["tracks"]
            for i, beats in enumerate(track["bars"])
            for beat in beats
            for note in beat["notes"]
            if not note["tie"]
        ]
    return None


def compare_notes(ours: list[tuple], theirs: list[tuple]) -> dict[str, int]:
    """How many notes are the same, moved in time, only in ours, only in theirs."""
    waiting: dict[tuple, list[float]] = defaultdict(list)
    for *what, onset in theirs:
        waiting[tuple(what)].append(onset)
    found = {"same": 0, "moved": 0, "missing": 0, "added": 0}
    left = []
    # Equal notes first, so that a moved neighbour cannot take their place.
    for *what, onset in sorted(ours, key=lambda n: n[-1]):
        near = [t for t in waiting[tuple(what)] if abs(t - onset) <= SAME]
        if near:
            waiting[tuple(what)].remove(min(near, key=lambda t: abs(t - onset)))
            found["same"] += 1
        else:
            left.append((tuple(what), onset))
    for what, onset in left:
        near = [t for t in waiting[what] if abs(t - onset) <= MOVED]
        if near:
            waiting[what].remove(min(near, key=lambda t: abs(t - onset)))
            found["moved"] += 1
        else:
            found["missing"] += 1
    found["added"] = sum(map(len, waiting.values()))
    return found


def compare_audio(ours: Path, theirs: Path) -> str | None:
    """None when the files hold the same sound, else how much they differ."""
    if sha256_file(ours) == sha256_file(theirs):
        return None
    (a, rate_a), (b, rate_b) = read_audio(ours), read_audio(theirs)
    if rate_a != rate_b or a.shape != b.shape:
        return f"{len(a)} samples at {rate_a} Hz against {len(b)} at {rate_b} Hz"
    difference = float(np.sqrt(np.mean((a - b) ** 2)))
    if difference == 0:
        return None
    level = float(np.sqrt(np.mean(a**2))) + 1e-12
    return (
        f"{20 * np.log10(difference / level):.0f} dB below the signal" if difference < level else "unrelated"
    )


def without_manifest(folder: Path) -> list[Path]:
    return sorted(p.relative_to(folder) for p in folder.rglob("*") if p.is_file() and p.name != MANIFEST)


def compare_stage(name: str, ours: Path, theirs: Path) -> Row:
    if not (ours / MANIFEST).exists() or not (theirs / MANIFEST).exists():
        both = not (ours / MANIFEST).exists() and not (theirs / MANIFEST).exists()
        return Row(name, both, "not made" if both else "made by only one of them", notes=not both)
    mine = notes_of(name, ours)
    if mine is not None:
        counts = compare_notes(mine, notes_of(name, theirs))
        same = counts["same"] == len(mine) and not counts["added"]
        detail = f"{len(mine)} notes" if same else ", ".join(f"{n} {what}" for what, n in counts.items() if n)
        return Row(name, same, detail, notes=True)
    files = without_manifest(ours)
    if files != without_manifest(theirs):
        return Row(name, False, "different files")
    changed = []
    for file in files:
        if file.suffix == ".wav":
            if difference := compare_audio(ours / file, theirs / file):
                changed.append(f"{file.name}: {difference}")
        elif file.suffix == ".json":
            if read_json(ours / file) != read_json(theirs / file):
                changed.append(file.name)
        elif sha256_file(ours / file) != sha256_file(theirs / file):
            changed.append(file.name)
    return Row(name, not changed, "; ".join(changed) or f"{len(files)} files")


def compare_song(ours: Project, theirs: Project) -> list[Row]:
    if ours.info["sha256"] != theirs.info["sha256"]:
        return [Row("song", False, "these are two different recordings", notes=True)]
    decoded = compare_audio(ours.mix, theirs.mix)
    rows = [Row("decoded song", decoded is None, decoded or "same sound")]
    if not ours.decisions_file.exists() and not theirs.decisions_file.exists():
        choices = True
    else:
        choices = (
            ours.decisions_file.exists()
            and theirs.decisions_file.exists()
            and read_json(ours.decisions_file) == read_json(theirs.decisions_file)
        )
    rows.append(Row("your choices", choices, "same" if choices else "different: compare without them first"))
    return rows + [
        compare_stage(s.name, ours.stage_dir(s.name), theirs.stage_dir(s.name))
        for s in make_pipeline(ours).stages
    ]


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("ours", type=Path)
    parser.add_argument("theirs", type=Path)
    parser.add_argument("songs", nargs="*")
    given = parser.parse_args(arguments)
    names = given.songs or sorted(p.parent.name for p in given.ours.glob("*/project.json"))
    pairs = [(Project(given.ours / n), Project(given.theirs / n)) for n in names]
    pairs = [(a, b) for a, b in pairs if all((p.root / "project.json").exists() for p in (a, b))]
    if not pairs:
        print("No song is in both workspaces.")
        return 2
    equal = True
    for a, b in pairs:
        rows = compare_song(a, b)
        print(a.name)
        for row in rows:
            print(f"  {'same     ' if row.same else 'DIFFERENT'}  {row.step:<14} {row.detail}")
        first = next((r.step for r in rows if not r.same), None)
        print(f"  First difference: {first}" if first else "  Everything is the same.")
        equal &= all(r.same for r in rows if r.notes)
    return 0 if equal else 1


if __name__ == "__main__":
    sys.exit(main())
