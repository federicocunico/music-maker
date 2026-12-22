# Proposal

## Why

On the Listen screen and on the lineup question a separated instrument can only be heard from where playback happens to be, and on the Listen screen the place is shown on the band of the whole song, away from the instrument. To check a passage in the middle of a song one has to listen through everything before it.

## What Changes

- Clicking or dragging on an instrument's waveform plays it from that place.
- A line on that instrument's waveform shows where the listening is, instead of on the band of the whole song.

## Capabilities

### New Capabilities
- `stem-listening`: hearing a separated instrument on its own, from any place in the song.

### Modified Capabilities

None.

## Impact

- A new `web/src/components/StemWave.vue`, used by `ListenPage.vue` and `LineupPage.vue`, and their tests. No server, data or dependency changes.
