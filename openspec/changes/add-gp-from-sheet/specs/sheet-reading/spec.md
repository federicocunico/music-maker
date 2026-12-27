# Spec Delta

## Purpose

Turns a clean sheet, tab or standard notation or both, into the notes, lengths and signs that are printed on it, by fixed rules, and says where the reading is in doubt.

## ADDED Requirements

### Requirement: The same sheet gives the same tab
The reading SHALL follow fixed rules only. Reading the same file twice, on any supported system, SHALL give the same notes, lengths, signs and doubts.

#### Scenario: Two computers
- **WHEN** the same sheet is read on a Mac and on Windows
- **THEN** both tabs have the same tracks, bars, notes and doubts

### Requirement: Symbols are recognised by their shape
The system SHALL recognise clefs, note heads, flags, rests, accidentals, dots and numbers by their shape, whichever program made the sheet, whatever its size, and whether they are stored as letters or as drawings. A sign near a staff that resembles no known symbol closely enough SHALL be reported with its page and bar, and SHALL NOT be taken for the most similar one.

#### Scenario: Symbols stored as drawings
- **WHEN** a PDF from Guitar Pro holds note heads as outlines and only the fret numbers as text
- **THEN** its notes are read like those of a PDF that holds them as letters

#### Scenario: Unknown sign
- **WHEN** a sheet uses a sign that is not among the known ones
- **THEN** the bar is marked as doubtful, and the report shows the sign and where it is

### Requirement: Staves, tracks and bars
The system SHALL find every staff with its kind (standard notation, or a tab with its number of strings), the staves played together, and the bars with their numbers. A staff and the tab below it that show the same music SHALL be one track, and so SHALL the two staves of a piano. The number of tracks SHALL be the same through the whole sheet, also where the program hides empty staves.

#### Scenario: One guitar
- **WHEN** a sheet has a staff and a tab for one guitar
- **THEN** the tab has one track

#### Scenario: Tab with five strings
- **WHEN** a tab has five lines, as many as a staff
- **THEN** it is read as a tab with five strings

#### Scenario: Hidden staves
- **WHEN** a system shows three of the five tracks of a sheet, and the names or brackets do not tell which
- **THEN** the most likely tracks are proposed and those bars are marked as doubtful

### Requirement: Time, repeats and tempo
The system SHALL read the time signature and its changes, repeats with their count, first and second endings, double bar lines, section names and tempo marks. A tempo that is not printed SHALL be taken as 120 and reported as assumed.

#### Scenario: Change of time
- **WHEN** a song in 4/4 has one bar in 2/4
- **THEN** that bar lasts two quarter notes and the next ones follow what is printed

#### Scenario: Repeat played five times
- **WHEN** a repeat is marked "x5"
- **THEN** the repeat is written with five plays

#### Scenario: No tempo printed
- **WHEN** a sheet has no tempo mark
- **THEN** the tab is written at 120 and the user is told that this was assumed

### Requirement: Note lengths
The system SHALL read the length of every note and rest from heads, stems, flags, beams, dots, tuplet numbers and brackets, down to 64th notes, with tuplets of 3, 5, 6, 7 and 9, ties and grace notes, both on a staff and on a tab with stems.

#### Scenario: Sixteenths under one beam
- **WHEN** four notes share a double beam
- **THEN** they are four sixteenth notes

#### Scenario: Triplet without a bracket
- **WHEN** three beamed eighth notes have a 3 above them and no bracket
- **THEN** they are a triplet and last one quarter note together

#### Scenario: Tie over the bar line
- **WHEN** a note is tied to the same note in the next bar
- **THEN** the second one is written as a tie and is not played again

### Requirement: Pitches of a staff
The system SHALL read the pitch of every note from the clef, the key signature, the accidentals in force in the bar and the octave marks, and SHALL write guitar and bass an octave above their sound, as is customary.

#### Scenario: Accidental in force
- **WHEN** a sharp stands before a note and the same note follows in the same bar without a sign
- **THEN** both are sharp, and the same note in the next bar is not

### Requirement: Strings and frets of a tab
The system SHALL read string and fret of every number of a tab, including frets of two digits, dead notes, numbers in brackets and grace notes, for tabs of four to eight strings, and SHALL use the tuning and capo printed on the sheet. A tuning that is not printed SHALL be found from the staff when there is one, or else taken as the standard one for that number of strings and reported as assumed.

