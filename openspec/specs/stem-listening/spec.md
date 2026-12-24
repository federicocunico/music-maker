# stem-listening Specification

## Purpose
Lets the user hear each separated instrument on its own, from any place in the song, to decide what is playing.

## Requirements

### Requirement: Play from a chosen place
The studio SHALL let the user choose any place on an instrument's waveform and hear that instrument alone from there, with the pointer or with the keyboard.

#### Scenario: Click in the middle
- **WHEN** the user clicks the middle of an instrument's waveform
- **THEN** that instrument plays alone from the middle of the song

#### Scenario: Click on another instrument
- **WHEN** one instrument is playing and the user clicks another one's waveform
- **THEN** only the other instrument plays, from the clicked place

#### Scenario: Keyboard
- **WHEN** the waveform has keyboard focus and the user presses an arrow key
- **THEN** that instrument plays from the new place

### Requirement: Show the listening place
The studio SHALL mark on the waveform of the chosen instrument the place being heard, and SHALL keep the mark there while paused.

#### Scenario: Playing
- **WHEN** an instrument plays
- **THEN** a line moves along its waveform and no other waveform has one

#### Scenario: While the song is processed
- **WHEN** an instrument is played on the Listen screen
- **THEN** the line is on that instrument and not on the band of the whole song

### Requirement: Remote listeners get compressed sound
Through the remote door, the studio SHALL send recordings for listening compressed, at most a fifth of their size, and at the same place in time as the original within 5 milliseconds. A browser that cannot play it SHALL get the original. Downloads SHALL stay the original files.

#### Scenario: Remote
- **WHEN** a remote user plays the guitar of a song of 4 minutes
- **THEN** less than 9 MB are sent, and the guitar sounds in time with the tab

#### Scenario: Local
- **WHEN** the admin plays the same guitar at the local door
- **THEN** the original recording is sent

#### Scenario: Browser without the format
- **WHEN** the browser cannot decode the compressed sound
- **THEN** it plays the original recording instead
