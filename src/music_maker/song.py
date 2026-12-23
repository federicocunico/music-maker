"""The stages that turn a song into a tab, in order."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from .models import registry
from .pipeline import Decisions, Event, Pipeline, Stage
from .project import Project
from .stages import (
    arrange,
    consensus,
    export,
    harmony,
    lead_rhythm,
    lineup,
    parts,
    rhythm,
    separate,
    techniques,
    transcribe,
)
from .storage import read_json, write_json

CHECKPOINTS = ("lineup", "rhythm", "parts")

STAGES = [
    Stage("separate", separate.run),
    Stage("lineup", lineup.run, version=2, needs=("separate",), checkpoint="lineup", check=lineup.check),
    Stage("rhythm", rhythm.run, version=2, needs=("separate",), checkpoint="rhythm", check=rhythm.check),
    Stage("grid", rhythm.run_grid, needs=("rhythm",), decisions=("rhythm",)),
    Stage("notes_mix", transcribe.run_mix, settings=("engine", "mode")),
    Stage(
        "notes_lineup",
        transcribe.run_lineup,
        version=3,
        needs=("separate",),
        settings=("engine",),
        decisions=("lineup",),
    ),
    Stage(
        "notes_shifted",
        transcribe.run_shifted,
        needs=("separate",),
        settings=("engine", "mode"),
        decisions=("lineup",),
    ),
    Stage(
        "notes_stems",
        transcribe.run_stems,
        version=3,
        needs=("separate",),
        settings=("engine", "mode"),
        decisions=("lineup",),
    ),
    Stage("drum_hits", transcribe.run_drums, needs=("separate",), decisions=("lineup",)),
    Stage(
        "consensus",
        consensus.run,
        version=3,
        needs=("separate", "notes_mix", "notes_lineup", "notes_shifted", "notes_stems", "drum_hits"),
        decisions=("lineup",),
        extra=consensus.tuning_of,
    ),
    Stage(
        "parts",
        parts.run,
        version=3,
        needs=("separate", "consensus", "grid"),
        decisions=("lineup",),
        checkpoint="parts",
        check=parts.check,
    ),
    Stage("arrange", arrange.run, version=5, needs=("consensus", "parts", "grid"), decisions=("parts",)),
    Stage("export", export.run, version=2, needs=("arrange",)),
    # After the export, so that the tab is ready while techniques are still being looked for.
    Stage("techniques", techniques.run, version=3, needs=("arrange", "separate")),
]

# Added for songs that ask for lead and rhythm guitar apart, and needed by the stages that use it.
LEAD_RHYTHM = Stage("lead_rhythm", lead_rhythm.run, needs=("separate",))


# Added for songs that ask for a harmony track. Only the published tabs change.
HARMONY = Stage("harmony", harmony.run, needs=("export", "separate", "grid"), settings=("voicing",))
VOICINGS = harmony.VOICINGS


def stages_of(split: bool, chords: bool = False) -> list[Stage]:
    """The stages of a song. Without the options they are exactly those songs were always made with."""
    if not split and not chords:
        return STAGES
    found = []
    for stage in STAGES:
        if split and stage.name in ("lineup", "parts"):
            stage = replace(stage, needs=(*stage.needs, LEAD_RHYTHM.name))
        found.append(stage)
        if split and stage.name == "separate":
            found.append(LEAD_RHYTHM)
        if chords and stage.name == "export":
            found.append(HARMONY)
    return found


# Every stage a song can have, for finding one by name.
KNOWN_STAGES = stages_of(True, True)

# Stages the tab does not need: a song is ready without them.
OPTIONAL = ("techniques",)

TITLES = {
    "separate": "Separating instruments",
    "lead_rhythm": "Separating lead and rhythm guitar",
    "lineup": "Finding the lineup",
    "rhythm": "Finding the beat",
    "grid": "Drawing the bars",
    "notes_mix": "Transcribing the mix",
    "notes_lineup": "Transcribing known instruments",
    "notes_shifted": "Listening a second time",
    "notes_stems": "Transcribing the stems",
    "drum_hits": "Transcribing the drums",
    "consensus": "Combining the results",
    "parts": "Assigning notes to parts",
    "arrange": "Writing the tab",
    "export": "Exporting",
    "harmony": "Adding the harmony track",
    "techniques": "Looking for playing techniques",
}


def saved_settings(project: Project) -> dict:
    file = project.root / "settings.json"
    return read_json(file) if file.exists() else {"mode": "quality", "fallback": False}


def set_lead_rhythm(project: Project, on: bool) -> None:
    """Choose whether lead and rhythm guitar are told apart for this song.

    A change makes the lineup a new question: the saved answers were about other
    parts. Saved versions of the tab are not touched.
    """
    saved = saved_settings(project)
    if bool(saved.get("lead_rhythm")) == on:
        return
    write_json(project.root / "settings.json", {**saved, "lead_rhythm": on})
    decisions = Decisions(project)
    for checkpoint in ("lineup", "parts"):
        decisions.reset(checkpoint)


def set_harmony(project: Project, on: bool | None = None, voicing: str | None = None) -> None:
    """Choose whether this song gets a harmony track, and its chord shapes; None keeps the choice.

    Nothing is asked again: the track changes only the published tabs.
    """
    if voicing is not None and voicing not in VOICINGS:
        raise ValueError(f"Unknown chord shapes {voicing!r}. Use {' or '.join(VOICINGS)}.")
    saved = saved_settings(project)
    chosen = {**saved}
    if on is not None:
        chosen["harmony"] = on
    if voicing is not None:
        chosen["voicing"] = voicing
    if chosen != saved:
        write_json(project.root / "settings.json", chosen)


def make_pipeline(
    project: Project,
    mode: str | None = None,
    fallback: bool | None = None,
    on_event: Callable[[Event], None] = lambda e: None,
    harmony: bool | None = None,
    voicing: str | None = None,
) -> Pipeline:
    """The pipeline for a song. Mode, models and the harmony track stay as last chosen for it."""
    set_harmony(project, harmony, voicing)
    saved = saved_settings(project)
    chosen = {
        **saved,
        "mode": saved["mode"] if mode is None else mode,
        "fallback": saved["fallback"] if fallback is None else fallback,
    }
    if chosen != saved:
        write_json(project.root / "settings.json", chosen)
    usable = not chosen["fallback"] and registry.muscriptor_access()[0]
    settings = {"mode": chosen["mode"], "engine": "muscriptor" if usable else "fallback"}
    split = bool(chosen.get("lead_rhythm"))
    if split:
        settings["lead_rhythm"] = True
    chords = bool(chosen.get("harmony"))
    if chords:
        settings["voicing"] = chosen.get("voicing", "jazz")
    return Pipeline(project, stages_of(split, chords), settings, on_event)
