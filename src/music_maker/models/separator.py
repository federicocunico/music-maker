"""Source separation with audio-separator checkpoints."""

from __future__ import annotations

import logging
import os

import numpy as np

from ..config import models_dir
from .registry import Weights, device, ensure, free_gpu


def separate(audio: np.ndarray, sample_rate: int, weights: Weights) -> dict[str, np.ndarray]:
    """Split audio of shape (frames, 2) into named stems of the same shape."""
    ensure(weights)
    from audio_separator.separator import Separator
    from audio_separator.separator.uvr_lib_v5.device_utils import MPS_BUFFER_BUDGET_ENV

    where = device()
    separator = Separator(
        log_level=logging.ERROR,
        model_file_dir=str(models_dir()),
        sample_rate=sample_rate,
        # On a Mac, in 16 bits where the library knows it to be safe: 2 GB less for the two largest
        # models, and what differs is 57 dB below the sound or more; see docs/evaluation.md.
        use_native_fp16=where == "mps",
    )
    if where == "mps":
        # In GB. It would keep the whole song beside the model, where four minutes are too many for a
        # Mac with 8 GB. In the computer's own memory they take as much, and leave the model its share.
        os.environ.setdefault(MPS_BUFFER_BUDGET_ENV, "0.001")
    if where == "cpu":  # it chooses by itself, and would not know that the processor was asked for
        import torch

        separator.torch_device, separator.torch_device_mps = torch.device("cpu"), None
    try:
        separator.load_model(weights.filename)
    except SystemExit as e:  # how it ends when a model does not load, for example for lack of memory
        raise (e.__context__ or RuntimeError(f"{weights.filename} could not be loaded.")) from None
    # It makes its own copy of the audio.
    stems = separator.separate_numpy(audio.astype(np.float32, copy=False), sample_rate)
    del separator
    free_gpu()
    return {name.lower(): fit_length(stem, len(audio)) for name, stem in stems.items()}


def fit_length(stem: np.ndarray, frames: int) -> np.ndarray:
    """Pad or cut the few frames that models add or drop at the end."""
    if len(stem) >= frames:
        return stem[:frames]
    return np.pad(stem, ((0, frames - len(stem)), (0, 0)))
