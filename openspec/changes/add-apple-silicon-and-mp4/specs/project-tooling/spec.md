# Spec Delta

## MODIFIED Requirements

### Requirement: Install with one command
The project SHALL provide one setup command that installs pinned dependencies in the project folder on Windows, Linux and macOS with Apple silicon.

#### Scenario: Fresh checkout
- **WHEN** a user with the listed prerequisites runs the setup command
- **THEN** the pipeline can be started without further manual installation

#### Scenario: Fresh checkout on a Mac
- **WHEN** a user of a Mac with Apple silicon, with uv and Node, runs the setup command
- **THEN** the studio starts and a song can be run

#### Scenario: Other systems keep their packages
- **WHEN** the setup command is run on Windows or Linux after this change
- **THEN** the versions installed are the same as before

### Requirement: Check the environment
The project SHALL provide a check command that reports the state of ffmpeg, Node, GPU, disk space and model access, with a fix for each problem.

#### Scenario: Missing model access
- **WHEN** access to the primary model has not been granted
- **THEN** the check shows the page to visit and states that the fallback will be used

#### Scenario: Missing ffmpeg
- **WHEN** ffmpeg is not installed
- **THEN** the check fails and explains how to install it, naming the setup command first

#### Scenario: Fixes on a Mac
- **WHEN** the check finds a problem on a Mac
- **THEN** the fix names a command or an action that exists on a Mac, and never an NVIDIA driver or `winget`

## ADDED Requirements

### Requirement: Bring ffmpeg with the project
On Windows, Linux and macOS with Apple silicon, the setup command SHALL download ffmpeg and ffprobe, in a fixed release, into the project folder. The project SHALL use these before any other on the computer, and nothing outside the project folder SHALL change.

#### Scenario: Computer without ffmpeg
- **WHEN** the setup command is run on a computer that has no ffmpeg
- **THEN** songs, videos and links can be imported and tabs exported, without installing anything else

#### Scenario: Computer with another ffmpeg
- **WHEN** the computer already has an ffmpeg of another version
- **THEN** the project uses its own, and that of the computer stays as it was

#### Scenario: Setup run again
- **WHEN** the setup command is run again and the expected release is already there
- **THEN** ffmpeg is not downloaded again

### Requirement: Use only the expected ffmpeg
A downloaded ffmpeg SHALL be used only if it is exactly the expected file. When it cannot be had, setup SHALL say so and how to go on, and an ffmpeg found on the computer SHALL be used instead.

#### Scenario: Unexpected file
- **WHEN** the downloaded file is not the expected one
- **THEN** it is removed and never run, and setup says so

#### Scenario: Download not possible
- **WHEN** the download fails and the computer has an ffmpeg
- **THEN** the project works with that one, and the environment check says which one is used
