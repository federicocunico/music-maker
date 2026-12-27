# Tasks

Group 1 decides whether the rules hold outside the trial, so it comes first. Groups 2 to 6 give a Guitar Pro file from the terminal; 7 and 8 bring it to the studio; 9 tries everything together. Figures are those of design.md, "Tried".

## 1. Sheets from real programs

- [x] 1.1 Write about 20 short pieces of invented music, each with its content: guitar, bass, piano, drums, two voices, tuplets of 3, 5, 6, 7 and 9, other keys and clefs, time changes, repeats and endings, sections, every playing sign, drop D and capo. Keep them in `tests/sheets/` as `.gp` with a `.json`. Verify that the `.gp` read back with the exporter has the content of the `.json`, and that no piece comes from `data/`
- [x] 1.2 Draw them with alphaTab and with Verovio, by a script that makes the same files again. Verify that the PDFs together take less than 3 MB and that each page opens
- [ ] 1.3 Export them by hand from Guitar Pro 8, with staff and tab, staff only and tab only, and from MuseScore; note program, version and settings beside them. Verify that at least 15 PDFs of each program are there. This task needs a person at the computer
  - Open: Guitar Pro 8 was exported from, MuseScore was not at hand.
- [ ] 1.4 Read the PDFs of 1.3 with the scripts of the trial, before moving any rule, and write in design.md what fails, by cause and count. Verify that every rule that did not hold is listed with what replaces it; if more than one bar in twenty is wrong for a program, stop and review the plan with the user
  - Open for MuseScore. What Guitar Pro 8 showed is in design.md.

## 2. The page

- [x] 2.1 Add `pdfplumber` and `pypdfium2`, pinned, for the three systems. Verify that `uv sync --locked` works, that the other entries of `uv.lock` do not change, and that both licences are in the README
- [x] 2.2 Write `sheet/page.py` and `sheet/vector.py`: strokes, shapes, curves, letters and outlines of a page, without what is drawn in white. Verify with tests on the PDFs of group 1: same letters and strokes as listed in their files, and a page in less than a second
- [x] 2.3 Make the templates of single symbols from fonts under the Open Font License, with a script and a list of fonts and licences; leave out any font whose licence does not allow it. Verify with a test that the file holds only single symbols, and that each font is named with its licence
- [x] 2.4 Name symbols by shape, once for each group of equal outlines, with "unknown" as an answer. Verify that all symbols of the sheets of group 1 are named right, that a drawing that is no symbol stays unknown, and, on the private sheets with each font left out in turn, that the figures of the trial are reached

## 3. Staves, tracks and bars

- [x] 3.1 Find staves, their kind, systems and bar lines. Verify on the sheets of group 1 printed at 70, 100 and 130%, and that a tab with five strings is not taken for a staff
- [x] 3.2 Read numbers of bars, time changes, repeats with their count, endings, double bars, sections and tempo. Verify with a test for each on the invented sheets, and one for a sheet without a tempo: 120, reported as assumed
- [x] 3.3 Join staves into tracks and propose name, kind, tuning and capo; when staves are hidden, propose the most likely tracks and mark what is uncertain. Verify with tests: staff with tab, piano, band, two guitars with one name, hidden staves

## 4. Notes

- [x] 4.1 Read lengths on a staff: heads, stems, beams, flags, dots, rests, tuplets, ties, grace notes. Verify that every bar of the invented sheets is right for guitar, bass and piano
- [x] 4.2 Read two voices and the two staves of a piano. Verify with tests: shared rests, crossing voices, a chord between the two staves, a voice that starts in the middle of the bar
- [x] 4.3 Read pitches: clefs, keys, accidentals through the bar, ties across bars and pages, octave marks. Verify with the invented sheets in several keys, and a test for an 8va line, which the trial did not cover
- [x] 4.4 Read the tab: strings and frets, dead notes, brackets, grace notes, tab with stems. Verify that every number of the invented sheets has its string and fret
- [x] 4.5 Compare staff and tab at every beat, find the tuning when it is not printed, and mark the beats that differ. Verify with a sheet changed on purpose in one number: that beat, and only that, is marked
- [x] 4.6 Estimate the lengths of a tab without rhythm and mark its bars. Verify that every bar is full and marked, and that eighths in 4/4 are right
- [x] 4.7 Read drums, with one and two voices, using Guitar Pro's table of sounds. Verify that every head of the invented sheets has its sound, and that an unknown head is reported
- [x] 4.8 Read the playing signs, in this order: palm mute, slides, hammer-on and pull-off, bends, let ring, vibrato, harmonics, ghost notes, staccato, accents. Verify with a test for each, and that a sign that is not understood is in the report

## 5. The score and the files

