# Tasks

## 1. Songs from links

- [x] 1.1 Add `yt-dlp` and `youtube.py` with its limits and failures; `tests/test_youtube.py` passes without network
- [x] 1.2 Accept a link in `music-maker run`; covered by `tests/test_youtube.py`
- [x] 1.3 Add `POST /api/links` and the link field; studio and web tests pass
- [x] 1.4 Stop a download when the studio closes, and stay on the page the user went to; their tests pass
- [x] 1.5 Let one recording be added twice at once and skip leftover folders; project tests pass
- [x] 1.6 Describe links, limits, terms and updating in the README
- [x] 1.7 Download one real video and import it

## 2. Separation progress

- [x] 2.1 Count the separation chunks in `chunks.py` and report them; `tests/test_chunks.py` passes
- [x] 2.2 Check on the real model that the percentage rises during a part
