"""Songs from YouTube links: the audio of one video, imported like a dropped file."""

from __future__ import annotations

import contextlib
import re
import threading
import uuid
from collections.abc import Callable
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlsplit

from .project import ImportFailed, Project, import_song
from .storage import remove_tree, write_json

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
MAX_SECONDS = 20 * 60
# Characters and names that Windows or Linux do not allow in a file name.
UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
# The files yt-dlp opens during the download of this thread, see _note_open_files.
_OPENED: ContextVar[list | None] = ContextVar("opened", default=None)
_NOTING = threading.Lock()


def is_link(text: str) -> bool:
    return text.lower().startswith(("http://", "https://"))


def import_link(url: str, workspace: Path, progress: Callable[[float], None] = lambda f: None) -> Project:
    """Download the audio of a video and import it, named after the video. Progress goes from 0 to 1."""
    _check_link(url)
    workspace = Path(workspace)
    tmp = workspace / f".download-{uuid.uuid4().hex}"
    try:
        try:
            tmp.mkdir(parents=True)
            title, audio = _download(url, tmp, progress)
            name = _safe_name(title)
            audio = audio.rename(tmp / f"{name}.m4a")
            try:
                project = import_song(audio, workspace)
                # Where it came from, to be shown with the song. Also for a song added earlier as a file.
                write_json(project.root / "project.json", {**project.info, "url": url})
                return project
            except ImportFailed as e:  # its message names the temporary file, which is about to be deleted
                raise ImportFailed(f'The audio of "{name}" ({url}) cannot be used: {e.reason}') from None
        finally:
            remove_tree(tmp)
    except OSError as e:
        raise _not_saved(e.strerror or e) from None


def _not_saved(reason: object) -> ImportFailed:
    return ImportFailed(f"Could not save the audio: {reason}")


def _check_link(url: str) -> None:
    try:
        parts = urlsplit(url)
        allowed = parts.scheme in ("http", "https") and parts.hostname in HOSTS
    except ValueError:
        allowed = False
    if not allowed:
        raise ImportFailed(f"Not a YouTube link: {url}")


class _Silent:
    """Keeps yt-dlp quiet; its errors reach the user through ImportFailed."""

    def debug(self, message: str) -> None:
        pass

    info = warning = error = debug


def _download(url: str, folder: Path, progress: Callable[[float], None]) -> tuple[str, Path]:
    """The title of the video and its audio, saved in the folder."""
    import yt_dlp  # slow to import, and only needed here

    done = 0.0

    def hook(status: dict) -> None:
        nonlocal done
        total = status.get("total_bytes") or status.get("total_bytes_estimate")
        if status["status"] == "finished":
            progress(1.0)
        elif status["status"] == "downloading":
            if total:
                done = min(status.get("downloaded_bytes", 0) / total, 1.0)
            progress(done)  # also without a size: raising in here is how a download is stopped

    options = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",  # "best" has video too
        "noplaylist": True,
        "allowed_extractors": ["youtube.*"],  # never fetch from another site
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _Silent(),
        "js_runtimes": {"node": {}, "deno": {}},
        "outtmpl": str(folder).replace("%", "%%") + "/audio.%(ext)s",
        "progress_hooks": [hook],
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}],
    }
    _note_open_files(yt_dlp)
    opened: list = []
    noting = _OPENED.set(opened)
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = _look_up(downloader, url)
            _check_video(info)
            downloader.process_ie_result(info, download=True)
    except yt_dlp.utils.YoutubeDLError as e:
        reason = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).removeprefix("ERROR: ")
        if isinstance(e, yt_dlp.utils.UnavailableVideoError):  # how yt-dlp reports a failed write
            raise _not_saved(reason) from None
        raise ImportFailed(f"YouTube did not give this video: {reason}") from None
    finally:
        _OPENED.reset(noting)
        # Stopped by a raise in a progress hook, a download in fragments leaves its file open until
        # the raise is forgotten, and Windows cannot delete an open file.
        for stream in opened:
            with contextlib.suppress(OSError):  # the file is about to be deleted
                stream.close()
    audio = folder / "audio.m4a"
    if not audio.is_file():
        raise ImportFailed("YouTube did not give this video: no audio was downloaded")
    return info.get("title") or "", audio


def _note_open_files(yt_dlp) -> None:
    """Have every downloader of yt-dlp note the files it opens, once for the whole program."""
    downloader = yt_dlp.downloader.common.FileDownloader
    with _NOTING:
        if getattr(downloader.sanitize_open, "notes_files", False):
            return
        sanitize_open = downloader.sanitize_open

        def noting(self, filename, open_mode):
            stream, name = sanitize_open(self, filename, open_mode)
            opened = _OPENED.get()
            if opened is not None and filename != "-":  # "-" is the standard output
                opened.append(stream)
            return stream, name

        noting.notes_files = True
        downloader.sanitize_open = noting


def _look_up(downloader, url: str) -> dict:
    """What the link leads to, without choosing formats: a live stream may offer none that fit."""
    info = downloader.extract_info(url, download=False, process=False)
    for _ in range(5):  # youtu.be and playlist addresses lead on to the video
        if info.get("_type") not in ("url", "url_transparent"):
            break
        info = downloader.extract_info(info["url"], download=False, process=False, ie_key=info.get("ie_key"))
    return info


def _check_video(info: dict) -> None:
    """Refuse what must not be downloaded."""
    if info.get("_type", "video") != "video":
        raise ImportFailed("This link is a playlist or a channel. Paste the link of one video.")
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
        raise ImportFailed("Live streams cannot be used. Paste the link of a finished video.")
    duration = info.get("duration")
    if duration is None:
        raise ImportFailed("YouTube did not say how long this video is, so it cannot be used.")
    if duration > MAX_SECONDS:
        raise ImportFailed(
            f"This video is longer than {MAX_SECONDS // 60} minutes, the most that can be used."
        )


def _safe_name(title: str) -> str:
    """The title as a file name: at most 100 characters, and 240 bytes."""
    name = UNSAFE.sub("_", title)[:100].encode("utf-8", "ignore")[:240].decode("utf-8", "ignore")
    name = name.strip(" .")
    if not name:
        return "YouTube song"
    return f"YouTube {name}" if RESERVED.fullmatch(name) else name
