# Design

## Context

See proposal.md for the motivation. What shapes the approach:

- Every song is a folder with a recording (`project.json` names the audio and its duration), and the steps, the queue, the time estimates and the pages count on it.
- `score.json` has one `beats_per_bar` for the whole song, one voice per bar and one staff per track. The exporter knows nine drums, one tuplet (3) and no playing signs, repeats or sections.
- The Tab page plays instruments as audio files on the time of the recording. The synthesizer (`review/synth.ts`) only needs the start of each bar.
- The editor shows every voice and staff but changes only the first of each.
- `review.py`, `queue.py` and the pages read `stages/arrange/score.json` and `stages/export/`.

### What exists already

Read before writing our own (stars on 26 December 2026):

| Project | Stars, licence | Why not as it is |
|---|---|---|
| Audiveris | 3,086, AGPL | Java; finds a tab and ignores it |
| oemer, homr | 842 MIT, 539 AGPL | Neural networks for photographs; staff only |
| PDF-to-GP5 | 26, MIT | Python, tab first. Its idea of one page model for vector and picture is taken up here |
| pdf-to-guitar-pro, pdf-tab-to-gp, FretScan | under 10, MIT | Vector only, few signs. Read for ideas |

None reads staff and tab together with drums and piano. They were read, not run.

### Tried on 26 December 2026

**Sheets with known content.** alphaTab drew 781 sheets from 51 of the owner's songs: one track or several, staff and tab, staff, tab with stems, tab alone; guitar, bass, piano, drums, voice, winds. Every fifth song was kept apart and used only to measure at the end. Verovio, another engraver, drew 65 more with five other fonts. One real sheet (132 bars, one guitar) was read too. Nobody knows which program made it: the PDF only says that a Mac printed it in 2018. Its content is not known either, but staff and tab must agree and bars must add up. The sheets are in `data/sheets/`, which git ignores.

Vector pages, songs kept apart:

| What | Right |
|---|---|
| Number of tracks, sheets | 155 of 155 |
| Bars found and numbered | 8,950 of 8,952 |
| Time changes; repeat starts and ends; endings; tempo marks | 178 of 178; 533 of 533; 218 of 218; 55 of 55 |
| Fret numbers with their string | 73,910 of 73,910 |
| Guitar, bars with every length right (with a staff) | 1,473 of 1,473 |
| Bass; piano; others | 649 of 649; 154 of 154; 900 of 900 |
| Pitches from the staff alone | 41,492 of 41,517 |
| Drums, bars with every length and drum right | 522 of 522 |
| Drums with two voices | 692 of 710; the other 18 were marked |
| Tab with stems and no staff | 1,001 of 1,004; one page of 31 bars lost |
| Palm mute; let ring; vibrato | 2,104 of 2,104; 122 of 122; 147 of 147 |

- **Another engraver.** With the names of the symbols given, the first version of the rules read between 0 and 88% of its bars, by kind of sheet: they were tied to alphaTab. Rewritten in staff spaces and with symbols named by shape, they read 531 of 542 bars kept apart, and alphaTab's sheets as before.
- **A font that is not among the templates.** Leaving each font out in turn: Bravura and Gootville 100% of the bars, Leland 99%, Leipzig 98%, Petaluma 38%. Petaluma imitates handwriting; most of its symbols came out as unknown, not wrong.
- **The main test case**: a guitar of 132 bars, with staff and tab, made by an unknown program; the owner has no `.gp` of it and wants one. Its symbols are outlines, not letters. 132 of 132 bars, all add up, no unknown symbol, tempo and time read. A trial script wrote the Guitar Pro file from the tab: 830 beats, 1,933 notes, 354 ties, 89 dead notes, 8 sections, 8 double bars. The staff, read by another script, gives the same length, pitches and ties for all 830 beats. The comparison found two things to keep: a dead note held over is printed on the staff only (11 of the 89), and one reader lost a sharp in the last chord, which the tab corrected.
- **Tab without rhythm.** From distances alone, bars entirely right: 69 to 84% with eighths and longer notes, about half with sixteenths, a third to a half with triplets, 9 to 21% with rests. It is an estimate and is called so.
- **Libraries.** `pdfplumber` gives the same letters as PyMuPDF (11,865 of 11,865) in 0.11 s a page. `pypdfium2` and the drawings inside the PDF give the outline of every music symbol tried (90 of 90).

**Limits of the trial.** The piano kept apart is one song, and one of its pages was seen while the rules were written. Three of the songs kept apart repeat bars of the others; without them the result is the same. Two voices were made up from songs that have one. No sheet of MuseScore, Finale or Sibelius was read, and one of an unknown program. Group 1 of the tasks closes this gap first.

