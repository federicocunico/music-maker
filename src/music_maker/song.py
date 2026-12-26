"""The stages that turn a song into a tab, in order."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from .models import registry
from .pipeline import Event, Pipeline, Stage, Step
from .project import Project
from .settings import ENGINES, LARGE, LIGHTER, SIMPLE, Settings, configure, load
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

STAGES = [
    Stage("separate", separate.run, title="Separating instruments", gpu=True),
    Stage(
        "lineup",
        lineup.run,
        title="Finding the lineup",
        version=2,
        needs=("separate",),
        checkpoint="lineup",
        check=lineup.check,
    ),
    Stage(
        "rhythm",
        rhythm.run,
        title="Finding the beat",
        gpu=True,
        version=2,
        needs=("separate",),
        checkpoint="rhythm",
        check=rhythm.check,
    ),
    Stage("grid", rhythm.run_grid, title="Drawing the bars", needs=("rhythm",), decisions=("rhythm",)),
    Stage(
        "notes_mix", transcribe.run_mix, title="Transcribing the mix", gpu=True, settings=("engine", "mode")
    ),
    Stage(
        "notes_lineup",
        transcribe.run_lineup,
        title="Transcribing known instruments",
        gpu=True,
        version=3,
        needs=("separate",),
        settings=("engine",),
        decisions=("lineup",),
    ),
    Stage(
        "notes_shifted",
        transcribe.run_shifted,
        title="Listening a second time",
        gpu=True,
        needs=("separate",),
        settings=("engine", "mode"),
        decisions=("lineup",),
    ),
    Stage(
        "notes_stems",
        transcribe.run_stems,
        title="Transcribing the stems",
        gpu=True,
        version=3,
        needs=("separate",),
        settings=("engine", "mode"),
        decisions=("lineup",),
    ),
    Stage(
        "drum_hits",
        transcribe.run_drums,
        title="Transcribing the drums",
        gpu=True,
        needs=("separate",),
        decisions=("lineup",),
    ),
    Stage(
        "consensus",
        consensus.run,
        title="Combining the results",
        version=3,
        needs=("separate", "notes_mix", "notes_lineup", "notes_shifted", "notes_stems", "drum_hits"),
        decisions=("lineup",),
        extra=consensus.tuning_of,
    ),
    Stage(
        "parts",
        parts.run,
        title="Assigning notes to parts",
        version=3,
        needs=("separate", "consensus", "grid"),
        decisions=("lineup",),
        checkpoint="parts",
        check=parts.check,
    ),
    Stage(
        "arrange",
        arrange.run,
        title="Writing the tab",
        version=5,
        needs=("consensus", "parts", "grid"),
        decisions=("parts",),
    ),
    Stage("export", export.run, title="Exporting", version=2, needs=("arrange",)),
    # After the export, so that the tab is ready while techniques are still being looked for.
    Stage(
        "techniques",
        techniques.run,
        title="Looking for playing techniques",
        version=3,
        needs=("arrange", "separate"),
        optional=True,
    ),
]
CHECKPOINTS = tuple(s.checkpoint for s in STAGES if s.checkpoint)

# Added for songs that ask for lead and rhythm guitar apart, and needed by the stages that use it.
LEAD_RHYTHM = Stage(
    "lead_rhythm", lead_rhythm.run, title="Separating lead and rhythm guitar", gpu=True, needs=("separate",)
)


# Added for songs that ask for a harmony track. Only the published tabs change.
HARMONY = Stage(
    "harmony",
    harmony.run,
    title="Adding the harmony track",
    needs=("export", "separate", "grid"),
    settings=("voicing",),
)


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


# Every stage a song can have, by name.
KNOWN_STAGES = {s.name: s for s in stages_of(True, True)}


def pipeline_settings(chosen: Settings) -> dict:
    """What the stages read. An option that is off is absent, so it changes no fingerprint."""
    settings = {"mode": chosen.mode, "engine": chosen.models}
    if chosen.lead_rhythm:
        settings["lead_rhythm"] = True
    if chosen.harmony:
        settings["voicing"] = chosen.voicing
    return settings


def make_pipeline(
    project: Project, on_event: Callable[[Event], None] = lambda e: None, **choices
) -> Pipeline:
    """The pipeline of a song, with what was last chosen for it. ``choices`` are saved first."""
    chosen = configure(project, **choices)
    if chosen.engine is None and not chosen.fallback:
        # Made before the models were remembered: whose transcriptions are these?
        for engine in ENGINES:
            if heard_with(_pipeline(project, replace(chosen, engine=engine))):
                chosen = configure(project, engine=engine)
                break
    return _pipeline(project, chosen, on_event)


def _pipeline(
    project: Project, chosen: Settings, on_event: Callable[[Event], None] = lambda e: None
) -> Pipeline:
    return Pipeline(
        project, stages_of(chosen.lead_rhythm, chosen.harmony), pipeline_settings(chosen), on_event
    )


def heard_with(pipeline: Pipeline) -> bool:
    """Whether some transcription of the song was made with the pipeline's models."""
    return any(step.done for step in pipeline.steps() if "engine" in step.stage.settings)


def to_run(project: Project, on_event: Callable[[Event], None] = lambda e: None, **choices) -> Pipeline:
    """The same, about to run: settles which transcription models are used, and remembers it.

    A song that has transcriptions keeps their models: others would make them all again, and when
    the better ones are out of reach, replace good notes with worse ones without a word.
    """
    pipeline, chosen = make_pipeline(project, on_event, **choices), load(project)
    if chosen.fallback or chosen.lighter or heard_with(pipeline):
        engine = chosen.models
    else:
        engine = LARGE if registry.muscriptor_access()[0] else SIMPLE
    if engine == LIGHTER and any("engine" in s.stage.settings and not s.done for s in pipeline.steps()):
        registry.check_medium()  # said now, and not after the separation
    return make_pipeline(project, on_event, engine=engine)


def is_ready(steps: list[Step]) -> bool:
    return all(s.done or s.stage.optional for s in steps)


def goes_alone(chosen: Settings, steps: list[Step]) -> bool:
    """Whether the song is processed without asking. When nobody has said, a finished song with
    questions that have no answer was made so."""
    if chosen.auto is not None:
        return chosen.auto
    return is_ready(steps) and any(s.stage.checkpoint and not s.confirmed for s in steps)


def before_a_change(project: Project) -> None:
    """Remember that a song was made without asking: once its answers change, nothing would tell."""
    if load(project).auto is None and goes_alone(load(project), make_pipeline(project).steps()):
        configure(project, auto=True)
