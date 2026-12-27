# How accurate the tabs are

Every figure here was measured on recordings whose notes are known, never by
looking at a tab and judging it. Run the same commands to check them again.

## Notes

A note is right when its pitch is right and it starts within 50 ms of the real
one. *Any track* ignores which instrument it was given to, and counts a note that
several instruments play together once; in BabySlakh that is 37% of the notes.
F1 covers the pitched notes; drums have their own column. *Heard* uses the time
at which the models heard it, *written* the place in the tab.

| Songs | Written notes that are right | Real notes that are found | F1 |
| --- | --- | --- | --- |
| GuitarSet: 10 real recordings of one acoustic guitar | 74% | 79% | 0.77 |
| BabySlakh: 16 songs, any track | 73% | 63% | 0.68 |
| BabySlakh: 16 songs, on the right track | 51% | 35% | 0.42 |

About three written notes in four are right. In a full song about one real note in
three is missing. The gap between the last two rows comes from notes given to the
wrong instrument, and from unisons written in only one of their parts.
*Strings* and *other* are 0 in the tables below because the lineup never proposes
them: their notes end up in other parts.

### Modes and passes

`uv run music-maker evaluate --dataset babyslakh --compare quality,fast,...`,
21 December 2026, 0:20 to 1:20 of each song. The four songs used to choose the
first defaults are not included.

| Configuration | F1 heard | F1 heard, any track | F1 written | Octave errors | Time per minute |
| --- | --- | --- | --- | --- | --- |
| quality | 0.424 | 0.696 | 0.417 | 6.5% | 6.3 min |
| fast | 0.371 | 0.631 | 0.364 | 6.9% | 2.4 min |
| mix | 0.358 | 0.588 | 0.354 | 9.2% | 2.3 min |
| lineup | 0.371 | 0.631 | 0.364 | 6.9% | 2.4 min |
| shifted | 0.364 | 0.615 | 0.358 | 7.5% | 2.6 min |
| stems | 0.399 | 0.618 | 0.399 | 7.5% | 2.1 min |
| mix+lineup | 0.368 | 0.632 | 0.361 | 7.6% | 3.6 min |
| lineup+shifted | 0.385 | 0.654 | 0.377 | 6.5% | 3.9 min |
| lineup+stems | 0.417 | 0.661 | 0.408 | 6.6% | 3.4 min |
| mix+lineup+shifted | 0.400 | 0.680 | 0.392 | 6.7% | 5.2 min |
| lineup+shifted+stems | 0.426 | 0.692 | 0.418 | 6.5% | 5.0 min |

F1 of the written tab by track:

| Configuration | bass | drums | guitar | keys | other | strings | voice | winds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| quality | 0.684 | 0.697 | 0.505 | 0.321 | 0.000 | 0.000 | 0.398 | 0.124 |
| fast | 0.672 | 0.508 | 0.441 | 0.270 | 0.000 | 0.000 | 0.355 | 0.077 |
| mix | 0.598 | 0.507 | 0.431 | 0.300 | 0.000 | 0.000 | 0.000 | 0.077 |
| lineup | 0.672 | 0.508 | 0.441 | 0.270 | 0.000 | 0.000 | 0.355 | 0.077 |
| shifted | 0.633 | 0.505 | 0.441 | 0.267 | 0.000 | 0.000 | 0.266 | 0.100 |
| stems | 0.714 | 0.446 | 0.477 | 0.333 | 0.000 | 0.000 | 0.326 | 0.082 |
| mix+lineup | 0.675 | 0.669 | 0.462 | 0.256 | 0.000 | 0.000 | 0.000 | 0.068 |
| lineup+shifted | 0.676 | 0.680 | 0.481 | 0.262 | 0.000 | 0.000 | 0.316 | 0.085 |
| lineup+stems | 0.730 | 0.508 | 0.495 | 0.324 | 0.000 | 0.000 | 0.331 | 0.091 |
| mix+lineup+shifted | 0.682 | 0.697 | 0.488 | 0.275 | 0.000 | 0.000 | 0.316 | 0.112 |
| lineup+shifted+stems | 0.706 | 0.680 | 0.513 | 0.314 | 0.000 | 0.000 | 0.398 | 0.117 |

On GuitarSet `quality` gets 0.766 and `fast` 0.762: with one instrument alone, one
pass is enough. In full songs `quality` finds the most right notes. `fast` and
`lineup` are the same pass.

