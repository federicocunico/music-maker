# Spec Delta

## ADDED Requirements

### Requirement: Write what a sheet says
For a song made from a sheet, the `.gp` file SHALL carry its time changes, repeats, endings, double bar lines, section names, tempo changes, two voices, the two staves of a piano, tuplets, grace notes and playing signs, and the MIDI file SHALL have its notes, times and tempos.

#### Scenario: Read back
- **WHEN** the exported file of a sheet is loaded again
- **THEN** its tracks, tunings, bars with their times and repeats, voices, lengths, notes and signs match what was read

#### Scenario: More than a file can hold
- **WHEN** a bend on the sheet turns three times, or a slide leads to a note after a rest in the next bar
- **THEN** the file is still written, with the nearest that it can hold, and the place is one to check

#### Scenario: Drums
- **WHEN** a sheet has a drum staff with crash, ride bell and side stick
- **THEN** each is written as that sound, on the line and with the head that Guitar Pro uses for it

## MODIFIED Requirements

### Requirement: Include the original audio
For a song made from a recording, the system SHALL embed the original audio in the `.gp` file with synchronization points, and SHALL always write a second `.gp` file without audio. A song made from a sheet SHALL get one `.gp` file, without audio and without `(no audio)` in its name.

#### Scenario: Synced playback
- **WHEN** the exported file is played with its audio track
- **THEN** each bar line falls within 50 ms of its position in the recording

#### Scenario: Export without audio
- **WHEN** export completes
- **THEN** a file named `(no audio)` with the same score and no recording is next to the first one

#### Scenario: Song from a sheet
- **WHEN** the export of a sheet completes
- **THEN** there is one Guitar Pro file and one MIDI file, both with the title of the song
