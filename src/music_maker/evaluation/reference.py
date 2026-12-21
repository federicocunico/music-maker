"""References: notes known to be right, frozen so that later edits cannot change them.

A reference is a copy, in ``workspace/<song>/reference/<n>.json``, of the notes
of some bars and tracks: bars of the tab that the user corrected, or a whole tab
imported from a Guitar Pro file. It holds times in the recording, so a later
change of the rhythm or of the parts does not move it.
"""

from __future__ import annotations

import base64
import binascii
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from ..project import Project
from ..stages import export
from ..storage import read_json, write_json
from .metrics import CLASSES, class_of_program
from .notes import bar_seconds, inside, written


class ReferenceProblem(Exception):
    """The message is shown to the user."""


def folder(project: Project) -> Path:
    return project.root / "reference"


def references(project: Project) -> list[dict]:
    files = sorted((f for f in folder(project).glob("*.json") if f.stem.isdigit()), key=lambda f: int(f.stem))
    return [read_json(f) for f in files if f.stem.isdigit()]


def summary(reference: dict) -> dict:
    return {k: v for k, v in reference.items() if k != "notes"} | {"count": len(reference["notes"])}


def remove(project: Project, number: str) -> None:
    file = folder(project) / f"{number}.json"
    if not number.isdigit() or not file.exists():
        raise ReferenceProblem(f"There is no reference {number}.")
    file.unlink()


def store(project: Project, data: dict) -> dict:
    target = folder(project)
    target.mkdir(exist_ok=True)
    number = max((int(f.stem) for f in target.glob("*.json") if f.stem.isdigit()), default=0) + 1
    reference = {"id": str(number), "created": datetime.now(UTC).isoformat(timespec="seconds"), **data}
    write_json(target / f"{number}.json", reference)
    return reference


def song_bar_times(project: Project) -> list[float]:
    file = project.stage_dir("arrange") / "score.json"
    if not file.exists():
        raise ReferenceProblem("This song has no tab yet. Make it first.")
    return read_json(file)["bar_times"]


def tab_of_version(project: Project, version: str) -> tuple[dict, list[float], list[str] | None]:
    """A saved tab with the start of each bar and the class of each track."""
    from ..studio import review

    try:
        file = review.version_file(project, version)
    except review.VersionError as e:
        raise ReferenceProblem(str(e)) from None
    if version == review.GENERATED:
        score = read_json(project.stage_dir("arrange") / "score.json")
        return score, score["bar_times"], None
    data = review.version_data(project, version)
    classes = [CLASSES.get(t["kind"], "other") for t in data["review"]["tracks"]]
    return export.read_gp(file), data["review"]["barTimes"], classes


def mark(
    project: Project,
    score: dict,
    bar_times: list[float],
    first: int,
    last: int,
    names: list[str] | None = None,
    classes: list[str] | None = None,
    label: str = "",
) -> dict:
    """Keep bars ``first`` to ``last`` (from 1) of some tracks, by name, as right."""
    tracks = score["tracks"]
    if not 1 <= first <= last <= max(len(t["bars"]) for t in tracks):
        raise ReferenceProblem(f"Bars {first} to {last} are not in the tab.")
    notes = written(score, bar_times, classes)
    kinds = classes or [
        CLASSES.get(t.get("kind", "")) or class_of_program(t.get("program", 0), t.get("percussion", False))
        for t in tracks
    ]
    chosen = [t["name"] for t in tracks] if names is None else names
    unknown = [n for n in chosen if n not in {t["name"] for t in tracks}]
    if unknown:
        raise ReferenceProblem(f"The tab has no track called {unknown[0]}.")
    wanted = sorted({kinds[i] for i, t in enumerate(tracks) if t["name"] in chosen})
    others = {kinds[i] for i, t in enumerate(tracks) if t["name"] not in chosen}
    if set(wanted) & others:
        clash = sorted(set(wanted) & others)[0]
        raise ReferenceProblem(f"Choose every {clash} track or none: they are measured together.")
    times = bar_seconds(bar_times, last)
    start, end = times[first - 1], times[last]
    return store(
        project,
        {
            "source": "marked",
            "label": label or f"bars {first} to {last} of {', '.join(chosen)}",
            "bars": [first, last],
            "start": round(start, 4),
            "end": round(end, 4),
            "tracks": wanted,
            "notes": inside(notes, start, end, wanted),
        },
    )


def mark_version(
    project: Project, version: str, first: int, last: int, names: list[str] | None = None
) -> dict:
    score, bar_times, classes = tab_of_version(project, version)
    return mark(project, score, bar_times, first, last, names, classes)


def mark_upload(
    project: Project, gp: str, bar_times: list[float], kinds: list[str], first: int, last: int, names
) -> dict:
    """Bars of the tab open in the studio, saved or not."""
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "tab.gp"
        file.write_bytes(decode(gp))
        score = export.read_gp(file)
    return mark(project, score, bar_times, first, last, names, [CLASSES.get(k, "other") for k in kinds])


def decode(gp: str) -> bytes:
    try:
        content = base64.b64decode(gp, validate=True)
    except binascii.Error:
        content = b""
    if not content.startswith(b"PK"):
        raise ReferenceProblem("The tab arrived damaged.")
    return content


def import_tab(project: Project, file: Path, first_bar: int = 1, names: list[str] | None = None) -> dict:
    """A Guitar Pro tab of the song, whose bar 1 is bar ``first_bar`` of the song."""
    try:
        score = export.read_gp(file)
    except export.ExportFailed:
        raise ReferenceProblem(f"{file.name} could not be read as a Guitar Pro file.") from None
    song = song_bar_times(project)
    if not 1 <= first_bar < len(song):
        raise ReferenceProblem(f"The song has no bar {first_bar}.")
    bar_times = song[first_bar - 1 :]
    bars = max(len(t["bars"]) for t in score["tracks"])
    chosen = names or [t["name"] for t in score["tracks"]]
    reference = mark(project, score, bar_times, 1, bars, chosen, label=f"{file.name} from bar {first_bar}")
    reference["source"] = "imported"
    reference["bars"] = [first_bar, first_bar + bars - 1]
    write_json(folder(project) / f"{reference['id']}.json", reference)
    return reference