### Voting rule

| Configuration | F1 heard | F1 heard, any track | F1 written | Octave errors |
| --- | --- | --- | --- | --- |
| quality | 0.424 | 0.696 | 0.417 | 6.5% |
| quality:enough=1.5 | 0.424 | 0.696 | 0.417 | 6.5% |
| quality:enough=3 | 0.418 | 0.673 | 0.410 | 6.8% |
| quality:weight=0.5 | 0.424 | 0.696 | 0.417 | 6.5% |
| quality:weight=1 | 0.407 | 0.672 | 0.402 | 5.7% |
| quality:weight=1.5 | 0.403 | 0.667 | 0.398 | 5.6% |
| quality:drum_votes=1 | 0.424 | 0.696 | 0.417 | 6.5% |
| quality:drum_votes=3 | 0.424 | 0.696 | 0.417 | 6.5% |
| lineup+shifted+stems | 0.426 | 0.692 | 0.418 | 6.5% |
| lineup+shifted+stems:weight=1 | 0.416 | 0.684 | 0.409 | 5.9% |

F1 of the written tab by track:

| Configuration | bass | drums | guitar | keys | other | strings | voice | winds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| quality | 0.684 | 0.697 | 0.505 | 0.321 | 0.000 | 0.000 | 0.398 | 0.124 |
| quality:enough=1.5 | 0.684 | 0.697 | 0.505 | 0.321 | 0.000 | 0.000 | 0.398 | 0.124 |
| quality:enough=3 | 0.709 | 0.697 | 0.518 | 0.303 | 0.000 | 0.000 | 0.250 | 0.095 |
| quality:weight=0.5 | 0.684 | 0.697 | 0.505 | 0.321 | 0.000 | 0.000 | 0.398 | 0.124 |
| quality:weight=1 | 0.641 | 0.697 | 0.475 | 0.319 | 0.000 | 0.000 | 0.464 | 0.125 |
| quality:weight=1.5 | 0.638 | 0.697 | 0.470 | 0.316 | 0.000 | 0.000 | 0.474 | 0.130 |
| quality:drum_votes=1 | 0.684 | 0.674 | 0.505 | 0.321 | 0.000 | 0.000 | 0.398 | 0.124 |
| quality:drum_votes=3 | 0.684 | 0.675 | 0.505 | 0.321 | 0.000 | 0.000 | 0.398 | 0.124 |
| lineup+shifted+stems | 0.706 | 0.680 | 0.513 | 0.314 | 0.000 | 0.000 | 0.398 | 0.117 |
| lineup+shifted+stems:weight=1 | 0.668 | 0.680 | 0.487 | 0.321 | 0.000 | 0.000 | 0.461 | 0.121 |

The defaults stay: two votes, no weight for audio support, two drum votes.

- Three votes lower F1 and lose 15 points on the voice.
- Counting audio support as part of a vote lowers F1, and bass by 4 points.
- One or three drum votes lose 2 points on the drums.
- `lineup+shifted+stems`, without the pass over the mix, writes 0.418 instead of
  0.417. That is too small to mean anything, and it finds fewer right notes on
  any track (0.692 against 0.696), so all four passes stay. It takes 20% less time.

### Corrections to the reference

The first run of this comparison was wrong in three ways, all in how it measured
and not in the pipeline:

- songs faster than 120 beats per minute were read at 120, so 6 songs of 16 were
  left out because "audio and notes do not line up";
- most BabySlakh basses play the notes up to B flat 1 an octave above their MIDI,
  so right bass notes counted as wrong. The octave is now decided from the odd
  harmonics in the recording, never from the transcription. The recording is the
  separated bass, which the pipeline uses too;
- on any track, a unison written once counted as one note found and one lost.

With the first two corrected, F1 of the written bass went from 0.29 on ten songs to
0.68 on sixteen.

## Suggestions from repeated bars

A suggestion is right when the instrument really plays the suggested note, and
not the one it replaces. BabySlakh, 16 songs:

| The bar | Right |
| --- | --- |
| lacks a note that is written in another part | 11 of 17 |
| lacks a note that is nowhere in the tab | 35 of 230 |
| has a different note | 11 of 207 |

Repetition alone is weak evidence: when a bar differs, it is nearly always
because it was played differently. So the Check panel shows only the first kind,
which moves the note, and keeps the other two behind a button that says how
rarely they are right. Seventeen cases are few: the first row may change with
more songs. On GuitarSet the other two kinds were right 9 times of 39 and 1 of 31.

