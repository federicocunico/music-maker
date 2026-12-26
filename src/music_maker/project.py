"""A song project: one folder per song, holding the audio, results and decisions."""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import subprocess
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import Path

from .storage import move_new, read_json, remove_tree, sha256_file, write_json

# Characters and names that Windows or Linux do not allow in a file name.
UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
AUDIO_SUFFIXES = (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4")
# Of these only the sound is kept.
VIDEO_SUFFIXES = (".mp4",)
# ffmpeg goes by the content of a file, whatever its name. A playlist would make it open other
# files, or addresses, so only formats that hold their sound themselves are read.
READ_ONLY_SOUND = [
    "-format_whitelist",
    "mp3,wav,w64,flac,ogg,mov,aac,aiff,matroska",
    "-protocol_whitelist",
    "file",
]


class ImportFailed(Exception):
    """The file could not become a project. The message is shown to the user.

    ``reason`` says the same without naming paths, for a file the user did not choose.
    """

    def __init__(self, message: str, reason: str | None = None):
        super().__init__(message)
        self.reason = reason or message


class InUse(Exception):
    """Windows removes no file that is being read, for example sent to someone who listens to it."""

    status = 409

    def __init__(self, done: str = ""):
        why = "One of the recordings is being listened to or downloaded. Try again in a moment."
        super().__init__(f"{done} {why}".strip())


def discard(folder: Path) -> None:
    """Remove a folder, or nothing of it."""
    # Renamed first: names with a dot are not listed, so a removal cut short leaves no half a song.
    gone = folder.with_name(f".{folder.name}-{uuid.uuid4().hex[:8]}.deleted")
    try:
        move_new(folder, gone)
    except PermissionError:
        raise InUse from None
    with contextlib.suppress(PermissionError):  # what is left goes at the next start
        remove_tree(gone)


def file_name(sent: str) -> str:
    """The name of a file someone sent, as one this computer can write."""
    name = Path(UNSAFE.sub("_", Path(sent.replace("\\", "/")).name))
    stem = name.stem[:150].encode("utf-8", "ignore")[:200].decode("utf-8", "ignore")
    return ("_" if RESERVED.fullmatch(stem) or not stem.strip(". ") else "") + stem + name.suffix[:10]


@dataclass(frozen=True)
class Project:
    root: Path

    def delete(self) -> None:
        """Remove the song and everything made from it."""
        discard(self.root)

    def free(self) -> None:
        """Remove what the steps wrote, which can be made again."""
        if (self.root / "stages").exists():
            discard(self.root / "stages")

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def info(self) -> dict:
        return read_json(self.root / "project.json")

    @property
    def original(self) -> Path:
        return self.root / "audio" / self.info["audio"]

    @property
    def mix(self) -> Path:
        """The song decoded once to 44.1 kHz stereo, the input of every stage."""
        return self.root / "audio" / "mix.wav"

    def stage_dir(self, stage: str) -> Path:
        return self.root / "stages" / stage

    @property
    def decisions_file(self) -> Path:
        return self.root / "decisions.json"

    @property
    def exports(self) -> Path:
        return self.root / "exports"


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-").lower() or "song"


def _last_line(said: str, *paths: Path) -> str:
    """Why a program failed, from the last line it wrote, with file names in place of paths."""
    line = said.strip().splitlines()[-1]
    if coded := re.search(r"(?:return|error) code:? -\d+ \((.+)\)$|thread with error: (.+)$", line):
        return coded[1] or coded[2]  # ffmpeg's words for the error, after the names of its threads
    line = re.sub(r"^(\[[^\]]* @ [^\]]*\] *)+", "", line)
    for path in paths:
        line = line.removeprefix(f"{path}: ").replace(str(path), path.name)
    return line


def probe_duration(path: Path) -> float:
    """Duration in seconds, or ImportFailed with the reason."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        *READ_ONLY_SOUND,
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_type:format=duration",
        "-of",
        "json",
        str(path),
    ]
    result = _program(cmd, 120)
    data = json.loads(result.stdout or "{}") if result.returncode == 0 else {}
    if not data.get("streams"):
        said, reason = result.stderr.strip(), "no audio stream found"
        if said:
            reason = said.splitlines()[-1]
        raise ImportFailed(
            f"Cannot read {path} as audio: {reason}", _last_line(said, path) if said else reason
        )
    return float(data["format"].get("duration", 0))


def _program(cmd: list[str], seconds: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds
        )
    except subprocess.TimeoutExpired:
        raise ImportFailed(f"{cmd[0]} did not finish reading the recording.") from None


def _convert(source: Path, target: Path, how: list[str]) -> None:
    """The first sound of a recording, written as ``how`` tells ffmpeg."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", *READ_ONLY_SOUND, "-i", str(source)]
    result = _program([*cmd, "-map", "0:a:0", *how, str(target)], 1800)
    if result.returncode != 0 or not target.exists():
        said = result.stderr.strip()
        raise ImportFailed(
            f"Cannot decode {source}: {said or 'ffmpeg failed'}",
            _last_line(said, source, target) if said else "ffmpeg failed",
        )


