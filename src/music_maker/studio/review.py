"""What the score view needs beside the Guitar Pro file: doubts, candidates, versions."""

from __future__ import annotations

import base64
import binascii
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path

import numpy as np

from .. import checkpoints, quantize
from ..checkpoints import load_grid
from ..pipeline import MANIFEST
from ..project import SHEET, SOUND, Project
from ..refine import repetition
from ..stages import export, harmony
from ..stages.arrange import COPY, DOUBTFUL
from ..stages.parts import apply_operations
from ..stems import heard_on
from ..storage import read_json, write_json
from ..types import PERCUSSION

# alphaTab counts 960 ticks in a quarter note.
SCALE = 960 // quantize.TICKS
GENERATED = "generated"
# Spaces of a staff. A tempo, a name, chords and high notes fit in it above a line; most of a title does not.
AROUND = 10


class VersionError(Exception):
    """The message is shown to the user."""


def score_id(project: Project) -> str | None:
    """Changes whenever the pipeline writes another tab."""
    try:
        return read_json(project.stage_dir("arrange") / MANIFEST)["fingerprint"][:16]
    except (FileNotFoundError, PermissionError):
        return None  # missing, or being replaced at this moment by a run in progress


def describe(project: Project) -> dict:
    """Tracks, bar times, and what to check: doubtful notes and detections left out of the tab, or the
    places of a sheet that were not clear."""
    score = read_json(project.stage_dir("arrange") / "score.json")
    if not project.has_sound:
        return describe_sheet(project, score)
    consensus = read_json(project.stage_dir("consensus") / "notes.json")
    grid = load_grid(project)
    sources = {
        False: {n["id"]: n for n in consensus["notes"]},
        True: {h["id"]: h for h in consensus["drums"]},
    }
    marks, written, keys = [], set(), set()
    for track in score["tracks"]:
        drums = track["percussion"]
        for bar, beats in enumerate(track["bars"]):
            for beat in beats:
                for note in beat["notes"]:
                    pitch = note["percussion"] if drums else note["pitch"]
                    written.add((drums, note["id"] % COPY))
                    keys.add((track["id"], bar, beat["start"], pitch))
                    if note["tie"] or note["confidence"] >= DOUBTFUL:
                        continue
                    marks.append(
                        {
                            "id": f"{'d' if drums else 'n'}{note['id']}",
                            "track": track["id"],
                            "bar": bar,
                            "tick": beat["start"] * SCALE,
                            "pitch": pitch,
                            "confidence": note["confidence"],
                            "heard": heard(sources[drums][note["id"] % COPY]),
                        }
                    )
    problems = {p["id"] for p in read_json(project.stage_dir("arrange") / "report.json")["problems"]}
    answer = checkpoints.load(project, "parts").value
    recorded = heard_on(answer["parts"], answer["operations"])
    return {
        "source": SOUND,
        "score": score_id(project),
        "title": score["title"],
        "beatsPerBar": score["beats_per_bar"],
        "barTimes": score["bar_times"],
        "passes": len(consensus["passes"]),
        "tracks": [
            {**{k: t[k] for k in ("id", "kind", "name", "percussion", "strings")}, "stem": recorded[t["id"]]}
            for t in score["tracks"]
        ],
        "marks": marks,
        "candidates": candidates(project, score, consensus, grid, written, keys, problems),
        "suggestions": [
            {
                **{k: v for k, v in s.items() if k != "slot"},
                "elsewhere": s["elsewhere"]
                and {"track": s["elsewhere"]["track"], "tick": round(s["elsewhere"]["slot"] * 3 * SCALE)},
                "tick": round(s["slot"] * 3 * SCALE),
                "length": round(s["length"] * 3 * SCALE),
            }
            for s in repetition.for_score(score, rejected(project))
        ],
        "rejected": [],
        "techniques": techniques(project, score, rejected(project)),
    }


