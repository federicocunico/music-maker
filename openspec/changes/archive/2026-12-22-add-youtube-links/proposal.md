# Proposal

## Why

A song had to be a file on the computer, and many are only at hand as a YouTube link. The first step of a run can also stay at 0% for most of an hour on a CPU, which looks like a hang.

## What Changes

- Add a song from a YouTube link, in the studio and in the terminal. Only the audio is downloaded.
- Move the progress of the instrument separation with each piece of audio processed.
- Let the same recording be added twice at once, and ignore folders left by an import that was killed.

## Capabilities

### New Capabilities
- `youtube-import`: making a song from a YouTube link, its limits and its failures.
- `separation-progress`: showing how far the separation of instruments has got.

### Modified Capabilities

None in the main specs, which were empty. The requirement "Keep audio local" of `song-project`, still in the open change `add-transcription-pipeline`, is corrected there to allow downloading the audio of a link.

## Impact

- New dependency `yt-dlp[default]`; Node.js, already required, runs YouTube's JavaScript checks.
- New `POST /api/links`, a link field on the songs page, and `music-maker run` accepting a link.
- New modules `youtube.py` and `chunks.py`; changes to `project.py`, `stages/separate.py`, the studio, `uv.lock` and the README.
- Downloading goes against YouTube's terms of service; the README says to use it only for music one has the rights to.
