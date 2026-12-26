"""Beat and downbeat detection with Beat This!"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .registry import BEAT_THIS, ensure, free_gpu, light_device


def detect(audio: Path) -> tuple[np.ndarray, np.ndarray]:
    """Beat and downbeat times in seconds."""
    from beat_this.inference import File2Beats

    model = File2Beats(checkpoint_path=str(ensure(BEAT_THIS)), device=light_device(), dbn=False)
    beats, downbeats = model(str(audio))
    del model
    free_gpu()
    return np.asarray(beats, dtype=float), np.asarray(downbeats, dtype=float)
