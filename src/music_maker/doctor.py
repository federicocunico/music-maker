"""Check that this computer can run the pipeline, with a fix for each problem."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import EXPORTER, models_dir, workspace_dir
from .models import registry

MIN_NODE = 18
MIN_VRAM_GB = 11
MIN_DISK_GB = 20


@dataclass(frozen=True)
class Check:
    name: str
    state: str  # "ok", "warning" or "problem"
    detail: str
    fix: str = ""


def check_ffmpeg() -> Check:
    missing = [tool for tool in ("ffmpeg", "ffprobe") if not shutil.which(tool)]
    if missing:
        fix = "Install it with `winget install Gyan.FFmpeg` (Windows) or `sudo apt install ffmpeg` (Ubuntu), then open a new terminal."
        return Check("ffmpeg", "problem", f"{' and '.join(missing)} not found", fix)
    return Check("ffmpeg", "ok", "found")


def node_version() -> int | None:
    if not shutil.which("node"):
        return None
    found = re.match(r"v(\d+)", subprocess.run(["node", "--version"], capture_output=True, text=True).stdout)
    return int(found[1]) if found else None


def check_node() -> Check:
    version = node_version()
    if version is None or version < MIN_NODE:
        detail = "not found" if version is None else f"version {version} is too old"
        return Check(
            "Node.js",
            "problem",
            detail,
            f"Install Node.js {MIN_NODE} or newer from https://nodejs.org, then open a new terminal.",
        )
    if not (EXPORTER / "node_modules" / "@coderline" / "alphatab").exists():
        return Check(
            "Node.js",
            "problem",
            "the Guitar Pro exporter is not installed",
            "Run `npm ci --prefix exporter`.",
        )
    return Check("Node.js", "ok", f"version {version}")


def gpu() -> tuple[str, float] | None:
    """Name and memory in GB of the GPU that would be used."""
    import torch

    if not torch.cuda.is_available():
        return None
    properties = torch.cuda.get_device_properties(0)
    return properties.name, properties.total_memory / 2**30


def check_gpu() -> Check:
    found = gpu()
    if found is None:
        return Check(
            "GPU",
            "warning",
            "no CUDA GPU; transcription will take hours",
            "Use an NVIDIA GPU and install its current driver.",
        )
    name, memory = found
    if memory < MIN_VRAM_GB:
        return Check(
            "GPU",
            "warning",
            f"{name} has {memory:.0f} GB",
            "12 GB or more is recommended. If memory runs out, try `--mode fast`.",
        )
    return Check("GPU", "ok", f"{name}, {memory:.0f} GB")


def free_gb(path: Path) -> float:
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free / 2**30


def check_disk() -> Check:
    from huggingface_hub.constants import HF_HUB_CACHE

    places = {"models": models_dir(), "songs": workspace_dir()}
    if not registry.muscriptor_cached():
        places["Hugging Face cache"] = Path(HF_HUB_CACHE)
    low = [
        f"{free_gb(path):.0f} GB free for {name} ({path})"
        for name, path in places.items()
        if free_gb(path) < MIN_DISK_GB
    ]
    if low:
        fix = "Free some space, or move folders with MUSIC_MAKER_MODELS, MUSIC_MAKER_WORKSPACE and HF_HOME."
        return Check("Disk", "warning", "; ".join(low), fix)
    return Check("Disk", "ok", f"at least {MIN_DISK_GB} GB free where needed")


def check_muscriptor() -> Check:
    usable, reason = registry.muscriptor_access()
    if usable:
        return Check("MuScriptor", "ok", reason)
    fix = f"Accept the terms at {registry.MUSCRIPTOR_PAGE}, then run `uv run hf auth login`."
    return Check(
        "MuScriptor",
        "warning",
        f"{reason}; the fallback models will be used (guitar, bass, piano and drums only)",
        fix,
    )


def run_checks() -> list[Check]:
    return [check_ffmpeg(), check_node(), check_gpu(), check_disk(), check_muscriptor()]
