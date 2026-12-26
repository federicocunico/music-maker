"""Which transcription model suits this computer: the most accurate one that fits in its memory and
in that of its graphics card. Time does not decide, and nothing is chosen for the user."""

from __future__ import annotations

from dataclasses import dataclass

from .settings import LARGE, LIGHTER, SIMPLE

NAMES = {LARGE: "MuScriptor large", LIGHTER: "MuScriptor medium", SIMPLE: "The simpler models"}
# GB of the computer's memory a whole run needs, the system included; see docs/evaluation.md. The
# lighter model was measured on a Mac only.
MEMORY = {
    "cuda": {LARGE: 8, LIGHTER: 8},
    "mps": {LARGE: 8, LIGHTER: 8},
    "cpu": {LARGE: 12, LIGHTER: 8},
}
# GB of the graphics card, or of what a Mac lends its graphics. With the lighter model it is the
# separation that takes the most.
CARD = {"cuda": {LARGE: 6, LIGHTER: 3.9}, "mps": {LARGE: 4.5, LIGHTER: 3.5}}
SYSTEM = 0.5  # what a computer keeps for itself of the memory it is sold with


@dataclass(frozen=True)
class Suggestion:
    model: str
    why: str  # shown to the user


def suggest(device: str, memory: float | None, lent: float | None) -> Suggestion | None:
    """``memory`` and ``lent``, of the computer and of its graphics, are in GB. None when not known."""
    if not memory or (device in CARD and not lent):
        return None
    problem = ""
    for model in (LARGE, LIGHTER):
        short = _short(model, device, memory, lent)
        if short is None:
            why = problem or f"it is the most accurate, and fits in {_found(device, memory, lent)}"
            return Suggestion(model, f"{NAMES[model]} is suggested for this computer: {why}.")
        problem = f"{NAMES[model]} needs {short}"
    only = "They know only guitar, bass, piano and drums."
    return Suggestion(SIMPLE, f"{NAMES[SIMPLE]} are suggested for this computer: {problem}. {only}")


def _short(model: str, device: str, memory: float, lent: float | None) -> str | None:
    """What is not enough for a model, in words."""
    if device in CARD and lent < CARD[device][model]:
        return f"{CARD[device][model]:g} GB of graphics memory, and there are {lent:.1f}"
    if memory < MEMORY[device][model] - SYSTEM:
        return f"{MEMORY[device][model]} GB of memory, and there are {memory:.0f}"
    return None


def _found(device: str, memory: float, lent: float | None) -> str:
    if device == "cuda":
        return f"the {lent:.0f} GB of the graphics card and the {memory:.0f} GB of memory"
    if device == "mps":
        return f"the {memory:.0f} GB of memory, of which the graphics may take {lent:.1f}"
    return f"the {memory:.0f} GB of memory"


def here() -> Suggestion | None:
    """For this computer. It loads PyTorch, so the server asks ``studio.computer`` instead."""
    from .doctor import memory_gb
    from .models.registry import device, lent_memory

    lent = lent_memory()
    return suggest(device(), memory_gb(), lent and lent / 2**30)
