"""The first start of the installed program: the main model's terms, accepted or not."""

from __future__ import annotations

from collections.abc import Callable

from .config import models_dir
from .models import registry

SHORTCUT = "Choose the main model"
TERMS = f"""
[bold]The main model[/]
MuScriptor recognises every kind of instrument. It is free, but its authors ask you to accept
their terms: no commercial use, and you must have the rights to the music you transcribe.
It is downloaded now: about 3 GB, which take 5 on the disk.

Without it, simpler models are used. They only know guitar, bass, piano and drums.
The terms: {registry.MUSCRIPTOR_PAGE}
"""


def welcome(
    say: Callable[[str], None],
    ask: Callable[[str], str],
    again: bool = False,
    skip: bool = False,
) -> bool:
    """Whether the main model will be used. Asks only once, unless told to do it again."""
    skipped, accepted = (
        models_dir() / name for name in (registry.MAIN_MODEL_SKIPPED, registry.MAIN_MODEL_ACCEPTED)
    )
    if skipped.exists() and not again:
        return False
    if registry.muscriptor_cached() or (accepted.exists() and not again):
        skipped.unlink(missing_ok=True)
        return True
    models_dir().mkdir(parents=True, exist_ok=True)
    say(TERMS)
    if (
        not skip
        and ask("Press Enter to accept the terms, or type S to leave it out: ").strip().lower() != "s"
    ):
        skipped.unlink(missing_ok=True)
        accepted.touch()  # its download may be interrupted, and the question is not for the next start
        say("[green]The main model will be used.[/]")
        return True
    accepted.unlink(missing_ok=True)
    skipped.touch()
    say(
        "The simpler models will be used: guitar, bass, piano and drums. "
        f"To change this later, open “{SHORTCUT}” in the Start menu."
    )
    return False
