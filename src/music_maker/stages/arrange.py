"""Build the score: tracks, bars, note values, strings and frets."""

from __future__ import annotations

import itertools

import numpy as np

from .. import fingering, quantize
from ..grid import Grid, grid_from_json
from ..pipeline import Context
from ..storage import read_json, write_json
from ..types import KINDS, PERCUSSION
from .consensus import family_of
from .parts import apply_operations, copies, open_strings, removed_parts

# Below this confidence a note in the tab is worth a second look.
DOUBTFUL = 0.6
KEEP = ("id", "pitch", "confidence", "string", "fret")
# Notes copied into a second part get their id plus this.
COPY = 1_000_000


def run(ctx: Context) -> None:
    data = read_json(ctx.stage("consensus") / "notes.json")
    grid = grid_from_json(read_json(ctx.stage("grid") / "grid.json"))
    assignment = read_json(ctx.stage("parts") / "assignment.json")
    score, report = build(data, assignment, ctx.decisions["parts"], grid, ctx.project.info["title"])
    write_json(ctx.out / "score.json", score)
    write_json(ctx.out / "report.json", report)


def build(data: dict, assignment: dict, decision: dict, grid: Grid, title: str) -> tuple[dict, dict]:
    notes = data["notes"]
    operations = decision.get("operations", [])
    owner = apply_operations(notes, assignment, operations)
    copied = copies(notes, assignment, operations)
    accepted = [i for i, n in enumerate(notes) if n["accepted"]]
    onsets = np.array([notes[i]["onset"] for i in accepted])
    shift = quantize.timing_shift(grid.position(onsets)) if accepted else 0.0

    hits = played_hits(data["drums"], grid)
    tracks, problems = [], []
    for part in decision["parts"]:
        if part["id"] in removed_parts(operations):
            continue
        if part["kind"] == "drums":
            tracks.append(drum_track(part, hits, grid))
            continue
        mine = [
            {"id": i, **{k: notes[i][k] for k in ("onset", "offset", "pitch", "confidence")}}
            for i in accepted
            if owner[i] == part["id"]
        ]
        # A copy has its own id, so that each note of the tab can still be named.
        mine += [
            {"id": COPY + i, **{k: notes[i][k] for k in ("onset", "offset", "pitch", "confidence")}}
            for i, to in copied
            if to == part["id"] and notes[i]["accepted"]
        ]
        mine.sort(key=lambda n: (n["onset"], n["pitch"]))
        track, trouble = pitched_track(part, mine, grid, shift)
        problems += [{"part": part["id"], "bar": grid.bar_of(p["onset"]), **p} for p in trouble]
        tracks.append(track)

    score = {
        "title": title,
        "beats_per_bar": grid.beats_per_bar,
        "tempos": [round(t, 2) for t in grid.tempos()],
        "bar_times": [round(float(t), 4) for t in grid.bar_times],
        "tracks": tracks,
    }
    written = [n for t in tracks for bar in t["bars"] for beat in bar for n in beat["notes"] if not n["tie"]]
    report = {
        "notes": len(written),
        "doubtful": sum(n["confidence"] < DOUBTFUL for n in written),
        "candidates": sum(not n["accepted"] for n in notes) + len(data["drums"]) - len(hits),
        "cross_checked": data["cross_checked"],
        "missing": data["missing"],
        "unassigned": sum(owner[i] is None and assignment["owner"][i] is None for i in accepted),
        "problems": problems,
    }
    return score, report


def pitched_track(part: dict, notes: list[dict], grid: Grid, shift: float) -> tuple[dict, list[dict]]:
    beats = grid.bar_count * grid.beats_per_bar
    positions = (
        np.clip(grid.position(np.array([n["onset"] for n in notes])) - shift, 0, beats) if notes else []
    )
    divisions = quantize.choose_divisions(positions, beats)
    events = quantize.make_events(notes, grid, divisions, shift)
    kind = KINDS[part["kind"]]
    # A part without strings, such as winds or a voice, is written as a guitar would play it.
    strings = open_strings(part["tuning"] if kind.fretted else "guitar-standard")
    gaps = [0.0] + [(b.start - a.start) / quantize.TICKS for a, b in itertools.pairwise(events)]
    chords, problems = fingering.assign([e.notes for e in events], gaps, strings)
    for event, chord in zip(events, chords, strict=True):
        event.notes = chord
    events = [e for e in events if e.notes]
    for event in events:
        event.notes = [{k: n[k] for k in KEEP if k in n} for n in event.notes]
    track = {
        "id": part["id"],
        "kind": part["kind"],
        "name": part["name"],
        "program": kind.program,
        "percussion": False,
        "strings": list(strings),
        "bars": quantize.write_bars(events, divisions, grid.bar_count, grid.beats_per_bar),
    }
    return track, problems


def played_hits(hits: list[dict], grid: Grid) -> list[dict]:
    """Accepted hits, plus uncertain ones that a nearby bar has at the same place.

    Drummers repeat themselves. The same rule was tried on pitched notes, where
    it made no difference.
    """
    if not hits:
        return []
    raw = grid.position(np.array([h["onset"] for h in hits]))
    slots = np.round((raw - quantize.timing_shift(raw)) * 4).astype(int)
    bar = 4 * grid.beats_per_bar
    sure = {(s, family_of(h["piece"])) for s, h in zip(slots, hits, strict=True) if h["accepted"]}
    return [
        h
        for s, h in zip(slots, hits, strict=True)
        if h["accepted"] or any((s + k * bar, family_of(h["piece"])) in sure for k in (-2, -1, 1, 2))
    ]


def drum_track(part: dict, hits: list[dict], grid: Grid) -> dict:
    beats = grid.bar_count * grid.beats_per_bar
    raw = grid.position(np.array([h["onset"] for h in hits])) if hits else np.array([])
    shift = quantize.timing_shift(raw)
    divisions = quantize.choose_divisions(np.clip(raw - shift, 0, beats), beats)
    events = quantize.make_events(hits, grid, divisions, shift, percussion=True)
    for event in events:
        event.notes = [
            {
                "id": h["id"],
                "percussion": PERCUSSION["tom_mid" if h["piece"] == "toms" else h["piece"]],
                "confidence": h["confidence"],
            }
            for h in event.notes
        ]
    return {
        "id": part["id"],
        "kind": "drums",
        "name": part["name"],
        "program": 0,
        "percussion": True,
        "strings": None,
        "bars": quantize.write_bars(events, divisions, grid.bar_count, grid.beats_per_bar),
    }
