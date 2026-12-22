# Proposal

## Why

The separated instruments can be heard in the studio but not taken out of it. To practise along, or to use them in another program, the user has to find large WAV files inside the song's folder.

## What Changes

- A "Download" button on the Listen screen opens a dialog with a checkbox for each instrument and two choices, each explained on a card: one MP3 mixing the ticked instruments, or a zip with one MP3 for each of them. A progress bar shows the file being made.

## Capabilities

### New Capabilities
- `stem-download`: taking the separated instruments of a song out of the studio.

### Modified Capabilities

None.

## Impact

- New endpoints to prepare a download, reporting progress, and to fetch the file; a button on `ListenPage.vue` and a dialog built on `ModalDialog.vue`.
- Uses ffmpeg, already required. No new dependencies.
- A terminal command, WAV or FLAC, volume controls and hearing the mix before downloading it are not part of this change.
