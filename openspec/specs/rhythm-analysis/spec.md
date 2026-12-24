# rhythm-analysis Specification

## Purpose

Establishes the tempo, meter and bar lines that turn note times into readable notation.

## Requirements

### Requirement: Detect tempo and bars
The system SHALL estimate tempo, time signature and bar positions for the whole song, including sections where beat detection is uncertain.

#### Scenario: Song recorded to a click
- **WHEN** the beats fit one constant tempo
- **THEN** a single tempo and an evenly spaced grid are used from the first bar to the last

#### Scenario: Varying tempo
- **WHEN** the beats do not fit one constant tempo
- **THEN** the grid follows the detected beats with tempo changes

### Requirement: Flag uncertain rhythm
The system SHALL identify time ranges where the detected beats or downbeats disagree with the proposed grid.

#### Scenario: Unclear intro
- **WHEN** detected downbeats in the intro disagree with the grid
- **THEN** the rhythm proposal lists that range as uncertain

### Requirement: Accept rhythm corrections
The system SHALL let the user override tempo, time signature and first downbeat, and SHALL offer half and double tempo as alternatives.

#### Scenario: Half-time detection
- **WHEN** the user selects double tempo
- **THEN** the grid is rebuilt at twice the tempo and later stages use it
