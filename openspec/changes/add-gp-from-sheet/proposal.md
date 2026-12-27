# Proposal

## Why

The program makes a tab only from a recording. Many songs already exist as a sheet, tab or standard notation, printed to PDF by Guitar Pro, MuseScore, Finale or similar, and typing one back into Guitar Pro takes hours. Such a sheet is exact, so it can be read by rules, without models and without guessing: in a trial on 781 sheets the rules read nearly every bar right, for guitar, bass, piano and drums.

## What Changes

- **Two ways to make a tab** on the home page: **GP from Sound**, which is what exists today, and **GP from Sheet**, which takes a PDF.
- **Reading by fixed rules**: staves, tracks, bars, note lengths, pitches, strings and frets, drums, time changes, repeats, tempo and playing signs. The same file always gives the same tab. No model, no graphics card and no internet are needed, and a song takes seconds.
- **Any clean sheet**: symbols are recognised by their shape, so it does not matter which program made the PDF or whether it stores them as letters or as drawings.
- **Staff and tab together**: when a track has both, the tab gives string and fret, the staff gives the lengths, and each checks the other. A track with only one of them is read from that one.
- **One question**: how many tracks there are and what each one is (guitar, bass, drums or another kind), with its tuning and the tempo, shown on the first system of the sheet. With "decide alone" it is not asked.
- **Doubts are shown, not hidden**: a bar that does not add up, a sign that is not known, or a staff and a tab that disagree are marked in the tab, next to the picture of that line of the sheet.
- **A Guitar Pro file that says what the sheet says**: time changes, repeats and endings, section names, two voices, the two staves of a piano, dead and ghost notes, palm mute, slides, bends and the other signs.
- **A measure**: a command compares the reading with sheets whose content is known, so that a change to a rule is kept only when it helps. The sheets made from the owner's songs stay outside the repository.

Out of scope:

- pages that are only a picture, which the change `read-sheet-images` adds on top of this one; until then they are refused with an explanation;
- photographs, scans, handwriting and fonts that imitate it;
- lyrics, chord diagrams and dynamics;
- playing repeats in the studio, where every bar plays once;
- editing the second voice or the second staff in the studio, where they are shown and kept;
- telling instruments apart beyond guitar, bass and drums: the others are called guitar unless the user says otherwise.

## Capabilities

### New Capabilities

- `sheet-import`: which files are accepted as a sheet, what is kept of them, and what is refused and why.
- `sheet-reading`: what is read from a clean sheet, how staff and tab work together, and how doubts are reported.

### Modified Capabilities

- `song-start`: the home page has two ways to make a tab, each with its own choices.
- `guided-decisions`: a sheet has one question, about its tracks and tempo.
- `tab-arrangement`: the rule that every bar adds up is for notes heard in a recording; a sheet is written as printed.
- `tab-export`: the file carries what a sheet says, and a song without a recording gets one Guitar Pro file.
- `score-review`: the tab of a sheet is checked against the picture of the sheet, and played without a recording.
- `time-estimates`: the steps of a sheet are estimated by its pages.
- `transcription-evaluation`: the reading of sheets is measured on sheets with known content.

## Impact

- New package `src/music_maker/sheet/`, with templates of single symbols drawn from fonts under the Open Font License.
- `project.py`, `song.py`, `settings.py`, `timing.py`: a song that has a sheet instead of a recording, with its own steps.
- `score.json`: new optional fields. Songs made from recordings do not get them, so their steps are not run again.
- `exporter/export.mjs`, `stages/export.py`: what a sheet can say and a recording cannot.
- `studio/`, `web/`: the two ways on the home page, the question about the tracks, the sheet beside the tab, playing without a recording.
- `cli.py`: `run`, `decide` and `evaluate` accept a sheet.
- New packages: `pdfplumber` (MIT) and `pypdfium2` (Apache or BSD), a few megabytes. The trial used PyMuPDF, whose licence (AGPL) does not suit this project; the same data was obtained with these two.
- Nothing changes for songs made from a recording.
