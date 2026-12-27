"""What was chosen for a song: the one place that reads, checks and writes its settings.json."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace

from .config import MODES
from .pipeline import Decisions
from .project import Project
from .storage import read_json, write_json

VOICINGS = ("jazz", "standard")
# The main model, the freely downloadable ones, and the lighter size of the main model.
LARGE, SIMPLE, LIGHTER = ENGINES = ("muscriptor", "fallback", "muscriptor-medium")
ANEW = ""


def every_pass(mode: str, engine: str) -> bool:
    """Whether the recording is transcribed more than once: not in fast mode, nor by the freely
    downloadable models."""
    return mode == MODES[0] and engine != SIMPLE


class SettingsError(ValueError):
    """The message is shown to the user."""


@dataclass(frozen=True)
class Settings:
    mode: str = MODES[0]
    # The freely downloadable models were asked for.
    fallback: bool = False
    # The lighter main model was asked for: the same instruments, with less memory and time.
    lighter: bool = False
    # Accept every proposal without asking; None when nobody has said (see song.goes_alone).
    auto: bool | None = None
    # Tell lead and rhythm guitar apart.
    lead_rhythm: bool = False
    # Add a harmony track, with these chord shapes.
    harmony: bool = False
    voicing: str = VOICINGS[0]
    # The transcription models of the last run. None: never said, so its steps may tell.
    # ANEW: to be chosen again at the next run.
    engine: str | None = None

    @property
    def models(self) -> str:
        """The transcription models its results are taken to be made with."""
        return SIMPLE if self.fallback else LIGHTER if self.lighter else self.engine or LARGE


def load(project: Project) -> Settings:
    file = project.root / "settings.json"
    saved = read_json(file) if file.exists() else {}
    return Settings(**{f.name: saved[f.name] for f in fields(Settings) if f.name in saved})


def check(name: str, value: str | None) -> None:
    """Refuse a choice that does not exist, in the same words everywhere."""
    what, known = {
        "mode": ("mode", MODES),
        "voicing": ("chord shapes", VOICINGS),
        "engine": ("models", ENGINES),
    }[name]
    if value is not None and value not in known:
        raise SettingsError(f"Unknown {what} {value!r}. Use {' or '.join(known)}.")


def configure(project: Project, **choices) -> Settings:
    """Save choices for a song; None, or leaving one out, keeps what it has.

    Telling lead and rhythm apart, or no longer, makes the lineup a new question:
    the saved answers were about other parts. Saved versions of the tab stay.
    """
    before = load(project)
    given = {k: v for k, v in choices.items() if v is not None}
    if given.keys() - {"auto"} and not project.has_sound:
        raise SettingsError("A sheet is read, not heard: there is no mode, model or extra track to choose.")
    for name in ("mode", "voicing", "engine"):
        check(name, given.get(name))
    if given.get("fallback") and given.get("lighter"):
        raise SettingsError("Choose either the lighter model or the simpler ones, not both.")
    for one, other in (("fallback", "lighter"), ("lighter", "fallback")):
        if given.get(one):
            given[other] = False
    if before.engine == SIMPLE and ("mode" in given or given.get("fallback") is False):
        given.setdefault("engine", ANEW)  # asked for anew, and the better models may be within reach by now
    if before.engine == LIGHTER and given.get("lighter") is False:
        given.setdefault("engine", ANEW)
    chosen = replace(before, **given)
    if chosen != before:
        write_json(project.root / "settings.json", asdict(chosen))
    if chosen.lead_rhythm != before.lead_rhythm:
        for checkpoint in ("lineup", "parts"):
            Decisions(project).reset(checkpoint)
    return chosen
