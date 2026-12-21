"""Run a song again with another configuration, reusing everything it can.

A configuration is written as text:

    quality             every pass, as `make run`
    fast                one pass
    lineup              only the named passes (mix, lineup, shifted, stems), joined by +
    lineup+stems
    quality:enough=3    any of them with values of the acceptance rule changed:
                        enough (votes), weight (of audio support in a vote),
                        support (needed by a single pass), drum_votes

The song itself always holds the quality run. Every other configuration works on
a copy in ``<evaluation>/runs/<configuration>/<song>`` whose files are hard links
to the song's, so only the stages the configuration changes run again.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..config import MODES
from ..models import registry
from ..pipeline import MANIFEST, Event, Pipeline
from ..project import Project
from ..song import STAGES
from ..stages.consensus import PASSES
from ..storage import read_json, remove_tree

KNOBS = {"enough": float, "weight": float, "support": float, "drum_votes": int}


class ConfigError(Exception):
    """The message is shown to the user."""


@dataclass(frozen=True)
class Config:
    name: str
    mode: str = "quality"
    tuning: dict = field(default_factory=dict)

    @property
    def is_base(self) -> bool:
        return self.mode == "quality" and not self.tuning

    @property
    def folder(self) -> str:
        return "".join(c if c.isalnum() or c in "+-=." else "_" for c in self.name)


def parse(text: str) -> Config:
    base, _, knobs = text.strip().partition(":")
    tuning: dict = {}
    if base in MODES:
        mode = base
    else:
        passes = base.split("+")
        unknown = [p for p in passes if p not in PASSES]
        if unknown:
            raise ConfigError(
                f"Unknown configuration {base!r}. Use {', '.join(MODES)}, or passes among "
                f"{', '.join(PASSES)} joined by +."
            )
        mode, tuning["passes"] = "quality", [p for p in PASSES if p in passes]
    for item in filter(None, knobs.split(",")):
        key, _, value = item.partition("=")
        if key not in KNOBS:
            raise ConfigError(f"Unknown value {key!r}. Use {', '.join(KNOBS)}.")
        try:
            tuning[key] = KNOBS[key](value)
        except ValueError:
            raise ConfigError(f"{key} needs a number, not {value!r}.") from None
    return Config(text.strip(), mode, tuning)


def settings(config: Config) -> dict:
    engine = "muscriptor" if registry.muscriptor_access()[0] else "fallback"
    return {"mode": config.mode, "engine": engine, "tuning": config.tuning or None}


def link_tree(source: Path, target: Path) -> None:
    """Copy a folder as hard links, or plain copies where links are not possible."""
    for root, folders, files in os.walk(source):
        folders[:] = [f for f in folders if not f.startswith(".")]
        here = target / Path(root).relative_to(source)
        here.mkdir(parents=True, exist_ok=True)
        for name in files:
            try:
                os.link(Path(root) / name, here / name)
            except OSError:
                shutil.copy2(Path(root) / name, here / name)


def prepare(song: Project, config: Config, runs: Path) -> Project:
    if config.is_base:
        return song
    target = runs / config.folder / song.root.name
    remove_tree(target)
    target.mkdir(parents=True)
    for name in ("project.json", "decisions.json"):
        if (song.root / name).exists():
            os.link(song.root / name, target / name)
    for name in ("audio", "stages", "reference"):
        if (song.root / name).exists():
            link_tree(song.root / name, target / name)
    return Project(target)


def run(
    song: Project, config: Config, runs: Path, on_event: Callable[[Event], None] = lambda e: None
) -> Project:
    """The song's results with this configuration, up to the tab."""
    project = prepare(song, config, runs)
    outcome = Pipeline(project, STAGES, settings(config), on_event).run(auto=True, until="arrange")
    if outcome.problem:
        raise ConfigError(outcome.problem)
    return project


def seconds(project: Project, config: Config) -> float | None:
    """Time the configuration needs up to the tab; None when a step was never timed."""
    left_out = {f"notes_{p}" for p in PASSES if p not in config.tuning.get("passes", PASSES)}
    total = 0.0
    for stage in STAGES:
        if stage.name == "export":
            break
        if stage.name in left_out:
            continue
        manifest = project.stage_dir(stage.name) / MANIFEST
        value = read_json(manifest).get("seconds") if manifest.exists() else None
        if value is None:
            return None
        total += value
    return total
