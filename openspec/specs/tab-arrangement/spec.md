# tab-arrangement Specification

## Purpose

Turns detected notes into playable, readable tracks with rhythm, tuning and string/fret positions.

## Requirements

### Requirement: Propose tracks from the lineup
The system SHALL assign each accepted note to one part of the confirmed lineup, and SHALL put all winds in one track unless the user asks for separate ones.

#### Scenario: Band with winds
- **WHEN** the lineup is guitar, bass, drums, voice and winds
- **THEN** exactly five tracks are proposed

#### Scenario: Same note on several winds
- **WHEN** trumpet and saxophone detections share pitch and onset
- **THEN** the winds track contains that note once

### Requirement: Quantize to the bar grid
The system SHALL express notes as standard durations on the bar grid, supporting sixteenth notes and eighth-note triplets, and every bar SHALL add up to its time signature.

#### Scenario: Complete bars
- **WHEN** a song is arranged in 4/4
- **THEN** every bar of every track lasts exactly four quarter notes, including rests

### Requirement: Propose a tuning
The system SHALL propose a tuning for each fretted track that covers its reliable notes, and SHALL let the user choose another.

#### Scenario: Bass below low E
- **WHEN** reliable bass notes go below E1
- **THEN** a tuning that reaches them is proposed, such as a five-string bass

#### Scenario: Note out of range
- **WHEN** the chosen tuning cannot play a note
- **THEN** the note is reported and is not silently transposed

### Requirement: Assign playable positions
The system SHALL give every note in a fretted track a string and fret that reproduce its pitch, with no more than one note per string at a time, and SHALL prefer positions with little hand movement.

#### Scenario: Chord
- **WHEN** three notes sound together on guitar
- **THEN** they use three different strings within a playable fret span, or the chord is reported as unplayable
