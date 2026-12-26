# Proposal

## Why

The project installs only on Windows and Linux with an NVIDIA card: on a Mac `uv sync` finds no solution, and the server stops because it reads `/proc`. The Mac at hand is an M2 with 8 GB of memory shared between processor and graphics, while loading the main model the way it is done today takes about 11 GB for a moment. A trial on this Mac shows that the same model fits in 4.6 GB when it is loaded differently, so a full tab on 8 GB is within reach.

The song to try is an MP4, which the program refuses only because of its extension.

## What Changes

- **MP4 files** can be imported from the studio and the terminal. Only the sound is kept, unchanged, not the video.
- **Installation on a Mac with Apple silicon**, with the same setup command. Windows and Linux keep exactly the packages they have.
- **ffmpeg comes with the project**, on Windows, Linux and Mac: setup always downloads a fixed release into the project folder and checks it, like the other packages and as the Windows program already does. It is no longer something to install by hand, and everyone uses the same one.
- **The Mac's GPU** (Metal) runs the heavy models: separation, the lead and rhythm split, and MuScriptor. The small ones stay on the processor.
- **Less memory:**
  - on a Mac the main model is read piece by piece, in half precision, instead of whole and twice;
  - separated instruments are written as soon as they are ready instead of all being held until the end, on every system;
  - graphics memory is given back between models, and has a limit, so that a run that does not fit stops with an explanation instead of blocking the computer.
- **A lighter main model, by choice**: MuScriptor medium takes a quarter of the memory and is about five times faster on this Mac. It is never chosen by the program; large stays the default.
- **A suggestion for this computer**: home page, processing screen and terminal name the most accurate model that fits in its memory and in that of its graphics card, and why. It never chooses.
- **What it costs is said first**: on a Mac, terminal and studio give the expected time and the quicker choices before a run.
- `doctor`, the README and the server's figures for memory and processor work on a Mac.

Out of scope: Macs with an Intel processor, an installer for the Mac, the GPU inside Docker on a Mac (Docker cannot reach it), other video formats, showing the video in the studio, and a rewrite of the models for MLX or Core ML.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `song-project`: MP4 is accepted, and only its sound is kept.
- `compute-device`: the GPU of a Mac is used; a run fits in 8 GB; its cost is said first; running out of memory is explained.
- `note-transcription`: the user can choose a lighter main model, and is told which one suits this computer.
- `project-tooling`: setup and environment check work on a Mac with Apple silicon, and setup brings ffmpeg on every system.

## Impact

- `pyproject.toml` and `uv.lock`: a third environment. On Apple silicon `audio-separator` needs PyTorch 2.13 or newer, so the Mac gets its own versions (2.16.0 in the trial); the pins for Windows and Linux do not change.
- `project.py`, `web/src/contract.ts` and the home page: the new format.
- `models/` (`registry`, `muscriptor`, `separator`, `adtof`, `beats`, `crnn`), `stages/separate.py`: device and memory.
- `settings.py`, `song.py`, `timing.py`, `cli.py`, `studio/`: the lighter model, times on a Mac, messages.
- `doctor.py`, `studio/computer.py`: facts about a Mac.
- A new step of `make setup` for ffmpeg: 57 MB on a Mac, 67 on Linux, 106 on Windows, in a folder that git ignores. The builds are GPL, so they are downloaded from their authors and not committed or passed on. The container and the Windows program already bring their own and do not change.
- Songs already made are not processed again: no fingerprint of a finished step changes.
- MuScriptor medium is a new download of 1.2 GB, with the same non-commercial terms, and needs a Hugging Face sign-in.