## Playing techniques

`uv run music-maker evaluate --techniques`

96 synthetic plucked-string phrases, each with one known technique (or none).
The thresholds were chosen on other phrases (seed 7); these are new ones (seed
2027). Precision says how many suggestions were right, recall how many of the
played techniques were found.

| Technique | Precision | Recall | Right | Wrong | Missed |
| --- | --- | --- | --- | --- | --- |
| bend | 0.91 | 0.83 | 10 | 1 | 2 |
| slide | 0.89 | 1.00 | 24 | 3 | 0 |
| hammer | 1.00 | 0.83 | 5 | 0 | 1 |
| pull | 1.00 | 0.83 | 5 | 0 | 1 |
| vibrato | 1.00 | 1.00 | 12 | 0 | 0 |
| palm mute | 1.00 | 1.00 | 48 | 0 | 0 |

Synthetic strings have no amplifier, no other instruments and no separation
noise: on real songs expect fewer techniques found and more wrong ones. That is
why they are suggestions in the Check panel, written only when accepted, and why
those below 30% confidence are not shown. On 6_Pacco, a song played mostly in
chords, 27 were suggested: 14 slides, 6 palm mutes, 5 hammer-ons, 1 pull-off and
1 vibrato. Whether they are right has not been checked by ear yet.

Known weak points, seen while choosing the thresholds:

- a half-tone bend and a hammer-on differ only in how fast the pitch moves; the
  rule is the time from 20% to 80% of the change;
- a fast slide over three or more frets can look like a hammer-on; frets on the
  way are looked for first;
- a muted note followed by another looks like legato; a note that dies within
  0.12 seconds is never part of a legato pair.

## Two guitars

`uv run music-maker evaluate --guitars`

Synthetic mixes where a rhythm guitar strums low chords and a lead guitar plays
a higher line. The true part of every note is known.

| Mix | Notes in the right part | Doubled notes found | Result |
| --- | --- | --- | --- |
| panned, left and right | 100% | - | divided |
| slightly panned | 100% | - | divided |
| centred, different sound and register | - | - | left to you |
| panned, then both play the same riff | 100% | 100% | divided |
| centred, same sound | - | - | left to you |

A division is proposed only when the guitars sit in different places between
left and right; even a slight panning is enough. Guitars in the middle are left
to you, with the notes in one part and the Parts screen to move, swap or merge
bars. A first version also used brightness and register, and it failed where it
mattered:

- on BabySlakh Track00012, two muted electric guitars in a mono mix, it divided
  the 209 notes it could check with 55% in the right part, which is chance,
  while saying it was sure;
- in chords the notes share harmonics, so brightness changes between chords and
  single notes: two identical synthetic guitars measured 0.28 apart, as much as
  two different sounds;
- one guitar playing low chords and a high line looks exactly like two guitars
  in different registers.

With the final rule, on real material:

| Song | Guitars | Result |
| --- | --- | --- |
| 6_Pacco (stereo) | one guitar, a second added to the lineup by hand | left to you: right, there is one |
| BabySlakh Track00005 (mono) | steel acoustic and overdriven | left to you |
| BabySlakh Track00012 (mono) | two muted electrics | left to you |
| Great British Summer (stereo) | an acoustic recorded twice, left and right, and an electric with another part in the middle | left to you |

