"""Run a song again with another configuration, reusing everything it can.

A configuration is written as text:

    quality             every pass, as `make run`
    fast                one pass
    lineup              only the named passes (mix, lineup, shifted, stems), joined by +
    lineup+stems
    quality:enough=3    any of them with values of the acceptance rule changed:
                        enough (votes), weight (of audio support in a vote),
                        support (needed by a single pass), drum_votes

Songs are only read. Every configuration works on a copy in
``<evaluation>/runs/<configuration>/<song>`` whose files are hard links to those of
the quality run, so only the stages the configuration changes run again. The quality
run is the song itself when it has one, and otherwise a copy too.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..config import MODES
from ..pipeline import MANIFEST, Decisions, Event
from ..project import Project
from ..settings import load
from ..song import make_pipeline, stages_of, to_run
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
    """A copy of the song to process with this configuration."""
    target = runs / config.folder / song.root.name
    remove_tree(target)
    target.mkdir(parents=True)
    for name in ("project.json", "decisions.json", "settings.json"):
        if (song.root / name).exists():
            os.link(song.root / name, target / name)
    for name in ("audio", "stages", "reference"):
        if (song.root / name).exists():
            link_tree(song.root / name, target / name)
    return Project(target)


def process(project: Project, config: Config, on_event: Callable[[Event], None]) -> None:
    """Up to the tab, with the song's own options and answers.

    Only the quality run may choose the models: the others are held against it, so they use its own.
    """
    if config.is_base:
        pipeline = to_run(project, on_event, mode=config.mode)
    else:
        pipeline = make_pipeline(project, on_event, mode=config.mode, engine=load(project).models)
    pipeline.settings["tuning"] = config.tuning or None
    pipeline.run(auto=True, until="arrange")


def quality_run(
    song: Project, runs: Path, on_event: Callable[[Event], None] = lambda e: None, in_place: bool = False
) -> Project:
    """Where the song's quality run is, made if needed: in a copy, unless ``in_place``."""
    base = parse(MODES[0])
    if not in_place:
        steps = {step.stage.name: step.done for step in make_pipeline(song).steps()}
        if load(song).mode == base.mode and all(steps[s] for s in before_the_tab(song)):
            return song
        song = made_before(song, base, runs) or prepare(song, base, runs)
    process(song, base, on_event)
    return song


def made_before(song: Project, base: Config, runs: Path) -> Project | None:
    """The quality run of an earlier evaluation, while the song has the same choices and answers."""
    copy = Project(runs / base.folder / song.root.name)
    if not (copy.root / "project.json").exists() or copy.info != song.info:
        return None
    if Decisions(copy).all() != Decisions(song).all():
        return None
    ours, theirs = (replace(load(p), mode=base.mode, engine=None) for p in (song, copy))
    steps = {step.stage.name: step.done for step in make_pipeline(copy).steps()}
    if ours != theirs or not all(steps.get(s) for s in before_the_tab(song)):
        return None
    remove_tree(copy.root / "reference")  # the one part of a song that is only for the evaluation
    if (song.root / "reference").exists():
        link_tree(song.root / "reference", copy.root / "reference")
    return copy


def run(
    song: Project, config: Config, runs: Path, on_event: Callable[[Event], None] = lambda e: None
) -> Project:
    """The results of a song's quality run with this configuration instead."""
    if config.is_base:
        return song
    project = prepare(song, config, runs)
    process(project, config, on_event)
    return project


def before_the_tab(project: Project) -> list[str]:
    """The stages up to the tab, for a song with its options."""
    names = [stage.name for stage in stages_of(load(project).lead_rhythm)]
    return names[: names.index("export")]


def seconds(project: Project, config: Config) -> float | None:
    """Time the configuration needs up to the tab; None when a step was never timed."""
    left_out = {f"notes_{p}" for p in PASSES if p not in config.tuning.get("passes", PASSES)}
    total = 0.0
    for stage in before_the_tab(project):
        if stage in left_out:
            continue
        manifest = project.stage_dir(stage) / MANIFEST
        value = read_json(manifest).get("seconds") if manifest.exists() else None
        if value is None:
            return None
        total += value
    return total
