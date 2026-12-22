# Songs from YouTube links

Paste a link instead of dropping a file. Studio and terminal.

## Design

- `yt-dlp[default]` (Python dependency) downloads the audio only, as M4A, using Node.js (or Deno) for YouTube's JavaScript checks.
- New module `src/music_maker/youtube.py` downloads into a temporary folder in the workspace, then calls `import_song`, the same import as a dropped file. The video title is the song name. Later stages do not change.
- Studio: a "Paste a YouTube link" field under the drop area, with the same accuracy and question choices, showing download progress.
- Terminal: `music-maker run "https://youtu.be/..."` (and `make run SONG=...`).

## Limits

- One video per link. A link to a video inside a playlist takes only that video; playlist-only links and live streams are refused.
- Only `http(s)` links to `youtube.com`, `www.`, `m.`, `music.youtube.com` and `youtu.be`.
- At most 20 minutes, checked before anything is downloaded.
- Private, removed, age-restricted or blocked videos give a plain message with the reason.

## Testing

Automatic tests replace the downloader, so they need no network. One real link is tried by hand.

## Notes

Downloading goes against YouTube's terms of service; the README says to use it only for music you have the rights to. YouTube changes often, so `yt-dlp` sometimes needs `uv lock --upgrade-package yt-dlp`.
