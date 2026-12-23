# Spec Delta

## ADDED Requirements

### Requirement: Show where a song came from
The system SHALL keep the link a song was added from, and the song's page in the studio SHALL show it and open it apart from the studio.

#### Scenario: Song from a link
- **WHEN** the user opens a song added from a link
- **THEN** the link is shown and opens in a new tab

#### Scenario: Song from a file
- **WHEN** the user opens a song added as a file, or added from a link before links were kept
- **THEN** no link is shown

#### Scenario: Link added again
- **WHEN** a link gives a recording that is already a song
- **THEN** that song shows the link
