# lead-rhythm-guitar Specification

## Purpose
Lets the user have a guitar solo written apart from the rhythm guitar, as an experimental choice made when a song is added.

## Requirements

### Requirement: Opt in on the home page
The home page SHALL offer "Separate lead and rhythm guitar" in a section marked as experimental, SHALL leave it off unless the user turns it on, and SHALL NOT require it to start a song.

#### Scenario: Page opens
- **WHEN** the user opens the home page
- **THEN** the feature is shown as experimental and is off

#### Scenario: Turned on
- **WHEN** the user turns it on and makes a tab
- **THEN** the song is processed with it, also when the run is stopped and continued later

### Requirement: No effect when off
With the feature off, the system SHALL NOT download its model, spend time on it, or process again any stage of a song already made.

#### Scenario: Song made before
- **WHEN** a song made before this feature is opened or continued
- **THEN** all its finished stages are reused

### Requirement: Two guitar parts when there is a lead
With the feature on, the system SHALL propose a lead guitar and a rhythm guitar when a lead is heard, and a single guitar otherwise.

#### Scenario: Song with a solo
- **WHEN** the guitar has a solo over a rhythm guitar
- **THEN** the lineup proposes both parts and the solo's notes are written in the lead part

#### Scenario: One guitar only
- **WHEN** the song has one guitar and no solo
- **THEN** the lineup proposes a single guitar and no empty lead part

### Requirement: The user decides
The user SHALL be able to hear the lead and the rhythm track alone when the lineup is asked, and to keep a single guitar instead.

#### Scenario: The split is wrong
- **WHEN** the user removes the lead guitar from the lineup
- **THEN** all guitar notes are written in the remaining part

### Requirement: Turning it on for a song already made
When a song is added again with the feature changed, the system SHALL make a new lineup proposal, and SHALL keep the saved versions of its tab.

#### Scenario: Added again with the feature on
- **WHEN** the user adds the same recording and turns the feature on
- **THEN** the lineup is proposed again and earlier saved versions can still be opened

### Requirement: Only the expected model is used
The system SHALL download the model only when the feature is first used, and SHALL NOT load a file that differs from the one the project was tested with.

#### Scenario: Altered file
- **WHEN** the model file does not match
- **THEN** the run stops and says to delete the file

### Requirement: The two parts are heard apart
Wherever the studio plays one part of a song, a lead and a rhythm guitar SHALL each be heard on their own track when both are in the lineup. When only one guitar is kept, it SHALL be heard on the whole guitar track.

#### Scenario: Who plays these bars
- **WHEN** the parts question asks whether some bars belong to the lead or the rhythm guitar and the user plays each
- **THEN** the lead's track and the rhythm's track are heard, and their waveforms are shown

#### Scenario: Lead removed
- **WHEN** the user removed the lead guitar from the lineup
- **THEN** the remaining guitar is heard on the whole guitar track
