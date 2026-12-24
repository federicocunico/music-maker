# score-review Specification

## Purpose

Lets the user check the generated tab against the recording, resolve doubtful notes and correct the result.

## Requirements

### Requirement: Compare tab and recording
The studio SHALL play the original, any combination of stems, and the synthesized tab in sync with a moving cursor, with solo, mute and volume for each source.

#### Scenario: Check the bass
- **WHEN** the user solos the bass stem and the synthesized bass track
- **THEN** both play in sync with the cursor on the bass tab

#### Scenario: Loop slowly
- **WHEN** the user loops two bars at half speed
- **THEN** the range repeats at half speed with the original pitch

### Requirement: Show doubtful notes
The studio SHALL distinguish doubtful notes from reliable ones without relying on colour alone, and SHALL let the user step through them.

#### Scenario: Next doubtful note
- **WHEN** the user asks for the next doubtful note
- **THEN** the cursor moves to it and its bar can be played

### Requirement: Resolve doubtful notes
The studio SHALL let the user accept or reject a note and add a stored candidate to the tab.

#### Scenario: Restore a candidate
- **WHEN** the user adds a candidate note
- **THEN** it appears in the chosen track at its position with a playable string and fret

### Requirement: Edit the tab
The studio SHALL let the user change notes, durations, strings, frets, effects, bars, tracks and tunings, and move selected notes to another track, with undo and redo.

#### Scenario: Move notes to another track
- **WHEN** the user moves two bars from guitar to winds
- **THEN** the notes keep pitch and timing and disappear from the guitar track

#### Scenario: Undo
- **WHEN** the user undoes the move
- **THEN** both tracks return to their earlier content

### Requirement: Keep manual edits safe
The studio SHALL save edits separately from generated results, and a later pipeline run SHALL NOT overwrite them.

#### Scenario: Rerun after editing
- **WHEN** the user reruns the parts stage on an edited song
- **THEN** the edited tab is kept as a version and the user chooses which one to open

### Requirement: Export the reviewed tab
The studio SHALL export the current tab as `.gp`, with or without the original audio, and as MIDI.

#### Scenario: Download
- **WHEN** the user exports with audio after editing
- **THEN** the file contains the edits and the synced recording
