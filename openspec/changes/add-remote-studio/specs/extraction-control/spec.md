# Spec Delta

## MODIFIED Requirements

### Requirement: Show live progress
The studio SHALL show the state of each stage, the progress of the current one and any error with its reason, and SHALL keep this state across page reloads.

#### Scenario: Reload during transcription
- **WHEN** the user reloads the page during transcription
- **THEN** the run continues and its current progress is shown

#### Scenario: One job at a time
- **WHEN** a song is started in the local studio while another is running
- **THEN** the new run is queued and shown as waiting

#### Scenario: On the server
- **WHEN** a song is started on the server while as many as the admin allows are running
- **THEN** the new run is queued and shown as waiting
