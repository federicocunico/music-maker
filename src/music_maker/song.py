"""The stages that turn a song into a tab, in order."""

from __future__ import annotations

from collections.abc import Callable

from .models import registry
from .pipeline import Event, Pipeline, Stage
from .project import Project
from .stages import arrange, consensus, export, lineup, parts, rhythm, separate, techniques, transcribe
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

# Stages the tab does not need: a song is ready without them.
OPTIONAL = ("techniques",)

TITLES = {
    "separate": "Separating instruments",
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
    "techniques": "Looking for playing techniques",
}


def saved_settings(project: Project) -> dict:
    file = project.root / "settings.json"
    return read_json(file) if file.exists() else {"mode": "quality", "fallback": False}


def make_pipeline(
    project: Project,
    mode: str | None = None,
    fallback: bool | None = None,
    on_event: Callable[[Event], None] = lambda e: None,
) -> Pipeline:
    """The pipeline for a song. Mode and models stay as last chosen for it."""
    saved = saved_settings(project)
    chosen = {
        "mode": saved["mode"] if mode is None else mode,
        "fallback": saved["fallback"] if fallback is None else fallback,
    }
    if chosen != saved:
        write_json(project.root / "settings.json", chosen)
    usable = not chosen["fallback"] and registry.muscriptor_access()[0]
    settings = {"mode": chosen["mode"], "engine": "muscriptor" if usable else "fallback"}
    return Pipeline(project, STAGES, settings, on_event)