def describe_sheet(project: Project, score: dict) -> dict:
    """The same for a sheet, where nothing was heard: doubts with their reason, and where each bar is printed."""
    report = read_json(project.stage_dir("arrange") / "report.json")
    staves = read_json(project.stage_dir("staves") / "staves.json")
    tracks = checkpoints.load(project, "tracks").value["tracks"]
    systems = with_surroundings(staves)
    heights = [track_heights(system, tracks) for system in systems]
    return {
        "source": SHEET,
        "score": score_id(project),
        "title": score["title"],
        "beatsPerBar": score["beats_per_bar"],
        "barTimes": score["bar_times"],
        "times": score["times"],
        "passes": 0,
        "tracks": [
            {**{k: t[k] for k in ("id", "kind", "name", "percussion", "strings")}, "stem": None}
            for t in score["tracks"]
        ],
        "marks": [],
        "candidates": [],
        "suggestions": [],
        "rejected": [],
        "techniques": [],
        "doubts": [
            {
                **{k: d.get(k) for k in ("id", "track", "bar", "reason", "text")},
                "tick": round(d["start"] * SCALE) if "start" in d else None,  # None: the whole bar
            }
            for d in report["doubts"]
        ],
        "repeats": report["repeats"],
        "assumed": report["assumed"],
        "pages": staves["pages"],
        "places": [
            {
                **{k: systems[b["system"]][k] for k in ("page", "top", "bottom")},
                "x0": b["x0"],
                "x1": b["x1"],
                "number": b["number"],
                "tracks": heights[b["system"]],
            }
            for b in staves["bars"]
        ],
    }


def with_surroundings(staves: dict) -> list[dict]:
    """The systems with what is written around their staves, such as stems, high and low notes, names and
    tempos: each up to half way to the next one on its page."""
    systems = staves["systems"]
    seen = []
    for system in systems:
        spaces = [b - a for staff in system["staves"].values() for a, b in pairwise(staff["lines"])]
        most = AROUND * min(spaces, default=0)
        beside = [s for s in systems if s["page"] == system["page"]]
        over = max((s["bottom"] for s in beside if s["bottom"] <= system["top"]), default=0)
        under = min((s["top"] for s in beside if s["top"] >= system["bottom"]), default=None)
        end = staves["pages"][system["page"] - 1]["height"]
        room_over = (system["top"] - over) / (2 if over else 1)
        room_under = end - system["bottom"] if under is None else (under - system["bottom"]) / 2
        top, bottom = system["top"] - min(most, room_over), system["bottom"] + min(most, room_under)
        seen.append({**system, "top": round(top, 2), "bottom": round(bottom, 2)})
    return seen


def sheet_question(project: Project, proposal: dict) -> dict:
    """What the page of the tracks question shows of the sheet: the line that has them all, and the lines
    whose staves are a guess."""
    systems = with_surroundings(read_json(project.stage_dir("staves") / "staves.json"))
    keys = ("page", "top", "bottom", "first", "bars")
    picture = proposal["picture"]
    if picture:
        # It has some room around it already, so it holds its line and no other.
        middle = (picture["top"] + picture["bottom"]) / 2
        for line in systems:
            if line["page"] == picture["page"] and line["top"] < middle < line["bottom"]:
                picture = {**picture, "top": line["top"], "bottom": line["bottom"]}
    return {
        "proposal": {**proposal, "picture": picture},
        "systems": [{k: systems[n][k] for k in keys} for n in proposal["unsure"]],
    }


def track_heights(system: dict, tracks: list[dict]) -> dict[str, list[float]]:
    """The first and the last line of each track in a system. A track that is hidden there is missing."""
    lines = {
        t["id"]: [y for s in t["staves"] if s in system["staves"] for y in system["staves"][s]["lines"]]
        for t in tracks
    }
    return {track: [min(ys), max(ys)] for track, ys in lines.items() if ys}


def heard(source: dict) -> list[str]:
    """Which instrument each pass reported, or the drum detectors that agree."""
    if "sources" in source:
        return source["sources"]
    return [source["labels"].get(p, ["?"])[0] for p in source["passes"]]


