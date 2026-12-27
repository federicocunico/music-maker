# Tasks

The rules after the page are those of `add-gp-from-sheet`. The trial (`data/sheets/tools/image.py`, `picture.py`) is where the steps come from.

## 1. What the pixels are compared with

- [x] 1.1 Let `scripts/draw_symbols.py` also write the outlines of the signs, and pictures of single digits from fonts under open licences. Verify that both files hold only single signs, name their fonts and licences, and that the files used today do not change
- [x] 1.2 Add `rapidocr-onnxruntime` with its other packages left out. Verify that `uv sync --locked` works, that OpenCV is not installed, that the other entries of `uv.lock` do not change, and that the licence is in the README and in `packaging/components.json` where it belongs

## 2. From pixels to a page

- [x] 2.1 Find staff lines, their size and what must be refused: no staff, too small, tilted, shaded. Verify with drawn pages for each, and with grey lines
- [ ] 2.2 Find uprights, blocks, heads, flags, rests, accidentals, clefs, figures and the other signs, choosing the font once for each sheet. Verify against the page read from the strokes of the same invented sheets at 150 and 200 dpi: every sign found, none invented, or a doubt
  - Open: at 200 dpi 580 of the 608 invented bars are right and 26 of the others marked. In the last two the length of a grace note is wrong without a mark. At 150 dpi 515 are right, 91 are marked and 2 are not.
- [ ] 2.3 Find the numbers of a tab, dead notes and brackets. Verify that every number of the invented sheets is right at 200 dpi, and right or marked at 150
  - Open: a number under a slide or in the angle brackets of a harmonic is still misread at 200 dpi. Those bars are marked.
- [ ] 2.4 Find curves and slanted strokes: ties, slurs, slides, bends, wedges, brackets of tuplets and endings. Verify that every tie of the invented sheets is found at 200 dpi
  - Open: 38 of the 41 ties of the invented sheets are found at 200 dpi.
- [ ] 2.5 Read the words outside the staves. Verify title, tempo, sections, tunings, names and the words of playing signs on the invented sheets, and that a word read without certainty is reported when it changes the music
  - Open: 21 of the 24 names of sections of the invented sheets are read at 200 dpi. Tempos and tunings all are, and the titles of the sheets that the tests compare.

## 3. A song from pictures

- [x] 3.1 Accept pages that are pictures in a PDF, in the import and in the step `pages`, with the limits. Verify a PDF of pictures, a mixed one, a page that cannot be read among others, a huge picture and a small file that unpacks to a huge one
- [x] 3.2 Accept PNG and JPEG files, one or several as pages, in the terminal, in the studio and on the server. Verify the order of names, two files of different size, a file that is no picture, and that dropping pictures on "GP from Sound" changes the way
- [x] 3.3 Estimate pages that are pictures by themselves. Verify that estimates of other sheets and of recordings do not change
- [x] 3.4 Say on the pages and in the README what pictures can be read, how large they must be, and what to do when they are not. Verify that no text still says that pictures cannot be read

## 4. How good it is

- [ ] 4.1 Add `--pictures DPI` to `evaluate --sheets`: the same sheets as pictures, with figures of their own. Verify that the figures of the trial are reached for guitar, bass, piano and drums at 200 dpi, songs kept apart separately, with JPEG too, and that at least 95 of 100 wrong bars carry a mark
  - Open: the command, its figures and the comparison with JPEG are there. Of the wrong bars 26 of 28 are marked on the invented sheets, but only 102 of 114 on the private songs. The other 12 concern a tie.
- [x] 4.2 Read the main test case as pictures at 200 dpi. Verify that it gives the tab it gives from its strokes, or that each bar that differs is marked
- [x] 4.3 Review by independent agents, as for `add-gp-from-sheet`. Verify that every accepted finding is corrected with a test
