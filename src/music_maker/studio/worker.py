"""One run of a song, or a few bars transcribed again, in its own process, reporting as JSON
lines on stdout.

A separate process is what makes "Stop" reliable: when it ends, the graphics
memory is free. It also ends by itself when the server goes away, because its
stdin closes.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import traceback
import warnings
from pathlib import Path


def main() -> None:
    root, bars = Path(sys.argv[1]), json.loads(sys.argv[2]) if len(sys.argv) > 2 else None
    # Libraries print to stdout, so messages use a private copy of it.
    messages = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)
    os.environ.setdefault("TQDM_DISABLE", "1")
    warnings.filterwarnings("ignore")
    # Programs started by a stage must not inherit the pipe: they would wait on it.
    server = os.dup(0)
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    threading.Thread(target=end_with_server, args=(server,), daemon=True).start()

    def send(kind: str, **data) -> None:
        messages.write(json.dumps({"kind": kind, **data, **card_memory()}) + "\n")

    try:
        if bars is None:
            limit_sheet(root)
            run(root, send)
        else:
            transcribe(root, bars, send)
    except Exception as e:
        traceback.print_exc()
        known = explain(e)
        send("error", message=known or f"{type(e).__name__}: {e}", unexpected=known is None)
        sys.exit(1)


def end_with_server(server: int) -> None:
    while os.read(server, 1):
        pass
    os._exit(3)


def limit_sheet(root: Path) -> None:
    """End this process when a sheet takes more than one should: the queue tells why by its code."""
    from ..config import sheet_memory, sheet_seconds
    from ..project import Project
    from ..sheet import limits

    if not Project(root).has_sound:
        # The PDF is opened by yet another process. What was read of all its pages is here, together.
        limits.Watch(2 * sheet_memory(), sheet_seconds())


def run(root: Path, send) -> None:
    """What to do was saved with the song when the run was asked for."""
    from .. import doctor, downloads, settings
    from ..models.registry import device
    from ..project import Project
    from ..song import goes_alone, to_run
    from ..stages.export import publish

    project = Project(root)
    # A sheet needs no ffmpeg, no model and no graphics card, so nothing is asked about them.
    checks = [doctor.check_ffmpeg, doctor.check_node] if project.has_sound else [doctor.check_node]
    for check in (ask() for ask in checks):
        if check.state == "problem":
            send("error", message=f"{check.name}: {check.detail}. {check.fix}")
            return
    if project.has_sound:
        downloads.follow(lambda download: send("download", download=download))
        send("device", device=device())
    pipeline = to_run(
        project, on_event=lambda e: send(e.kind, stage=e.stage, fraction=e.fraction, message=e.message)
    )
    outcome = pipeline.run(auto=goes_alone(settings.load(project), pipeline.steps()))
    if outcome.waiting_for:
        send("waiting", checkpoint=outcome.waiting_for)
    else:
        publish(project)
        send("finished")


def transcribe(root: Path, bars: dict, send) -> None:
    from .. import downloads
    from ..models.registry import device
    from ..project import Project
    from ..refine.retry import retry
    from ..timing import RETRY
    from .songs import audio_file

    project = Project(root)
    downloads.follow(lambda download: send("download", download=download))
    send("device", device=device())
    send("start", stage=RETRY)
    notes = retry(
        project,
        audio_file(project, bars["source"]),
        bars["first"],
        bars["last"],
        bars["kinds"],
        lambda fraction: send("progress", fraction=fraction, message=""),
    )
    send("done", stage=RETRY)
    send("notes", notes=notes)
    send("finished")


def card_memory() -> dict:
    """The graphics memory this process has, once it has used the card."""
    torch = sys.modules.get("torch")
    try:
        if torch is None or not torch.cuda.is_initialized():
            return {}
        return {"held": torch.cuda.memory_reserved(), "peak": torch.cuda.max_memory_reserved()}
    except AttributeError:
        return {}  # still being imported


def out_of_memory(error: Exception) -> bool:
    """On Windows what goes to the card needs room in the computer's memory too, and says so in several ways."""
    return (
        isinstance(error, MemoryError)
        or type(error).__name__ == "OutOfMemoryError"
        or getattr(error, "winerror", None) == 1455  # "the paging file is too small"
        # Seen when a model of 5 GB was read with 5 GB of memory free.
        or (isinstance(error, RuntimeError) and "invalid python storage" in str(error))
        or (isinstance(error, RuntimeError) and "MPS backend out of memory" in str(error))  # a Mac
    )


def explain(error: Exception) -> str | None:
    """A reason the user can act on; None for what nobody foresaw."""
    from ..models.registry import NoAccess
    from ..refine.retry import RetryProblem
    from ..stages.export import ExportFailed
    from ..stages.sheet import SheetProblem

    if out_of_memory(error):
        return (
            "The graphics card, or the computer, ran out of memory. Close games and other AI programs, "
            "then continue. Finished steps are kept."
        )
    if isinstance(error, (ExportFailed, NoAccess, RetryProblem, SheetProblem)):
        return str(error)
    if isinstance(error, OSError) and error.errno == 28:
        return "The disk is full. Free some space, then continue. Finished steps are kept."
    return None


if __name__ == "__main__":
    main()
