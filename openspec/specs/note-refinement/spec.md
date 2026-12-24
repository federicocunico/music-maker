# note-refinement Specification

## Purpose

Improves notes using musical repetition and targeted second attempts, while leaving the final choice to the user.

## Requirements

### Requirement: Detect repeated passages
The system SHALL find passages that repeat within a track, tolerating small differences in timing and notes.

#### Scenario: Repeated riff
- **WHEN** a riff is repeated for several bars with a few transcription errors
- **THEN** those bars are grouped as repetitions

### Requirement: Suggest from repetition
The system SHALL suggest a correction when a bar differs from its repetitions, and SHALL NOT apply it without confirmation.

#### Scenario: One bar differs
- **WHEN** one bar out of seven has a different note
- **THEN** the note is flagged with the alternative and how many repetitions support it

#### Scenario: Real variation
- **WHEN** the user rejects the suggestion
- **THEN** the note stays and the suggestion is not shown again

### Requirement: Transcribe a passage again
The system SHALL let the user transcribe a selected range again with chosen instruments and source, and SHALL show the result as an alternative to the current notes.

#### Scenario: Retry the bass
- **WHEN** the user retries bars 16 to 20 from the bass stem
- **THEN** both versions can be played and the user chooses which to keep
