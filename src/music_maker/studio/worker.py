"""One pipeline run in its own process, reporting as JSON lines on stdout.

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
    root, mode, auto = Path(sys.argv[1]), sys.argv[2], sys.argv[3] == "auto"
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
        messages.write(json.dumps({"kind": kind, **data}) + "\n")

    try:
        run(root, mode, auto, send)
    except Exception as e:
        traceback.print_exc()
        send("error", message=explain(e))
        sys.exit(1)


def end_with_server(server: int) -> None:
    while os.read(server, 1):
        pass
    os._exit(3)


def run(root: Path, mode: str, auto: bool, send) -> None:
    from .. import doctor, downloads
    from ..models.registry import device
    from ..project import Project
    from ..song import make_pipeline
    from ..stages.export import publish

    for check in (doctor.check_ffmpeg(), doctor.check_node()):
        if check.state == "problem":
            send("error", message=f"{check.name}: {check.detail}. {check.fix}")
            return
    project = Project(root)
    downloads.follow(lambda download: send("download", download=download))
    send("device", device=device())
    pipeline = make_pipeline(
        project,
        mode=mode,
        fallback=False,
        on_event=lambda e: send(e.kind, stage=e.stage, fraction=e.fraction, message=e.message),
    )
    outcome = pipeline.run(auto=auto)
    if outcome.waiting_for:
        send("waiting", checkpoint=outcome.waiting_for)
    else:
        publish(project)
        send("finished")


def explain(error: Exception) -> str:
    """A reason the user can act on."""
    from ..stages.export import ExportFailed

    if type(error).__name__ == "OutOfMemoryError":
        return (
            "The graphics card ran out of memory. Close games and other AI programs, then continue. "
            "Finished steps are kept."
        )
    if isinstance(error, ExportFailed):
        return str(error)
    if isinstance(error, OSError) and error.errno == 28:
        return "The disk is full. Free some space, then continue. Finished steps are kept."
    return f"{type(error).__name__}: {error}"


if __name__ == "__main__":
    main()
