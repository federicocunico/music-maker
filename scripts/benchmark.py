"""Transcribe excerpts of BabySlakh, whose exact notes are known.

Usage: uv run python scripts/benchmark.py data/slakh/babyslakh_16k data/bench Track00006 ...

The results stay on disk for scripts/score.py. Download BabySlakh (883 MB) from
https://zenodo.org/records/4603870 and unpack it in data/slakh first.
"""

import sys
import time
from pathlib import Path

import soundfile as sf

from music_maker.project import import_song
from music_maker.song import make_pipeline

START, LENGTH = 20, 60


def main(dataset: Path, workspace: Path, names: list[str]) -> None:
    (workspace / "clips").mkdir(parents=True, exist_ok=True)
    for name in names:
        clip = workspace / "clips" / f"{name}.wav"
        if not clip.exists():
            audio, rate = sf.read(dataset / name / "mix.wav", start=START * 16000, frames=LENGTH * 16000)
            sf.write(clip, audio, rate)
        project = import_song(clip, workspace)
        started = time.monotonic()
        make_pipeline(project, mode="quality", audio=False).run(auto=True, until="arrange")
        print(name, f"{time.monotonic() - started:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:])
