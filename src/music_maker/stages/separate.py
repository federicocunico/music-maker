"""Split the song into stems and record when each one is audible."""

from __future__ import annotations

import contextlib

import numpy as np

from ..audio import active_ranges, loudness, read_audio, write_audio
from ..chunks import counting
from ..models import registry, separator
from ..pipeline import Context
from ..storage import write_json

BAND = ("bass", "drums", "guitar", "piano", "other", "vocals")
PIECES = {"kick": "kick", "snare": "snare", "toms": "toms", "hh": "hihat", "ride": "ride", "crash": "crash"}
# A stem needs this much audible material to count as an instrument in the song.
MIN_ACTIVE_SECONDS = 2.0


def run(ctx: Context) -> None:
    mix, rate = read_audio(ctx.project.mix)
    with part(ctx, 0.0, 0.35, "instruments"):
        stems = separator.separate(mix, rate, registry.SIX_STEMS)
    missing = set(BAND) - set(stems)
    if missing:
        raise RuntimeError(f"Separation returned no {', '.join(sorted(missing))}")
    stems = {name: stems[name] for name in BAND}

    with part(ctx, 0.35, 0.7, "lead and backing vocals"):
        if active_ranges(stems["vocals"], rate):
            split = separator.separate(stems["vocals"], rate, registry.LEAD_BACKING)
            stems["lead_vocals"], stems["backing_vocals"] = split["vocals"], split["instrumental"]
        else:
            stems["lead_vocals"] = stems["backing_vocals"] = np.zeros_like(mix)

    with part(ctx, 0.7, 0.9, "drum pieces"):
        if active_ranges(stems["drums"], rate):
            pieces = separator.separate(stems["drums"], rate, registry.DRUM_PIECES)
            stems |= {f"drum_{ours}": pieces[theirs] for theirs, ours in PIECES.items()}
        else:
            stems |= {f"drum_{ours}": np.zeros_like(mix) for ours in PIECES.values()}

    with part(ctx, 0.9, 1.0, "wind instruments"):
        winds = 0.0
        other = active_ranges(stems["other"], rate)
        if other:
            winds = wind_share(
                separator.separate(stems["other"], rate, registry.WINDS)["woodwinds"], stems["other"], rate
            )

    activity = {}
    for name, audio in stems.items():
        write_audio(ctx.out / f"{name}.wav", audio, rate)
        activity[name] = describe(audio, rate)
    write_json(ctx.out / "stems.json", {"stems": activity, "wind_share": winds})


@contextlib.contextmanager
def part(ctx: Context, start: float, end: float, name: str):
    """One model's share of the stage: its chunks move the progress from ``start`` to ``end``."""
    ctx.report(start, name)
    with counting(lambda done: ctx.report(start + (end - start) * done, name)):
        yield


def describe(audio: np.ndarray, rate: int) -> dict:
    ranges = active_ranges(audio, rate)
    seconds = sum(end - start for start, end in ranges)
    return {"active": seconds >= MIN_ACTIVE_SECONDS, "seconds": round(seconds, 1), "ranges": ranges}


def wind_share(winds: np.ndarray, other: np.ndarray, rate: int) -> float:
    """Share of the audible 'other' stem that a wind detector keeps nearly whole."""
    level, reference = loudness(winds, rate), loudness(other, rate)
    audible = reference > -45
    return round(float((level[audible] > reference[audible] - 6).mean()), 2) if audible.any() else 0.0
