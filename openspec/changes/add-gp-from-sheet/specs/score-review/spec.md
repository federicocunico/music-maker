# Spec Delta

## ADDED Requirements

### Requirement: Check the tab against the sheet
For a song made from a sheet, the studio SHALL show above the tab the picture of the system that holds the current bar, with that bar marked, and SHALL let the user go from one doubt to the next with the reason of each. A doubt SHALL disappear when the user accepts it or changes its bar.

#### Scenario: Next doubt
- **WHEN** the user asks for the next doubt
- **THEN** the cursor moves to its bar, the sheet shows the same bar, and the reason is given in words

#### Scenario: Nothing in doubt
- **WHEN** the reading left no doubts
- **THEN** the page says so, and the sheet is still shown above the tab

### Requirement: Play a tab without a recording
For a song made from a sheet, the studio SHALL play the tab with its own sounds at the printed tempo, with the cursor, loop, speed, solo and volume of the other songs, and SHALL offer nothing that needs a recording: instruments to listen to or download, bars transcribed again, or a file with audio. Every bar SHALL be played once, and the page SHALL say so when the sheet has repeats.

#### Scenario: Play from here
- **WHEN** the user plays the tab of a sheet from bar 12
- **THEN** its tracks are heard from there and the cursor follows

#### Scenario: Sheet with repeats
- **WHEN** a sheet repeats bars 5 to 8
- **THEN** the studio plays them once and says that Guitar Pro plays the repeat

### Requirement: Second voice and second staff are kept
The studio SHALL show the second voice and the second staff of a track and SHALL keep them when the user edits the first, and SHALL say that they can be changed in Guitar Pro.

#### Scenario: Edit the hands
- **WHEN** the user changes a note of the first voice in a bar with two voices
- **THEN** the second voice stays as it was, on the page and in the exported file
