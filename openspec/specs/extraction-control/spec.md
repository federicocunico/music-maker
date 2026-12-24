# extraction-control Specification

## Purpose

Lets the user import songs and steer the extraction from the browser while it is running.

## Requirements

### Requirement: Start the studio locally
The system SHALL start the studio with one command and SHALL accept connections only from the same computer by default.

#### Scenario: Start
- **WHEN** the user runs `make studio`
- **THEN** the studio opens in the browser and lists existing song projects

### Requirement: Import and run a song
The studio SHALL let the user import an audio file, choose quality or fast mode and guided or automatic mode, and start the pipeline.

#### Scenario: Import by drag and drop
- **WHEN** the user drops an MP3 on the studio and starts a guided run
- **THEN** a project is created and its first stage starts

### Requirement: Show live progress
The studio SHALL show the state of each stage, the progress of the current one and any error with its reason, and SHALL keep this state across page reloads.

#### Scenario: Reload during transcription
- **WHEN** the user reloads the page during transcription
- **THEN** the run continues and its current progress is shown

#### Scenario: One job at a time
- **WHEN** a song is started in the local studio while another is running
- **THEN** the new run is queued and shown as waiting

#### Scenario: On the server
- **WHEN** a song is started on the server while as many as the admin allows are running
- **THEN** the new run is queued and shown as waiting

### Requirement: Cancel a run
The studio SHALL let the user cancel a run while keeping completed stages.

#### Scenario: Cancel and resume
- **WHEN** the user cancels during transcription and starts again
- **THEN** separation is reused

### Requirement: Answer checkpoints in the browser
The studio SHALL present each checkpoint with the proposal, its alternatives, the reason for uncertainty and playable audio, and SHALL continue the run when the user confirms.

#### Scenario: Lineup with stems
- **WHEN** the run reaches the lineup checkpoint
- **THEN** the user can play every stem alone, add, remove or rename instruments, and confirm

#### Scenario: Rhythm by ear
- **WHEN** the run reaches the rhythm checkpoint
- **THEN** the user can hear a click over the song, move the first downbeat, and switch to half or double tempo

#### Scenario: Assign a group of notes
- **WHEN** a group of notes could be guitar or winds
- **THEN** the user can play that range in each stem and assign the group to either part

### Requirement: Reopen a decision
The studio SHALL let the user reopen any earlier decision and SHALL state which stages will run again, and whether an edited tab exists, before applying it.

#### Scenario: Change the rhythm later
- **WHEN** the user reopens the rhythm decision on a finished song
- **THEN** the studio lists the stages to recompute and waits for confirmation

### Requirement: Share decisions with the terminal
Decisions made in the studio and in the terminal SHALL be interchangeable.

#### Scenario: Switch front end
- **WHEN** the user confirms the lineup in the terminal and opens the song in the studio
- **THEN** the studio shows the confirmed lineup and the next checkpoint
