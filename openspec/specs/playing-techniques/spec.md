# playing-techniques Specification

## Purpose

Adds the articulations that make a tab read like a guitarist's part rather than a list of notes.

## Requirements

### Requirement: Suggest techniques
The system SHALL suggest bends, slides, hammer-ons, pull-offs, vibrato and palm mutes on fretted tracks, each with a confidence, and SHALL mark them as suggestions until accepted.

#### Scenario: Bend
- **WHEN** a guitar note rises by a whole tone and holds
- **THEN** one note with a full bend is suggested instead of two separate notes

#### Scenario: Legato bass
- **WHEN** two bass notes are joined by a continuous glide on one string
- **THEN** a slide is suggested between them

### Requirement: Keep techniques playable
The system SHALL suggest only techniques that are possible with the assigned strings and frets, or SHALL propose the position change they need.

#### Scenario: Slide across strings
- **WHEN** a slide is detected between notes assigned to different strings
- **THEN** the suggestion includes positions on one string, or is not made

### Requirement: Control techniques
The system SHALL let the user accept, reject or disable suggestions per technique, and SHALL export accepted ones to Guitar Pro.

#### Scenario: Disable vibrato
- **WHEN** the user disables vibrato suggestions
- **THEN** none are shown or exported
