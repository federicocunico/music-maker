# Proposal

## Why

Some sheets reach the user as a PDF whose pages are pictures: a print to image, a page saved by a web site, a cutting of a longer sheet. The change `add-gp-from-sheet` refuses them. They are still clean, because a notation program drew them, so the same rules can read them once the strokes and signs are found in the pixels.

## What Changes

- **Pages that are pictures are read** in "GP from Sheet", with the same question, the same doubts and the same Guitar Pro file. A PDF may mix both kinds of page.
- **PNG and JPEG files** are accepted beside PDF, one or several together as the pages of one sheet: a cutting of a tab is often just that.
- **Two ways in, one set of rules.** A page with strokes and letters is read as now. A picture goes through a new step that finds staff lines, strokes, beams, curves, signs, numbers and words in the pixels, and gives the same page. Everything after it is the same code.
- **Words** outside the staves (title, tempo, sections, tuning, names, "P.M.", "full") are read by a small text reader that comes with the packages and runs on the processor. Notes, rests, signs and the numbers of a tab are never given to it.
- **Said when it is too small**: a picture whose staves have too few pixels is refused with the reason, or marked when it is on the edge.

Out of scope:

- photographs, scans of paper, handwriting, and fonts that imitate it. A page that is tilted, shaded or stained is refused, not guessed;
- improving a picture that is too small.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `sheet-import`: pages that are pictures, and picture files, are accepted; which of them are refused and why.
- `sheet-reading`: what is read from a picture, and how sure it is.
- `time-estimates`: a page that is a picture takes longer than one with strokes.

## Impact

- New modules in `src/music_maker/sheet/`, with outlines of single symbols and pictures of single digits from fonts under open licences.
- `sheet/importing.py`, `sheet/paging.py`, `project.py`, `stages/sheet.py`, `timing.py`, `studio/app.py`, `web/src/pages/SongsPage.vue`.
- New package: `rapidocr-onnxruntime` (Apache 2.0), of which only the model that reads a line of text is used, 11 MB. `onnxruntime`, `scipy` and `pillow` are here already.
- This change is built on `add-gp-from-sheet` and is archived after it.
