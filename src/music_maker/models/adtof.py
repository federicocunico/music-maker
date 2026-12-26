"""ADTOF: drum hits in five classes."""

from __future__ import annotations

import contextlib
import io
import tempfile
from pathlib import Path

from .registry import free_gpu, light_device

CLASSES = {35: "kick", 38: "snare", 47: "toms", 42: "hihat", 49: "cymbal"}


def hits(drums: Path) -> list[dict]:
    import pretty_midi
    from adtof_pytorch import transcribe_to_midi

    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        midi = transcribe_to_midi(drums, Path(tmp) / "drums.mid", device=light_device())
        found = [n for i in pretty_midi.PrettyMIDI(str(midi)).instruments for n in i.notes]
    free_gpu()
    return sorted(
        ({"onset": round(float(n.start), 4), "piece": CLASSES[n.pitch]} for n in found),
        key=lambda h: h["onset"],
    )
