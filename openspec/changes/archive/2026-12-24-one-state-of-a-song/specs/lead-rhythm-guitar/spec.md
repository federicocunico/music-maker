# Spec Delta

## ADDED Requirements

### Requirement: The two parts are heard apart
Wherever the studio plays one part of a song, a lead and a rhythm guitar SHALL each be heard on their own track when both are in the lineup. When only one guitar is kept, it SHALL be heard on the whole guitar track.

#### Scenario: Who plays these bars
- **WHEN** the parts question asks whether some bars belong to the lead or the rhythm guitar and the user plays each
- **THEN** the lead's track and the rhythm's track are heard, and their waveforms are shown

#### Scenario: Lead removed
- **WHEN** the user removed the lead guitar from the lineup
- **THEN** the remaining guitar is heard on the whole guitar track
