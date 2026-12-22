"""Songs from YouTube links: the audio of one video, imported like a dropped file."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from .project import ImportFailed, Project, import_song
from .storage import remove_tree

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
MAX_SECONDS = 20 * 60
# Characters and names that Windows or Linux do not allow in a file name.
UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)


def is_link(text: str) -> bool:
    return text.lower().startswith(("http://", "https://"))


def import_link(url: str, workspace: Path, progress: Callable[[float], None] = lambda f: None) -> Project:
    """Download the audio of a video and import it, named after the video. Progress goes from 0 to 1."""
    _check_link(url)
    tmp = Path(workspace) / f".download-{uuid.uuid4().hex}"
    try:
        tmp.mkdir(parents=True)
        title, audio = _download(url, tmp, progress)
        return import_song(audio.rename(tmp / f"{_safe_name(title)}.m4a"), Path(workspace))
    finally:
        remove_tree(tmp)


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

    def hook(status: dict) -> None:
        total = status.get("total_bytes") or status.get("total_bytes_estimate")
        if status["status"] == "finished":
            progress(1.0)
        elif status["status"] == "downloading" and total:
            progress(min(status.get("downloaded_bytes", 0) / total, 1.0))

    options = {
        "format": "bestaudio[ext=m4a]/bestaudio",
        "noplaylist": True,
        "extract_flat": "in_playlist",  # a playlist is refused without reading every video in it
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
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=False)
            _check_video(info)
            downloader.process_ie_result(info, download=True)
    except yt_dlp.utils.YoutubeDLError as e:
        reason = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).removeprefix("ERROR: ")
        raise ImportFailed(f"YouTube did not give this video: {reason}") from None
    audio = folder / "audio.m4a"
    if not audio.is_file():
        raise ImportFailed("YouTube did not give this video: no audio was downloaded")
    return info.get("title") or "", audio


def _check_video(info: dict) -> None:
    """Refuse what must not be downloaded."""
    if info.get("_type") == "playlist":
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
