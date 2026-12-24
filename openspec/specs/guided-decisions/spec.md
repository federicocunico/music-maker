# guided-decisions Specification

## Purpose

Lets the user steer the extraction while it runs, by confirming, choosing or changing the proposals the system is unsure about.

## Requirements

### Requirement: Pause at checkpoints
In guided mode the system SHALL pause after proposing the lineup, the rhythm and the parts, and SHALL continue only after the user confirms or changes the proposal.

#### Scenario: Confirm a proposal
- **WHEN** the user confirms the proposed rhythm
- **THEN** the pipeline continues with it

#### Scenario: Change the lineup
- **WHEN** the lineup proposes piano and the user replaces it with winds
- **THEN** the following stages use winds and create no piano track

### Requirement: Show evidence and alternatives
Each checkpoint SHALL show the proposed value, the available alternatives and the reason for any uncertainty.

#### Scenario: Ambiguous instrument
- **WHEN** a group of notes could belong to guitar or winds
- **THEN** the parts checkpoint shows both options, the time range and the stem files to listen to

### Requirement: Run without interaction
The system SHALL provide an automatic mode that accepts every proposal without prompting, and SHALL list the uncertain choices at the end.

#### Scenario: Automatic run
- **WHEN** the user runs a song in automatic mode
- **THEN** a tab is produced without prompts and the summary lists the choices worth reviewing

### Requirement: Remember and revise decisions
The system SHALL store user decisions with the project, SHALL apply them on later runs and SHALL let the user change or reset any of them at any time.

#### Scenario: Revise after export
- **WHEN** the user changes the bass tuning after a tab was exported
- **THEN** a new tab is produced without repeating separation or transcription

#### Scenario: Leave and return
- **WHEN** the user quits at a checkpoint and runs the song again
- **THEN** earlier decisions are kept and the same checkpoint is shown

### Requirement: Move notes between parts
The system SHALL let the user rename, merge and remove parts and reassign a part's notes to another part within a bar range.

#### Scenario: Reassign a range
- **WHEN** the user assigns bars 10 to 14 of the guitar part to winds
- **THEN** those notes appear in the winds track with pitch and timing unchanged
