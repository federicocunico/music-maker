# Spec Delta

## MODIFIED Requirements

### Requirement: Use the GPU when there is one
Processing SHALL use a supported NVIDIA GPU, or the GPU of a Mac with Apple silicon, when it is available and the CPU otherwise, without the user editing a file.

#### Scenario: Container on a computer with an NVIDIA GPU
- **WHEN** the container command is run
- **THEN** the environment check in the container names the GPU

#### Scenario: Container on a computer without a GPU
- **WHEN** the same command is run
- **THEN** the studio starts and processes songs on the CPU

#### Scenario: Forced choice
- **WHEN** the user asks for the CPU on a computer with a GPU
- **THEN** the CPU is used

#### Scenario: Mac with Apple silicon
- **WHEN** a song is run on a Mac with Apple silicon
- **THEN** separation and the main transcription model run on its GPU, and the environment check names the chip and the memory its GPU may use

#### Scenario: Forced choice on a Mac
- **WHEN** the user asks for the CPU on a Mac with Apple silicon
- **THEN** no model uses the GPU, separation included

### Requirement: Never lower the accuracy silently
Using the CPU or the GPU of a Mac SHALL NOT change the mode or the models. Quicker, lighter or less accurate choices SHALL be made by the user.

#### Scenario: Default on the CPU
- **WHEN** a song is run on the CPU without options
- **THEN** the most accurate mode is used with the same models as on the GPU

#### Scenario: Default on a Mac with little memory
- **WHEN** a song is run without options on a Mac with 8 GB of memory
- **THEN** the most accurate mode is used with the same models as on an NVIDIA GPU

## ADDED Requirements

### Requirement: Fit in a Mac with 8 GB
On a Mac with Apple silicon and 8 GB of memory, a song of up to five minutes SHALL reach its exported tab in every mode, with at most 6 GB held by the run at any moment.

#### Scenario: Whole song
- **WHEN** a song of four minutes is run in the most accurate mode on a Mac with 8 GB and no other large program open
- **THEN** its tab is exported, and the most memory the run held is at most 6 GB

#### Scenario: Between two models
- **WHEN** a model has finished its work
- **THEN** its memory is given back before the next one is loaded

### Requirement: Same results with less memory
Holding less memory while separating SHALL NOT change what is written: on the same computer and device, the separated instruments and what is recorded about them SHALL be identical to those made before.

#### Scenario: Separation before and after
- **WHEN** a song is separated with the previous and the new version on the same device
- **THEN** every file is identical

#### Scenario: Songs already made
- **WHEN** a song finished with the previous version is opened or run again
- **THEN** every step is reused

### Requirement: Stop when a run does not fit
On a Mac, a run that needs more graphics memory than the system recommends SHALL stop with a message that says what happened and names the lighter choices, and SHALL keep the finished steps.

#### Scenario: Out of memory
- **WHEN** a model needs more than the GPU of the Mac may use
- **THEN** the run stops, the message names the lighter main model and closing other programs, and continuing starts from the step that stopped

### Requirement: Say what a run costs on a Mac
Before a song is processed on the GPU of a Mac, terminal and studio SHALL say so, with the expected time for that song and the quicker choices.

#### Scenario: Run in the terminal on a Mac
- **WHEN** a song is started on a Mac with Apple silicon
- **THEN** the program states the expected time, and that of the fast mode and of the lighter main model, before the first step

#### Scenario: Home page on a Mac
- **WHEN** the home page is opened on a Mac with Apple silicon
- **THEN** it gives the expected time for a song of three minutes on this Mac, and does not say that the CPU is used