### What Guitar Pro 8 showed

Its exports of the invented pieces (five PDFs, 27 December 2026) were read when most rules were written. The first time, the signs that Guitar Pro takes from a font and the other programs draw, such as arrowheads, were not known. A sign of a font and a drawn one are now the same thing to the rules. What still differs from the pieces, by cause and number of bars:

| Cause | Staff and tab, of 117 | Staff, of 117 | Tab with stems, of 117 |
|---|---|---|---|
| The tempo is printed as 161 and is 160.5 | 4 | 4 | 4 |
| Bend: some of its turns | 2 | 0 | 2 |
| Whammy bar: some of its turns | 2 | 0 | 2 |
| Let ring, printed beat by beat | 1 | 0 | 1 |
| Two voices are divided otherwise | 2 | 2 | 2 |
| Two voices on one stem | 0 | 0 | 7 |
| Notes of bends and of the whammy bar, on the staff alone | 0 | 5, all marked | 0 |
| A hammer-on is missing | 0 | 1 | 0 |

Drums: a double bar line, an accent, and two voices divided otherwise, one bar each, of 25. Piano: nothing, of 18. No sheet of MuseScore, Finale or Sibelius was read: that needs a person with those programs.

## Goals / Non-Goals

**Goals:**
- Guitar, piano and drums as near to 100% of the bars as the sheet allows, and no wrong bar without a mark.
- One reader for every notation program, with distances only in staff spaces.
- A page model that a picture can fill too, for the change `read-sheet-images`.
- Nothing recomputed for songs made from a recording.

**Non-Goals:**
- A neural network, or a service on the internet.
- Reading the internal data of a program: only what is on the page counts.
- An editor for sheets. Corrections are made in the tab.

## Decisions

### A song has a recording or a sheet

`project.json` gets `"source": "sheet"`, `"sheet": "original.pdf"` and `"pages"`; without `source` a song is a recording, as all existing ones. The file is kept in `sheet/original.pdf`. `Project.mix` and `original` do not exist for a sheet, and code that needs them asks `project.has_sound` first.

`duration`, used everywhere, becomes known only after reading. `Project.duration` gives the recording's length, or that of the score once it is written; the list shows pages until then.

*Alternative:* a separate kind of project with its own list and pages. It would repeat the queue, versions, editor, export and accounts.

### Five steps, the last two with the names they have

```
 sheet/original.pdf
        |
     [pages]     letters, strokes and shapes of every page      no question
        |
     [staves]    staves, systems, tracks, bars, times, tempo --> question "tracks"
        |
     [notes]     lengths, pitches, strings, frets, drums, signs
        |
     [arrange]   score.json, report.json
        |
     [export]    song.gp, song.mid
```

`song.stages_of` returns these for a sheet. `arrange` and `export` keep their names, so that versions, review and downloads find their files. None of them uses the graphics card, so the queue starts them at once. The answer to the question is read by `arrange` only: changing a tuning or a kind does not read the pages again. Joining or splitting staves is applied there too, because `notes` works staff by staff.

### One page model, filled by a reader

`sheet/page.py` holds a page as flat and upright strokes, filled shapes, curves, letters with their place, and symbols with a name. `sheet/vector.py` fills it from a PDF. Everything after it sees only this model, and a second reader for pictures can be added without touching the rules.

White shapes drawn to hide lines are left out, and lines cut to make room for a number are joined again.

### Symbols named by shape

Equal outlines are grouped over the whole document, and each group is compared once with templates of single symbols: 604 in the trial, drawn from Bravura, Leland, Leipzig, Gootville and Petaluma. A group is named when its likeness is over 0.74 and the next best is at least 0.012 behind, or over 0.68 and 0.1; else it is unknown. A code of the SMuFL standard is never trusted alone, because older fonts use the same codes for other things.

The outline of a letter comes from the drawing inside the PDF (Type 3 fonts, as Chrome writes them) or from PDFium (TrueType and OpenType).

The templates are committed as one file with the name and licence of each font. The Open Font License lets them be passed on; fonts under other licences are not used. Task 2.3 checks each one, and leaves out a font whose licence does not allow it.

*Alternatives:* a small classifier trained on these symbols could be more tolerant, but gives an answer also for what it has never seen. Trusting the codes is simpler and fails on the main test case, which has outlines.

### The rules

`s` is the distance between two lines of a staff, `g` between two lines of a tab. These worked on both engravers; the numbers are where to start, not to be believed on a third.

**Staves, tracks and bars**

