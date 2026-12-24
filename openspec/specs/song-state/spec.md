# song-state Specification

## Purpose

Gives one answer to what is done in a song, which of the user's answers are in force, which question is open and what a run would do, so that the studio, the terminal and the time left never disagree.

## Requirements

### Requirement: One rule for the answer in force
An answer the user gave SHALL be in force only while it fits the question as it stands; otherwise the proposal is. The run, the state shown by the studio and the terminal, the tab's review and the evaluation SHALL follow this rule alike.

#### Scenario: Automatic run after the lineup changed
- **WHEN** the parts were confirmed, the lineup is then changed, and the song is processed without questions
- **THEN** the song is ready, its tab opens, and the parts are shown as not confirmed

### Requirement: The open question is the one the run waits for
When a run stops at a question, the song SHALL name that question, and answering it SHALL let the run go on.

#### Scenario: Earlier question not confirmed
- **WHEN** a run with questions stops at the lineup of a song whose later steps were done earlier
- **THEN** the song says that it waits for the lineup

### Requirement: Corrections of a song made without questions
When the user corrects an answer of a finished song that was made without questions, the song SHALL be processed to the end without asking the others.

#### Scenario: Asked to ask
- **WHEN** a finished song made with "decide alone" is run again with "ask me"
- **THEN** it stops at each question, and an answer does not turn "decide alone" back on

#### Scenario: Corrected in the terminal
- **WHEN** the user changes an answer of such a song with `music-maker decide`
- **THEN** the command it names to go on asks nothing either

#### Scenario: Rhythm corrected
- **WHEN** the user changes the rhythm of a song made with "decide alone"
- **THEN** the steps announced run, and the song is ready again with the other proposals kept

### Requirement: What will run is told as it is
The steps and the time announced before a change, and those shown as left afterwards, SHALL be those of the next run: every step that would run and no step that would be reused. Whether a later answer still fits is known only when its question is made again: for those the announcement SHALL say that they may be asked again.

#### Scenario: Harmony track
- **WHEN** the user changes an answer of a song with a harmony track
- **THEN** adding the harmony track is among the steps that run again

#### Scenario: Two answers changed before a run
- **WHEN** the rhythm was changed and saved without running, and the lineup is changed next
- **THEN** the steps announced are those that both changes need

#### Scenario: Rhythm of a finished song
- **WHEN** the user saves another rhythm for a finished song
- **THEN** the transcription steps stay done and their time is not counted as left

### Requirement: The models of a song are remembered
The transcription models a song was processed with SHALL be remembered with it, and SHALL be used for its corrections as long as it has transcriptions made with them. Reading the state of songs SHALL NOT need the internet, and a finished song SHALL stay finished when the models cannot be reached.

#### Scenario: Without a connection
- **WHEN** the models are not on this computer and there is no connection
- **THEN** songs made with them are listed as ready, and no request is sent

#### Scenario: Models chosen in the terminal
- **WHEN** a song made with `--fallback` is corrected in the studio
- **THEN** the same models are used and its transcription is not repeated

#### Scenario: Better models out of reach
- **WHEN** a song made with MuScriptor is corrected after its model was removed and cannot be downloaded
- **THEN** the run says so, and the notes it had are not replaced with those of the simpler models

### Requirement: Evaluating leaves songs alone
`music-maker evaluate` SHALL NOT change the steps, choices or saved versions of the songs it measures, and SHALL measure a song with its own options and, in every configuration, its own transcription models. A song that has not changed SHALL NOT be transcribed again by the next evaluation.

#### Scenario: Song with lead and rhythm
- **WHEN** a song with lead and rhythm guitar apart is evaluated
- **THEN** its tab still has both, and it is still ready

### Requirement: Server and pages agree
The project's tests SHALL fail when the server's answers and the types used by the pages differ, or when a list of names both use is changed on one side only.

#### Scenario: Field renamed on the server
- **WHEN** a field of a song is renamed in the server only
- **THEN** `make test` fails
