# Design

## Context

`add-gp-from-sheet` reads a PDF in two parts: `sheet/vector.py` fills a `Page` (level, upright and slanted strokes, blocks, curves, letters, signs with a name), and every rule after it sees only that page. A picture needs another first part and nothing else.

It was tried on pictures made from the private sheets, at 150 and 200 dots per inch, with the readers of the trial. Bars entirely right:

| Sheets | From strokes | Picture, 200 dpi |
|---|---|---|
| Drums, songs kept apart | 48 of 48 | 48 |
| Guitar, staff, kept apart | 158 of 159 | 155 |
| Guitar, staff and tab, kept apart | 425 of 427 | 419 |
| Guitar, tab alone, kept apart | 311 of 342 | 336 |
| Piano, songs seen before | 88 of 88 | 88 |
| Drums with two voices, kept apart | 692 of 710 | 659, 48 of the 51 wrong ones marked |
| Verovio, four fonts, kept apart | 340 of 344 | 326 |
| Verovio, Petaluma (imitates handwriting) | | 94 of 200 |

What remains wrong is mostly ties that are not found. At 150 dpi alphaTab's sheets lose little; Verovio's smaller print is too coarse. A page takes 2 to 4 seconds, and a sheet 3 to 25 seconds once, to choose the font. The pictures were clean renderings: no scan was tried, and none is promised.

A reader of text was tried on six of them: title, tempo, sections, tunings, "P.M.", "LetRing", "full" and "w/bar" came back right, in 1 to 2 seconds a page; spaces between words are sometimes lost, and a quarter note before "=136" becomes a stray letter.

## Goals / Non-Goals

**Goals**
- The same tab from a picture as from the strokes, or a mark where the pixels do not tell.
- One set of rules. No rule after the page knows which of the two filled it.
- The owner's kinds of sheet first: guitar with staff and tab, drums, piano.

**Non-Goals**
- Scans, photographs, straightening, removing noise.
- A learned model for notes.

## Decisions

### The pixels fill the same `Page`

The package `sheet/picture/` gives `read_picture(pixels, number, points) -> Page`. It works on darkness from 0 to 1 at the size the picture has: making it smaller lost thin strokes. Lengths are counted in staff spaces, so the resolution enters once. A margin of 24 pixels is put around every picture, so that a cutting without one is read like any other. In this order, each step taking its pixels away from the next:

1. **Staff lines**: rows of dark pixels with the same distance, found at a fraction of a pixel; then removed where nothing crosses them. They give the size of everything else. A staff that the edge of the picture cuts is painted over and said to be missing.
2. **Uprights and blocks**: bar lines, stems, beams.
3. **Signs**: single symbols drawn at the size of this page from their outlines and compared with the pixels, by how much of the ink they explain. Heads first, because stems tell where they are.
4. **Numbers of a tab**: what is left on its lines, compared with pictures of single digits.
5. **Curves and slanted strokes**: what is left, followed along its middle.
6. **Words**: what is left outside the staves.

Ink that nothing explains becomes an `Unknown`, as in a page with strokes, and so a doubt.

Where one sign hides a part of another, what can be seen decides and not the whole shape:

- the short lines that lead to a head are covered by heads that touch each other, and are found by their ends on both sides;
- a rest whose foot lies under a head of the other voice is compared with the rest that has one hook more;
- a flag whose end lies under its head is told by its hooks beside the stem;
- two beams whose space a line of the staff fills are parted at that line;
- heads of drums that have all of another one and a thin line more are compared with it on the whole ink.

*Alternative considered:* turning the picture into strokes with a tracing program and reading those. Thin signs melt with the lines at 150 dpi, and the second reading would inherit it.

### Which font

The outlines of the five open fonts are tried on the clefs, heads and rests of the first page that has enough of them, and the best is used for the sheet; signs it lacks come from the others. A page that fits no font clearly, such as a tab without any sign, chooses none and leaves it to the next. A later page with another kind of staff is looked at again. The outlines are kept once: `symbols.json` holds small pictures now, for comparing outlines, and the picture reader needs the outlines themselves. `scripts/draw_symbols.py` writes both files.

### Words come from a small reader of text

`rapidocr-onnxruntime` (Apache 2.0) holds a model that reads one line of text, 11 MB. Only that file is used, run with `onnxruntime`, which the project has; its other packages (OpenCV and more, which need libraries that a container lacks) are left out with an override in `pyproject.toml`. The lines of text are found by our own code, because staves and signs are already gone.

