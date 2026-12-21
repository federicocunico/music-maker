"""The first start of the installed program: access to the main model, or not."""

from __future__ import annotations

import subprocess
import sys
import webbrowser
from collections.abc import Callable
from pathlib import Path

from .config import models_dir
from .models import registry

SKIPPED = "main-model-skipped"
TERMS = f"""
[bold]The main model[/]
MuScriptor recognises every kind of instrument. It is free, but its authors ask you to accept
their terms: no commercial use, and you must have the rights to the music you transcribe.
You need a free account at Hugging Face, where the model is published.

Without it, simpler models are used. They only know guitar, bass, piano and drums.
The terms: {registry.MUSCRIPTOR_PAGE}
"""


def sign_in() -> bool:
    """Shows a code to enter in the browser. The sign-in stays on this computer."""
    hf = Path(sys.executable).with_name("hf.exe" if sys.platform == "win32" else "hf")
    return subprocess.run([str(hf), "auth", "login", "--format", "human"]).returncode == 0


def welcome(
    say: Callable[[str], None],
    ask: Callable[[str], str],
    again: bool = False,
    skip: bool = False,
    login: Callable[[], bool] = sign_in,
    browse: Callable[[str], object] = webbrowser.open,
) -> bool:
    """Whether the main model will be used. Asks only once, unless told to do it again."""
    skipped = models_dir() / SKIPPED
    if skipped.exists() and not again:
        return False
    if registry.muscriptor_access()[0]:
        skipped.unlink(missing_ok=True)
        return True
    say(TERMS)
    while not skip:
        if ask("Press Enter to sign in, or type S to skip: ").strip().lower() == "s":
            break
        if not login():
            say("[yellow]The sign-in did not work.[/]")
            continue
        while not (access := registry.muscriptor_access())[0]:
            say(f"[yellow]Not yet: {access[1]}.[/] Accept the terms on the page that opens now.")
            browse(registry.MUSCRIPTOR_PAGE)
            if ask("Press Enter when you have accepted them, or type S to skip: ").strip().lower() == "s":
                break
        else:
            skipped.unlink(missing_ok=True)
            say("[green]The main model can be used.[/]")
            return True
        break
    skipped.parent.mkdir(parents=True, exist_ok=True)
    skipped.touch()
    say(
        "The simpler models will be used: guitar, bass, piano and drums. "
        "To change this later, open “Sign in to the main model” in the Start menu."
    )
    return False
