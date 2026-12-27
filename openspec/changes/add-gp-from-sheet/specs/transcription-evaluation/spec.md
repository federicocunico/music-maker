# Spec Delta

## ADDED Requirements

### Requirement: Measure the reading of sheets
The system SHALL compare the reading of a folder of sheets with their known content, and SHALL report for each kind of track (guitar, bass, piano, drums, other) and each kind of sheet (staff and tab, staff, tab with stems, tab alone) how many bars are entirely right, and how many notes, rests, tuplets, ties, pitches, strings and frets, drums and signs were right, missed or invented. Results on sheets kept apart from the writing of the rules SHALL be reported separately.

#### Scenario: Measure a folder
- **WHEN** the user runs the measure on a folder of sheets with their content
- **THEN** a table shows these figures, and the wrong bars are listed with sheet, bar and reason

#### Scenario: A rule that harms
- **WHEN** a change to a rule lowers the share of bars entirely right below the figures recorded for that folder
- **THEN** the measure fails and names what became worse

#### Scenario: Wrong and not marked
- **WHEN** a bar was read wrong and carries no doubt
- **THEN** it is counted apart from the wrong bars that were marked

### Requirement: Private sheets stay private
Sheets made from the user's songs, and what is measured on them bar by bar, SHALL stay in a folder that is not part of the repository. The repository SHALL hold only single symbols, music invented for the tests, and totals.

#### Scenario: Before a commit
- **WHEN** the private sheets are on the computer and the changes are listed for a commit
- **THEN** none of them is in the list
