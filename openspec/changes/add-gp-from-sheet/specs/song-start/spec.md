# Spec Delta

## ADDED Requirements

### Requirement: Two ways to make a tab
The home page SHALL offer "GP from Sound" and "GP from Sheet", and SHALL show for each only what it takes and what there is to choose. It SHALL open with "GP from Sound", and SHALL remember on this computer which one was used last. The list of songs SHALL show both kinds together and say which were made from a sheet.

#### Scenario: From a sheet
- **WHEN** the user chooses "GP from Sheet"
- **THEN** the page takes a PDF, asks only what to do when it is unsure, and shows no link field, accuracy, model or experimental feature

#### Scenario: File of the other kind
- **WHEN** the user drops a PDF while "GP from Sound" is chosen
- **THEN** the page changes to "GP from Sheet" with that file, and starts nothing

#### Scenario: Both kinds at once
- **WHEN** the user drops an MP3 and a PDF together
- **THEN** the page asks to add them one kind at a time

## MODIFIED Requirements

### Requirement: Choices are explicit
The home page SHALL open with no accuracy and no way of handling doubts selected, and SHALL NOT start a song until the user has made the choices of the way in use: both for a recording, only the way of handling doubts for a sheet.

#### Scenario: Page opens
- **WHEN** the user opens the home page
- **THEN** none of the choices is selected and "Make the tab" is disabled

#### Scenario: Something is missing
- **WHEN** a song is given but one of its choices is not made
- **THEN** "Make the tab" stays disabled and the page says what is still to choose

#### Scenario: Enter in the link field
- **WHEN** the user presses Enter in the link field before both choices are made
- **THEN** nothing is started

#### Scenario: Everything chosen
- **WHEN** a recording is given and both choices are made
- **THEN** "Make the tab" is enabled and starts the song with those choices

#### Scenario: Everything chosen for a sheet
- **WHEN** a sheet is given and the way of handling doubts is chosen
- **THEN** "Make the tab" is enabled and starts the reading
