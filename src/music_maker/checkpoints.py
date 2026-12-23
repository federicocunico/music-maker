"""Answering checkpoints, the same way from the terminal and from the studio."""

from __future__ import annotations

from dataclasses import dataclass

from .edits import EditError, edit
from .grid import Grid, build_grid, grid_from_json
from .pipeline import PROPOSAL, Decisions, Stage
from .project import Project
from .storage import read_json


@dataclass(frozen=True)
class Question:
    """A checkpoint as it stands: the proposal and the answer in force."""

    name: str
    proposal: dict
    value: dict
    confirmed: bool
    # Why an earlier answer no longer applies, if so.
    problem: str | None


def stage_of(checkpoint: str) -> Stage:
    from .song import STAGES

    # The split changes what lineup and parts need, not how their answers are checked.
    return next(s for s in STAGES if s.checkpoint == checkpoint)


def load(project: Project, checkpoint: str) -> Question | None:
    """None while the pipeline has not reached this checkpoint."""
    stage = stage_of(checkpoint)
    file = project.stage_dir(stage.name) / PROPOSAL
    if not file.exists():
        return None
    proposal = read_json(file)
    stored = Decisions(project).all().get(checkpoint)
    problem = stage.check(stored, proposal) if stored is not None and stage.check else None
    confirmed = stored is not None and problem is None
    return Question(checkpoint, proposal, stored if confirmed else proposal["value"], confirmed, problem)


def verify(checkpoint: str, value: dict, proposal: dict) -> None:
    """The same test the pipeline will apply to the answer."""
    check = stage_of(checkpoint).check
    problem = check(value, proposal) if check else None
    if problem:
        raise EditError(problem)


def change(project: Project, checkpoint: str, value: dict, command: str, proposal: dict) -> dict:
    """One edit, checked the same way the pipeline will check it."""
    changed = edit(checkpoint, value, command, proposal, load_grid(project))
    verify(checkpoint, changed, proposal)
    return changed


def affected(checkpoint: str) -> list[str]:
    """Stages that run again when the answer changes."""
    from .song import STAGES

    again: list[str] = []
    for stage in STAGES:
        if checkpoint in stage.decisions or any(n in again for n in stage.needs):
            again.append(stage.name)
    return again


def load_grid(project: Project) -> Grid | None:
    file = project.stage_dir("grid") / "grid.json"
    return grid_from_json(read_json(file)) if file.exists() else None


def rhythm_grid(project: Project, value: dict) -> Grid:
    """The bars a rhythm answer would give, before it is confirmed."""
    start = read_json(project.stage_dir("rhythm") / "detected.json")["music_start"]
    return build_grid(value, project.info["duration"], start)
