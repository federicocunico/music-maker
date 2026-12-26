"""Makes the tab of a song on a Mac, and reports what each step took of time and memory.

    uv run python scripts/measure_mac.py SONG [--mode fast] [--lighter] [--seconds 30] [--workspace DIR]

Memory is the footprint of the program as the system counts it, with what the graphics use of it.
Swap is that of the whole computer: close the other programs first. Steps already done are reused,
so a new workspace is needed to measure them again.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import torch

from music_maker import config, settings, song
from music_maker.models.registry import device
from music_maker.project import import_song
from music_maker.stages.export import publish

GB = 2**30
# Where proc_pid_rusage (version 4) writes, in numbers of 8 bytes; the first two are an identifier.
FOOTPRINT, MOST_FOOTPRINT, NUMBERS = 2 + 7, 2 + 28, 2 + 35


def footprint() -> tuple[int, int]:
    """Bytes this program holds now, and the most it ever held."""
    numbers = (ctypes.c_uint64 * NUMBERS)()
    if ctypes.CDLL(None).proc_pid_rusage(os.getpid(), 4, ctypes.byref(numbers)):
        raise OSError("macOS did not say how much memory this program holds.")
    return numbers[FOOTPRINT], numbers[MOST_FOOTPRINT]


def swap() -> int:
    said = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
    return int(float(re.search(r"used = ([\d.]+)M", said)[1]) * 2**20)


class Watch:
    """Looks at the memory twenty times a second, and keeps the most for the running step."""

    def __init__(self):
        self.steps: dict[str, dict] = {}
        self.step: str | None = None
        self.part = ""  # of the step, as its progress names it
        self.before = swap()
        threading.Thread(target=self.look, daemon=True).start()

    def look(self) -> None:
        turn = 0
        while True:
            if step := self.steps.get(self.step):
                now, graphics = footprint()[0], torch.mps.driver_allocated_memory()
                parts = step["parts"]
                parts[self.part] = max(parts.get(self.part, (0, 0, 0)), (now, graphics, time.monotonic()))
                step["memory"] = max(step["memory"], now)
                if turn % 20 == 0:
                    step["swap"] = max(step["swap"], swap())
            turn += 1
            time.sleep(0.05)

    def on_event(self, event) -> None:
        if event.kind == "start":
            self.steps[event.stage] = {"memory": 0, "swap": 0, "began": time.monotonic(), "parts": {}}
            self.step, self.part = event.stage, ""
        elif event.kind == "progress":
            self.part = event.message
        elif event.kind == "done":
            step, self.step = self.steps[event.stage], None
            began = step.pop("began")
            step["seconds"] = time.monotonic() - began
            print(
                f"{event.stage:<14}{step['seconds']:>8.1f} s{step['memory'] / GB:>8.2f} GB"
                f"{step['swap'] / GB:>8.2f} GB swap",
                flush=True,
            )
            if len(step["parts"]) > 1:
                for part, (most, graphics, moment) in step["parts"].items():
                    print(
                        f"  {part or 'before it says':<26}{most / GB:>6.2f} GB, {graphics / GB:.2f} on the graphics, "
                        f"at {moment - began:.0f} s",
                        flush=True,
                    )


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("song", type=Path)
    ask.add_argument("--mode", choices=config.MODES, default=config.MODES[0])
    ask.add_argument("--lighter", action="store_true")
    ask.add_argument("--seconds", type=float, help="only this much, from the middle of the song")
    ask.add_argument("--until", help="stop after this step")
    ask.add_argument("--workspace", type=Path, default=config.workspace_dir())
    given = ask.parse_args()
    config.keep_no_memory()  # as the program does
    given.workspace.mkdir(parents=True, exist_ok=True)

    source = given.song
    if given.seconds:
        from music_maker.project import probe_duration

        begin = max(0, (probe_duration(source) - given.seconds) / 2)
        source = given.workspace / f"{given.song.stem} {given.seconds:g}s.wav"
        cut = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            str(begin),
            "-t",
            str(given.seconds),
            "-i",
            str(given.song),
        ]
        subprocess.run([*cut, "-map", "0:a:0", str(source)], check=True)
    project = import_song(source, given.workspace)
    settings.configure(project, mode=given.mode, lighter=given.lighter, auto=True)

    watch, began = Watch(), time.monotonic()
    pipeline = song.to_run(project, watch.on_event)
    try:
        outcome = pipeline.run(auto=True, until=given.until)
    except Exception:
        print(f"Stopped in {watch.step}: at most {footprint()[1] / GB:.2f} GB, {watch.steps[watch.step]}")
        raise
    took, length = time.monotonic() - began, project.info["duration"]
    files = [] if given.until else publish(project)
    print(
        f"{device()}, {given.mode}, {pipeline.settings['engine']}: {took:.0f} s for {length:.0f} s of music "
        f"({took / length:.1f} times), at most {footprint()[1] / GB:.2f} GB, swap {watch.before / GB:.2f} GB before; "
        f"reused: {', '.join(outcome.reused) or 'nothing'}"
    )
    print(json.dumps({"steps": watch.steps, "files": [str(f) for f in files]}, default=str))


if __name__ == "__main__":
    main()
