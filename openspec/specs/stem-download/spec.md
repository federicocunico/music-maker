# stem-download Specification

## Purpose
Lets the user take the separated instruments of a song out of the studio, to practise with them or use them in other programs.

## Requirements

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

### Requirement: Download a mix
The studio SHALL download the ticked instruments mixed into one MP3 as long as the song, each at its own volume, lowered together only as far as needed not to distort. The file SHALL be named after the song and the instruments.

#### Scenario: Play along
- **WHEN** the user unticks the guitar and downloads the mix
- **THEN** one MP3 holds every other instrument and no guitar

### Requirement: Download separate tracks
The studio SHALL download a zip named after the song holding one MP3 for each ticked instrument, each as long as the song and named after the instrument.

#### Scenario: Two instruments
- **WHEN** only bass and drums are ticked and separate tracks are chosen
- **THEN** the zip holds two files, the bass and the drums

### Requirement: Show the preparation
After the user asks for a download, the dialog SHALL show a progress bar that advances as the file is made, then start the download. It SHALL give the reason when the file cannot be made.

#### Scenario: Preparing
- **WHEN** the user presses the download button in the dialog
- **THEN** a bar advances from empty to full and the file is then downloaded

#### Scenario: Closed while preparing
- **WHEN** the user closes the dialog before the file is ready
- **THEN** the preparation stops and nothing is downloaded or kept

#### Scenario: Failure
- **WHEN** an instrument cannot be encoded
- **THEN** the dialog says why and the user receives no incomplete file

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