The last one is a song of the album published as
[AlbumDB](https://zenodo.org/records/19683001) (Tom McKenzie, CC BY 4.0), whose
separate tracks tell which guitar plays each note. Two of those tracks, with
different parts, were also placed at chosen positions, without any separation:

| Acoustic and electric at | Result | Right if notes were simply cut by side |
| --- | --- | --- |
| -0.8 and +0.8 | left to you | 97% |
| -0.4 and +0.4 | left to you | 97% |
| -0.2 and +0.2 | left to you | 97% |
| both in the middle | left to you | - |

So on real playing the division gives up even where the position would be enough.
Two guitars that strum all the time pull each other's notes towards the middle,
and the whole song then counts as unclear. The rule was kept, because nothing
measured tells this case safely from one guitar with a wide sound: the two groups
of notes are 0.64 apart with the pair at -0.4 and +0.4, and 0.54 apart in 6_Pacco,
where dividing would split one guitar at random. In practice, expect to divide two
guitars by hand on the Parts screen.

### Giving notes to instruments

On the 16 BabySlakh songs, 81% of the right notes go to the right instrument,
counting only instruments that are in the lineup. Fifteen variants of the rule,
in these groups, were compared on 21 December 2026, and none was better:

| Rule | Right instrument |
| --- | --- |
| now | 80.5% |
| less weight to the instrument heard in the stem | 78.0-78.8% |
| less weight to the energy in each stem | 78.5-78.9% |
| notes struck together stay together | 79.8-80.1% |
| no trust in a stem that is silent while the instrument is heard | 78.7-79.3% |
| neighbours up to a wider interval | 79.5% |

Most of the errors are keyboards written as guitar. The rule can still split a
chord between two parts where the separation put a guitar in the "other" stem, as
in 6_Pacco, bars 42 to 64: look there for the questions of the Parts screen.

### Chords that a hand cannot hold

A chord that does not fit on the neck loses notes. In 6_Pacco, before and after
the change of 21 December 2026:

| | Before | After |
| --- | --- | --- |
| Guitar notes left out | 226 | 174 |
| of which not an octave of a note that stays | 152 | 38 |
| Chords above the 15th fret | 8 | 3 |

A hand may now reach five frets between the 5th and the 15th, only for chords that
cannot be played otherwise; octaves are left out before any other note; and a
repeated chord is judged with its neighbours. GuitarSet stays at 0.766 and
BabySlakh at 0.416 (it was 0.417).

## Lead and rhythm guitar

The optional split (experimental), tried on one real song of 4:31 with a guitar
solo over a rhythm guitar, on a 12-core Ryzen CPU:

- the split took 768 seconds, with other work running; 608 in an earlier run;
- the lead track carried the guitar for 50 seconds and the rhythm track for 262,
  so both parts were proposed (at least 10 seconds each);
- of 4419 guitar notes, 608 went to the lead, most of them from 2:00 to 2:30 and
  from 4:00 on, where the solos are. By ear the two tracks were judged very good.

How many of those notes are in the right part is not known: the song has no
reference. A song with one guitar and no solo, and a solo without rhythm, have
not been tried, so the threshold of 10 seconds is a first guess.

## Reading sheets

`uv run music-maker evaluate --sheets FOLDER` reads the PDFs of a folder whose content is
known, and compares every bar. `tests/sheets` is such a folder, with invented music:

- `--number 100` takes that many sheets from all over the folder, about a minute of work;
  `--all` takes every one;
- `--record` keeps the figures in the folder, as `sheet-figures.json`. From then on the command
  fails, and names what became worse, when a figure falls below them on the same sheets;
- `--report tables.md` writes the tables below. They name no sheet;
- `--pictures 200` draws every sheet as a picture of so many dots per inch first and reads that, and
  `--jpeg 75` also stores the picture as a JPEG of that quality. These figures are kept in a file of
  their own, such as `sheet-figures-200.json`.

Beside each `NAME.pdf` stands `NAME.content.json`, or `NAME.json` where there is none, with

| Field | Meaning |
| --- | --- |
| `piece` | the file that holds what is played: its path in the folder, without `.json`. It has the `tracks` of a `score.json`, as `src/music_maker/sheet/FORMATS.md` describes them. A rest that is not printed has `"hidden": true`. Its `times`, `keys`, `tempos` and `marks` are compared too, each when it is there; a tempo that is not known is `null` |
| `layout` | `both` for staff and tab, `staff`, `stems` for a tab with stems, or `tab` for a tab alone |
| `kept_apart` | `true` for a song that nobody looks at while writing the rules: it has tables of its own |
| `left_out` | the signs that this sheet does not print, such as `["palm", "bend"]`, and `"capo"` when it has one that it does not name |
| `plain_crosses` | `true` when every cymbal is printed with the same cross. Its place then says all there is: on the first ledger line it can only mean a crash, also where the tab had a splash |

A PDF without this file is passed over. Private sheets and their figures stay out of the
repository: `data/` and `sheet-figures*.json` are ignored by git.

A bar is right when every note has its place, length, tie and voice, and its string and fret,
its pitch or its drum. Rests and signs are counted by themselves. The lengths of a tab alone
are not on the page, so there only the order of the numbers counts. *Marked* bars carry a doubt
that the user sees; the others are the ones to worry about.

Two more tables say what the bars do not show: times, keys, tempo, repeats, endings and sections, and the
strings and capo. Whoever answers the question about the tracks is taken to know the tuning, so the bars are
read with the right one; the second table counts how often the program would have had it right alone, and how
often it was wrong without saying that it was assumed.

A full run on private sheets, on 27 December 2026: 886 PDFs of songs and exercises whose files are at hand.
**Every one of them was drawn by alphaTab or by Verovio.** The figures say how well the sheets of these two
programs are read, and nothing about those of Finale, Sibelius, MuseScore or any other. The rules are not
written from the songs kept apart.

| Track, sheet | Bars | Right | Wrong, marked | Wrong, not marked | Kept apart: bars | Right | Wrong, marked | Wrong, not marked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| guitar, staff and tab | 10,430 | 99.99% | 0 | 1 | 2,312 | 99.91% | 2 | 0 |
| guitar, staff | 9,510 | 99.93% | 7 | 0 | 2,438 | 99.79% | 3 | 2 |
| guitar, tab with stems | 5,296 | 99.74% | 11 | 3 | 1,274 | 99.69% | 2 | 2 |
| guitar, tab alone | 2,392 | 99.96% | 0 | 1 | 480 | 100.00% | 0 | 0 |
| bass, staff and tab | 2,664 | 100.00% | 0 | 0 | 674 | 100.00% | 0 | 0 |
| bass, staff | 3,401 | 100.00% | 0 | 0 | 714 | 99.86% | 0 | 1 |
| bass, tab with stems | 1,213 | 98.76% | 0 | 15 | 208 | 100.00% | 0 | 0 |
| bass, tab alone | 767 | 100.00% | 0 | 0 | 360 | 100.00% | 0 | 0 |
| piano, staff and tab | 900 | 99.11% | 8 | 0 | 120 | 100.00% | 0 | 0 |
| piano, staff | 2,248 | 100.00% | 0 | 0 | 432 | 98.84% | 1 | 4 |
| piano, tab with stems | 900 | 98.56% | 13 | 0 | 120 | 100.00% | 0 | 0 |
| piano, tab alone | 900 | 99.11% | 0 | 8 | 120 | 100.00% | 0 | 0 |
| drums, staff | 8,144 | 99.48% | 11 | 31 | 2,078 | 99.09% | 12 | 7 |
| other, staff and tab | 3,423 | 100.00% | 0 | 0 | 1,140 | 99.91% | 1 | 0 |
| other, staff | 5,779 | 99.97% | 2 | 0 | 1,380 | 99.78% | 2 | 1 |
| other, tab with stems | 3,685 | 99.89% | 4 | 0 | 840 | 99.76% | 2 | 0 |
| other, tab alone | 2,729 | 100.00% | 0 | 0 | 660 | 100.00% | 0 | 0 |
| all | 64,381 | 99.82% | 56 | 59 | 15,350 | 99.73% | 25 | 17 |

Of the bars that were right, 304 carry a doubt all the same, and 103 of those kept apart. *Other* is every
other instrument, such as a string or a wind. By element:

| | Right | Missed | Invented | Kept apart: right | Missed | Invented |
| --- | --- | --- | --- | --- | --- | --- |
| Notes | 499,138 | 204 | 159 | 150,222 | 62 | 37 |
| Rests | 36,453 | 11 | 183 | 11,390 | 6 | 39 |
| Tuplets | 19,568 | 143 | 49 | 11,863 | 85 | 0 |
| Ties | 7,567 | 38 | 36 | 2,943 | 20 | 7 |
| Pitches | 271,514 | 33 | 2 | 86,796 | 22 | 14 |
| Strings and frets | 262,619 | 115 | 108 | 76,920 | 28 | 16 |
| Drums | 105,378 | 28 | 12 | 30,816 | 26 | 18 |
| Signs | 12,376 | 36 | 42 | 2,957 | 4 | 21 |

What stands around the notes, where it is known: in how many bars the time, key and tempo were right, and
how many repeats, endings and sections, with those missed (-) and invented (+).

| | Times | Keys | Tempo | Repeats | Endings | Sections |
| --- | --- | --- | --- | --- | --- | --- |
| used for the rules | 40,724 | 20,424 | 12,675 | 2,800 | 836 | 4,889 -3 +3 |
| kept apart | 10,218 | 5,041 -9 | 2,952 | 592 | 218 | 1,185 -1 |

Of 855 tracks with strings, the program took the tuning of 811 right by itself, and said of the other 44 that it
was assumed; of 201 kept apart, 191 and 10. The capo is not in this count, because neither program prints it
on these sheets.

### Sheets of other looks

Guitar Pro 8 exported invented pieces as PDF, joined into long ones. The rules were first written without
them, and then corrected with them, so they are no test of an unknown program any more. So many bars differ
from what the pieces hold:

| Sheet | Bars | Not right | Of these without a doubt |
| --- | --- | --- | --- |
| guitar, staff and tab | 117 | 11 | 11 |
| guitar, staff | 117 | 12 | 7 |
| guitar, tab with stems | 117 | 18 | 11 |
| piano | 18 | 0 | 0 |
| drums | 25 | 3 | 3 |

Most of these are not on the page in that form: Guitar Pro prints a tempo of 160.5 as 161, let ring beat by
beat, and not every rest or second voice of a tab. Seven bars of the tab have two voices on one stem, which
the rules do not part; six of them are marked.

Verovio also drew random invented music in random looks: four fonts, several sizes and papers. Of 90 such
sheets, drawn after the last change of a rule and used for none, 1,050 bars of 1,064 were right, 12 wrong and
marked, and 2 wrong without a mark. The rules as they were a day before got 857 right and left 189 wrong without
a mark, most of them for a crash that they took for a splash.

### From pictures

The same sheets drawn as pictures, on 27 December 2026, and read without any stroke or letter of the PDF.
The invented sheets of `tests/sheets`, 608 bars:

| | Right | Wrong, marked | Wrong, not marked |
| --- | --- | --- | --- |
| from the strokes | 604 | 4 | 0 |
| 200 dots per inch | 580 | 26 | 2 |
| 200 dots per inch, JPEG of quality 75 | 583 | 25 | 0 |
| 150 dots per inch | 515 | 91 | 2 |

These sheets hold every sign there is, many of them rare. Sixty private sheets at 200 dots per inch, taken
from all over the folder, of which the strokes give 4,655 bars of 4,658:

| Track, sheet | Bars | Right | Wrong, marked | Wrong, not marked | Kept apart: bars | Right | Wrong, marked | Wrong, not marked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| guitar, staff and tab | 747 | 98.26% | 13 | 0 | 240 | 99.17% | 2 | 0 |
| guitar, staff | 433 | 99.08% | 4 | 0 | 300 | 97.00% | 7 | 2 |
| guitar, tab with stems | 120 | 100.00% | 0 | 0 | 120 | 90.83% | 11 | 0 |
| guitar, tab alone | 240 | 99.58% | 1 | 0 |  |  |  |  |
| bass, staff and tab | 60 | 86.67% | 8 | 0 |  |  |  |  |
| bass, staff | 212 | 100.00% | 0 | 0 | 60 | 95.00% | 0 | 3 |
| bass, tab with stems | 76 | 100.00% | 0 | 0 |  |  |  |  |
| bass, tab alone | 60 | 98.33% | 1 | 0 | 60 | 100.00% | 0 | 0 |
| piano, staff | 244 | 97.95% | 5 | 0 |  |  |  |  |
| piano, tab with stems | 120 | 100.00% | 0 | 0 |  |  |  |  |
| piano, tab alone | 120 | 72.50% | 29 | 4 |  |  |  |  |
| drums, staff | 393 | 96.18% | 15 | 0 | 180 | 98.33% | 3 | 0 |
| other, staff and tab | 94 | 100.00% | 0 | 0 | 120 | 100.00% | 0 | 0 |
| other, staff | 60 | 98.33% | 1 | 0 | 60 | 100.00% | 0 | 0 |
| other, tab with stems | 120 | 100.00% | 0 | 0 |  |  |  |  |
| other, tab alone | 299 | 99.00% | 1 | 2 | 120 | 98.33% | 1 | 1 |
| all | 3,398 | 97.53% | 78 | 6 | 1,260 | 97.62% | 24 | 6 |

- Of the 114 wrong bars of these songs 102 carry a mark. In each of the other 12 a tie is missing or invented.
- A tie is lost where its bow runs along a line for a good part of its length. This happens most in a tab
  alone: in each of the 33 wrong bars of the piano a tie is missing or invented.
- Of the names of sections 321 were found, 85 were not, and 21 texts came out that no section has.
- At 150 dots per inch thin signs go lost, above all in tabs with bends, harmonics and grace notes.
- A page takes 6 to 10 seconds on a Mac with an M2, and about 20 at 600 dots per inch.
- Every picture was drawn by a program. No scan and no photograph was tried.

## Expected times

Songs made through the server on 24 December 2026, on Windows with an RTX 3090, in
quality mode, one after the other, while other programs used about 4 GB of the card.
The second column is what the server says at the start when it has learned from the
songs above it; it was worked out afterwards from the measured steps.

| Song | Expected | Took | Off by |
| --- | --- | --- | --- |
| One minute of 6_Pacco, before anything was learned | 510 s | 421 s | +21% |
| 6_Pacco, 2:36 | 1091 s | 1186 s | -8% |
| The same minute | 447 s | 420 s | +6% |
| The same minute | 441 s | 420 s | +5% |

Four runs of one song say that learning works, not how often a time will be right: the *Admin* page counts that.
The first song after a pause reads the models from the disk again, about 45 seconds more
for the separation. On a whole song that is 4%; half a minute of music in fast mode took
146 s where 88 were expected, and the next one 71 where the first had taught 124.

### Two songs at once

A run held up to 10.4 GB of graphics memory, but only while the main model was loaded:
its file was read onto the card beside the model. Since 24 December 2026 it is read into
the computer's memory first. The notes are the same, all 562 of half a minute of music,
and the most a run holds is 5.2 GB, 6 with what the driver adds; transcribing takes 3.9.

So two fit beside other programs that use 3.5 GB of the 24. One minute of 6_Pacco in
quality mode, in the container (`make docker-server`), with the songs in a Windows folder:

| | Each took | Both ready after | Most graphics memory, other programs included | Most memory of the container |
| --- | --- | --- | --- | --- |
| One alone | 508 s (510 expected) | 1016 s, one after the other | 9.4 GB | 2.5 GB |
| Two at once | 738 s | 738 s | 14.9 GB | 4.9 GB |

Each is 1.45 times slower, and both are ready in 27% less time. The expected time of the
two was 1008 s, because the program started from a guess of twice as slow: now it starts
from 1.5, and then learns.

## Windows and the container

The same song (6_Pacco, 2:36) was processed on Windows and in the container on 21
December 2026, on the same RTX 3090, and compared with
`uv run python scripts/compare_workspaces.py`. Every step is identical: the
separated instruments, all 4,800 to 6,107 notes of each pass, the 5,449 notes of
the tab, and the Guitar Pro and MIDI files. BabySlakh was therefore not repeated
in the container.

This needed one change. PyTorch has a variant of attention only on Linux, and with
it the container heard about one note in eight differently. It is now switched off.

| | Time | Most memory, without file cache |
| --- | --- | --- |
| Container, songs in a Docker volume | 30.7 min | 3.9 GB |
| Container, songs in a Windows folder | 35.1 min | 4.3 GB |

The two times are single runs on a computer that was also doing other work, and
the second was made before that change, so they do not show what the folder costs.

One minute of the song, in quality mode, on 24 December 2026, alone on the card and
with the same 1,595 notes, does:

| | Time | |
| --- | --- | --- |
| Container, models and songs in Docker volumes on an SSD | 276 s | |
| Container, models as above, songs in a Windows folder on the SSD | 285 s | 3% longer |
| Container, models and songs in Windows folders on a mechanical disk | 508 s | 84% longer |

So the songs can stay in a folder, which the README keeps as it is, but the models want
a fast disk: each pass reads the 5.5 GB of the main model again. While Windows was
defragmenting the mechanical disk, reading them took minutes for each pass.

The installed Windows program, from an empty folder, gave the same as `make auto` in
every step for half a minute of the song, 788 notes in the tab.

### On the CPU

Without a graphics card everything runs on the processor. One minute of
`6_Pacco.mp3` (from 1:00 to 2:00) in the container without `compose.gpu.yaml`, on
an Intel Core i9-12900F (16 cores, 24 threads; PyTorch used 12), with 15.6 GB for
WSL2. Memory is the most the container used, without file cache. The simpler
models were downloaded without a Hugging Face account.

| Mode | Time for one minute of music | Most memory |
| --- | --- | --- |
| quality (default) | 113 min | 8.3 GB |
| fast | 35 min | 8.0 GB |
| simpler models (`--fallback`) | 12 min | 3.5 GB |

| Step | Seconds per second of music |
| --- | --- |
| Separating instruments | 11.3 to 12.7 |
| MuScriptor, the mix | 30.1 |
| MuScriptor, known instruments | 22.0 (fast) to 24.8 (quality) |
| MuScriptor, a second hearing | 22.5 |
| MuScriptor, the stems | 22.9 |
| Simpler models, one pass | 0.42 |
| Everything else together | under 0.3 |

Each mode was run once, and the computer was doing other work during parts of the
quality run, so the times are a guide within about 10%. The studio and
`music-maker run` use these numbers before a run on the CPU, then what each step
really took on that computer.

### On a Mac

`tutorial_files_chitarra_Learn_To_Fly_GUIT_2.mp4`, 4:06, on 26 December 2026, on a Mac with an M2 and
8 GB, macOS 26.5, PyTorch 2.16.0. Measured with `scripts/measure_mac.py`: memory is what the
system counts for the program, with what the graphics use of it. Other programs were open, and 2.6
to 3.1 GB of swap were in use before each run; it rose to at most 3.9 in these.

| Step | Large | Medium | Most memory |
| --- | --- | --- | --- |
| Separating instruments | 720 s | the same | 4.9 GB, 5.9 in another run |
| MuScriptor, the mix | 529 s | | 4.5 GB |
| MuScriptor, known instruments | 633 s | 142 s | 4.5 GB; medium 2.3 |
| MuScriptor, a second hearing | 615 s | | 4.5 GB |
| MuScriptor, the stems | 498 s | | 4.6 GB |
| Everything else together | about 35 s | | 3.3 GB |
| Whole song, fast | 23 min | 15 min | |
| Whole song, quality | 50 min | not run | |

The runs with large reused the separation of the first, so the two totals are sums. Of the separation,
the instruments take 27%, lead and backing vocals 55%, the drum pieces 14% and the winds 4%. The
second takes so long because its authors have it hear every moment four times.

Announced before the run, from these numbers: 114 s for another half a minute in fast mode with
medium, which took 102.

**The notes on Metal are those of the processor.** Medium, on half a minute of the song: 525 notes in
16 bits on Metal and 525 in 32 bits on the processor, all with the same pitch and instrument within
50 ms. Metal took 16 s and the processor 54. Large was not compared: in 32 bits it does not fit.

**Medium and large hear different things.** On the whole song, one pass over the known instruments: 4,889
notes and 5,614. Whatever the instrument, 69% of the notes of medium are also in large, and 60% of those of
large in medium. On the bass they agree on 86% and 82%. The true notes of this song are not known, so this
says how much they differ, not which is right.

**Separation in 16 bits.** On a Mac the two largest separation models run in 16 bits, which saves 1.9 GB each.
Compared with 32 bits on 20 seconds of the song, what changes is 57 to 74 dB below each stem; for the piano,
which does not play there, 40.

Each separation model alone, on 20 seconds of the song: no stem was empty where it should sound, and none had
invalid values.

| Model | Time | Most on the graphics |
| --- | --- | --- |
| Six instruments, 16 bits | 16.4 s | 1.5 GB |
| Lead and backing vocals, 16 bits | 9.7 s | 2.2 GB |
| Drum pieces, 32 bits | 12.3 s | 3.1 GB |
| Winds, 32 bits | 5.5 s | 3.3 GB |
| Lead and rhythm guitar, 32 bits | 16.4 s | 2.2 GB |

The last three were measured before the sums were kept out of the graphics' memory, and now take less.

**What was needed to fit.** The first run of the whole song stopped: the second separation model needed more
than the 5.3 GB the system lends. The first that finished held 6.2 GB, and its last
separation model 6.8 when measured alone, up to the highest moment. The sums of the whole song are now kept out of the graphics' memory, the two
models are in 16 bits, and macOS is told to take back at once what is freed.

**Five minutes.** The same song, repeated up to 5:00, was only separated, the step that takes the most memory: 879 s,
as announced, and 5.4 GB. The same work on 4:06 held 4.9 GB once and 5.9 another time, and why is not known, so a song of
five minutes may at times go a little over 6.

Not tried: Macs with other chips or more memory, songs longer than five minutes, and, after these changes, Windows
and Linux with an NVIDIA card, because no such computer was at hand. The tests that pass on the Mac
check that those choose the same devices, precision and models as before, and that the separation
writes the same files from the same stems.
