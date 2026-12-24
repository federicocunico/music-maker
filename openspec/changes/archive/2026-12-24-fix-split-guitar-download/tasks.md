# Tasks

## 1. Make the file with both guitar parts

- [x] 1.1 Add Lead guitar and Rhythm guitar to `studio/bundle.py` and read every file through `songs.audio_file`; verify with tests in `tests/test_bundle.py` that fail today: a zip of the two parts holds both, a mix of only the two sounds like both, and every name in `songs.STEMS` has a download name

## 2. Offer the guitar once

- [x] 2.1 Hide Guitar in `DownloadDialog.vue` when both parts are offered, and the single part when only one is; verify with tests in `web/src/pages/ListenPage.test.ts` for both cases and for a song without the split
- [x] 2.2 Say in the README that a split song's download offers Lead and Rhythm instead of Guitar; verify the sentence against the dialog

## 3. Define the instruments once

- [x] 3.1 Move the ids, kinds and names into `music_maker/stems.py`, used by `studio/songs.py` and `studio/bundle.py`, and refuse an unknown id in the download; verify with the Python tests
- [x] 3.2 Send `name` and `part_of` with each stem, use them on the pages instead of `STEM_NAMES` and literal ids, and share the split rule between the download window and the Tab page; verify with the web tests and the type check

- [x] 3.3 List on the Listen page the same instruments the download offers; verify with the web tests

## 4. Check the whole

- [x] 4.1 Run `ruff check`, the Python tests, the web tests and the web build, and download both parts of a split song in the studio; verify all pass and the zip holds the two parts

## Workflow follow-up

- Restart the studio so the new server code is used.
