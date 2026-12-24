# tab-export Specification

## Purpose

Delivers the result as files that open in Guitar Pro and other music software, ready to play against the original recording.

## Requirements

### Requirement: Export Guitar Pro
The system SHALL export one `.gp` file with a named track per part, including tunings, tempo, time signature, percussion and standard notation for non-fretted instruments.

#### Scenario: Read back
- **WHEN** an exported file is loaded again
- **THEN** its tracks, tunings, bar count and notes match the arranged score

### Requirement: Include the original audio
The system SHALL embed the original audio in the `.gp` file with synchronization points, and SHALL always write a second `.gp` file without audio.

#### Scenario: Synced playback
- **WHEN** the exported file is played with its audio track
- **THEN** each bar line falls within 50 ms of its position in the recording

#### Scenario: Export without audio
- **WHEN** export completes
- **THEN** a file named `(no audio)` with the same score and no recording is next to the first one

### Requirement: Export MIDI
The system SHALL export a multi-track MIDI file with the same notes and tempo as the tab.

#### Scenario: MIDI output
- **WHEN** export completes
- **THEN** a MIDI file with one track per part is available next to the `.gp` file

### Requirement: Preserve earlier exports
The system SHALL NOT overwrite an exported file that changed after it was written.

#### Scenario: Edited export
- **WHEN** the user edited the exported `.gp` and exports again
- **THEN** the edited file is kept and the new export gets a different name
