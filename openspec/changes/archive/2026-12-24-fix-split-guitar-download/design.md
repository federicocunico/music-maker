# Design

## Context

`studio/bundle.py` has its own table of instrument names, without `lead_guitar` and `rhythm_guitar`. It keeps only the requested names found in that table, so the others vanish without an error, and it reads every file from the separation stage, while these two are in the lead and rhythm stage. `studio/songs.py` already knows both folders (`audio_file`). The two parts add up to the guitar track: rhythm is computed as guitar minus lead.

## Goals / Non-Goals

**Goals:** every ticked instrument reaches the file; each separated instrument is defined in one place; the page holds no copy of instrument ids or names.

**Non-Goals:** The download API still accepts any instrument that is heard. The ids the separation and transcription stages use for their own files are not changed.

## Decisions

- **One table, `music_maker/stems.py`**: id, kind, name, and which instrument a part is cut from (`part_of`). The studio and the download both read it. Keeping the two lists and testing that they match was rejected: it keeps the duplicate that caused the bug.
- **The download refuses an id it does not know** instead of skipping it.
- **The server sends `name` and `part_of` with each stem.** The page drops its own names table and its id lists, and TypeScript requires both fields.
- **One rule on the page for a split instrument** (`once` in `common.ts`), used by the Listen page (and so by its download window) and by the Tab page's recording mixer: with every part heard, offer the parts; otherwise the whole. The server still sends every stem, because the other pages need the whole guitar, for instance to choose what to transcribe again.
- **"Exist" means heard.** A split song whose lead is silent has no Lead guitar in the list; offering Rhythm next to Guitar would give the same sound twice.

## Risks / Trade-offs

- [A faint lead counts as heard, so Guitar is hidden although one part holds little] → Ticking both parts still gives the whole guitar.
- [A part is heard and its sibling is not] → The rule must know a whole has two parts: with a single heard part, the whole is offered.
