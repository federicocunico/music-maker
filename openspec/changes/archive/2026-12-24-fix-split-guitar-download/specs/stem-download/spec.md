# Spec Delta

## MODIFIED Requirements

### Requirement: Choose what to download
Once a song is separated, the studio SHALL offer one download button that opens a dialog with a checkbox for each instrument shown for that song, and a choice between a mix and separate tracks, each explained. The exception is a guitar split into lead and rhythm, which the dialog SHALL offer only once: as the two parts, or as the whole guitar.

#### Scenario: Dialog opens
- **WHEN** the user opens the dialog
- **THEN** every listed instrument is ticked and neither choice is selected

#### Scenario: Lead and rhythm both heard
- **WHEN** the song has both a lead guitar and a rhythm guitar shown
- **THEN** the dialog lists Lead guitar and Rhythm guitar, and not Guitar

#### Scenario: Only one of the two heard
- **WHEN** the song was split but only one of the lead and rhythm guitar is shown
- **THEN** the dialog lists Guitar, and neither Lead guitar nor Rhythm guitar

#### Scenario: All at once
- **WHEN** the user presses "Select all" or "Deselect all"
- **THEN** every instrument is ticked or unticked, and the choice between mix and tracks stays

#### Scenario: Nothing ticked or not chosen
- **WHEN** no instrument is ticked, or neither the mix nor separate tracks is selected
- **THEN** the download button is disabled and a tooltip says what is missing

#### Scenario: Closed without downloading
- **WHEN** the user closes the dialog
- **THEN** nothing is downloaded and the screen is as before

#### Scenario: While the run goes on
- **WHEN** the song is separated and later steps are still running
- **THEN** the download is offered and the run continues

#### Scenario: Not separated yet
- **WHEN** the song has not been separated
- **THEN** no download is offered

## ADDED Requirements

### Requirement: The page and the dialog list the same instruments
The separated instruments listed on the song's page SHALL be the ones the download dialog offers.

#### Scenario: Lead and rhythm both heard
- **WHEN** the song has both a lead guitar and a rhythm guitar shown
- **THEN** the page lists Lead guitar and Rhythm guitar, and not Guitar

### Requirement: Nothing ticked is left out
Every instrument the user ticks SHALL be in the downloaded file, the lead and rhythm guitar included.

#### Scenario: The two guitar parts as tracks
- **WHEN** Lead guitar and Rhythm guitar are ticked and separate tracks are chosen
- **THEN** the zip holds one MP3 for each, named Lead guitar and Rhythm guitar

#### Scenario: The two guitar parts as a mix
- **WHEN** only Lead guitar and Rhythm guitar are ticked and the mix is chosen
- **THEN** one MP3 holds both parts