def import_song(source: Path, workspace: Path, longest: float | None = None) -> Project:
    """Create a project for an audio file or a video, or return the one it already has.

    ``longest`` is the most seconds accepted. What a file says of its length may be wrong, so
    decoding stops there too.
    """
    source = Path(source)
    if not source.is_file():
        raise ImportFailed(f"File not found: {source}")
    if source.suffix.lower() not in AUDIO_SUFFIXES:
        raise ImportFailed(
            f"Unsupported file type {source.suffix or '(none)'}: {source}. Use {', '.join(sorted(AUDIO_SUFFIXES))}."
        )
    digest = sha256_file(source)
    slug = slugify(source.stem)
    root, made = _place(workspace, slug, digest)
    if made:
        return Project(root)

    too_long = f"is longer than {longest / 60:.0f} minutes" if longest else ""
    if longest and probe_duration(source) > longest:
        raise ImportFailed(f"{source} {too_long}", f"it {too_long}")
    if not longest:
        probe_duration(source)
    tmp = workspace / f".{slug}-{uuid.uuid4().hex[:8]}.tmp"  # its own, if the song is imported twice at once
    (tmp / "audio").mkdir(parents=True)
    try:
        if source.suffix.lower() in VIDEO_SUFFIXES:
            audio = "original.m4a"
            # Copied, not encoded again, so it may be of any kind an MP4 can hold: hence the format.
            sound = ["-c:a", "copy", "-map_chapters", "-1", "-f", "mp4"]
            _convert(source, tmp / "audio" / audio, sound)
        else:
            audio = f"original{source.suffix.lower()}"
            shutil.copyfile(source, tmp / "audio" / audio)
        mix = tmp / "audio" / "mix.wav"
        limit = [] if longest is None else ["-t", str(longest + 1)]
        _convert(source, mix, [*limit, "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le"])
        duration = probe_duration(mix)
        if duration < 1:
            short = "contains less than one second of audio"
            raise ImportFailed(f"{source} {short}", f"it {short}")
        if longest and duration > longest:
            raise ImportFailed(f"{source} {too_long}", f"it {too_long}")
        write_json(
            tmp / "project.json",
            {"title": source.stem, "audio": audio, "sha256": digest, "duration": duration},
        )
        while True:  # another import may have taken the place while this one was decoding
            root, made = _place(workspace, slug, digest)
            if made:
                remove_tree(tmp)
                break
            try:
                move_new(tmp, root)
                break
            except OSError:
                if not root.exists():
                    raise
    except BaseException:
        remove_tree(tmp)
        raise
    return Project(root)


def _place(workspace: Path, slug: str, digest: str) -> tuple[Path, bool]:
    """The folder of this recording and True, or a free one for it and False."""
    root, n = workspace / slug, 2
    while root.exists():
        if (root / "project.json").exists() and read_json(root / "project.json")["sha256"] == digest:
            return root, True
        root, n = workspace / f"{slug}-{n}", n + 1
    return root, False


def find_project(name_or_file: str, workspace: Path) -> Project:
    """Accept either an audio file or the name of an existing project."""
    root = workspace / name_or_file
    if re.fullmatch(r"[A-Za-z0-9-]+", name_or_file) and (root / "project.json").exists():
        return Project(root)
    return import_song(Path(name_or_file), workspace)


def remove_deleted(workspace: Path) -> None:
    """Finish removals that were cut short. What cannot be removed now is left for the next time."""
    found = [f for where in (".*.deleted", "*/.*.deleted") for f in Path(workspace).glob(where)]
    for folder in found:
        with contextlib.suppress(OSError):
            remove_tree(folder)


def list_projects(workspace: Path) -> list[Project]:
    if not workspace.exists():
        return []
    found = sorted(workspace.glob("*/project.json"))
    # A name starting with a dot is a song still being imported, or left by an import that was killed.
    return [Project(p.parent) for p in found if not p.parent.name.startswith(".")]
