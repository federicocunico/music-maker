# stem-separation Specification

## Purpose

Splits a recording into separately playable stems that support transcription, instrument attribution and review by ear.

## Requirements

### Requirement: Separate instrument stems
The system SHALL produce time-aligned stems for bass, drums, guitar, piano, vocals and other, each with the same duration as the source.

#### Scenario: Band recording
- **WHEN** separation completes for a song
- **THEN** all six stems exist and play back in sync with the original

### Requirement: Split vocals and drums further
The system SHALL split vocals into lead and backing, and drums into kick, snare, toms, hi-hat, ride and crash.

#### Scenario: Secondary split
- **WHEN** the vocals and drums stems contain audible material
- **THEN** lead and backing vocals and the six drum pieces are available as separate files

### Requirement: Report inactive stems
The system SHALL record when each stem is audible and SHALL mark a stem with no audible material as inactive.

#### Scenario: Instrument not in the song
- **WHEN** a stem stays below the audibility threshold for the whole song
- **THEN** it is marked inactive and is not proposed as an instrument in the lineup
