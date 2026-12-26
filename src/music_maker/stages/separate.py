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
# Everything that is written, in the order of stems.json.
WRITTEN = (*BAND, "lead_vocals", "backing_vocals", *(f"drum_{ours}" for ours in PIECES.values()))
# A stem needs this much audible material to count as an instrument in the song.
MIN_ACTIVE_SECONDS = 2.0


def run(ctx: Context) -> None:
    """Each stem is written and let go as soon as no model needs it: all together, those of a song of
    four minutes take 1.3 GB beside the models. The next model gets what the one before it made, not
    what is in the files, which are in 16 bits."""
    activity = {}

    def keep(name: str, audio: np.ndarray) -> None:
        write_audio(ctx.out / f"{name}.wav", audio, rate)
        activity[name] = describe(audio, rate)

    mix, rate = read_audio(ctx.project.mix)
    with part(ctx, 0.0, 0.35, "instruments"):
        stems = separator.separate(mix, rate, registry.SIX_STEMS)
    del mix
    missing = set(BAND) - set(stems)
    if missing:
        raise RuntimeError(f"Separation returned no {', '.join(sorted(missing))}")
    for name in ("bass", "guitar", "piano"):
        keep(name, stems.pop(name))

    with part(ctx, 0.35, 0.7, "lead and backing vocals"):
        vocals = stems.pop("vocals")
        keep("vocals", vocals)
        if activity["vocals"]["ranges"]:
            split = separator.separate(vocals, rate, registry.LEAD_BACKING)
            lead, backing = split.pop("vocals"), split.pop("instrumental")
        else:
            lead = backing = np.zeros_like(vocals)
        del vocals
        keep("lead_vocals", lead)
        keep("backing_vocals", backing)
        del lead, backing

    with part(ctx, 0.7, 0.9, "drum pieces"):
        drums = stems.pop("drums")
        keep("drums", drums)
        if activity["drums"]["ranges"]:
            pieces = separator.separate(drums, rate, registry.DRUM_PIECES)
        else:
            pieces = dict.fromkeys(PIECES, np.zeros_like(drums))
        del drums
        for theirs, ours in PIECES.items():
            keep(f"drum_{ours}", pieces.pop(theirs))
        del pieces

    with part(ctx, 0.9, 1.0, "wind instruments"):
        winds, other = 0.0, stems.pop("other")
        keep("other", other)
        if activity["other"]["ranges"]:
            winds = wind_share(separator.separate(other, rate, registry.WINDS)["woodwinds"], other, rate)

    write_json(
        ctx.out / "stems.json", {"stems": {name: activity[name] for name in WRITTEN}, "wind_share": winds}
    )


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
