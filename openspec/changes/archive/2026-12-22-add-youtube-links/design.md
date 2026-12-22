# Design

## Context

Songs enter through `import_song`, which takes an audio file. Separation reports only where its four models start. See proposal.md for motivation.

## Goals / Non-Goals

**Goals:** a link behaves like a dropped file from the import on; progress without changing any result.

**Non-Goals:** playlists, live streams, other sites, video, stopping a download from the page, progress inside other steps.

## Decisions

- **`yt-dlp` as a dependency.** A separately installed `yt-dlp` is one more setup step; converter sites are unreliable and would see the links.
- **Download to a temporary folder, then `import_song`.** Later stages need no change.
- **Check before downloading.** The video is looked up without choosing a format, so that a live stream is refused for what it is.
- **The studio answers with lines of JSON** (progress, then the song or the reason). The existing event stream is about songs that already exist.
- **Count the separation library's own progress bar.** `audio-separator` counts audio chunks with a hidden bar; splitting the audio ourselves would change the results.

## Risks / Trade-offs

- [YouTube changes often] → update `yt-dlp` in `uv.lock` (`uvx uv@0.10.2 lock --upgrade-package yt-dlp`; newer uv rewrites the whole file).
- [Closing the studio waits while a link is looked up or converted, or a download is stalled] → accepted; an active download stops at once.
- [A library update changes its progress bars] → the step still works and only shows less progress.
- [The four parts of separation take unequal time] → the percentage shows movement, not the time left.
