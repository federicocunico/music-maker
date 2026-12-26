# Spec Delta

## ADDED Requirements

### Requirement: Choose a lighter main model
The user SHALL be able to choose, for a song, a lighter version of the primary transcription model that knows the same instruments. It SHALL be off unless chosen, SHALL be saved with the song, and SHALL work with every mode.

#### Scenario: Chosen in the terminal
- **WHEN** a song is run with the lighter model in the most accurate mode
- **THEN** all the passes are made with it, and notes are cross-checked as usual

#### Scenario: Chosen in the studio
- **WHEN** the user turns the lighter model on at the home page and starts a song
- **THEN** the song is transcribed with it, and the choice says that it takes less memory and time and may be less accurate

#### Scenario: Changed for a finished song
- **WHEN** the choice is changed for a song that already has a tab
- **THEN** separation is reused, the transcription runs again, and saved versions are kept

#### Scenario: Not chosen
- **WHEN** a song is run without choosing
- **THEN** the large model is used

### Requirement: Never replace the lighter model without asking
When the lighter model was chosen and cannot be downloaded, the run SHALL stop and name the page where access is requested, and SHALL NOT use other models instead.

#### Scenario: No access
- **WHEN** the lighter model is chosen, is not on the computer, and access has not been granted
- **THEN** the run stops before transcribing, names the page and the sign-in command, and keeps the finished steps

### Requirement: Suggest the best model that fits
The studio and the terminal SHALL suggest the most accurate transcription model that fits in the memory of the computer and of its graphics card, and SHALL say why, with the memory found and needed. Accuracy SHALL come before time. The suggestion SHALL NOT choose for the user.

#### Scenario: The large model fits
- **WHEN** the home page is opened on a Mac with 8 GB, where the large model fits
- **THEN** the large model is suggested although the lighter one is faster, and the choice stays as the user left it

#### Scenario: Only the lighter model fits
- **WHEN** the graphics card, or the memory, is too small for the large model and enough for the lighter one
- **THEN** the lighter one is suggested, with the memory found and the memory the large one needs

#### Scenario: Neither fits
- **WHEN** the memory is not enough for the lighter model either
- **THEN** the simpler models are suggested, with the instruments they know

#### Scenario: While a song is processed
- **WHEN** the processing screen of a song is open
- **THEN** it names the model in use, and says that it is the one suggested for this computer or, if another one is, which and why

#### Scenario: Memory not known
- **WHEN** the memory cannot be read
- **THEN** nothing is suggested, and everything else works
