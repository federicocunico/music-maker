# Spec Delta

## ADDED Requirements

### Requirement: Read a picture with the same rules
For a page that is a picture, the system SHALL find staves, strokes, beams, curves, signs, numbers and words, and SHALL read them with the rules used for a page with strokes. The same picture SHALL always give the same tab.

#### Scenario: Same sheet, both ways
- **WHEN** a sheet is imported once as exported and once as pictures at 200 dots per inch
- **THEN** both give the same tracks, bars, lengths, pitches, strings, frets and drums, apart from bars that carry a doubt

#### Scenario: Colours and grey lines
- **WHEN** the staff lines are grey and the notes black
- **THEN** both are found

### Requirement: Edges of a cutting
A picture may be cut out of a page. The system SHALL read staves that reach to its edges. A staff of which the edge leaves only a part SHALL NOT be read, and the system SHALL say that its music is missing.

#### Scenario: Staff cut in two
- **WHEN** the lower edge of a picture goes through a staff
- **THEN** the staves above it are read, and the question says that a staff is cut off at the lower edge

#### Scenario: Cutting without a margin
- **WHEN** the staff lines begin at the left edge of the picture
- **THEN** its first bar is read like any other

### Requirement: Words of a picture
The system SHALL read title, tempo, sections, tunings, names of tracks and the words of playing signs from a picture. It SHALL NOT use the reader of words for notes, rests, accidentals, time signatures or the numbers of a tab. A word that is read without certainty and changes the music, such as a tempo or a tuning, SHALL be reported.

#### Scenario: Tempo above the first bar
- **WHEN** a quarter note, an equals sign and 136 are printed above the first bar
- **THEN** the tempo is 136

#### Scenario: Unclear tuning
- **WHEN** the name of a tuning cannot be read with certainty
- **THEN** the tuning that fits heads and numbers is proposed, and the question says that it was not read

### Requirement: Say when a picture is small or blurred
Where a picture can be read but is small, or its edges are soft as when a small one was made larger, the system SHALL read it and SHALL say with the question that signs may be missing or wrong.

#### Scenario: Picture made larger
- **WHEN** a sheet of 100 dots per inch was made twice as large before it is imported
- **THEN** its bars are found, and the question says that the picture is blurred and should be exported again in its full size

### Requirement: Doubt what the pixels do not settle
Where two signs, two numbers or two strokes explain the pixels nearly as well, the system SHALL mark the beat, and SHALL NOT choose in silence.

#### Scenario: 3 or 8 on a tab
- **WHEN** a number on a small tab could be 3 or 8
- **THEN** the staff beside it decides when it agrees with one of them, and otherwise the beat is marked
