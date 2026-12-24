"""Split the guitar stem into lead and rhythm, for songs that ask for it (experimental)."""

from __future__ import annotations

import numpy as np

from ..audio import ACTIVITY_HOP, AUDIBLE_DB, loudness, read_audio, write_audio
from ..models import lead_rhythm as model
from ..pipeline import Context
from ..stems import StemId
from ..storage import write_json
from .separate import describe

LEAD, RHYTHM = StemId.LEAD_GUITAR, StemId.RHYTHM_GUITAR
# Both must carry the guitar for this long to be two parts. Less is taken for leakage.
MIN_SECONDS = 10.0
# A track "carries the guitar" where it is at most this much quieter than the whole guitar track.
WITHIN_DB = 6.0


def run(ctx: Context) -> None:
    guitar, rate = read_audio(ctx.stage("separate") / f"{StemId.GUITAR}.wav")
    if (loudness(guitar, rate) > AUDIBLE_DB).any():
        ctx.report(0.0, "lead and rhythm guitar")
        lead, rhythm = model.split(guitar, rate, lambda done: ctx.report(done, "lead and rhythm guitar"))
    else:
        lead = rhythm = np.zeros_like(guitar)
    tracks = {LEAD: lead, RHYTHM: rhythm}
    for name, audio in tracks.items():
        write_audio(ctx.out / f"{name}.wav", audio, rate)
    heard = {name: seconds_carrying(audio, guitar, rate) for name, audio in tracks.items()}
    write_json(
        ctx.out / "stems.json",
        {
            "stems": {name: describe(audio, rate) for name, audio in tracks.items()},
            "heard": heard,
            "two_parts": min(heard.values()) >= MIN_SECONDS,
        },
    )


def seconds_carrying(track: np.ndarray, guitar: np.ndarray, rate: int) -> float:
    level, whole = loudness(track, rate), loudness(guitar, rate)
    return round(float(((level > AUDIBLE_DB) & (level > whole - WITHIN_DB)).sum() * ACTIVITY_HOP), 1)
