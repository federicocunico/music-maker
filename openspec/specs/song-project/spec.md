# song-project Specification

## Purpose

Gives every song its own local workspace, so that results can be resumed, inspected and recomputed without repeating expensive work.

## Requirements

### Requirement: Import an audio file
The system SHALL create a song project from an MP3, WAV, FLAC, OGG or M4A file and SHALL leave the source file unchanged.

#### Scenario: Supported file
- **WHEN** the user imports `data/6_Pacco.mp3`
- **THEN** a project is created containing a copy of the original audio and its duration

#### Scenario: Unreadable file
- **WHEN** the user imports a file that cannot be decoded as audio
- **THEN** the system reports the file and the reason, and creates no project

### Requirement: Reuse completed stages
The system SHALL reuse a stage result when its inputs, settings, decisions and model are unchanged.

#### Scenario: Repeated run
- **WHEN** the user runs the pipeline twice on the same song without changes
- **THEN** the second run reports every stage as reused and performs no model inference

#### Scenario: Changed decision
- **WHEN** the user changes the first downbeat after a completed run
- **THEN** separation is reused and only the stages that depend on the rhythm are recomputed

### Requirement: Resume after interruption
The system SHALL resume from the first incomplete stage, and SHALL NOT treat a partially written result as complete.

#### Scenario: Interrupted transcription
- **WHEN** the process is stopped during transcription and the user runs the song again
- **THEN** completed stages are reused and transcription restarts

### Requirement: Keep audio local
The system SHALL process audio on the local machine and SHALL NOT upload audio or derived results. Network access SHALL be limited to downloading software, model weights and the audio of links the user gives.

#### Scenario: Offline run
- **WHEN** all models are already downloaded and the machine is offline
- **THEN** the full pipeline completes
