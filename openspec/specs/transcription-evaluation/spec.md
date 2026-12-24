# transcription-evaluation Specification

## Purpose

Measures how correct a transcription really is, so that changes to the pipeline are kept only when they help.

## Requirements

### Requirement: Mark reference passages
The system SHALL let the user mark a range of corrected bars on chosen tracks as reference, or import a tab as reference, independently of later edits.

#### Scenario: Mark sixteen bars
- **WHEN** the user marks bars 7 to 22 of bass and guitar as reference
- **THEN** those bars and tracks are stored and used by later evaluations

### Requirement: Measure accuracy
The system SHALL report precision, recall and F1 for note pitch and onset per track and overall, both with and without considering the assigned track.

#### Scenario: Wrong track, right notes
- **WHEN** all notes are right but some are on the wrong track
- **THEN** the score without tracks is 100% and the score with tracks is lower

#### Scenario: No reference
- **WHEN** evaluation is requested without a reference
- **THEN** the system explains how to create one and reports no accuracy figure

### Requirement: Compare configurations
The system SHALL compare several pipeline configurations on the same references and report accuracy and processing time for each.

#### Scenario: Compare modes
- **WHEN** the user compares fast and quality modes
- **THEN** a table shows accuracy and time for both

#### Scenario: Small reference
- **WHEN** all references come from one song
- **THEN** the report states that results may not apply to other songs
