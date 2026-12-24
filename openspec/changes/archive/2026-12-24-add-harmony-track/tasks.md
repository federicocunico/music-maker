# Tasks

## 1. Pipeline

- [x] 1.1 Add the `harmony` stage for songs with the feature on, after `export`, with `voicing` as its setting and a time estimate in `timing.py`; verify by test that a song without it keeps the stages and every fingerprint it has today, and that changing the shapes reruns only `harmony`
- [x] 1.2 Publish the tabs of the `harmony` stage when the song has it; verify by test that the files in `exports/` end with the harmony track and that `export/` and the editor's file are unchanged
- [x] 1.3 Save `harmony` and `voicing` with the song and keep them when a run does not mention them; verify by test that turning it on for a finished song runs only `harmony` and that saved versions remain

## 2. Terminal

- [x] 2.1 Add `--harmony` and `--voicing jazz|standard` to `music-maker run`; verify with CLI tests for the default, both shapes, and a later run without the options
- [x] 2.2 Add `music-maker harmony FILE` with `--song`, `--voicing`, `--output` and `--replace`; verify with CLI tests that the original is unchanged, a last harmony track is replaced, and a Guitar Pro 5 file is refused with a message
- [x] 2.3 Describe both in the README's terminal section; verify the commands run as written

## 3. Studio

- [x] 3.1 Accept `harmony` and `voicing` in the run request and save them with the song; verify with API tests, including a run that leaves them out
- [x] 3.2 Add "Add a harmony track" to the experimental section of the home page, with the choice of shapes shown when it is on; verify with page tests, type check and build, and describe it in the README
- [x] 3.3 Add the track to an exported edited version from its own notes; verify by test that a version with changed guitar notes gets different chords

## 4. Real songs

- [ ] 4.1 Run both songs in the workspace with the feature on, open their tabs in Guitar Pro 8, and compare the chords of `6-pacco` with the chart made by hand; verify by recording the agreement and what was wrong in `docs/evaluation.md` (Not done: the user archived the change on 24 December 2026 without this check in Guitar Pro)

## Workflow follow-up

- Archive the change once the real-song check is done.
