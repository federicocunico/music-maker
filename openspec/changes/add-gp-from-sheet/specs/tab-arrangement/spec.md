# Spec Delta

## MODIFIED Requirements

### Requirement: Quantize to the bar grid
The system SHALL express the notes heard in a recording as standard durations on the bar grid, supporting sixteenth notes and eighth-note triplets, and every bar made from a recording SHALL add up to its time signature. The bars of a sheet SHALL be written as printed.

#### Scenario: Complete bars
- **WHEN** a song is arranged in 4/4
- **THEN** every bar of every track lasts exactly four quarter notes, including rests

#### Scenario: Pickup
- **WHEN** the first bar of a sheet in 4/4 holds one quarter note in every staff
- **THEN** it is written after three quarters of rest, and the bar is a place to check

#### Scenario: Bar of a sheet
- **WHEN** a bar of a sheet has thirty-second notes or a group of five
- **THEN** they are written with those lengths, and not moved to the nearest sixteenth
