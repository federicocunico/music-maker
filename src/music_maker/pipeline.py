"""Runs stages in order, reusing finished results and stopping at checkpoints.

A stage reads earlier stage folders and writes its own. Its manifest records a
fingerprint of everything that can change the result: stage version, settings,
the decisions it reads, and the fingerprints of the stages it depends on.

A checkpoint is data, not a prompt. A stage writes ``proposal.json``; the user's
answer is kept in ``decisions.json``. Terminal and web are two ways to fill it.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .project import Project
from .storage import fingerprint, read_json, remove_tree, replace_dir, write_json

PROPOSAL = "proposal.json"
MANIFEST = "manifest.json"


@dataclass
class Context:
    """What a stage may read while it runs."""

    project: Project
    settings: dict[str, Any]
    decisions: dict[str, Any]
    out: Path
    report: Callable[[float, str], None] = lambda fraction, message: None

    def stage(self, name: str) -> Path:
        return self.project.stage_dir(name)


@dataclass(frozen=True)
class Stage:
    name: str
    run: Callable[[Context], None]
    version: int = 1
    needs: tuple[str, ...] = ()
    settings: tuple[str, ...] = ()
    decisions: tuple[str, ...] = ()
    # Values computed at run time that affect the result, such as model availability.
    extra: Callable[[dict[str, Any]], Any] | None = None
    # Name of the decision this stage proposes, if any.
    checkpoint: str | None = None
    # Returns an error text when a stored decision no longer fits the proposal.
    check: Callable[[Any, dict], str | None] | None = None


@dataclass
class Event:
    kind: str  # "start", "progress", "done", "reused"
    stage: str
    fraction: float = 0.0
    message: str = ""


@dataclass
class Outcome:
    waiting_for: str | None = None
    proposal: dict | None = None
    problem: str | None = None
    ran: list[str] = field(default_factory=list)
    reused: list[str] = field(default_factory=list)
    # Proposals accepted without asking, by checkpoint name.
    accepted: dict[str, dict] = field(default_factory=dict)


class Decisions:
    """The user's answers, by checkpoint name."""

    def __init__(self, project: Project):
        self._path = project.decisions_file

    def all(self) -> dict[str, Any]:
        return read_json(self._path) if self._path.exists() else {}

    def set(self, name: str, value: Any) -> None:
        write_json(self._path, {**self.all(), name: value})

    def reset(self, name: str) -> bool:
        data = self.all()
        if name not in data:
            return False
        del data[name]
        write_json(self._path, data)
        return True


class Pipeline:
    def __init__(
        self,
        project: Project,
        stages: list[Stage],
        settings: dict[str, Any],
        on_event: Callable[[Event], None] = lambda e: None,
    ):
        self.project, self.stages, self.settings, self.on_event = project, stages, settings, on_event

    def run(self, auto: bool = False, until: str | None = None) -> Outcome:
        """Run to the end, to an unanswered checkpoint, or through stage ``until``."""
        outcome = Outcome()
        stored = Decisions(self.project).all()
        effective: dict[str, Any] = {}
        prints: dict[str, str] = {}
        for stage in self.stages:
            prints[stage.name] = self._fingerprint(stage, prints, effective)
            if self._is_complete(stage, prints[stage.name]):
                outcome.reused.append(stage.name)
                self.on_event(Event("reused", stage.name))
            else:
                self._execute(stage, prints[stage.name], effective)
                outcome.ran.append(stage.name)
            if stage.checkpoint:
                proposal = read_json(self.project.stage_dir(stage.name) / PROPOSAL)
                answer, problem = stored.get(stage.checkpoint), None
                if answer is not None and stage.check:
                    problem = stage.check(answer, proposal)
                if answer is not None and problem is None:
                    effective[stage.checkpoint] = answer
                elif auto:
                    effective[stage.checkpoint] = proposal["value"]
                    outcome.accepted[stage.checkpoint] = {**proposal, "problem": problem}
                else:
                    outcome.waiting_for, outcome.proposal, outcome.problem = (
                        stage.checkpoint,
                        proposal,
                        problem,
                    )
                    return outcome
            if stage.name == until:
                return outcome
        return outcome

    def status(self) -> list[tuple[str, str]]:
        """The state of every stage, without running anything."""
        stored = Decisions(self.project).all()
        effective: dict[str, Any] = {}
        prints: dict[str, str] = {}
        rows, blocked = [], False
        for stage in self.stages:
            if blocked:
                rows.append((stage.name, "pending"))
                continue
            prints[stage.name] = self._fingerprint(stage, prints, effective)
            if not self._is_complete(stage, prints[stage.name]):
                rows.append((stage.name, "pending"))
                blocked = True
                continue
            state = "done"
            if stage.checkpoint:
                proposal = read_json(self.project.stage_dir(stage.name) / PROPOSAL)
                effective[stage.checkpoint] = stored.get(stage.checkpoint, proposal["value"])
                state = "done, confirmed" if stage.checkpoint in stored else "done, proposal not confirmed"
            rows.append((stage.name, state))
        return rows

    def _fingerprint(self, stage: Stage, prints: dict[str, str], decisions: dict[str, Any]) -> str:
        return fingerprint(
            {
                "stage": stage.name,
                "version": stage.version,
                "audio": self.project.info["sha256"],
                "needs": [prints[n] for n in stage.needs],
                "settings": {k: self.settings.get(k) for k in stage.settings},
                "decisions": {k: decisions[k] for k in stage.decisions},
                "extra": stage.extra(self.settings) if stage.extra else None,
            }
        )

    def _is_complete(self, stage: Stage, expected: str) -> bool:
        try:
            return read_json(self.project.stage_dir(stage.name) / MANIFEST)["fingerprint"] == expected
        except (FileNotFoundError, PermissionError):
            return False  # missing, or being replaced at this moment by a run in progress

    def _execute(self, stage: Stage, expected: str, decisions: dict[str, Any]) -> None:
        final = self.project.stage_dir(stage.name)
        tmp = final.with_name(f".{stage.name}.tmp")
        remove_tree(tmp)
        tmp.mkdir(parents=True)
        self.on_event(Event("start", stage.name))
        started = time.monotonic()
        visible = {k: decisions[k] for k in stage.decisions}
        stage.run(
            Context(
                self.project,
                self.settings,
                visible,
                tmp,
                lambda f, m="": self.on_event(Event("progress", stage.name, f, m)),
            )
        )
        # The manifest comes last, so its presence means the result is whole.
        seconds = round(time.monotonic() - started, 2)
        write_json(tmp / MANIFEST, {"stage": stage.name, "fingerprint": expected, "seconds": seconds})
        replace_dir(tmp, final)
        self.on_event(Event("done", stage.name))
