# Tasks

## 1. Project setup and tooling

- [x] 1.1 Create the Python package, `.python-version` (3.12), `pyproject.toml` with the cu128 index and pinned git dependencies, and `uv.lock`; verify `uv sync` succeeds in a fresh clone and torch reports the GPU
- [x] 1.2 Create `exporter/` with alphaTab 1.8.0 and a lock file; verify `npm ci --prefix exporter` succeeds
- [x] 1.3 Add `.gitignore` for media in `data/`, `workspace/`, weights and environments; verify `git status` does not list `data/6_Pacco.mp3`
- [x] 1.4 Implement `music-maker doctor` (ffmpeg, Node, GPU, disk, MuScriptor access) with a fix per problem; verify with tests that simulate each missing item
- [x] 1.5 Add the Makefile (`help` as default, `setup`, `doctor`, `models`, `run`, `auto`, `test`, `lint`, `clean`); verify each target from PowerShell and Git Bash, including a song path with spaces, and that `clean` never deletes songs or exports
- [x] 1.6 Write the README quickstart: prerequisites, MuScriptor access, setup, check, first run, commands without `make`, time, limits and model terms; verify every command shown runs as written

## 2. Song projects and stage engine

- [x] 2.1 Implement ingest and the project folder; verify with tests for a valid file, a corrupt file and an unchanged source
- [x] 2.2 Implement stage manifests, atomic writes, reuse and resume; verify with fake stages that a repeated run does no work, a changed input reruns only dependents, and an interrupted stage is redone
- [x] 2.3 Implement proposals, `decisions.json` and the waiting state; verify confirm, change, reset, quit and return with tests
- [x] 2.4 Implement `run` (guided), `run --auto`, `decide` and `status` with progress output; verify with fake stages that automatic mode never prompts and ends with the list of uncertain choices

## 3. Separation and lineup

- [x] 3.1 Implement model download with SHA-256 checks and weights-only loading; verify a tampered file is refused, and record the result for each checkpoint used
- [x] 3.2 Implement the six-stem, lead/backing and drum-piece splits; verify on the sample song that all stems match the source duration within one sample frame
- [x] 3.3 Implement stem activity and inactive marking; verify with a synthetic silent stem
- [x] 3.4 Implement the lineup proposal and its terminal checkpoint; verify guitar, bass, drums, voice and winds can be confirmed for the sample song

## 4. Rhythm

- [x] 4.1 Implement beat detection, constant-tempo fit and downbeat voting; verify synthetic click tracks at constant and varying tempo, and 122.0 +/- 0.1 BPM on the sample song
- [x] 4.2 Implement uncertain ranges, alternatives and the rhythm checkpoint, with a click-over-song preview file; verify half and double tempo and a moved downbeat with tests

## 5. Notes

- [x] 5.1 Implement the MuScriptor adapter with conditioning, progress and GPU memory release; verify the three passes complete on the sample song within 24 GB
- [x] 5.2 Implement silence gating; verify a pass over the guitar stem yields no notes in its silent ranges
- [x] 5.3 Implement consensus, confidence and candidates; verify merging, vote order and thresholds with constructed notes
- [x] 5.4 Implement drum transcription with the ADTOF and DrumSep votes; verify on a synthetic drum loop and report agreement on the sample song
- [x] 5.5 Implement the fallback for missing MuScriptor access; verify with access simulated as denied that the run completes and lists missing instruments
- [x] 5.6 Implement fast mode; verify it runs one pass and marks notes as not cross-checked

## 6. Arrangement and parts

- [x] 6.1 Implement attribution with bar smoothing and wind merging; verify with constructed cases that no accepted note is lost or duplicated
- [x] 6.2 Implement the parts checkpoint: rename, merge, remove, reassign a bar range; verify pitch and timing are unchanged after each operation
- [x] 6.3 Implement quantization; verify with property tests that every bar adds up and that sixteenths and triplets are recovered from jittered input
- [x] 6.4 Implement tuning proposals and fingering; verify every position reproduces its pitch, no string is used twice at once, and a bass line down to C1 gets a tuning that reaches it

## 7. Export

- [x] 7.1 Define `score.json` and implement `export.mjs` with audio and per-bar sync points; verify by reading the file back and comparing tracks, tunings, bars, notes and sync times
- [x] 7.2 Implement audio-free export, MIDI export and protection of edited files; verify each with tests

## 8. Integration checks

- [x] 8.1 Run the sample song in guided and automatic modes from a fresh clone; verify both produce a readable `.gp`, and record times and peak GPU memory in the README
- [x] 8.2 Change the bass tuning and the first downbeat after export; verify separation and transcription are reused
- [ ] 8.3 Open the exported file in Guitar Pro or another independent reader and listen against the recording; record compatibility problems found (Not done: the user archived the change on 24 December 2026 without this check in Guitar Pro)
