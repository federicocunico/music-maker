"""Instrument kinds and the few names every stage must agree on."""

from __future__ import annotations

from dataclasses import dataclass

# MuScriptor instrument groups covered by each lineup kind.
WIND_LABELS = (
    "trumpet",
    "trombone",
    "tuba",
    "french_horn",
    "brass_section",
    "soprano_and_alto_sax",
    "tenor_sax",
    "baritone_sax",
    "clarinet",
    "flutes",
    "oboe",
)
COMMON_WINDS = ("trumpet", "trombone", "brass_section", "soprano_and_alto_sax", "tenor_sax", "baritone_sax")


@dataclass(frozen=True)
class Kind:
    name: str
    labels: tuple[str, ...]
    # How well each stem can contain this instrument, 0..1.
    stems: dict[str, float]
    low: int
    high: int
    program: int
    fretted: bool = False
    # The labels to ask the model for; all of them when empty. Asking for rare ones
    # as well makes every other instrument less accurate.
    ask: tuple[str, ...] = ()

    @property
    def prompt(self) -> tuple[str, ...]:
        return self.ask or self.labels


KINDS: dict[str, Kind] = {
    k.name: k
    for k in [
        Kind(
            "guitar",
            ("clean_electric_guitar", "distorted_electric_guitar", "acoustic_guitar"),
            {"guitar": 1.0, "other": 0.5, "piano": 0.3},
            38,
            88,
            27,
            True,
            ("clean_electric_guitar", "distorted_electric_guitar"),
        ),
        Kind(
            "bass",
            ("electric_bass", "acoustic_bass", "contrabass"),
            {"bass": 1.0},
            23,
            67,
            33,
            True,
            ("electric_bass",),
        ),
        Kind("drums", ("drums",), {"drums": 1.0}, 0, 127, 0),
        Kind("voice", ("voice",), {"lead_vocals": 1.0, "backing_vocals": 0.5}, 36, 84, 54),
        Kind("backing_voice", ("voice",), {"backing_vocals": 1.0}, 36, 84, 52),
        Kind("winds", WIND_LABELS, {"other": 1.0, "guitar": 0.2}, 34, 96, 61, ask=COMMON_WINDS),
        Kind("trumpet", ("trumpet",), {"other": 1.0}, 52, 96, 56),
        Kind("trombone", ("trombone",), {"other": 1.0}, 34, 77, 57),
        Kind("sax", ("soprano_and_alto_sax", "tenor_sax", "baritone_sax"), {"other": 1.0}, 36, 92, 65),
        Kind("piano", ("acoustic_piano", "electric_piano"), {"piano": 1.0, "other": 0.3}, 21, 108, 0),
        Kind("organ", ("organ",), {"other": 0.8, "piano": 0.5}, 24, 100, 16),
        Kind("synth", ("synth_lead", "synth_pad"), {"other": 0.9, "piano": 0.4}, 24, 108, 81),
        Kind(
            "strings",
            ("string_ensemble", "synth_strings", "violin", "viola", "cello"),
            {"other": 0.9},
            28,
            103,
            48,
            ask=("string_ensemble", "violin"),
        ),
    ]
}

PERCUSSION = {
    "kick": 36,
    "snare": 38,
    "hihat": 42,
    "hihat_open": 46,
    "tom_low": 43,
    "tom_mid": 47,
    "tom_high": 50,
    "crash": 49,
    "ride": 51,
}

# Open strings from the lowest to the highest, as MIDI pitches.
TUNINGS: dict[str, tuple[str, tuple[int, ...]]] = {
    "guitar-standard": ("guitar", (40, 45, 50, 55, 59, 64)),
    "guitar-drop-d": ("guitar", (38, 45, 50, 55, 59, 64)),
    "guitar-half-step-down": ("guitar", (39, 44, 49, 54, 58, 63)),
    "guitar-d-standard": ("guitar", (38, 43, 48, 53, 57, 62)),
    "guitar-drop-c": ("guitar", (36, 43, 48, 53, 57, 62)),
    "guitar-7-string": ("guitar", (35, 40, 45, 50, 55, 59, 64)),
    "bass-standard": ("bass", (28, 33, 38, 43)),
    "bass-drop-d": ("bass", (26, 33, 38, 43)),
    "bass-5-string": ("bass", (23, 28, 33, 38, 43)),
}
MAX_FRET = 24

# Instruments a lineup may have more than once; their notes are divided in parts.
REPEATABLE = ("guitar",)
