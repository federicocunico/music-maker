# Design

## Context

Separation leaves one 16-bit WAV for each stem, about 48 MB each for a song of four and a half minutes. The Listen screen lists the audible ones.

## Goals / Non-Goals

**Goals:** files that play everywhere and line up when loaded together.

**Non-Goals:** choosing the format or volumes, hearing the mix first, the drum pieces, the original recording, a terminal command.

## Decisions

- **MP3 at 320 kbit/s.** It plays on phones, players and audio programs, at about 11 MB for each instrument. FLAC is lossless but about twice as large and less widely played; WAV is what is already on disk and too large to download comfortably.
- **The same instruments as the Listen screen.** What is heard is what is downloaded.
- **Made when asked, not kept.** The file is built in a temporary folder and deleted once sent, when the preparation is cancelled or fails, and when the studio closes.
- **The zip stores without compressing**, as MP3 does not shrink.
- **One button and one dialog** for both downloads: the same checkboxes, then a radio card for the mix or for separate tracks, neither selected beforehand so that the user decides. "Select all" and "Deselect all" sit above the checkboxes. The instrument rows stay as they are.
- **The mix is made on the server with ffmpeg**, adding the stems at their own volume and then lowering the sum only if its peak would clip. Mixing in the browser would need an MP3 encoder there.
- **Prepare, then fetch.** `POST /api/songs/{name}/downloads` with the stems and the kind answers with lines of JSON: `{"fraction": ...}`, then `{"file": ...}` or `{"detail": ...}`, as `/api/links` does. The page then fetches the file as an ordinary download. A single request could not report progress before the file exists.
- **The fraction comes from ffmpeg's `-progress`**, counted over all the files to make, so the bar also moves during a mix. The bar is the existing `ProgressBar.vue`.

## Risks / Trade-offs

- [Encoding takes some seconds, longer while a run uses the CPU] → the button says it is preparing.
- [MP3 adds a few milliseconds of silence at the start] → the same in every file, so they stay aligned with each other.
