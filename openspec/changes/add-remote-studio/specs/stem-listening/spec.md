# Spec Delta

## ADDED Requirements

### Requirement: Remote listeners get compressed sound
Through the remote door, the studio SHALL send recordings for listening compressed, at most a fifth of their size, and at the same place in time as the original within 5 milliseconds. A browser that cannot play it SHALL get the original. Downloads SHALL stay the original files.

#### Scenario: Remote
- **WHEN** a remote user plays the guitar of a song of 4 minutes
- **THEN** less than 9 MB are sent, and the guitar sounds in time with the tab

#### Scenario: Local
- **WHEN** the admin plays the same guitar at the local door
- **THEN** the original recording is sent

#### Scenario: Browser without the format
- **WHEN** the browser cannot decode the compressed sound
- **THEN** it plays the original recording instead
