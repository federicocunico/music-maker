# Proposal

## Why

The terminal pipeline can ask questions, but judging "is this guitar or winds?" or "is this note right?" needs ears and eyes at the same time. A browser interface lets the user steer the extraction while it runs and correct the tab against the original stems.

Depends on `add-transcription-pipeline`.

## What Changes

- Add a local web studio, started with one command, that imports songs, runs the pipeline and shows live progress.
- Turn the lineup, rhythm and parts checkpoints into visual steps with audio to listen to, alternatives to pick and values to change.
- Show the tab next to the recording, with synced playback of original, stems and synthesized tab.
- Highlight doubtful notes and let the user accept, reject or replace them with stored candidates.
- Edit the tab in the browser, reusing the editing engine and studio components of its-mytabs.

Out of scope: user accounts, remote access, cloud processing and mobile layouts.

## Capabilities

### New Capabilities
- `extraction-control`: importing songs, running the pipeline and answering checkpoints in the browser.
- `score-review`: listening, checking, correcting and saving the tab.

### Modified Capabilities

None.

## Impact

- New local HTTP server in the Python package and a new `web/` application (Vue 3, alphaTab 1.8.0).
- Code copied from its-mytabs under its MIT licence, with the notice retained.
- New `studio` and `dev` Makefile targets and a README section.