#### Scenario: Two digits
- **WHEN** a tab shows 12 on the first string
- **THEN** the note is at fret 12, not at fret 1 and fret 2

#### Scenario: Dead note
- **WHEN** a tab shows an x on a string
- **THEN** a dead note is written on that string

#### Scenario: Tuning not printed
- **WHEN** a staff and a tab together only agree with the sixth string a tone lower
- **THEN** the track is proposed in drop D

### Requirement: Staff and tab confirm each other
For a track with both, the system SHALL take string and fret from the tab and lengths, ties and rests from the staff, and SHALL compare the pitches of the two at every beat. A beat where they differ SHALL be written as the tab says and marked as doubtful.

#### Scenario: They agree
- **WHEN** every chord of the staff has the pitches that its numbers give
- **THEN** no note of the track is doubtful for its pitch

#### Scenario: They disagree
- **WHEN** a number of the tab gives another pitch than the note above it
- **THEN** the note has the string and fret of the tab, and its beat is marked with both readings

#### Scenario: Held note printed only on the staff
- **WHEN** a tied note, or a tied dead note, is on the staff and the tab leaves it out
- **THEN** it is written as held, on the string where it began

### Requirement: Tracks with only a staff
For a guitar or bass with only a staff, the system SHALL choose playable strings and frets that give the printed pitches. A piano SHALL keep its two staves.

#### Scenario: Guitar without a tab
- **WHEN** a guitar track has only standard notation
- **THEN** its notes have the printed pitches and lengths, with a string and a fret each

#### Scenario: Piano
- **WHEN** a piano has a staff for each hand
- **THEN** it is one track, with each note on the staff where it is printed

### Requirement: Tabs without rhythm
For a tab that shows no lengths, the system SHALL estimate them from the distances between the numbers and the length of the bar, and SHALL mark every bar of that track as estimated.

#### Scenario: Numbers only
- **WHEN** a sheet has only numbers on a tab, without stems or a staff
- **THEN** strings and frets are read, the lengths fill every bar, and the user is told that the rhythm is an estimate to check

### Requirement: Drums
The system SHALL read a drum staff by the place and shape of each head, SHALL write the drum or cymbal it stands for in Guitar Pro, and SHALL keep hands and feet as two voices when the sheet does. A head that stands for no known drum SHALL be reported.

#### Scenario: Hi-hat and snare together
- **WHEN** an x above the staff and a filled head in the third space share a stem
- **THEN** a closed hi-hat and a snare are written on the same beat

#### Scenario: Hands and feet
- **WHEN** a bar has stems up for the hands and stems down for the feet
- **THEN** each voice has its own lengths and rests, and both fill the bar

### Requirement: Playing signs
The system SHALL read palm mute, let ring, slides, hammer-on and pull-off, bends with their size, vibrato, harmonics, ghost notes, staccato and accents, and SHALL give each to the notes it covers. A sign that is seen but not understood SHALL be reported.

#### Scenario: Palm mute with a dashed line
- **WHEN** "P.M." and a dashed line cover six beats
- **THEN** the notes of those six beats are palm muted and the next one is not

#### Scenario: Slide between two notes
- **WHEN** a slanted line joins two numbers on a string
- **THEN** the first note slides to the second

### Requirement: What is printed is kept
The system SHALL write a bar as printed also when its notes do not add up to its time signature, and SHALL mark it as doubtful. Missing time SHALL be filled with rests; nothing SHALL be cut or stretched to fit. The sum of a bar SHALL only be used to choose between readings that look the same on paper.

#### Scenario: Bar too short
- **WHEN** the notes of a 4/4 bar last three quarters
- **THEN** they keep their lengths, a quarter rest fills the bar, and the bar is marked

#### Scenario: Bar too long
- **WHEN** the notes of a bar last longer than its time signature
- **THEN** all of them are written with their lengths, and the bar is marked

### Requirement: A report of the doubts
After reading, the system SHALL report how many tracks, bars and notes were read and every doubt with its track, bar and reason, and SHALL keep the report with the song.

#### Scenario: Nothing in doubt
- **WHEN** every bar adds up, every sign is known, and staff and tab agree
- **THEN** the report says that there is nothing to check

#### Scenario: Some doubts
- **WHEN** two bars do not add up and one sign is unknown
- **THEN** the report lists these three places
