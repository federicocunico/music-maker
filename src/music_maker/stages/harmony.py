"""Add a harmony track to the exported tabs: chord names, diagrams and fingering.

Only for songs that ask for it. The editor keeps opening the tab of ``export``, which has no
such track, so it never sees a track it cannot check against the score.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import harmony
from ..pipeline import MANIFEST, Context
from ..project import Project
from ..storage import read_json
from . import export

# The tabs this stage writes in place of those of ``export``; the MIDI file stays that of ``export``.
FILES = ("song.gp", "song-no-audio.gp")
# What the stems say at each beat, kept for the edited versions of the tab.
EVIDENCE = "evidence.npz"
CHART = "chords.txt"
VOICINGS = ("jazz", "standard")


def run(ctx: Context) -> None:
    voicing = ctx.settings["voicing"]
    source = ctx.stage("export")
    ctx.report(0.05, "reading the tab")
    stems = {p.stem: p for p in sorted(ctx.stage("separate").glob("*.wav"))}
    listened = iter(np.linspace(0.1, 0.6, len(stems) + 1))
    audio = stem_evidence(
        source / "song-no-audio.gp",
        stems,
        ctx.stage("grid") / "grid.json",
        lambda message: ctx.report(float(next(listened, 0.6)), message),
    )
    if audio is not None:
        np.savez(ctx.out / EVIDENCE, **audio)
    score = read_json(ctx.stage("arrange") / "score.json")
    for done, name in enumerate(FILES):
        ctx.report(0.7 + 0.15 * done, "adding the chords" + (" to the tab without audio" if done else ""))
        _, text = harmony.add_harmony(source / name, ctx.out / name, voicing, audio=audio)
        check(score, ctx.out / name, with_audio=name == "song.gp")
    (ctx.out / CHART).write_text(text, encoding="utf-8")


def stem_evidence(tab: Path, stems: dict[str, Path], grid: Path, report) -> dict | None:
    """What the stems say at each beat of the tab, or None when its bars are not those of the grid."""
    if not stems or not grid.exists():
        return None
    score = harmony.read_gp(tab)
    data = json.loads(grid.read_text(encoding="utf-8"))
    beats, per_bar = np.asarray(data["beats"], dtype=float), int(data["beats_per_bar"])
    if (len(beats) - 1) // per_bar != len(score.bars):
        return None
    slots = harmony.make_slots(score.bars)
    return harmony.audio_evidence(stems, harmony.slot_times(slots, beats, per_bar, score.bars), report)


def check(score: dict, tab: Path, with_audio: bool) -> None:
    """The other tracks read back as the score, and the last one is the harmony track."""
    found = export.read_gp(tab)
    if not found["tracks"] or found["tracks"][-1]["name"] != "Harmony":
        raise export.ExportFailed("The harmony track is missing from the Guitar Pro file.")
    problems = export.compare(score, {**found, "tracks": found["tracks"][:-1]}, with_audio)
    if problems:
        raise export.ExportFailed(
            "The Guitar Pro file with the harmony track does not match the score: " + "; ".join(problems[:5])
        )


def wanted(project: Project) -> bool:
    from ..song import saved_settings

    return bool(saved_settings(project).get("harmony"))


def published(project: Project) -> dict[str, Path]:
    """The tabs to publish in place of those of ``export``, for a song that has the harmony track."""
    folder = project.stage_dir("harmony")
    if not wanted(project) or not (folder / MANIFEST).exists():
        return {}
    return {name: folder / name for name in FILES}


def add_to_version(project: Project, tabs: list[Path]) -> None:
    """Add the track to the tabs of an edited version, from its own notes and the song's stems."""
    from ..song import saved_settings

    voicing = saved_settings(project).get("voicing", "jazz")
    file = project.stage_dir("harmony") / EVIDENCE
    audio = dict(np.load(file)) if file.exists() else None
    for tab in tabs:
        evidence = audio
        if evidence is not None:
            slots = harmony.make_slots(harmony.read_gp(tab).bars)
            if len(evidence["chroma"]) != len(slots):  # the bars were changed: the notes alone
                evidence = None
        harmony.add_harmony(tab, tab, voicing, audio=evidence)
