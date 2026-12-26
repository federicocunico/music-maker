# Spec Delta

## MODIFIED Requirements

### Requirement: Import an audio file
The system SHALL create a song project from an MP3, WAV, FLAC, OGG, M4A or MP4 file and SHALL leave the source file unchanged.

#### Scenario: Supported file
- **WHEN** the user imports `data/6_Pacco.mp3`
- **THEN** a project is created containing a copy of the original audio and its duration

#### Scenario: Unreadable file
- **WHEN** the user imports a file that cannot be decoded as audio
- **THEN** the system reports the file and the reason, and creates no project

#### Scenario: MP4 in the terminal
- **WHEN** the user runs a song whose file is an MP4 with sound
- **THEN** a project is created with the title of the file and the duration of its sound, and every later step works as for an audio file

#### Scenario: MP4 in the studio
- **WHEN** the user drops an MP4 on the home page or chooses it from the file dialog
- **THEN** it is accepted, and the page names MP4 among the formats

## ADDED Requirements

### Requirement: Keep only the sound of a video
From an MP4 the project SHALL keep the first audio track as it is, without encoding it again, and SHALL NOT keep the video.

#### Scenario: Video with sound
- **WHEN** an MP4 of 29 MB whose sound takes 4 MB is imported
- **THEN** the original kept in the project takes about 4 MB, and decodes to the same samples as the sound of the MP4

#### Scenario: Same video twice
- **WHEN** the same MP4 is imported again
- **THEN** the existing project is returned and no second one is made

#### Scenario: Video without sound
- **WHEN** the user imports an MP4 that has no audio track
- **THEN** the system says that no audio was found, and creates no project
