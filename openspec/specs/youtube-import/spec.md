# youtube-import Specification

## Purpose
Lets users make a song from a YouTube link instead of an audio file, and says plainly why a link cannot be used.

## Requirements

### Requirement: Add a song from a link
The studio and the terminal SHALL accept the link of one YouTube video, take its audio, and treat it from then on like an added file, named after the video.

#### Scenario: Link in the studio
- **WHEN** the user pastes a link and starts
- **THEN** the download progress is shown and the song is processed with the chosen options

#### Scenario: Link in the terminal
- **WHEN** the user runs a song giving a link instead of a file
- **THEN** the audio is downloaded and the run continues as for a file

#### Scenario: Video inside a playlist
- **WHEN** the link names a video within a playlist
- **THEN** only that video is taken

### Requirement: Limit what is downloaded
Only links to YouTube SHALL be accepted, and only finished videos of at most 20 minutes. A refused link MUST NOT cause any audio to be downloaded.

#### Scenario: Another site
- **WHEN** the link is not a YouTube address
- **THEN** it is refused and nothing is fetched

#### Scenario: Too long, live or a playlist
- **WHEN** the link is a video over 20 minutes, a live or upcoming stream, or only a playlist
- **THEN** the user is told which and nothing is downloaded

### Requirement: Explain failures
A link that cannot be used SHALL give a message with the reason, and leave no song or downloaded file behind.

#### Scenario: Private or removed video
- **WHEN** YouTube does not give the video
- **THEN** the message includes YouTube's reason and no song is listed

#### Scenario: Link kept after a failure
- **WHEN** adding a link fails in the studio
- **THEN** the link stays in the field

### Requirement: Leaving does not lose a download
A download started in the studio SHALL finish even if the page is left, without moving the user to another screen. Closing the studio MUST end a download that is receiving data.

#### Scenario: Page left during a download
- **WHEN** the user leaves the songs page while a link downloads
- **THEN** the song is added and the user stays where they are

#### Scenario: Studio closed during a download
- **WHEN** the studio is closed while audio is arriving
- **THEN** it closes without waiting for the rest and removes the partial file

### Requirement: Adding the same recording at once
Two additions of the same recording made at the same time SHALL both succeed and give one song. What an interrupted addition leaves MUST NOT be listed as a song.

#### Scenario: Pasted twice
- **WHEN** a link is added again while its first download is still running
- **THEN** both finish and one song is listed

#### Scenario: Killed during import
- **WHEN** the program is killed while adding a recording
- **THEN** the song list shows no half-made song

### Requirement: Show where a song came from
The system SHALL keep the link a song was added from, and the song's page in the studio SHALL show it and open it apart from the studio.

#### Scenario: Song from a link
- **WHEN** the user opens a song added from a link
- **THEN** the link is shown and opens in a new tab

#### Scenario: Song from a file
- **WHEN** the user opens a song added as a file, or added from a link before links were kept
- **THEN** no link is shown

#### Scenario: Link added again
- **WHEN** a link gives a recording that is already a song
- **THEN** that song shows the link
