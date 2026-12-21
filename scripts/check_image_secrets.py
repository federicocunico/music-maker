"""Check that nothing private enters the container image.

    uv run python scripts/check_image_secrets.py

Puts a fake token, model and song in the project folder, builds the image, and
looks for them in its files and in its history. The planted files are removed
at the end.
"""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
IMAGE = "music-maker:secret-check"
# Where a token, a model or a song could really lie, from the obvious places to the easy to forget.
PLACES = (
    ".env",
    "token",
    "models/huggingface/token",
    "models/planted.safetensors",
    "data/planted.mp3",
    "workspace/planted/audio/original.mp3",
    "web/.env.local",
    "web/public/.env",
    "src/music_maker/.env",
    "exporter/.npmrc",
)


def docker(*arguments: str) -> str:
    result = subprocess.run(
        ["docker", *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=REPO
    )
    if result.returncode:
        raise SystemExit(f"docker {arguments[0]} failed:\n{result.stderr[-2000:]}")
    return result.stdout + result.stderr


def main() -> int:
    marker = f"hf_planted{uuid.uuid4().hex}"
    planted: list[Path] = []
    folders: list[Path] = []
    try:
        for place in PLACES:
            file = REPO / place
            if file.exists():
                print(f"{place} exists already and is left alone.")
                continue
            missing = [p for p in file.parents if not p.exists()]
            file.parent.mkdir(parents=True, exist_ok=True)
            folders += missing
            file.write_text(marker, encoding="utf-8")
            planted.append(file)
        docker("build", "--target", "runtime", "-t", IMAGE, ".")
        # grep ends with 1 when it finds nothing; the count is what matters here.
        search = f"grep -rlF {marker} /app /opt /home /models /tmp /etc 2>/dev/null; true"
        found = docker("run", "--rm", "--user", "root", "--entrypoint", "sh", IMAGE, "-c", search).split()
        history = docker("history", "--no-trunc", IMAGE)
    finally:
        for file in planted:
            file.unlink(missing_ok=True)
        for folder in sorted(set(folders), key=lambda f: -len(f.parts)):
            folder.rmdir()
        subprocess.run(["docker", "image", "rm", IMAGE], capture_output=True)
    if marker in history:
        found.append("the image history")
    print(f"{len(planted)} files planted.")
    print("Found in: " + ", ".join(found) if found else "None of them is in the image or in its history.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
