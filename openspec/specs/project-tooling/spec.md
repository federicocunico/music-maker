# project-tooling Specification

## Purpose

Lets a new user install, check and run the project quickly on a supported computer.

## Requirements

### Requirement: Install with one command
The project SHALL provide one setup command that installs pinned dependencies in the project folder on Windows and Linux.

#### Scenario: Fresh checkout
- **WHEN** a user with the listed prerequisites runs the setup command
- **THEN** the pipeline can be started without further manual installation

### Requirement: Check the environment
The project SHALL provide a check command that reports the state of ffmpeg, Node, GPU, disk space and model access, with a fix for each problem.

#### Scenario: Missing model access
- **WHEN** access to the primary model has not been granted
- **THEN** the check shows the page to visit and states that the fallback will be used

#### Scenario: Missing ffmpeg
- **WHEN** ffmpeg is not installed
- **THEN** the check fails and explains how to install it

### Requirement: Provide quick commands
The project SHALL provide a Makefile with commands for help, setup, environment check, model download, guided run, automatic run, tests and cleanup. Each SHALL have a documented equivalent that does not need `make`.

#### Scenario: List commands
- **WHEN** the user runs `make` without arguments
- **THEN** the available commands are listed with a short description

#### Scenario: Run a song
- **WHEN** the user runs `make run SONG="data/6_Pacco.mp3"` on Windows
- **THEN** the guided pipeline starts on that file

### Requirement: Quickstart
The README SHALL take a new user from prerequisites to a first exported tab, and SHALL state expected processing time, known limits and the non-commercial terms of the models.

#### Scenario: New user
- **WHEN** a user follows the quickstart on a supported computer
- **THEN** they obtain a `.gp` file from their own audio without reading other documents

### Requirement: Keep personal media out of version control
The repository SHALL exclude songs, generated projects and model weights from version control.

#### Scenario: Song in the data folder
- **WHEN** an audio file is placed in `data/`
- **THEN** version control does not list it as a new file