- [x] 5.1 Write `score.json` with the new fields and `report.json` with the doubts and their reasons; fill short bars with rests and keep long ones. Verify with tests for both, and that `test_fingerprints.py` shows no change for songs from recordings
- [x] 5.2 Teach the exporter time changes, repeats, endings, sections, tuplets, voices, second staff, drums and signs, and read them back. Verify that each invented piece written to `.gp` and read again has the same content, and that a `.gp` made from a recording is the same as before
- [x] 5.3 Compare the new fields before publishing, write one `.gp` without audio, and make the MIDI follow times and tempos. Verify with a test where a sign is taken out of the file: the export stops and names it
- [x] 5.4 Open the files of three invented pieces in Guitar Pro 8. Verify by eye that bars, drums, signs and both staves of the piano are as printed. This task needs a person at the computer

## 6. A song from a sheet

- [x] 6.1 Import a PDF as a project, with the refusals and limits of the specification. Verify with a test for each: protected, damaged, no staff, only pictures, too many pages, same file twice, title from the sheet
- [x] 6.2 Add the steps `pages`, `staves`, `notes`, `arrange`, `export` for a sheet, and make what needs a recording ask first whether there is one. Verify that a changed tuning runs only `arrange` and `export`, and that a sheet is read with no model, no ffmpeg and no connection
- [x] 6.3 Accept a sheet in `music-maker run`, `status` and `decide`, with the question about the tracks in the terminal. Verify with tests, and with the main test case of design.md, which stays out of the repository: 132 bars in 4/4 at 136, 1,933 notes, 354 ties, 89 dead notes, 11 of them held over, 8 sections, standard tuning, no doubts
- [x] 6.4 Estimate the time by pages. Verify that the estimates of recordings do not change
- [x] 6.5 Add `music-maker evaluate --sheets FOLDER`: figures by kind of track and sheet, songs kept apart separately, wrong bars that carry no mark, and failure when a figure falls below the recorded one. Verify that a sample of the private sheets takes about a minute, that all reach the figures of the trial for guitar, bass, piano and drums, and that `git status` shows none of them

## 7. The studio: start and question

- [x] 7.1 Accept a PDF in `POST /api/songs`, describe a song from a sheet, and refuse on the server what is over the limits. Verify with tests on the local studio and on the server, with a run of another song on the graphics card
- [x] 7.2 Put "GP from Sound" and "GP from Sheet" on the home page, each with its own choices, and say in the list which songs come from a sheet. Verify with tests: a PDF dropped on the wrong side, both kinds at once, choices missing, the way remembered
- [x] 7.3 Show the steps of a sheet (reading, tracks, tab) and the page of the tracks: the first system with each track in its colour, name, kind, tuning, tempo, joining and splitting staves. Verify with tests, and by keyboard alone
- [x] 7.4 Write both ways into the README: what a clean sheet is, how to export one from Guitar Pro and MuseScore, what is not read. Verify by following it with a new file

## 8. The studio: the tab of a sheet

- [ ] 8.1 Play a tab without a recording, with cursor, loop, speed, solo and volume; hide what needs a recording; say when there are repeats. Verify with tests, and by ear on a piece with a change of time and of tempo
  - Open: tested, but nobody has listened to it yet.
- [x] 8.2 Show the system of the current bar beside the tab, drawn from the PDF, with the bar marked. Verify that it follows the cursor and that a page appears in less than half a second
- [x] 8.3 List the doubts with their reasons, go from one to the next, and accept them. Verify with tests that a doubt disappears when accepted or when its bar is changed, and stays so after a reload
- [x] 8.4 Keep the second voice and the second staff through editing, saving and exporting. Verify with a drum bar with two voices and a piano: after an edit of the first voice the others are the same in the exported file

## 9. Everything together

- [ ] 9.1 Give the owner the `.gp` of the main test case, made from the home page on this Mac, and compare all its 132 bars with the PDF in Guitar Pro 8. Verify that no bar differs, or list those that do. This task needs a person at the computer
  - Open: the file is made and the program finds nothing to check. The owner has not compared it yet.
- [ ] 9.2 From the home page to the `.gp`, on this Mac: one invented piece of guitar, one of piano, one of drums and one of a band. Verify that each opens in Guitar Pro 8 and that its bars are as printed
  - Open: the exported files of the invented pieces are tested by the program, but these four were not compared in Guitar Pro 8.
- [x] 9.3 Verify that a recording still gives the tab it gave before: `make test`, and one song processed again with every step reused
- [ ] 9.4 Try on Windows and Linux: same tab from the same sheet. Verify by comparing the `score.json` of the invented sheets
  - Open: tried on a Mac only.
- [x] 9.5 Final review by independent agents that wrote none of this and are not told what its authors think of it: one on the reading rules and the figures, one on the songs, the server and untrusted PDFs, one on the pages used as a person would, one on the `.gp` files and on what must not change for recordings. Each looks for bugs and for behaviour that does not suit the specification or the user. Verify that every finding is reproduced before it is accepted, that each accepted one is corrected with a test, and that those left are listed for the user with the reason
