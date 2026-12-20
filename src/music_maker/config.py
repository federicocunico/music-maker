"""Folders and default settings."""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def workspace_dir() -> Path:
    return Path(os.environ.get("MUSIC_MAKER_WORKSPACE", REPO / "workspace"))


def models_dir() -> Path:
    return Path(os.environ.get("MUSIC_MAKER_MODELS", REPO / "models"))


EXPORTER = REPO / "exporter"
MODES = ("quality", "fast")
