# note-transcription Specification

## Purpose

Detects which notes are played and when, independently of which instrument they end up assigned to, and states how reliable each note is.

## Requirements

### Requirement: Detect notes independently of instrument
The system SHALL detect notes from the whole recording and SHALL keep a note even when its instrument is uncertain.

#### Scenario: Wrong instrument label
- **WHEN** a guitar note is initially labelled as piano
- **THEN** the note is kept with its pitch and timing and can be assigned to the guitar

### Requirement: Combine several passes
The system SHALL combine several transcription passes in its default quality mode, SHALL accept only notes detected by at least two of them, and SHALL record for each note which passes detected it. Duplicate detections of one note SHALL be merged. Every run SHALL use the quality mode unless that run asks for another.

#### Scenario: Note found by several passes
- **WHEN** two passes detect the same pitch within 50 ms
- **THEN** one note is kept, listing both passes

#### Scenario: Stem pass with loose timing
- **WHEN** the stem pass detects a note 100 ms away from the same pitch in another pass
- **THEN** one note is kept at the time given by the other pass

#### Scenario: Fast mode
- **WHEN** the user selects the fast mode
- **THEN** a single pass is used and notes are marked as not cross-checked

### Requirement: Assign note confidence
The system SHALL assign each note a confidence from the agreement between passes and its support in the audio.

#### Scenario: Agreement raises confidence
- **WHEN** two notes have equal audio support and one was detected by more passes
- **THEN** the note detected by more passes has the higher confidence

### Requirement: Keep rejected candidates
The system SHALL leave notes below the confidence threshold out of the tab and SHALL keep them available as candidates.

#### Scenario: Doubtful note
- **WHEN** a note falls below the threshold
- **THEN** it is absent from the exported tab and present in the stored candidates

### Requirement: Ignore notes in silence
The system SHALL reject notes detected in a stem while that stem is inaudible.

#### Scenario: Silent guitar section
- **WHEN** a pass over the guitar stem reports notes where that stem is silent
- **THEN** those detections contribute neither notes nor votes

### Requirement: Transcribe drums
The system SHALL transcribe kick, snare, toms, hi-hat, crash and ride as percussion hits.

#### Scenario: Drum track
- **WHEN** the lineup includes drums
- **THEN** the result contains percussion hits for the detected pieces

### Requirement: Work without the gated model
When the primary transcription model is unavailable, the system SHALL fall back to freely downloadable models for bass, guitar, piano and drums, and SHALL state which instruments are not transcribed.

#### Scenario: Terms not accepted
- **WHEN** the user has not been granted access to the primary model
- **THEN** the run warns, names the page where access is requested, completes with the fallback and lists the missing instruments
