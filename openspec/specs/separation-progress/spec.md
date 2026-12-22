# separation-progress Specification

## Purpose
Shows that the separation of instruments, the first and on a CPU very long step, is advancing and how far it has got.

## Requirements

### Requirement: Progress during separation
While instruments are separated, studio and terminal SHALL move the percentage as pieces of audio are finished, not only when a part of the step ends. It MUST never go backwards.

#### Scenario: Long first part
- **WHEN** the instruments are being separated on the CPU
- **THEN** the percentage rises several times before the vocals are started

#### Scenario: Results unchanged
- **WHEN** a song is separated with progress shown
- **THEN** the separated audio is the same as without it
