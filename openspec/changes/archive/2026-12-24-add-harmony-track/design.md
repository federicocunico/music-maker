# Design

## Context

- `src/music_maker/harmony.py` adds the track to a `.gp` file on its own: `python src/music_maker/harmony.py FILE.gp [--stems DIR --grid grid.json] [--voicing jazz|standard]`. It imports nothing from the project, so it can be copied and used alone.
- A stage's fingerprint covers only the settings it names and the fingerprints of the stages it needs (`pipeline.py`). `song.stages_of` already adds a stage only for songs that ask for it (`lead_rhythm`), so the other songs keep their fingerprints.
- `export` writes `song.gp` and `song-no-audio.gp` with alphaTab, and `publish` copies them to `exports/`. The studio's editor opens `export/song-no-audio.gp` and checks it against `arrange/score.json`.
- The grid has one bar per bar of the exported tab, and the stems are in `separate/`.

## Goals / Non-Goals

**Goals:**
- Songs without the feature behave and fingerprint exactly as today.
- Turning it on, off, or changing the shapes for a finished song costs seconds, not a new transcription.

**Non-Goals:**
- Chords in `score.json`, the studio's editor or its player.
- Choosing a different key or chord vocabulary by hand.

## Decisions

- **One self-contained module.** Standard library and NumPy; librosa and soundfile are imported only when stems are given. The stage, the `harmony` command and the edited-version export all call the same `add_harmony`. Alternative: a package of several files. Rejected: it could not be copied alone, which was asked for.
- **The file is read and written as it is, not through alphaTab.** The module reads `score.gpif` with ElementTree and adds the new elements to its text, adds the track to `PartConfiguration` and `LayoutConfiguration`, and copies every other entry byte for byte. Rewriting with alphaTab would drop what Guitar Pro keeps and alphaTab does not, such as sound settings and score views, which matters for files made elsewhere. The new track is a copy of the file's first guitar track with a standard tuning, so it sounds like the song's guitar. With no such track, it uses a template written in the module.
- **Rules, not a model.** Each beat gets two kinds of evidence: the pitch classes that sound, weighted by duration, from pitched parts other than drums, voice and winds counting less; and the bass note, from the lowest bass part note and the bass stem's fundamental. Notes and stems count the same. The key comes from profile correlation, and the tonic chord's third decides between major and minor. Each bar is then cut into one to four stretches of one chord, by dynamic programming over the whole song: each stretch is scored on its evidence taken together, its first beat counting double, against a fixed vocabulary of triads, sevenths, sixths and suspensions. Tones that sound gain, missing tones and sound outside the chord lose, a chord without a third loses when a third sounds, and the bass on the root or on a chord tone gains. Cutting a bar costs least on the bar line, more in its middle and most elsewhere, and common moves in the key get a bonus: V to I, ii to V, IV to V, bVI to V, and fifths down. Afterwards, rules colour what the evidence of the whole chord supports: ninths, sixths and elevenths, a dominant of a minor key with the flat thirteenth or flat ninth, a held minor chord over a line through its major seventh as a line cliché, a bass on another note as a slash chord, and a diminished chord a half step under the next chord spelt with sharps. Silent beats become rests. The weights are in one `Rules` object at the top of the module, with tests for each rule. Alternative: a trained chord recogniser. Rejected: a new model and download for an experimental feature, and its choices could not be explained or tuned.
- **Chord shapes come from movable grips.** Each quality has grips with the root on the sixth and on the fifth string, as frets relative to the root and fingers. `jazz` uses grips without open strings, of four or five notes, mostly shells with a colour tone, and takes the one nearest the previous chord on the neck. `standard` uses an open chord when one exists for that root and quality, and E- or A-shape barre chords otherwise, and first reduces the chord to a triad or a seventh with the same function (`m9` to `m7`, `7(b13)` to `7`, `maj9` to `maj7`); the name follows the notes played. A test checks every grip, for every root, against the notes of its chord.
- **A stage of its own, `harmony`, after `export`**, present only for songs with the feature on, needing `export`, `separate` and `grid`, with `voicing` as its setting. Turning the feature on adds a stage at the end, so nothing before it runs again. Changing the shapes changes only its fingerprint. It writes both tabs with the track, the chart as text, and the per-beat evidence of the stems, for the edited-version export.
- **Published from the harmony stage when the song has it.** `publish` takes its files from `harmony` instead of `export`, and `song.mid` is copied from `export`. The editor still opens `export/song-no-audio.gp`, so it never sees a track it cannot check against the score.
- **Saved per song** in `settings.json` as `harmony` and `voicing`, sent with the run request, and kept when a run does not mention them, as for `lead_rhythm`. No decision is reset: the harmony track asks nothing.
- **Edited versions** get the track after `attach`, worked out from the version's own notes and the saved stem evidence.
- **`music-maker harmony FILE`** takes `--song NAME` to use a song's stems and bars, `--voicing`, `--output` and `--replace`. It writes `FILE (harmony).gp` by default. A last track named "Harmony" is replaced, not duplicated.

## Risks / Trade-offs

- [The Guitar Pro format is not documented] → The writer follows what Guitar Pro 8 writes. Tests read the result back with the module and with alphaTab, and the real-song task opens it in Guitar Pro 8. By default a new file is written, so the original is never at risk.
- [Wrong notes give wrong chords] → Notes and stems are combined, rules need the evidence of several beats, and the track is labelled experimental. The chart is also written as text so it can be read quickly.
- [Music that is not functional, such as modal vamps or blues] → Progression bonuses are small against the evidence; a dominant seventh on the tonic is allowed when the minor seventh sounds.
- [A file whose bars do not match the stems] → The stems are used only when the file has as many bars as the grid; otherwise the notes alone.
- [Guitar Pro 6 or earlier files] → Refused with a message: they are not zip files with `score.gpif`.
