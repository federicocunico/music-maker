# compute-device Specification

## Purpose

Decides whether a song is processed on the GPU or on the CPU, and makes sure the user knows what that costs before waiting.

## Requirements

### Requirement: Use the GPU when there is one
Processing SHALL use a supported NVIDIA GPU when it is available and the CPU otherwise, without the user editing a file.

#### Scenario: Container on a computer with an NVIDIA GPU
- **WHEN** the container command is run
- **THEN** the environment check in the container names the GPU

#### Scenario: Container on a computer without a GPU
- **WHEN** the same command is run
- **THEN** the studio starts and processes songs on the CPU

#### Scenario: Forced choice
- **WHEN** the user asks for the CPU on a computer with a GPU
- **THEN** the CPU is used

### Requirement: Say when the CPU is used
Before a song is processed on the CPU, terminal and studio SHALL say so, with the expected time for that song and the quicker choices.

#### Scenario: Run in the terminal
- **WHEN** a song is started on the CPU
- **THEN** the program states the expected time and names the fast mode and the simpler models before the first step

#### Scenario: GPU present but unusable
- **WHEN** the computer has an NVIDIA GPU that the program cannot use
- **THEN** the environment check reports it and says how to fix it, instead of silently using the CPU

### Requirement: Never lower the accuracy silently
Using the CPU SHALL NOT change the mode or the models. Quicker, less accurate choices SHALL be made by the user.

#### Scenario: Default on the CPU
- **WHEN** a song is run on the CPU without options
- **THEN** the most accurate mode is used with the same models as on the GPU

### Requirement: Check the memory
The environment check SHALL report when the memory available to the program is less than was measured to be needed, and how to raise it.

#### Scenario: Small WSL2 limit
- **WHEN** WSL2 is limited to less memory than needed
- **THEN** the check names the limit, the needed amount and the setting to change
