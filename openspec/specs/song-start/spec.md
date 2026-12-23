# song-start Specification

## Purpose
Defines what the user chooses on the home page before a song is made into a tab.

## Requirements

### Requirement: Choices are explicit
The home page SHALL open with no accuracy and no way of handling doubts selected, and SHALL NOT start a song until the user has chosen both.

#### Scenario: Page opens
- **WHEN** the user opens the home page
- **THEN** none of the four choices is selected and "Make the tab" is disabled

#### Scenario: Something is missing
- **WHEN** a song is given but one of the two choices is not made
- **THEN** "Make the tab" stays disabled and the page says what is still to choose

#### Scenario: Enter in the link field
- **WHEN** the user presses Enter in the link field before both choices are made
- **THEN** nothing is started

#### Scenario: Everything chosen
- **WHEN** a song is given and both choices are made
- **THEN** "Make the tab" is enabled and starts the song with those choices
