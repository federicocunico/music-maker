"""How long a song will take, on the graphics card and on the CPU.

Times are seconds of work per second of music. Each step finished in the studio
replaces its value with what this computer really needs, kept apart by device:
a workspace may be used with and without a graphics card.
"""

from __future__ import annotations

from .config import MODES
from .project import Project
from .storage import read_json, write_json

# One song on an RTX 3090.
ON_GPU = {
    "separate": 0.78,
    "lead_rhythm": 0.2,  # not measured
    "lineup": 0.1,
    "rhythm": 0.06,
    "notes_mix": 1.27,
    "notes_lineup": 1.97,
    "notes_shifted": 2.27,
    "notes_stems": 1.79,
    "drum_hits": 0.1,
    "harmony": 0.12,  # 6-pacco, with the stems; it uses only the CPU
}
# One minute of music on an Intel i9-12900F (12 threads), in the container; see docs/evaluation.md.
ON_CPU = {
    "separate": 12.7,
    "lead_rhythm": 2.4,  # one song on a Ryzen CPU
    "lineup": 0.1,
    "rhythm": 0.07,
    "notes_mix": 30.1,
    "notes_lineup": 24.8,
    "notes_shifted": 22.5,
    "notes_stems": 22.9,
    "drum_hits": 0.04,
    "harmony": 0.12,  # as on the graphics card computer: it uses only the CPU
}
# The one pass of the freely downloadable models on the CPU.
FALLBACK_ON_CPU = 0.42
# What fast mode and the fallback models leave out.
SKIPPED = {"notes_mix": 0.0, "notes_shifted": 0.0, "notes_stems": 0.0}
OTHER = 0.02
# Steps only some songs have.
OPTIONS = ("lead_rhythm", "harmony")


def _file(project: Project):
    return project.root.parent / ".timings.json"


def _key(mode: str, device: str) -> str:
    return mode if device == "cuda" else f"{mode} on {device}"


def _measured(project: Project) -> dict[str, dict[str, float]]:
    return read_json(_file(project)) if _file(project).exists() else {}


def rates(project: Project | None, mode: str, device: str, engine: str = "muscriptor") -> dict[str, float]:
    known = dict(ON_GPU if device == "cuda" else ON_CPU)
    if mode == "fast" or engine == "fallback":
        known |= SKIPPED
    if engine == "fallback":
        # Measured times are those of MuScriptor, so they say nothing here.
        return known | ({} if device == "cuda" else {"notes_lineup": FALLBACK_ON_CPU})
    return known | (_measured(project).get(_key(mode, device), {}) if project else {})


def remember(project: Project, mode: str, device: str, stage: str, seconds: float) -> None:
    known, key = _measured(project), _key(mode, device)
    rate = round(seconds / project.info["duration"], 3)
    write_json(_file(project), {**known, key: {**known.get(key, {}), stage: rate}})


def seconds_left(
    project: Project,
    mode: str,
    pending: list[str],
    device: str = "cuda",
    engine: str = "muscriptor",
    running: str | None = None,
    fraction: float = 0.0,
) -> float:
    """Expected time for the given steps."""
    known = rates(project, mode, device, engine)
    total = sum(known.get(s, OTHER) * (1 - fraction if s == running else 1) for s in pending)
    return total * project.info["duration"]


def lengths(device: str) -> dict[str, float]:
    """For each mode, how many times the length of a song it takes."""
    # The split and the harmony track are optional, so they are not part of what a song is said to take.
    return {
        mode: round(sum(v for k, v in rates(None, mode, device).items() if k not in OPTIONS), 1)
        for mode in MODES
    }


def roughly(seconds: float) -> str:
    if seconds < 50:
        return "less than a minute"
    minutes = round(seconds / 60)
    if minutes < 90:
        return "about 1 minute" if minutes == 1 else f"about {minutes} minutes"
    hours = round(minutes / 30) / 2
    return f"about {hours:g} hours"
