# client-distribution Specification

## Purpose

Lets a person who does not develop install and use the program on a Windows computer with an NVIDIA GPU, without a terminal.

## Requirements

### Requirement: Install from one file
The client SHALL install from one file on Windows 10 and 11, and SHALL NOT require Docker, WSL, Python, Node, ffmpeg or git.

#### Scenario: Clean computer
- **WHEN** a user runs the installer on a Windows computer with only the NVIDIA driver, and then starts the program from the Start menu
- **THEN** the studio opens in the browser after the first-time download

### Requirement: Use the GPU without extra setup
The client SHALL use the NVIDIA GPU through the installed driver, and SHALL check it before downloading large files.

#### Scenario: No suitable GPU
- **WHEN** the computer has no NVIDIA GPU, or its driver is too old
- **THEN** the program explains it before the download and lets the user stop, or continue on the CPU

### Requirement: Same versions as the developers
The client SHALL install the exact versions of the locked dependencies and SHALL verify what it downloads.

#### Scenario: Damaged download
- **WHEN** a downloaded file does not match its expected checksum
- **THEN** it is not used and the user can try again

#### Scenario: Interrupted first start
- **WHEN** the first-time download is interrupted
- **THEN** the next start continues without repeating finished downloads

### Requirement: Guide access to the main model
The first start SHALL explain the terms of the main model and where to read them, SHALL download it only after the user accepts them, without asking for an account, and SHALL allow leaving it out.

#### Scenario: Accepted
- **WHEN** the user accepts the terms
- **THEN** the main model is downloaded from its authors, checked, and used

#### Scenario: Left out
- **WHEN** the user leaves it out
- **THEN** the program works with the freely downloadable models and says which instruments they cover

#### Scenario: Accepted later
- **WHEN** the user wants the main model after having left it out
- **THEN** the program asks again from the Start menu, without reinstalling

### Requirement: Redistribute only what may be redistributed
The installer SHALL contain only software whose licence allows redistribution, with its notices. Everything else SHALL be downloaded from its authors by the user's computer.

#### Scenario: Contents of the installer
- **WHEN** a release is built
- **THEN** the build lists every included component with its licence, and stops when one is missing from the approved list

### Requirement: Keep songs when updating or uninstalling
Songs SHALL be stored in a folder of the user, apart from the program. Updating or uninstalling SHALL NOT delete them.

#### Scenario: Update
- **WHEN** a newer version is installed over an older one
- **THEN** songs, edits, models and the choice about the main model are kept, and only changed parts are downloaded

#### Scenario: Uninstall
- **WHEN** the program is uninstalled
- **THEN** its own files and downloads are removed, the songs stay, and the user is told where they are
