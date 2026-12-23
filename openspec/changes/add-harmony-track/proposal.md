# Proposal

## Why

The transcribed guitar part is only partly right, so the chords behind a song are hard to read from it. A track that names the chords, one or a few per bar, with a diagram for each, is what a player needs to learn or accompany the song. Working this out by hand on one song needed the notes of every part, the stems and the rules of harmony together. `src/music_maker/harmony.py` now does the same on its own, on any Guitar Pro file. This change makes it a step of processing that the user can ask for.

## What Changes

- The home page's "Experimental features" section gets "Add a harmony track", off by default. With it on, a choice of chord shapes appears: "Jazz grips" (default) or "Open and barre chords".
- `music-maker run` gets `--harmony` and `--voicing jazz|standard`, off and jazz by default.
- With it on, the published tabs (with and without audio) have one more track, "Harmony", after the others: chord names with diagrams and fingering, one chord per bar or two to four where the harmony moves, and rests where the band stops. The other tracks are left exactly as they are.
- The chords are worked out from the notes of every pitched part and from the separated stems, by rules: key, chord tones against passing notes, the bass, the metre, and common progressions.
- The choice is saved with the song. Turning it on, off or changing the shapes for a song already made runs only this step, which takes seconds. Saved versions are kept.
- An edited version that is exported gets its own harmony track, worked out from its own notes.
- `music-maker harmony FILE.gp` adds the track to any Guitar Pro 7 or 8 file, and writes a new file unless asked to replace it.
- With it off, nothing changes: no extra step, no extra time, and songs already made are not processed again.
- Out of scope: editing the chords in the studio, and showing the harmony track in the studio's tab view.

## Capabilities

### New Capabilities
- `harmony-track`: the optional chord track of a tab, with its choice of chord shapes.

### Modified Capabilities

## Impact

- Pipeline: a new stage, `harmony`, present only for songs that ask for it, after `export`.
- Publishing: the results of that stage replace those of `export` when it is present.
- Studio: home page, run request, saved song settings, export of edited versions.
- Terminal: two options of `run` and a new `harmony` command.
- No new dependency and no download: the module uses NumPy, and librosa for the stems, both already installed.