| What | Rule |
|---|---|
| Staff | Flat, thin lines at equal distances with common ends; under 0.3 s thick |
| Kind | Number of lines; with five, the letters T-A-B one over the other mean a tab |
| System | Staves joined by a stroke at their left |
| Bar line | From the first to the last line, at the same place in every staff, with no head on one side of it |
| Repeat, double and final bars | Strokes less than 0.85 s apart are one sign; over 0.25 s is thick. Two dots in line mean a repeat, "x5" its count |
| Not a bar | A stretch with only clef, key or time in it |
| Bar number | What most numbers of a system agree on |
| Time | Two figures of equal height, one over the other, right after a bar line |
| Ending | Flat line with a hook at its left and a number |
| Tempo; section | "= number"; bold text over the start of a bar |
| Same track | A tab joins the staff above it unless each has its own name; a brace joins two staves |
| Tracks with hidden staves | The shortest list of tracks that contains every system in order; more than one possible list is a doubt |

**Lengths**

| What | Rule |
|---|---|
| Stem | Upright stroke over 1.2 s that touches heads; its free end is the one farther from them |
| Value | Beams crossing the stem near its free end (0.25 to 0.95 s thick), else the flag, else the head |
| Dot | Up to 1.7 s to the right of the chord; over or under a head it is staccato |
| Tuplet | The notes under the bracket or the beam its number belongs to; without either, the run centred on the number that fills it |
| Tie | An arc between the same place of two chords one after the other; with another pitch it is a slur |
| Rest block | Its top on a line: whole. Its bottom on a line: half |
| Head's staff | The one its ledger lines lead to, when there are two or more of them |
| Two voices | Two chords in one column; stems up are the first voice. Of the ways to place rests, the one that fills both voices |
| Tab with stems | The same. A quarter and a half look alike there, so the length of the bar decides |

**Tab and signs**

| What | Rule |
|---|---|
| Number | Figures that touch and have one size; its middle within 0.3 g of a line. Under 0.9 of the usual size it is a grace note |
| Beat | Numbers of different strings with their middles less than 0.75 of a figure apart |
| In brackets | Held when an arc ends there or the staff ties that pitch, else a ghost note |
| Palm mute, let ring | From the beat of the label to the last one before the dashed line ends |
| Slide | A slanted line on a string: at both numbers, to the next; at one, in or out |
| Hammer-on, pull-off | An arc between two frets with no slide |
| Bend | Arrowhead, where its curve starts, the nearest size |
| Tuning | The name or letters printed; else pitch of the staff minus fret, for each string |

**Drums:** place on the staff and shape of the head, looked up in Guitar Pro's own table. A few pairs cannot be told apart on paper (very low and low floor tom, hand clap and snare); the commoner is taken.

**Adding up** only chooses between readings that look the same: half or quarter under a tab, half or quarter with an x, a triplet of rests without its 3. In every other case the bar is written as printed and marked.

### The question is about tracks, tempo and what was assumed

`proposal.json` of `staves` lists the tracks (name, kind, strings, tuning, capo, which staves), the tempo, and what was assumed and why. The page shows the first system that has all tracks, each in its colour, using the fields of the lineup page. When staves are hidden and the tracks are not certain, it shows the doubtful systems too.

Kinds: percussion clef is drums; four or five strings, or a name that says so, is bass; everything else is guitar unless its name says piano, voice or winds. The instrument matters little for now and is changed with one click.

### `score.json` grows by optional fields

| Field | Meaning |
|---|---|
| `times` | Time signature of each bar |
| `marks` | Repeat start, repeat end with its count, endings, double bar line, section, by bar |
| `tracks[].voices` | Second and later voices; `bars` stays the first one |
| `tracks[].lower` | The second staff of a piano, with its own `bars` and `voices` |
| `capo`, and on notes `dead`, `ghost`, `slide`, `bend`… | What the sheet shows |
| `tempos`, `bar_times` | As today; the times come from tempo and time signatures |

A field that is absent means what it means today, so a score from a recording stays the same, byte by byte, and its steps are not repeated. Lengths keep the unit of 12 for a quarter note, with fractions for 32nd notes and groups of five or seven.

The exporter uses Guitar Pro's whole table of drums for sheets, and keeps the nine of today for recordings. `compare` in `stages/export.py`, which reads the file back, checks every new field: a sign that Guitar Pro would lose stops the export instead of vanishing.

*Alternative:* a new format for sheets. Review, MIDI, versions and evaluation would each need two readers.

### Playing without a recording

`bar_times` come from tempo and time signature, and each track is played by the synthesizer that already plays the tab. The mixer shows no instruments. The synthesizer would play repeats, and the cursor counts bars once, so the repeats are taken away while the sound is made, as is done today with the tempo, and put back at once.

