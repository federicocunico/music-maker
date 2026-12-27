"""Answering checkpoints, the same way from the terminal and from the studio."""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator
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
    from .song import SHEET_STAGES, STAGES

    # The split changes what lineup and parts need, not how their answers are checked.
    return next(s for s in (*STAGES, *SHEET_STAGES) if s.checkpoint == checkpoint)


def load(project: Project, checkpoint: str) -> Question | None:
    """None while the pipeline has not reached this checkpoint."""
    stage = stage_of(checkpoint)
    file = project.stage_dir(stage.name) / PROPOSAL
    if not file.exists():
        return None
    proposal = read_json(file)
    answer, problem = stage.answer(Decisions(project).all(), proposal)
    confirmed = answer is not None
    return Question(checkpoint, proposal, answer if confirmed else proposal["value"], confirmed, problem)


@contextlib.contextmanager
def expected_form() -> Iterator[None]:
    """An answer may come from anyone, and what reads it takes its form for granted."""
    try:
        yield
    except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError) as e:
        raise EditError("This answer does not have the form of the one that was proposed.") from e


def verify(checkpoint: str, value: dict, proposal: dict) -> None:
    """The same test the pipeline will apply to the answer."""
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except ValueError:  # half an emoji, or a number without end
        raise EditError("This answer holds a letter or a number that cannot be saved.") from None
    check = stage_of(checkpoint).check
    with expected_form():
        problem = check(value, proposal) if check else None
    if problem:
        raise EditError(problem)


def change(project: Project, checkpoint: str, value: dict, command: str, proposal: dict) -> dict:
    """One edit, checked the same way the pipeline will check it."""
    grid = load_grid(project)
    with expected_form():
        changed = edit(checkpoint, value, command, proposal, grid)
    verify(checkpoint, changed, proposal)
    return changed


def load_grid(project: Project) -> Grid | None:
    file = project.stage_dir("grid") / "grid.json"
    return grid_from_json(read_json(file)) if file.exists() else None


def rhythm_grid(project: Project, value: dict) -> Grid:
    """The bars a rhythm answer would give, before it is confirmed."""
    start = read_json(project.stage_dir("rhythm") / "detected.json")["music_start"]
    return build_grid(value, project.info["duration"], start)
