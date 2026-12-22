# YouTube Links Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Make a tab from a YouTube link, in the studio and in the terminal.

**Architecture:** `youtube.py` downloads the audio with yt-dlp and hands the file to the existing `import_song`. The CLI `run` command and a new studio endpoint call it.

**Tech Stack:** Python 3.12, uv, yt-dlp, FastAPI, Typer, Vue 3 + TypeScript, pytest.

**Spec:** `docs/superpowers/specs/2026-12-22-youtube-links-design.md`

## Global Constraints

- Dependency is `yt-dlp[default]`, added with `uv add` so that `uv.lock` is updated.
- Only `http(s)` links whose host is `youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com` or `youtu.be`.
- Audio only, M4A. One video per link. No live streams. At most 20 minutes, checked before downloading.
- Failures raise `project.ImportFailed` with a plain message.
- Automatic tests never use the network.
- Follow the style of the code around: short docstrings, plain English messages, line length 110 (`uv run ruff check .`).
- Write for users and developers; commit messages end with `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`.
- Stay on branch `youtube-links`. Do not push.

---

### Task 1: Download module and terminal

**Files:**
- Create: `src/music_maker/youtube.py`, `tests/test_youtube.py`
- Modify: `pyproject.toml`, `uv.lock`, `src/music_maker/cli.py` (`open_song`/`run`, the `Song` help of `run`)

**Interfaces:**
- Consumes: `project.import_song(source: Path, workspace: Path) -> Project`, `project.ImportFailed`, `project.slugify`.
- Produces: `youtube.is_link(text: str) -> bool` (true for anything starting `http://` or `https://`); `youtube.import_link(url: str, workspace: Path, progress: Callable[[float], None] = lambda f: None) -> Project` (progress from 0 to 1; blocking).

- [ ] **Step 1:** `uv add 'yt-dlp[default]'`
- [ ] **Step 2:** Write `tests/test_youtube.py`. Replace `yt_dlp.YoutubeDL` with a stand-in (monkeypatch) that writes a real short M4A or WAV-content file with ffmpeg/`music_maker.audio.write_audio` to the path it is asked for. Cover: each allowed host is accepted; `https://example.com/watch?v=x`, `https://youtube.com.evil.com/x`, `ftp://youtu.be/x` and `file:///etc/passwd` are refused without creating a downloader; duration over 1200 s, `is_live`, and a playlist result are refused without downloading; a `yt_dlp.utils.DownloadError` becomes `ImportFailed`; success gives a project whose `info["title"]` is the video title (characters such as `/ : ?` replaced by `_`, very long titles cut to 100 characters, empty title becomes `YouTube song`); the temporary folder is gone after success and after failure; `progress` gets values in 0..1; `music-maker run <link>` imports through `import_link`.
- [ ] **Step 3:** Run `uv run pytest tests/test_youtube.py -q`; expect failures (no module).
- [ ] **Step 4:** Write `youtube.py`:

```python
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
MAX_SECONDS = 20 * 60
```

  - Check scheme and `urlsplit(url).hostname in HOSTS` first.
  - Options: `format="bestaudio[ext=m4a]/bestaudio"`, `noplaylist=True`, `quiet=True`, `no_warnings=True`, `noprogress=True`, `js_runtimes={"node": {}, "deno": {}}`, `outtmpl` inside the temporary folder, `progress_hooks`, and `postprocessors=[{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}]` (does nothing when the file is already M4A).
  - `extract_info(url, download=False)` first; refuse `_type == "playlist"`, `is_live` / `live_status` in (`is_live`, `is_upcoming`), and `duration` > `MAX_SECONDS`; then `process_ie_result(info, download=True)`.
  - Temporary folder: `workspace / f".download-{uuid.uuid4().hex}"`, removed with `storage.remove_tree` in `finally`.
  - Rename the downloaded file to `<safe title>.m4a` before `import_song`, so that the title becomes the song name.
  - `DownloadError` → `ImportFailed("YouTube did not give this video: <reason without the 'ERROR: ' prefix and colour codes>")`.
  - Import `yt_dlp` inside the function, so that starting the program stays fast.
- [ ] **Step 5:** In `cli.py`, `run` accepts a link: when `youtube.is_link(song)`, show a `Downloading` progress bar (rich, like the others) and call `import_link`; failures go through `fail()`. Other commands are unchanged. Update the argument help of `run` to say a link works.
- [ ] **Step 6:** `uv run pytest -q` and `uv run ruff check .` pass.
- [ ] **Step 7:** Try one real link without making a tab: `MUSIC_MAKER_WORKSPACE=$(mktemp -d) uv run python -c "from music_maker import youtube; from music_maker.config import workspace_dir; p = youtube.import_link('https://www.youtube.com/watch?v=jNQXAC9IVRw', workspace_dir(), print); print(p.info)"`. Fix what fails; report the output.
- [ ] **Step 8:** Commit.

### Task 2: Studio and documentation

**Files:**
- Modify: `src/music_maker/studio/app.py`, `web/src/api.ts`, `web/src/pages/SongsPage.vue`, `web/src/style.css` (only if needed), `README.md`, `tests/test_studio.py`

**Interfaces:**
- Consumes: `youtube.import_link(url, workspace, progress)` from Task 1.
- Produces: `POST /api/links`, body `{"url": str}`, answers `application/x-ndjson`: lines `{"fraction": 0.42}`, then one last line `{"song": <songs.summary>}` or `{"detail": "<message>"}`. `api.link(url: string, progress: (fraction: number) => void): Promise<Song>`.

- [ ] **Step 1:** Write tests in `tests/test_studio.py`: monkeypatch `youtube.import_link` with a stand-in that calls `progress(0.5)` and imports a generated WAV; assert the lines and that the song is listed; a stand-in raising `ImportFailed("nope")` gives last line `{"detail": "nope"}`; a request with `Origin: https://example.com` gets 403. Run them; expect 404.
- [ ] **Step 2:** Add the endpoint in the `# --- songs ---` section. Run `import_link` with `asyncio.to_thread`; pass progress to the stream with `loop.call_soon_threadsafe` into an `asyncio.Queue`. An unexpected exception must also end the stream with a `detail` line.
- [ ] **Step 3:** `api.link` reads the response body stream line by line and resolves on `song`, rejects on `detail`, on a non-200 status, or if the stream ends early. Same wording for a studio that is not running as `upload`.
- [ ] **Step 4:** `SongsPage.vue`: under the drop area a labelled input "Paste a YouTube link" (`type="url"`), matching the look of the page. The existing button that starts files also starts the link (enabled when there are files or a link); Enter in the field does the same. Progress text `Downloading, 42%` in the same place as upload progress. Then `api.run(song.id, mode, auto)` and go to the listen page, as for one file. Keep the link in the field if it fails.
- [ ] **Step 5:** README: in Quickstart step 4 and in "In the terminal" say that a YouTube link works, its limits (one video, 20 minutes), that downloading goes against YouTube's terms so use it only for music you have the rights to, and that `uv lock --upgrade-package yt-dlp && uv sync` helps when downloads stop working.
- [ ] **Step 6:** `uv run pytest -q`, `uv run ruff check .`, `npm test --prefix web`, `npm run build --prefix web` and `npm run e2e --prefix web` pass.
- [ ] **Step 7:** Commit.
