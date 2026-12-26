"""Check that this computer can run the pipeline, with a fix for each problem."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import ffmpeg
from .config import EXPORTER, in_client, in_container, models_dir, shown, workspace_dir
from .models import registry
from .welcome import SHORTCUT

MIN_NODE = 22
FETCH = "`make setup` or `uv run music-maker ffmpeg`"
MIN_VRAM_GB = 7.5  # a card of 8 GB reports a little less; a run takes 6
MIN_DISK_GB = 20
# Main memory for a run: the most one used (docs/evaluation.md: 4.3 GB with the GPU,
# 8.3 GB on the CPU), and about 3.5 GB for the system.
MIN_MEMORY_GB = {"cuda": 8, "mps": 8, "cpu": 12}
# The first NVIDIA driver for the CUDA 12 libraries that PyTorch brings.
MIN_DRIVER = 527 if os.name == "nt" else 525  # for CUDA 12


@dataclass(frozen=True)
class Check:
    name: str
    state: str  # "ok", "warning" or "problem"
    detail: str
    fix: str = ""


def check_ffmpeg() -> Check:
    missing = [tool for tool in ffmpeg.PROGRAMS if not shutil.which(tool)]
    if missing:
        by_hand = {"win32": "winget install Gyan.FFmpeg", "darwin": "brew install ffmpeg"}
        fix = (
            f"Run {FETCH}, which downloads it into the project folder. Or install it yourself with "
            f"`{by_hand.get(sys.platform, 'sudo apt install ffmpeg')}`, then open a new terminal."
        )
        return Check("ffmpeg", "problem", f"{' and '.join(missing)} not found", fix)
    found = Path(shutil.which("ffmpeg"))
    if ffmpeg.release() and found.parent == ffmpeg.FOLDER:
        return Check("ffmpeg", "ok", f"version {ffmpeg.release().version}, the project's own")
    return Check(
        "ffmpeg", "ok", "found" if in_container() or in_client() else f"that of this computer, {found}"
    )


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


def mac_gpu() -> tuple[str, float] | None:
    """The chip of a Mac whose graphics would be used, and the GB of its memory they may take."""
    if in_container() or registry.device() != "mps":
        return None
    chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout
    return chip.strip() or "Apple silicon", registry.lent_memory() / 2**30


def nvidia_card() -> tuple[str, str] | None:
    """Name and driver of the first NVIDIA card, whether or not PyTorch can use it."""
    tool = shutil.which("nvidia-smi")
    if not tool:
        return None
    query = [tool, "--query-gpu=name,driver_version", "--format=csv,noheader"]
    answer = subprocess.run(query, capture_output=True, text=True)
    first = answer.stdout.strip().splitlines()[:1] if answer.returncode == 0 else []
    name, _, driver = first[0].rpartition(", ") if first else ("", "", "")
    return (name, driver) if name else None


def gpu_works() -> str | None:
    """None when the card can calculate, else the reason it cannot."""
    import torch

    try:
        torch.ones(8, device="cuda").sum().item()
    except Exception as e:  # PyTorch has no common class for these
        return str(e).strip().splitlines()[0]
    return None


def unusable(card: tuple[str, str]) -> Check:
    import torch

    name, driver = card
    if torch.version.cuda is None:
        why, fix = "this PyTorch is made for the CPU only", "Run `uv sync` to install the right one."
    elif driver.split(".")[0].isdigit() and int(driver.split(".")[0]) < MIN_DRIVER:
        why = f"its driver {driver} is too old"
        fix = f"Install driver {MIN_DRIVER} or newer from https://www.nvidia.com/drivers."
    else:
        why = "PyTorch cannot reach it"
        fix = "Install the current driver from https://www.nvidia.com/drivers and restart the computer."
    return Check("GPU", "warning", f"{name} is present, but {why}; the CPU will be used", fix)


def on_cpu() -> str:
    from . import timing

    return f"a song takes about {timing.lengths('cpu')['quality']:.0f} times its length"


def check_gpu() -> Check:
    found, card = gpu(), nvidia_card()
    if found is None and card:
        return unusable(card)
    if found is None and (mac := mac_gpu()):
        return Check("GPU", "ok", f"{mac[0]}, which lends its graphics up to {mac[1]:.1f} GB of the memory")
    if found is None and sys.platform == "darwin" and not in_container():
        return Check(
            "GPU",
            "warning",
            f"the graphics of this Mac are not used; on the CPU {on_cpu()}",
            "Only Macs with Apple silicon can use them, and only without MUSIC_MAKER_DEVICE=cpu.",
        )
    if found is None:
        return Check(
            "GPU",
            "warning",
            f"no NVIDIA GPU; on the CPU {on_cpu()}",
            "If this computer has an NVIDIA GPU, use `make` with GPU=1, or add `-f compose.yaml -f compose.gpu.yaml` "
            "after `docker compose`. On Linux, Docker also needs the NVIDIA Container Toolkit."
            if in_container()
            else "Use an NVIDIA GPU and install its current driver.",
        )
    name, memory = found
    if reason := gpu_works():
        return Check(
            "GPU",
            "problem",
            f"{name} was found, but it does not work: {reason}",
            "Install its current driver. If the card is too old for this PyTorch, use the CPU: GPU=0 with Docker, "
            "otherwise set CUDA_VISIBLE_DEVICES to -1.",
        )
    if memory < MIN_VRAM_GB:
        return Check(
            "GPU",
            "warning",
            f"{name} has {memory:.0f} GB",
            "8 GB or more is recommended. If memory runs out, close other programs that use the card, or "
            "try the simpler models: `--fallback`.",
        )
    return Check("GPU", "ok", f"{name}, {memory:.0f} GB")


def memory_gb() -> float:
    """Main memory this program may use: that of the computer, of WSL2 or of the container."""
    if os.name == "nt":
        import ctypes

        kilobytes = ctypes.c_ulonglong()
        ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kilobytes))
        return kilobytes.value / 2**20
    total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    limit = Path("/sys/fs/cgroup/memory.max")
    if limit.exists() and (text := limit.read_text().strip()).isdigit():
        total = min(total, int(text))
    return total / 2**30


def in_wsl() -> bool:
    version = Path("/proc/version")
    return version.exists() and "microsoft" in version.read_text().lower()


def check_memory() -> Check:
    device = "cuda" if gpu() else "mps" if mac_gpu() else "cpu"
    memory, needed = memory_gb(), MIN_MEMORY_GB[device]
    if memory >= needed - 0.5:  # the system keeps a little for itself
        return Check("Memory", "ok", f"{memory:.0f} GB")
    fix = "Close other programs during a run, or use a computer with more memory."
    if in_wsl():
        fix = (
            f"Write `memory={needed + 4}GB` under `[wsl2]` in the file .wslconfig of your Windows user folder, "
            "then run `wsl --shutdown` and start Docker Desktop again. This stops all containers."
        )
    where = "WSL2 is limited to" if in_wsl() else "this computer has"
    return Check("Memory", "warning", f"{where} {memory:.0f} GB, and a run needs {needed}", fix)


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
        f"{free_gb(path):.0f} GB free for {name} ({shown(path)})"
        for name, path in places.items()
        if free_gb(path) < MIN_DISK_GB
    ]
    if low:
        names = (
            "MM_MODELS and MM_WORKSPACE"
            if in_container()
            else "MUSIC_MAKER_MODELS, MUSIC_MAKER_WORKSPACE and HF_HOME"
        )
        fix = f"Free some space, or move folders with {names}."
        return Check("Disk", "warning", "; ".join(low), fix)
    return Check("Disk", "ok", f"at least {MIN_DISK_GB} GB free where needed")


def check_muscriptor() -> Check:
    usable, reason = registry.muscriptor_access()
    if usable:
        return Check("MuScriptor", "ok", reason)
    if (models_dir() / registry.MAIN_MODEL_SKIPPED).exists():
        fix = f"To use it, open “{SHORTCUT}” in the Start menu."
    else:
        fix = "Check the connection: the model comes from Hugging Face, or from its authors' Google Drive."
    return Check(
        "MuScriptor",
        "warning",
        f"{reason}; the fallback models will be used (guitar, bass, piano and drums only)",
        fix,
    )


def run_checks() -> list[Check]:
    return [check_ffmpeg(), check_node(), check_gpu(), check_memory(), check_disk(), check_muscriptor()]
