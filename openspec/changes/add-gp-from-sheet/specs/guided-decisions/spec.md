# Spec Delta

## ADDED Requirements

### Requirement: Ask about the tracks of a sheet
In guided mode the system SHALL pause once for a sheet, after finding its tracks, and SHALL show a picture of the first system where each track is marked, with its proposed name, kind, tuning and the tempo. The user SHALL be able to change each of these, to join or split staves, and to leave a track out. A tab of six or more strings SHALL be proposed as guitar, one of four or five as bass, and a staff with a percussion clef as drums.

#### Scenario: Confirm
- **WHEN** a sheet has a guitar with staff and tab and a bass with four strings
- **THEN** two tracks are proposed, a guitar and a bass, and confirming them writes the tab

#### Scenario: Piano instead of guitar
- **WHEN** the user changes a track from guitar to piano
- **THEN** the track has the sound of a piano, with the same notes and lengths

#### Scenario: Tuning corrected
- **WHEN** the user chooses drop D for a track whose tuning was assumed
- **THEN** the pitches of its tab follow the new tuning, and strings and frets stay as printed

#### Scenario: Decide alone
- **WHEN** a sheet is read with "decide alone"
- **THEN** the proposal is used without asking, and what was assumed is listed at the end

#### Scenario: Changed later
- **WHEN** the user changes an answer of a finished sheet
- **THEN** the tab is written again without reading the pages a second time