### The sheet above the tab

`staves` stores the place of every bar on its page. The studio asks for a system as a picture (`GET /api/songs/{name}/sheet/{page}?top=&bottom=&width=`), drawn by `pypdfium2` when asked. A person can then settle a doubt without opening the PDF.

`review.describe` has a second form for sheets: doubts from `report.json` instead of confidence, and no candidates, suggestions or techniques, which come from hearing.

### PDFs are not trusted

On the server a PDF comes from others, and a file of 2 KB can ask for any amount of memory, in more ways than can be looked for one by one: streams packed inside each other, widths for two billion letters, references that double at every step. So whatever opens a PDF (the import, the step `pages`, the picture of a line) runs in a process of its own, which is ended at 1 GB, when its time is over, or with the program that started it (`sheet/limits.py`). An honest sheet needs under 200 MB, whatever its length. There are also limits on pages, on the time for a page and for the sheet, and on shapes, letters and points of the whole sheet. Nothing in it is executed, and links and attachments are ignored.

### How the rules are kept good

- **In the repository:** about 20 short sheets of invented music with their content, in `tests/sheets/`: guitar, bass, piano, drums, two voices, tuplets, signs, repeats, time changes, drawn by alphaTab and Verovio. They run with `make test`.
- **From Guitar Pro 8 itself:** the same pieces, joined into long ones and exported by hand, are in `data/sheets/guitarpro/`, because their fonts may not be given away. The first time they were read, all 18 bars of the piano, 20 of 25 of the drums and notes and lengths of 114 of 117 of the guitar were right. What was wrong were signs that Guitar Pro takes from a font and the others draw, such as arrowheads.
- **On this computer:** `music-maker evaluate --sheets data/sheets` measures the private ones, songs kept apart separately, and compares with the figures saved there. A sample takes about a minute; `--all` reads every sheet.

The scripts of the trial stay in `data/sheets/tools/`, out of the repository. They are the reference while the package is written: each rule is moved with its figures, not copied, since they were written to measure and are hard to read.

### What a file cannot hold

One such place must not cost the whole song, so it is changed before the export and marked: a bend or a whammy bar with more turns than one is written with one, a slide or a hammer-on needs its second note in the same bar or at the start of the next (alphaTab drops it otherwise), an ending can be for the first eight times only, and a third dot becomes a short note tied on. Titles and names lose what XML cannot say. alphaTab leaves out the accidental of a note that the key has already; the export step writes it, as Guitar Pro does.

A first bar that all staves leave short is a pickup: its rests are written before the notes, and it is marked.

### What the final reviews left

Four independent reviews looked at the rules and their figures, at songs, server and untrusted files, at the pages as a person uses them, and at the `.gp` files and recordings. Each finding was reproduced first, and each accepted one has a test. These are left:

- **Two voices on one stem of a tab** are not parted. The page does not say which number belongs to which voice; most such bars are marked, because their lengths do not add up.
- **Turns of a bend or a whammy bar that the page draws like a simpler one** are written as they are drawn.
- **A tempo printed rounded** is written rounded.
- **Bars that are wrong without a mark**: 59 of 64,381, and 17 of 15,350 in the songs kept apart. Most are drums whose cross could be two cymbals, and tabs of a bass with stems. Their lengths add up and no second notation disagrees, so nothing on the page shows it.

## Risks / Trade-offs

- [Another program draws differently: MuseScore, Finale, Guitar Pro's own signs] → Group 1 comes first and measures it. Unknown symbols are marked, never guessed.
- [A bar is wrong and nothing says so] → Lengths are checked by adding up, pitches by staff against tab. A track with only a staff has no second check for its pitches; the evaluation counts these cases apart.
- [A bend prints the pitch it reaches] → With a tab, the number gives the note. From the staff alone 25 pitches of 41,517 were wrong, and those looked at were of this kind.
- [Rules tuned on one owner's music: rock, mostly 4/4] → The invented sheets cover other keys, times, clefs and tuplets.
- [Tab without rhythm is mostly wrong with rests] → It is said before and after, and every bar is marked.
- [Two readings of the same PDF library over time] → `pdfplumber` and `pypdfium2` are pinned, and the tests compare what they give on the invented sheets.
- [Reading everything at once takes memory] → Page by page: a page of the trial took 0.1 to 1 second and little memory.

## Migration Plan

Nothing to migrate. Songs without `source` are recordings. An older version of the program does not know songs made from sheets and would fail to list them, so going back means removing them first; the README says so.
