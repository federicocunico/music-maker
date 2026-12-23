"""Split a guitar track into lead and rhythm with a community Mel-Band RoFormer.

``audio-separator`` runs only the models in its own list, and its network drops
``mlp_expansion_factor`` for the mask layers, so this model is built and run here
with the library's classes.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

import numpy as np

from ..storage import sha256_file
from .registry import ModelRefused, device, free_gpu, hub_file

# The model's author. The files are fetched from there and never passed on; see README.md.
REPO = "listra92/MyModels"
REVISION = "aae55d81e0bce315bcb17bcf46c40f23cce41f5b"
CONFIG = "misc/config_mel_band_roformer_Lead_Rhythm_Guitar.yaml"
WEIGHTS = "misc/model_mel_band_roformer_ep_72_sdr_3.2232.ckpt"
SHA256 = {
    CONFIG: "fc47975bba58b7b4c6de363bfe158943092c77bfb0b9a41c0c741eafba330359",
    WEIGHTS: "b3c47bca33609ca1ba0bb2d2076410bfd1eb941b051b72afc1f3e24d12b17eef",
}
RATE = 44100


def fetch(name: str) -> Path:
    """One of the model's files, downloaded if needed and refused unless it is the expected one."""
    path = hub_file(REPO, name, REVISION)
    if sha256_file(path) != SHA256[name]:
        raise ModelRefused(
            f"{path} does not match its expected SHA-256 and was not loaded. Delete it and try again."
        )
    return path


def split(
    audio: np.ndarray, rate: int, report: Callable[[float], None] = lambda done: None
) -> tuple[np.ndarray, np.ndarray]:
    """Lead and rhythm of stereo audio shaped (frames, 2). Rhythm is what is not called lead."""
    if rate != RATE:
        raise ValueError(f"The lead and rhythm model needs {RATE} Hz audio, not {rate}.")
    model, chunk = load()
    try:
        lead = overlap_add(audio, model, chunk, report)
    finally:
        del model
        free_gpu()
    return lead, (audio - lead).astype(np.float32)


def load():
    """The network and the number of samples it hears at a time."""
    import torch
    import yaml
    from audio_separator.separator.uvr_lib_v5.roformer import mel_band_roformer as library

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor(
        "tag:yaml.org,2002:python/tuple", lambda loader, node: tuple(loader.construct_sequence(node))
    )
    config = yaml.load(fetch(CONFIG).read_text(encoding="utf-8"), Loader=Loader)

    mask = library.MaskEstimator
    library.MaskEstimator = partial(mask, mlp_expansion_factor=config["model"]["mlp_expansion_factor"])
    try:
        model = library.MelBandRoformer(**config["model"])
    finally:
        library.MaskEstimator = mask
    # weights_only: a file from a third party must not be able to run code.
    model.load_state_dict(torch.load(fetch(WEIGHTS), map_location="cpu", weights_only=True))
    return model.eval().to(device()), config["audio"]["chunk_size"]


def overlap_add(audio: np.ndarray, model, size: int, report: Callable[[float], None]) -> np.ndarray:
    """Run ``model`` over half-overlapping chunks and blend what it says."""
    import torch

    mix = torch.from_numpy(np.ascontiguousarray(audio.T, dtype=np.float32))
    frames, step = mix.shape[1], size // 2
    # Silence on both sides, so the first and last moments are heard twice like the rest.
    padded = torch.nn.functional.pad(mix, (step, size + step))
    window = torch.hann_window(size) + 1e-4
    result, weight = torch.zeros_like(padded), torch.zeros(padded.shape[1])
    starts = range(0, frames + step, step)
    target = device()
    with torch.inference_mode():
        for i, start in enumerate(starts):
            found = model(padded[None, :, start : start + size].to(target))[0].reshape(2, -1).cpu()
            n = found.shape[1]
            result[:, start : start + n] += found * window[:n]
            weight[start : start + n] += window[:n]
            report((i + 1) / len(starts))
    return (result / weight.clamp(min=1e-4))[:, step : step + frames].numpy().T
