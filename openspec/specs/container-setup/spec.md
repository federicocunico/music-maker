# container-setup Specification

## Purpose

Lets a new developer build, run and change the project in a container, without installing its tools and without losing data when the container is replaced.

## Requirements

### Requirement: Start with Docker and a driver only
The project SHALL run in a container on Windows 11 with WSL2 and on Linux, needing on the computer only Docker, the graphics driver and a copy of the repository.

#### Scenario: New developer
- **WHEN** a developer without uv, Node or ffmpeg follows the container quickstart
- **THEN** the studio opens in their browser and a song reaches an exported tab

#### Scenario: Without make
- **WHEN** `make` is not installed
- **THEN** the README gives an equivalent command for each container command

### Requirement: Keep data outside the container
Models, the Hugging Face sign-in and song projects SHALL be stored outside the container and SHALL survive rebuilding the image and removing the container.

#### Scenario: Rebuilt image
- **WHEN** the image is rebuilt after a song was finished
- **THEN** the song opens with its results, no model is downloaded again and the user is still signed in

#### Scenario: Files of the user
- **WHEN** the container writes a tab
- **THEN** the user can open, move and delete that file outside the container with their own account

### Requirement: Never store a secret in the image
The image and its build history SHALL NOT contain access tokens, model weights or songs.

#### Scenario: Secret in the project folder
- **WHEN** the image is built from a folder that contains a token file, models and songs
- **THEN** none of them is in the image or in its history

### Requirement: Serve this computer only
The studio in the container SHALL be reachable from the computer it runs on and SHALL NOT be reachable from other computers. The check that refuses requests from other websites SHALL stay active.

#### Scenario: Another computer
- **WHEN** another computer on the network opens the studio's port
- **THEN** the connection is refused

#### Scenario: Another website
- **WHEN** a page from another website sends a request to the studio
- **THEN** the studio refuses it

### Requirement: Show places the user can reach
Messages SHALL name files by a place that exists outside the container.

#### Scenario: Export in the studio
- **WHEN** a tab is exported from the studio in the container
- **THEN** the folder shown is the one on the user's computer

### Requirement: Same notes as the native installation
The project SHALL provide a comparison of the results of two installations on the same song, and the difference between container and native SHALL be measured and documented.

#### Scenario: Identical results
- **WHEN** both installations write the same notes for a song
- **THEN** the comparison says so for each step

#### Scenario: Different results
- **WHEN** some notes differ
- **THEN** the comparison names the first step that differs and counts the notes that are missing, added or moved

### Requirement: Work on the project in the container
Developers SHALL be able to run the tests and see changes to the studio's pages without rebuilding the image.

#### Scenario: Changed page
- **WHEN** a developer saves a change to a page while the development command runs on Windows
- **THEN** the browser shows it without a rebuild

### Requirement: Leave the native installation working
The commands and results of the native installation on Windows and Linux SHALL NOT change.

#### Scenario: Existing checkout
- **WHEN** a user of the native installation updates the repository and runs the setup command
- **THEN** their songs, models and commands work as before, without Docker
