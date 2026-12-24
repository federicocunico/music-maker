# Proposal

## Why

On a song with the lead and rhythm split, downloading Lead guitar and Rhythm guitar gives neither: the file is made without them and without any error, and ticking only those two as a mix fails. The dialog also offers Guitar next to the two parts it was cut into, so a default mix would play the guitar twice once the parts are included.

## What Changes

- Lead guitar and Rhythm guitar are part of the downloaded mix and of the separate tracks.
- When both Lead guitar and Rhythm guitar are heard, the song's page and its download window list them and not Guitar.
- When only one of the two is offered, the window offers Guitar and not that part, which holds the same sound.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `stem-download`: which instruments the dialog offers on a song with the lead and rhythm split.

## Impact

- `src/music_maker/studio/bundle.py`: the list of instruments and where their audio is read from.
- `web/src/components/DownloadDialog.vue`: which instruments are offered.
- `src/music_maker/stems.py` (new): the one definition of the separated instruments. Each stem the API returns gains `name` and `part_of`.
- The pages use those instead of their own names and ids, including the Tab page's recording mixer.
- No new dependencies and no change to songs on disk.
