"""The studio with stand-ins for the models, for the server and browser tests.

    python tests/fake_studio.py serve WORKSPACE PORT
    python tests/fake_studio.py work PROJECT      started by the server

A song called "Slow" waits in its first transcription; "Broken" fails there;
"Download" waits there a quarter of the way through downloading a model.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import fake_sheets
from fakes import CARD, RATE, FakeTranscriber, doubtful_song, install

WORKER = (sys.executable, str(Path(__file__).resolve()), "work")


def work() -> None:
    from music_maker.models import registry
    from music_maker.studio import worker

    registry.device = lambda: "cuda"
    root = Path(sys.argv[1])
    install(setattr, doubtful_song())
    fake_sheets.install(setattr)
    hear = FakeTranscriber.notes

    def notes(self, audio, rate, labels, report, lead=0.0):
        if root.name.startswith("broken") and not (root / "repaired").exists():
            raise RuntimeError("the model file is damaged")
        if root.name.startswith("slow"):
            report(0.3)
            time.sleep(60)
        if root.name.startswith("download"):
            from tqdm import tqdm

            from music_maker.downloads import downloading

            time.sleep(2)  # over one percent of the run, so that its bar has moved on any computer
            with downloading("Fake model"):
                tqdm(total=4_000_000_000, unit="B").update(1_000_000_000)
                time.sleep(60)
        return hear(self, audio, rate, labels, report, lead)

    FakeTranscriber.notes = notes
    worker.main()


def songs_to_add(workspace: Path) -> None:
    """Recordings and a sheet beside the workspace, for the tests to add."""
    from music_maker.audio import write_audio
    from music_maker.studio import computer
    from music_maker.timing import Times

    # The times shown depend on the device, and must not depend on the computer the tests run on.
    computer.device = lambda wait=True: "cuda"
    computer.lent_memory = lambda: CARD.total
    # The stand-ins take no time. Learned as this computer's speed, that would leave every
    # finished step counting for nothing beside the estimates for the others.
    Times.learn = lambda *measured: None

    workspace.mkdir(parents=True, exist_ok=True)
    for name in ("Tune", "Slow", "Broken", "Download"):
        write_audio(workspace.parent / f"{name}.wav", doubtful_song().mix, RATE)
    fake_sheets.write_pdf(workspace.parent / "Sheet.pdf", 2)
    for number in (1, 2):
        fake_sheets.write_picture(workspace.parent / f"Cutting {number}.png", 1600 + number)


def serve(workspace: Path, port: int) -> None:
    import uvicorn

    from music_maker.studio.app import create_app

    songs_to_add(workspace)
    uvicorn.run(create_app(workspace, WORKER), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    command = sys.argv.pop(1)
    if command == "work":
        work()
    else:
        serve(Path(sys.argv[1]), int(sys.argv[2]))
