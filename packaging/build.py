"""Collect the Windows program folder in build/client, ready for the installer.

    uv run python packaging/build.py              the folder only
    uv run python packaging/build.py --installer  also installer/Music-Maker-Setup-<version>.exe

Contains only what may be given to others: see components.json. Python, the
packages, ffmpeg and the models are downloaded on the user's computer.
The build stops when a file belongs to no listed component.
"""

from __future__ import annotations

import fnmatch
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "build" / "client"
DOWNLOADS = REPO / "build" / "downloads"

UV = (
    "https://github.com/astral-sh/uv/releases/download/0.10.2/uv-x86_64-pc-windows-msvc.zip",
    "493ebbe0e06128d6ee4905e1ed5e2a433fb0f7cfc08b0eaca9fab4ca76778ae1",
)
UV_LICENCE = (
    "https://raw.githubusercontent.com/astral-sh/uv/0.10.2/LICENSE-MIT",
    "860e3d7a86b84e6a7012c7a635fc64df475cebc6cce34dfeb73a5982ec58176c",
)
NODE = (
    "https://nodejs.org/dist/v22.23.5/node-v22.23.5-win-x64.zip",
    "4a191082e9706866830379d577d2cc8a50c776fcd9436a8d061b063ed0d9a0e3",
)
# Never in the folder, whatever components.json says.
FORBIDDEN = (
    "*.safetensors", "*.ckpt", "*.pth", "*.pt", "*.onnx", "*ffmpeg*", "*ffprobe*", "*torch*",
    "*.mp3", "*.wav", "*.gp", "*.env*", "*token",
)  # fmt: skip


class BuildError(Exception):
    pass


def fetch(url: str, sha256: str) -> bytes:
    file = DOWNLOADS / url.rsplit("/", 1)[1]
    if not file.exists():
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url) as answer:
            file.write_bytes(answer.read())
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        file.unlink()
        raise BuildError(f"{url} does not have the expected checksum.")
    return data


def from_zip(data: bytes, name: str) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(name)


def write(place: str, data: bytes) -> None:
    file = OUT / place
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)


def copy(source: str, place: str) -> None:
    write(place, (REPO / source).read_bytes())


def collect() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    # Only files known to git: nothing left behind by a run can get in.
    known = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "src"],
        cwd=REPO, capture_output=True, text=True, check=True,
    )  # fmt: skip
    for name in filter(None, known.stdout.split("\0")):
        copy(name, f"app/{name}")
    for name in (
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        "README.md",
        "LICENSE",
        "web/THIRD_PARTY.md",
    ):
        copy(name, f"app/{name}")
    for name in ("export.mjs", "package.json"):
        copy(f"exporter/{name}", f"app/exporter/{name}")
    alphatab = "exporter/node_modules/@coderline/alphatab"
    for name in ("LICENSE", "package.json", "dist/alphaTab.mjs", "dist/alphaTab.core.mjs"):
        copy(f"{alphatab}/{name}", f"app/{alphatab}/{name}")
    for file in (REPO / "web" / "dist").rglob("*"):
        if file.is_file():
            copy(file.relative_to(REPO).as_posix(), f"app/{file.relative_to(REPO).as_posix()}")

    write("tools/uv.exe", from_zip(fetch(*UV), "uv.exe"))
    write("licences/uv.txt", fetch(*UV_LICENCE))
    node = fetch(*NODE)
    folder = NODE[0].rsplit("/", 1)[1].removesuffix(".zip")
    write("tools/node.exe", from_zip(node, f"{folder}/node.exe"))
    write("licences/node.txt", from_zip(node, f"{folder}/LICENSE"))
    copy("web/node_modules/vue/LICENSE", "licences/vue.txt")
    copy("web/node_modules/@fontsource/ibm-plex-sans/LICENSE", "licences/ibm-plex.txt")
    copy("packaging/components.json", "components.json")
    # Windows PowerShell reads scripts without a byte order mark in the old code page.
    write("launch.ps1", b"\xef\xbb\xbf" + (HERE / "launch.ps1").read_bytes().removeprefix(b"\xef\xbb\xbf"))
    version = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    write("version.txt", version.encode())


def check(folder: Path, components: dict) -> None:
    """Every file belongs to a component, and every component has its licence and notice."""
    files = [f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()]
    notices = {c["notice"] for c in components["included"] if "notice" in c}
    patterns = [p for c in components["included"] for p in c["files"]]
    problems = [f"{c['name']} has no licence" for c in components["included"] if not c.get("licence")]
    problems += [f"the notice {n} is missing" for n in sorted(notices) if n not in files]
    for file in sorted(files):
        name = file.rsplit("/", 1)[-1].lower()
        if any(fnmatch.fnmatch(name, p) for p in FORBIDDEN):
            problems.append(f"{file} must not be redistributed")
        elif file not in notices and not any(fnmatch.fnmatchcase(file, p) for p in patterns):
            problems.append(f"{file} belongs to no component in components.json")
    if problems:
        raise BuildError("\n".join(problems))


def compiler() -> str:
    """ISCC.exe of Inno Setup, which does not add itself to PATH."""
    if found := shutil.which("ISCC"):
        return found
    places = [os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles")]
    places.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"))
    found = [f for p in places if p for f in sorted(Path(p).glob("Inno Setup */ISCC.exe"))]
    if not found:
        raise BuildError("Inno Setup was not found. Install it with `winget install JRSoftware.InnoSetup`.")
    return str(found[-1])


def make_installer() -> Path:
    result = subprocess.run([compiler(), "/Q", str(HERE / "installer.iss")])
    if result.returncode:
        raise BuildError("Inno Setup could not make the installer.")
    return max((REPO / "installer").glob("Music-Maker-Setup-*.exe"), key=lambda f: f.stat().st_mtime)


def main() -> int:
    components = json.loads((HERE / "components.json").read_text(encoding="utf-8"))
    try:
        collect()
        check(OUT, components)
        installer = make_installer() if "--installer" in sys.argv[1:] else None
    except BuildError as e:
        print(e, file=sys.stderr)
        return 1
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    for part in components["included"]:
        print(f"{part['name']}: {part['licence']}")
    print(f"{OUT}: {size / 2**20:.0f} MB")
    if installer:
        print(f"{installer}: {installer.stat().st_size / 2**20:.0f} MB")
        print(f"SHA-256 {hashlib.sha256(installer.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
