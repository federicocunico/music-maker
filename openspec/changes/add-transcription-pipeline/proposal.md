# Proposal

## Why

Turning a recording into an editable multi-track tab means chaining separation, beat tracking, transcription, fingering and export by hand, and no single tool found during exploration covers a full band on Windows. Tests on `data/6_Pacco.mp3` (guitar, bass, drums, voice, winds) show that current open models can produce a useful draft on a local RTX 3090, as long as the user can confirm or correct ambiguous choices along the way.

## What Changes

- Add a local command-line pipeline: audio file in, multi-track Guitar Pro `.gp` out, with the original audio embedded and synced.
- Separate the song into stems: bass, guitar, piano, other, lead voice, backing vocals and individual drum pieces.
- Transcribe notes first and assign them to instruments afterwards, so a wrong label never loses a correct note.
- Combine several transcription passes and give every note a confidence value.
- Pause at checkpoints (lineup, rhythm, parts) where the user confirms, chooses or changes the proposal; an automatic mode accepts every proposal.
- Cache each stage, so changing a decision reruns only what depends on it.
- Add one-command setup, an environment check, a Makefile with quick commands and a README quickstart for other people.

Out of scope here: the browser interface (`add-review-studio`), and accuracy measurement, technique detection and multi-guitar splitting (`improve-transcription-accuracy`).

## Capabilities

### New Capabilities
- `song-project`: per-song workspace, audio import, stage caching and resuming.
- `stem-separation`: splitting a recording into instrument, voice and drum-piece stems.
- `rhythm-analysis`: tempo, meter and bar grid.
- `note-transcription`: instrument-independent note detection with confidence.
- `guided-decisions`: checkpoints where the user confirms or changes pipeline choices.
- `tab-arrangement`: notes to tracks, quantized rhythm, tuning and string/fret positions.
- `tab-export`: Guitar Pro and MIDI output.
- `project-tooling`: setup, environment check, quick commands and quickstart.

### Modified Capabilities

None.

## Impact

- New Python 3.12 package, a small Node exporter, `Makefile`, `README.md` and `.gitignore`. The repository currently holds only `data/` and `openspec/`.
- Main dependencies: PyTorch (CUDA 12.8), audio-separator, beat-this, MuScriptor, ADTOF-pytorch, hf_midi_transcription, alphaTab 1.8.0.
- Prerequisites: `uv`, Node 22, `ffmpeg`, an NVIDIA GPU, about 20 GB of free disk, and a Hugging Face account that has accepted the MuScriptor terms.
- Several model weights are non-commercial or have no stated licence. The project is for personal and research use.
