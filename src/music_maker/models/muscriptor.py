"""MuScriptor large: notes for every instrument from a mix or a stem."""

from __future__ import annotations

import contextlib
import io
from collections.abc import Callable

import numpy as np

from .registry import device, free_gpu, muscriptor_weights

MIN_LENGTH = 0.03


def in_model_order(labels: list[str]) -> list[str]:
    """Labels in the order of the model's vocabulary.

    The model reads them as a sequence, and the order matters: in alphabetical
    order it heard no singer at all in a song where this order finds 350 notes.
    """
    from muscriptor.tokenizer.mt3 import MT3_FULL_PLUS_GROUP_NAMES as order

    return sorted(set(labels), key=order.__getitem__)


def same_everywhere():
    """Calculate attention the same way on Windows and Linux.

    PyTorch has the "flash" variant only on Linux. Its results differ in the
    last digits, but every five seconds of music continue from the notes before
    them, so one note in eight ended up different. Without it the notes are identical.
    """
    from torch.nn.attention import SDPBackend, sdpa_kernel

    if device() != "cuda":
        return contextlib.nullcontext()
    return sdpa_kernel([SDPBackend.EFFICIENT_ATTENTION, SDPBackend.MATH])


def file_in_memory(path, device: str):
    """The weights, in the memory of the computer whatever ``device`` says.

    MuScriptor reads them straight onto the graphics card, beside the model they are
    copied into: 11 GB for a moment, when transcribing needs less than half of that.
    """
    from safetensors.torch import load_file

    return load_file(path)


class Transcriber:
    """Holds the model on the GPU; use as a context manager to release it."""

    def __enter__(self) -> Transcriber:
        from muscriptor import TranscriptionModel, transcription_model
        from muscriptor.models import lm
        from muscriptor.modules import conditioners

        transcription_model.load_file = file_in_memory
        for module in (lm, conditioners):
            module.print = lambda *args, **kwargs: None  # timings for every five-second chunk

        weights = muscriptor_weights()  # config.json is read from next to them
        where = device()
        for attempt in (1, 2):
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    self._model = TranscriptionModel.load_model(
                        str(weights), device=where, dtype="bfloat16" if where == "cuda" else "float32"
                    )
                return self
            except RuntimeError:
                # Once, a file just downloaded failed to load with "invalid python storage",
                # and loaded the next time; the cause is unknown.
                if attempt == 2:
                    raise
                free_gpu()
        raise AssertionError("unreachable")

    def __exit__(self, *exc) -> None:
        del self._model
        free_gpu()

    def notes(
        self,
        audio: np.ndarray,
        rate: int,
        labels: list[str] | None,
        report: Callable[[float], None],
        lead: float = 0.0,
    ) -> list[dict]:
        """Detections as ``{onset, offset, pitch, label}``, restricted to ``labels`` if given.

        The model hears five seconds at a time. ``lead`` seconds of silence in
        front move those cuts, which gives a fresh opinion on the same music.
        """
        import torch
        from muscriptor import NoteEndEvent, NoteStartEvent

        mono = np.pad(audio.mean(1, dtype=np.float32), (round(lead * rate), 0))
        wave = torch.from_numpy(mono)[None]
        found: dict[int, dict] = {}
        with contextlib.redirect_stderr(io.StringIO()), same_everywhere():
            for event in self._model.transcribe((wave, rate), instruments=labels and in_model_order(labels)):
                if isinstance(event, NoteStartEvent):
                    found[event.index] = {
                        "onset": round(max(event.start_time - lead, 0), 4),
                        "offset": None,
                        "pitch": int(event.pitch),
                        "label": event.instrument,
                    }
                elif isinstance(event, NoteEndEvent):
                    found[event.start_event_index]["offset"] = round(event.end_time - lead, 4)
                else:
                    report(event.completed / max(event.total, 1))
        for note in found.values():
            note["offset"] = max(note["offset"] or 0, round(note["onset"] + MIN_LENGTH, 4))
        return sorted(found.values(), key=lambda n: (n["onset"], n["pitch"]))