def candidates(
    project: Project, score: dict, consensus: dict, grid, written: set, keys: set, problems: set
) -> list[dict]:
    notes, drums = consensus["notes"], consensus["drums"]
    operations = checkpoints.load(project, "parts").value["operations"]
    owner = apply_operations(notes, read_json(project.stage_dir("parts") / "assignment.json"), operations)
    tracks = {t["id"] for t in score["tracks"]}
    drum_track = next((t["id"] for t in score["tracks"] if t["percussion"]), None)
    bar_ticks = score["beats_per_bar"] * quantize.TICKS
    last = (len(score["bar_times"]) - 1) * bar_ticks - 3

    def collect(items: list[dict], accepted: list[float], place) -> list[dict]:
        if not items:
            return []
        shift = quantize.timing_shift(grid.position(np.array(accepted))) if accepted else 0.0
        found = []
        for item in items:
            track, pitch, end = place(item)
            if track not in tracks:
                continue
            at = round((float(grid.position(item["onset"])) - shift) * 4) * 3
            at = min(max(at, 0), last)
            length = max(3, round((float(grid.position(end)) - shift) * 4) * 3 - at)
            bar, tick = divmod(at, bar_ticks)
            if (track, bar, tick, pitch) in keys:
                continue
            keys.add((track, bar, tick, pitch))
            found.append(
                {
                    "id": f"{'d' if 'piece' in item else 'n'}{item['id']}",
                    "track": track,
                    "bar": bar,
                    "tick": tick * SCALE,
                    "length": length * SCALE,
                    "pitch": pitch,
                    "confidence": item["confidence"],
                    "heard": heard(item),
                    "unplayable": "piece" not in item and item["id"] in problems,
                }
            )
        return found

    left_notes = sorted((n for n in notes if (False, n["id"]) not in written), key=lambda n: -n["confidence"])
    left_hits = sorted((h for h in drums if (True, h["id"]) not in written), key=lambda h: -h["confidence"])
    return collect(
        left_notes,
        [n["onset"] for n in notes if n["accepted"]],
        lambda n: (owner[n["id"]], n["pitch"], n["offset"]),
    ) + collect(
        left_hits,
        [h["onset"] for h in drums if h["accepted"]],
        lambda h: (drum_track, PERCUSSION["tom_mid" if h["piece"] == "toms" else h["piece"]], h["onset"]),
    )


# --- versions ------------------------------------------------------------------


def edits_dir(project: Project) -> Path:
    return project.root / "edits"


def versions(project: Project) -> list[dict]:
    """The generated tab, then the saved edits, newest first."""
    current = score_id(project)
    found = []
    for file in (f for f in edits_dir(project).glob("*.json") if f.stem.isdigit()):
        data = read_json(file)
        found.append(
            {
                "id": file.stem,
                "created": data["created"],
                "open": open_in(data["review"]),
                "outdated": data["score"] != current,
            }
        )
    found.sort(key=lambda v: -int(v["id"]))
    if current and generated_tab(project).exists():
        found.insert(0, {"id": GENERATED, "created": None, "open": None, "outdated": False})
    return found


def still_open(project: Project) -> int | None:
    """The places to check in the version that the tab opens with; None when nobody changed what was written."""
    current = score_id(project)
    saved = [f for f in edits_dir(project).glob("*.json") if f.stem.isdigit()]
    for file in sorted(saved, key=lambda f: -int(f.stem)):
        data = read_json(file)
        if data["score"] == current:
            return open_in(data["review"])
    return None


def open_in(found: dict) -> int:
    return len(found["marks"]) + len(found.get("doubts", []))


def generated_tab(project: Project) -> Path:
    """The tab without a recording inside, which a sheet has only."""
    return project.stage_dir("export") / ("song-no-audio.gp" if project.has_sound else "song.gp")


def version_file(project: Project, version: str) -> Path:
    file = generated_tab(project) if version == GENERATED else edits_dir(project) / f"{version}.gp"
    if (version != GENERATED and not version.isdigit()) or not file.exists():
        raise VersionError("This version does not exist.")
    return file


