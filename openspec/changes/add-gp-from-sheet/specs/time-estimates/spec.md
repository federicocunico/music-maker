# Spec Delta

## ADDED Requirements

### Requirement: Sheets are estimated by their pages
The time of the steps of a sheet SHALL be estimated from its number of pages, learned from earlier sheets on this computer, and SHALL NOT change the estimates of songs made from recordings.

#### Scenario: Longer sheet
- **WHEN** sheets of 2 and 4 pages were read in 4 and 8 seconds
- **THEN** a sheet of 10 pages is expected to take 20 seconds

#### Scenario: Recordings
- **WHEN** many sheets have been read
- **THEN** the time expected for a recording is the same as before
