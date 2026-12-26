"""ffmpeg and ffprobe of one fixed release, in the project folder, for everyone who installs it.

The builds are under the GPL: they come from their authors and are not part of the repository. The
container and the installed Windows program bring their own (Dockerfile, packaging/launch.ps1).
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .config import REPO
from .storage import remove_tree, replace_dir, sha256_file

FOLDER = REPO / "tools" / "ffmpeg"
PROGRAMS = ("ffmpeg", "ffprobe")
MARK = "release.txt"  # written last: with it, the folder is complete


class NotFetched(Exception):
    """The message is shown to the user."""


@dataclass(frozen=True)
class Release:
    version: str
    megabytes: int
    files: dict[str, str]  # address of a zip -> SHA-256


MARTIN_RIEDL = "https://ffmpeg.martin-riedl.de/download"
RELEASES = {
    ("darwin", "arm64"): Release(
        "9.1",
        57,
        {
            f"{MARTIN_RIEDL}/macos/arm64/1795207104_9.1/ffmpeg.zip": "1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1",
            f"{MARTIN_RIEDL}/macos/arm64/1795207104_9.1/ffprobe.zip": "6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd",
        },
    ),
    ("linux", "x86_64"): Release(
        "9.1",
        67,
        {
            f"{MARTIN_RIEDL}/linux/amd64/1795205506_9.1/ffmpeg.zip": "707d4fa675932cc310e39e1506ac9224049786119689e345fed1c453a8a0896e",
            f"{MARTIN_RIEDL}/linux/amd64/1795205506_9.1/ffprobe.zip": "5e4c53c9c86d6371027efa83d62c2cea00e02ded0234d8cc952d06c9259e4b33",
        },
    ),
    # The same as in packaging/launch.ps1.
    ("win32", "AMD64"): Release(
        "8.0.1",
        106,
        {
            "https://github.com/GyanD/codexffmpeg/releases/download/8.0.1/ffmpeg-8.0.1-essentials_build.zip": "e2aaeaa0fdbc397d4794828086424d4aaa2102cef1fb6874f6ffd29c0b88b673",
        },
    ),
}


def release() -> Release | None:
    """The one for this computer."""
    return RELEASES.get((sys.platform, platform.machine()))


def names() -> list[str]:
    return [name + (".exe" if sys.platform == "win32" else "") for name in PROGRAMS]


def _identity(wanted: Release) -> str:
    return "\n".join([wanted.version, *wanted.files.values()])


def complete() -> bool:
    return (FOLDER / MARK).exists() and all((FOLDER / name).exists() for name in names())


def use() -> None:
    """Put the project's own before any other, for this program and those it starts."""
    before = os.environ.get("PATH", "")
    if complete() and str(FOLDER) not in before.split(os.pathsep):
        os.environ["PATH"] = str(FOLDER) + os.pathsep + before


def fetch(tell=lambda words: None) -> Path:
    """The folder with the expected release, downloaded if it is not there yet."""
    wanted = release()
    if wanted is None:
        raise NotFetched(f"There is no fixed release of ffmpeg for {sys.platform} on {platform.machine()}.")
    if complete() and (FOLDER / MARK).read_text(encoding="utf-8") == _identity(wanted):
        return FOLDER
    tell(f"Downloading ffmpeg {wanted.version}, {wanted.megabytes} MB...")
    new = FOLDER.with_name(f".ffmpeg-{uuid.uuid4().hex[:8]}.tmp")
    new.mkdir(parents=True)
    try:
        for address, expected in wanted.files.items():
            archive = new / "archive.zip"
            _download(address, archive)
            if sha256_file(archive) != expected:
                raise NotFetched("The ffmpeg that was downloaded is not the expected file. It was not used.")
            _unpack(archive, new)
            archive.unlink()
        if missing := [name for name in names() if not (new / name).exists()]:
            raise NotFetched(f"The release of ffmpeg has no {' and no '.join(missing)}. It was not used.")
        (new / MARK).write_text(_identity(wanted), encoding="utf-8")
        replace_dir(new, FOLDER)
    finally:
        remove_tree(new)
    use()
    return FOLDER


def _download(address: str, target: Path) -> None:
    """With curl, which Windows, macOS and most of Linux have: one of the authors refuses Python's own."""
    curl = shutil.which("curl")
    if curl is None:
        raise NotFetched("ffmpeg could not be downloaded: curl was not found.")
    command = [
        curl,
        "--fail",
        "--location",
        "--silent",
        "--show-error",
        "--retry",
        "2",
        "--output",
        str(target),
    ]
    result = subprocess.run([*command, address], capture_output=True, text=True, errors="replace")
    if result.returncode or not target.exists():
        said = (result.stderr.strip().splitlines() or ["no reason given"])[-1]
        raise NotFetched(f"ffmpeg could not be downloaded: {said}.")


def _unpack(archive: Path, folder: Path) -> None:
    """Only the expected names, wherever they are in the zip; nothing else is written."""
    try:
        with zipfile.ZipFile(archive) as z:
            for entry in z.infolist():
                name = Path(entry.filename).name
                if entry.is_dir() or name not in (*names(), "LICENSE") or (folder / name).exists():
                    continue
                with z.open(entry) as source, (folder / name).open("wb") as target:
                    shutil.copyfileobj(source, target, 1 << 20)
                (folder / name).chmod(0o755)
    except zipfile.BadZipFile as e:
        raise NotFetched("The ffmpeg that was downloaded cannot be unpacked. It was not used.") from e
