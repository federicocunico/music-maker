# Proposal

## Why

A guitar solo and the rhythm guitar under it come out of the separation as one track, so the tab writes both into one part that is hard to read. A community model splits the guitar track into lead and rhythm; a first try on one song was judged very good by ear.

A song added from a link does not remember it, so there is no way back to the video.

Separately, the home page starts with an accuracy and a way of handling doubts already selected, so a song can be started without either being chosen.

## What Changes

- Nothing is selected in "Accuracy" or "When it is unsure" when the home page opens. Both must be chosen, and "Make the tab" says what is missing. Terminal defaults do not change.
- The home page gets an "Experimental features" section under "When it is unsure", with "Separate lead and rhythm guitar", off by default.
- With it on, the guitar track is also split into lead and rhythm. When a lead is heard, the lineup proposes "Lead guitar" and "Rhythm guitar" and notes are shared between them by what each track plays. When none is heard, the song keeps one "Guitar".
- With it off, nothing changes: no download, no extra time, and songs already made are not processed again.
- A song added from a link keeps it, and its page shows it. Songs already made have none until the link is added again.
- Each song in the list shows the disk space it takes, and can be deleted after a confirmation.
- Splitting clean from distorted guitar is out of scope: no model for it was found.

## Capabilities

### New Capabilities
- `lead-rhythm-guitar`: the optional division of the guitar into a lead part and a rhythm part.
- `song-start`: what the user chooses before a song is made into a tab.

- `song-delete`: removing a song and its files.

### Modified Capabilities
- `youtube-import`: the link is kept and shown with the song.

## Impact

- Pipeline: a new optional stage, the lineup proposal and the assignment of notes to guitars.
- Studio: home page, run request, saved song settings, lineup question.
- A new download of about 340 MB from a third party, only for those who turn the feature on. Its page is tagged `openrail++` and says nothing about training data.
- About 10 minutes more on this computer's CPU for a song of four and a half minutes.
