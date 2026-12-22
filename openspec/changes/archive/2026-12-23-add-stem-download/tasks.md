# Tasks

## 1. Server

- [x] 1.1 Add `POST /api/songs/{name}/downloads` making the zip or the mix and reporting progress, and the route that sends the file; `tests/test_studio.py` covers both kinds, unknown, missing and no instruments, a song not yet separated, progress rising to 1, clipping and the file names
- [x] 1.2 Delete temporary files after sending, on failure, on cancel and on closing; `tests/test_studio.py` checks each

## 2. Studio

- [x] 2.1 Add the "Download" button and its dialog with checkboxes and two radio cards, with the progress bar and error state; `ListenPage.test.ts` covers opening, both choices, nothing ticked, progress, closing while preparing and failure
- [x] 2.2 Describe the download in the README
- [x] 2.3 Download a mix and separate tracks of a real song and check that the files play and have the song's length
- [x] 2.4 Take screenshots of the button, the dialog and the progress bar on a test song for the PR description
