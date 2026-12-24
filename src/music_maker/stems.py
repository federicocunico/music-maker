"""The separated instruments a song can have: the one list of them, in the order they are shown."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StemId(StrEnum):
    """The value is the name of the audio file, and what saved songs and the page use."""

    GUITAR = "guitar"
    LEAD_GUITAR = "lead_guitar"
    RHYTHM_GUITAR = "rhythm_guitar"
    BASS = "bass"
    DRUMS = "drums"
    LEAD_VOCALS = "lead_vocals"
    BACKING_VOCALS = "backing_vocals"
    OTHER = "other"
    PIANO = "piano"


@dataclass(frozen=True)
class Stem:
    kind: str
    name: str  # on the screen and in downloaded files
    part_of: StemId | None = None  # the stem this one was cut from


STEMS = {
    StemId.GUITAR: Stem("guitar", "Guitar"),
    StemId.LEAD_GUITAR: Stem("guitar", "Lead guitar", part_of=StemId.GUITAR),
    StemId.RHYTHM_GUITAR: Stem("guitar", "Rhythm guitar", part_of=StemId.GUITAR),
    StemId.BASS: Stem("bass", "Bass"),
    StemId.DRUMS: Stem("drums", "Drums"),
    StemId.LEAD_VOCALS: Stem("voice", "Voice"),
    StemId.BACKING_VOCALS: Stem("backing_voice", "Backing vocals"),
    StemId.OTHER: Stem("other", "Everything else"),
    StemId.PIANO: Stem("piano", "Piano"),
}
