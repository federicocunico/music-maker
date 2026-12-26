"""Freely downloadable single-instrument models, used without MuScriptor access."""

from __future__ import annotations

import contextlib
import io
import tempfile
from pathlib import Path

import numpy as np

from .registry import CRNN_REPO, CRNN_REVISION, free_gpu, hub_file, light_device, safe_torch_load

MODELS = {
    "bass": ("filobass_20000_iterations.pth", "electric_bass"),
    "guitar": ("guitar-gaps.pth", "clean_electric_guitar"),
    "piano": ("piano.pth", "acoustic_piano"),
}


def notes(kind: str, audio: np.ndarray, rate: int) -> list[dict]:
    import librosa
    import pretty_midi
    from hf_midi_transcription import MidiTranscriptionModel

    filename, label = MODELS[kind]
    checkpoint = hub_file(CRNN_REPO, filename, CRNN_REVISION)
    wave = librosa.resample(audio.mean(1), orig_sr=rate, target_sr=16000)
    with tempfile.TemporaryDirectory() as tmp, safe_torch_load(), contextlib.redirect_stdout(io.StringIO()):
        model = MidiTranscriptionModel(
            instrument=kind, checkpoint_path=str(checkpoint), device=light_device()
        )
        midi = Path(tmp) / "notes.mid"
        model.transcribe_audio_array(wave, str(midi))
        found = [n for i in pretty_midi.PrettyMIDI(str(midi)).instruments for n in i.notes]
    del model
    free_gpu()
    return sorted(
        (
            {
                "onset": round(float(n.start), 4),
                "offset": round(float(n.end), 4),
                "pitch": int(n.pitch),
                "label": label,
            }
            for n in found
        ),
        key=lambda n: (n["onset"], n["pitch"]),
    )
