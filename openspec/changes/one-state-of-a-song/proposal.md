# Proposal

## Why

A review of the whole architecture found the same fact worked out in several places: which steps a song has, which answer is in force, which question is open, which recording a part is heard on, which models a song uses. The copies have already drifted, and each time the user paid: a song that can no longer be continued, two guitars that sound the same in the question that asks to tell them apart, a tab that exists and does not open. Several people using the studio at once (`add-remote-studio`) would multiply this, so it is fixed first.

## What Changes

- The state of a song is worked out in one place and everything reads it: the studio, the terminal, the remaining time, and the evaluation.
- Correcting an answer of a song made with "decide alone" processes it to the end. Today it stops at a question the user never sees, and "Continue" does nothing.
- An answer that no longer fits is treated the same way everywhere. Today a song processed automatically after its lineup changed has a tab that the studio does not open.
- What is said to run again, and for how long, is what runs. Today a song with a harmony track leaves that step out, and a corrected rhythm announces every later step, with minutes of work instead of seconds.
- The two guitars of a split song are heard apart when the user chooses who plays some bars.
- The transcription models used for a song are remembered with it: a finished song stays finished without a connection, the studio no longer replaces the models chosen in the terminal, and listing songs asks nothing of the internet.
- Evaluating a song never changes it.
- The types the pages use are generated from the server's code, and answers of the real server are checked against them, so a change on one side alone fails a test.
- The fingerprints of all steps are written down in a test, so a change that would process every song again cannot happen unnoticed.

`make run` still goes back to the most accurate mode and models unless told otherwise. No finished step runs again because of this change.

## Capabilities

### New Capabilities
- `song-state`: what is done, which answer is in force, which question is open and what would run, the same for everyone who asks.

### Modified Capabilities
- `lead-rhythm-guitar`: the two parts are heard apart also when their notes are divided.

## Impact

- `pipeline.py`, `checkpoints.py`, `song.py`, a new `settings.py`, `stems.py`, the studio server, the terminal, `evaluation/runs.py`, `evaluation/notes.py`.
- `settings.json` of a song gets the models used and whether it decides alone. Older files are read as they are.
- `web/src/contract.ts` is generated; `npm test` also checks types.
- Builds on pull request #6, which gave the separated instruments one list.