It runs on the processor and needs no connection. What it says is used only where a word can stand, and is compared with the words the rules know (tunings, playing signs). A tempo or a tuning that it is not sure of is reported in the question.

*Alternative considered:* pictures of single letters, as for digits. A tab uses few fonts, but titles and sections use any.

### Where pictures come from

- A page of a PDF that is only a picture gives its own pixels, not a new rendering, so nothing is lost. It is drawn so that each of its pixels falls on one of the page, also where it is turned or has a margin around it: a page of 841.92 points gave its picture of 1,754 pixels one more, and 97 of 100 pixels changed. When several pictures make up a page, the page is drawn at the resolution of the finest.
- A picture more than twice as high as it is wide is cut into pages between two systems.
- PNG and JPEG files become the pages of a PDF kept as `sheet/original.pdf` (written by `pypdfium2`), so that everything after the import knows one kind of file: pictures of the systems, versions, deletion.
- A page with strokes for the text and a picture for the music counts as a picture.
- Limits: a side of at most 20,000 pixels, 40 million in all, checked before unpacking, inside the process with a limit of memory that `add-gp-from-sheet` has.

### What is refused

Before the signs are looked for: no staff; fewer than 8 pixels between two lines; lines that rise more than one pixel over their length after rounding, or whose darkness changes along the way, as on a scan or a photograph. Between 8 and 11 pixels the sheet is read and the question says that it is small. A picture that is light on dark, or whose darkest ink is paler than two thirds of the way from black to its paper, is refused too.

A blurred picture is read, and the question says so: the steepest edges of an export take at least 0.85 of the way from paper to ink in one pixel, a picture made twice as large less than 0.6, and below 0.65 signs begin to be lost. As many edges are looked at as a share of the ink, so a nearly empty last page is judged like a full one. A thin stroke is told by how much ink it has, not by how many pixels it covers, so bar lines survive the blur.

## Risks / Trade-offs

- [Ties are missed] → They are looked for where the rules expect them: between two heads of the same height that nothing else explains; ink left there without a name is a doubt.
- [3 and 8, 5 and 6 on a small tab] → Two digits that explain the pixels nearly as well are both kept, and the staff decides.
- [JPEG blurs] → Measured with JPEG of quality 60, 75 and 90 in the tests.
- [Slower, and in Python] → The work is in `numpy` and `scipy`. A page was to stay under 5 seconds on this Mac and does not: a full one takes 6 to 10 seconds at 200 dpi and about 20 at 600. The import says how long the pages will take, and reading them apart from the server keeps it answering.
- [The model for words reads wrong] → It decides no note, and what changes the music is reported.
- [`Page` differs slightly between the two] → Tests read the same sheet both ways and compare the pages, not only the tabs.

## What was reached

On 27 December 2026, with every sheet drawn as a picture by a program. `docs/evaluation.md` has the tables.

| Bars entirely right | From strokes | Picture, 200 dpi |
|---|---|---|
| Invented sheets, with every rare sign | 604 of 608 | 580; as JPEG 583; at 150 dpi 515 |
| Private songs, a sample of 60 sheets | 3,395 of 3,398 | 3,314 |
| The same, songs kept apart | 1,260 of 1,260 | 1,230 |
| Main test case, 10 pages | 132 bars, nothing to check | 125 the same, the other 7 marked, in 78 seconds |

Of the wrong bars of the private songs 102 of 114 are marked, which is 89 of 100 and not the 95 that were asked for. The other 12 all concern a tie.

What remains:

- **Ties that run along a line.** Where the top of a bow lies on a line of the staff or of the tab, nothing tells the two apart for a good part of its length. It is worst in a tab alone, where the piano comes to 87 bars of 120.
- **Tabs with stems and rare signs.** Without a staff nothing says how large the signs are, and a page with little more than flags and a time does not tell. Taking the size from less was tried and gave no better result: 8 bars of 14 instead of 9 on the sheet that shows it.
- **Small prints.** At 150 dpi thin signs go lost. The bars are marked: 91 of the 93 wrong ones.
- **Signs that lie over each other.** A slide drawn across a figure can change it, and a "P.M." that runs into the name of a section is lost. The final reviews found both; the bars with a changed figure are marked.
- **Names of sections.** About one in five is not found or read with certainty.
- **Only these programs.** alphaTab and Verovio drew the songs. Finale, Sibelius and MuseScore were not at hand.
