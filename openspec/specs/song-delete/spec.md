# song-delete Specification

## Purpose
Lets the user remove a song and what was made from it, without doing it by accident.

## Requirements

### Requirement: Delete a song from the list
The studio SHALL offer to delete each listed song, SHALL ask for confirmation saying what is lost, and then SHALL remove the song with all its files.

#### Scenario: Confirmed
- **WHEN** the user confirms
- **THEN** the song leaves the list and its files are removed

#### Scenario: Cancelled
- **WHEN** the user cancels
- **THEN** nothing is removed

### Requirement: A removal cut short is finished
When files of a deleted song are still there, the studio SHALL remove them when it next starts.

#### Scenario: Studio killed while deleting
- **WHEN** the studio starts and finds what is left of a deleted song
- **THEN** it removes it

### Requirement: Not while it is processed
The system SHALL NOT delete a song whose run is queued or running.

#### Scenario: Running
- **WHEN** a song is being processed
- **THEN** it cannot be deleted until the run is stopped

### Requirement: Say what a song takes
The song list SHALL show, for each song, how much disk space its files take, in MB.

#### Scenario: Listed song
- **WHEN** the user opens the home page
- **THEN** each song shows its size
