# harmony-track Specification

## Purpose

Lets the user have the chords of a song written as one more track of its tab, with names and diagrams in the chord shapes they prefer, as an experimental choice.

## Requirements

### Requirement: Opt in when a song is made
The home page SHALL offer "Add a harmony track" in the experimental section, off unless the user turns it on, and `music-maker run` SHALL offer `--harmony`, off unless given. The choice SHALL be saved with the song.

#### Scenario: Page opens
- **WHEN** the user opens the home page
- **THEN** "Add a harmony track" is shown as experimental and is off

#### Scenario: Turned on
- **WHEN** the user turns it on and makes a tab
- **THEN** the tab is made with a harmony track, also when the run is stopped and continued later

#### Scenario: Terminal
- **WHEN** the user runs `music-maker run SONG --harmony`
- **THEN** the published tabs have a harmony track, and later runs of the song keep it without the option

### Requirement: No effect when off
With the feature off, the system SHALL NOT spend time on it, change the published files, or process again any stage of a song already made.

#### Scenario: Song made before
- **WHEN** a song made before this feature is opened or continued with the feature off
- **THEN** all its finished stages are reused and its tabs are the same as before

### Requirement: The harmony track
With the feature on, each published tab SHALL have a track named "Harmony" after the other tracks, with one chord, or two to four chords where the harmony moves, in each bar, a rest where no chord sounds, and the other tracks unchanged.

#### Scenario: Chords in a bar
- **WHEN** a published tab is opened in Guitar Pro
- **THEN** each chord of the harmony track has a name, a diagram and its fingering, and plays the notes of its diagram

#### Scenario: Editing in the studio
- **WHEN** the song is opened in the studio's editor
- **THEN** the editor shows the tab without the harmony track, as before

#### Scenario: The band stops
- **WHEN** only the voice or the drums sound for a beat or more
- **THEN** the harmony track has a rest there

#### Scenario: Other tracks
- **WHEN** the tab with the harmony track is compared with the tab made without it
- **THEN** every other track has the same notes, tunings and settings

### Requirement: Chords follow the music
The chords SHALL be worked out from the notes of the pitched parts and, when they exist, the separated stems, preferring chords whose tones sound, a root that the bass plays, changes on strong beats and progressions common in the key of the song.

#### Scenario: A clear progression
- **WHEN** a song in C minor plays Cm, Fm, G7 and Cm, one bar each, on guitar and bass
- **THEN** the harmony track names those four chords in those bars

#### Scenario: Without stems
- **WHEN** the stems of the song are not available
- **THEN** the chords are worked out from the notes alone

### Requirement: Choice of chord shapes
The user SHALL be able to choose jazz grips, the default, or open and barre chords, on the home page when the feature is on and with `--voicing jazz|standard` in the terminal. Open and barre chords SHALL keep the chord's function and MAY leave out colour tones such as ninths.

#### Scenario: Default shapes
- **WHEN** the feature is turned on without choosing the shapes
- **THEN** the diagrams are jazz grips with the root on the fifth or sixth string and no open strings

#### Scenario: Open and barre chords
- **WHEN** the user chooses open and barre chords
- **THEN** the diagrams are open chords where one exists in first position and barre chords otherwise, and their names match the notes they play

### Requirement: Changing the choice for a song already made
Turning the feature on or off, or changing the shapes, for a song already made SHALL run only the harmony step, and SHALL keep the saved versions of its tab.

#### Scenario: Turned on later
- **WHEN** the user adds a finished song again with the feature on
- **THEN** only the harmony step runs and earlier saved versions can still be opened

### Requirement: Edited versions
When a saved edit is exported for a song with the feature on, the exported tabs SHALL have a harmony track worked out from the notes of that version.

#### Scenario: Notes changed in the studio
- **WHEN** the user changes the chords played by the guitar, saves the version and exports it
- **THEN** the harmony track of the exported tab follows the new notes

### Requirement: Any Guitar Pro file
`music-maker harmony FILE` SHALL add a harmony track to a Guitar Pro 7 or 8 file, write it beside the original under a new name unless told to replace the original, and use the stems and the bars of a song when it is given one.

#### Scenario: A file from elsewhere
- **WHEN** the user runs `music-maker harmony song.gp`
- **THEN** `song (harmony).gp` is written with the track and `song.gp` is unchanged

#### Scenario: Track already there
- **WHEN** the file already ends with a harmony track
- **THEN** that track is replaced and no second one is added

#### Scenario: Not a Guitar Pro 7 or 8 file
- **WHEN** the file is a Guitar Pro 5 file or is damaged
- **THEN** nothing is written and the command says why
