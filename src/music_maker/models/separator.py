"""Source separation with audio-separator checkpoints."""

from __future__ import annotations

import logging

import numpy as np

from ..config import models_dir
from .registry import Weights, ensure, free_gpu


def separate(audio: np.ndarray, sample_rate: int, weights: Weights) -> dict[str, np.ndarray]:
    """Split audio of shape (frames, 2) into named stems of the same shape."""
    ensure(weights)
    from audio_separator.separator import Separator

    separator = Separator(log_level=logging.ERROR, model_file_dir=str(models_dir()), sample_rate=sample_rate)
    separator.load_model(weights.filename)
    stems = separator.separate_numpy(audio.astype(np.float32), sample_rate)
    del separator
    free_gpu()
    return {name.lower(): fit_length(stem, len(audio)) for name, stem in stems.items()}


def fit_length(stem: np.ndarray, frames: int) -> np.ndarray:
    """Pad or cut the few frames that models add or drop at the end."""
    if len(stem) >= frames:
        return stem[:frames]
    return np.pad(stem, ((0, frames - len(stem)), (0, 0)))