def version_data(project: Project, version: str) -> dict | None:
    version_file(project, version)
    return None if version == GENERATED else read_json(edits_dir(project) / f"{version}.json")


def save_version(project: Project, gp: str, score: str, sync: list, review: dict) -> str:
    """Keep an edited tab. Nothing the pipeline does touches this folder."""
    try:
        content = base64.b64decode(gp, validate=True)
    except binascii.Error:
        content = b""
    if not content.startswith(b"PK"):
        raise VersionError("The edited tab arrived damaged and was not saved.")
    folder = edits_dir(project)
    folder.mkdir(exist_ok=True)
    number = max((int(f.stem) for f in folder.glob("*.gp") if f.stem.isdigit()), default=0) + 1
    (folder / f"{number}.gp").write_bytes(content)
    created = datetime.now(UTC).isoformat(timespec="seconds")
    write_json(
        folder / f"{number}.json", {"created": created, "score": score, "sync": sync, "review": review}
    )
    remember_rejected(project, review.get("rejected", []))
    return str(number)


def techniques(project: Project, score: dict, turned_down: set[str] = frozenset()) -> list[dict]:
    """Suggested playing techniques, placed on the notes of the tab, surest first."""
    file = project.stage_dir("techniques") / "techniques.json"
    if not file.exists():
        return []
    places = {}
    for track in score["tracks"]:
        for bar, beats in enumerate(track["bars"]):
            for beat in beats:
                for note in beat["notes"]:
                    if not note["tie"] and not track["percussion"]:
                        places[note["id"]] = {
                            "bar": bar,
                            "tick": beat["start"] * SCALE,
                            "pitch": note["pitch"],
                        }
    found = []
    for item in read_json(file)["found"]:
        name = f"{item['technique']}:{':'.join(map(str, item['notes']))}"
        if name in turned_down or not all(n in places for n in item["notes"]):
            continue
        notes = []
        for n in item["notes"]:
            moved = item["positions"].get(str(n))
            # The studio counts strings from 1, the lowest.
            notes.append({**places[n], "place": [moved[0] + 1, moved[1]] if moved else None})
        found.append(
            {
                "id": name,
                "track": item["track"],
                "technique": item["technique"],
                "notes": notes,
                "confidence": item["confidence"],
                "amount": item["amount"],
            }
        )
    return sorted(found, key=lambda t: -t["confidence"])


def rejected(project: Project) -> set[str]:
    """Suggestions the user turned down in any saved version."""
    file = edits_dir(project) / "rejected.json"
    return set(read_json(file)) if file.exists() else set()


def remember_rejected(project: Project, names: list[str]) -> None:
    known = rejected(project)
    if not set(names) <= known:
        write_json(edits_dir(project) / "rejected.json", sorted(known | set(names)))


def export_version(project: Project, version: str) -> list[Path]:
    """Write the version as Guitar Pro, with and without the recording if the song has one, and MIDI."""
    source = version_file(project, version)
    if version == GENERATED:
        return export.publish(project)
    export.check_unpacked(source)
    folder = edits_dir(project) / ".export"
    folder.mkdir(exist_ok=True)
    label = f" (edit {version})"
    if not project.has_sound:
        (folder / "song.gp").write_bytes(source.read_bytes())
        # The page writes the file with alphaTab, as the export step does.
        export.write_as_guitar_pro(folder / "song.gp")
        export.write_midi(export.read_gp(source), folder / "song.mid")
        return export.publish(project, folder, label)
    results = [folder / name for name in export.FILES]
    with_audio, without_audio, midi = results
    audio = export.embedded_audio(project, folder)
    export.node("attach", source, edits_dir(project) / f"{version}.json", audio, with_audio)
    without_audio.write_bytes(source.read_bytes())
    export.write_midi(export.read_gp(source), midi)
    if harmony.wanted(project):
        harmony.add_to_version(project, [with_audio, without_audio])
    return export.publish(project, folder, label)
