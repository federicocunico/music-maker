"""The separated instruments a song can have: the one list of them, in the order they are shown."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from .types import KINDS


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

    @property
    def stage(self) -> str:
        """The stage that writes its recording."""
        return "lead_rhythm" if self.part_of else "separate"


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


def of_kind(kind: str) -> StemId:
    """The stem that mostly holds this kind of instrument."""
    stems = KINDS[kind].stems
    return StemId(max(stems, key=stems.get))


def heard_on(parts: list[dict], operations: Sequence[dict] = ()) -> dict[str, StemId]:
    """The stem on which each part of a lineup is heard, by part.

    A part cut from a stem has its own only while all of its siblings, and no other
    part of that kind, are in the lineup. Otherwise its notes come from the whole stem.
    So they do when the answer about the parts merges one into another; one that is
    only left out of the tab changes nothing for the others.
    """
    merged = {o["part"] for o in operations if o["op"] == "merge"}
    found = {}
    for part in parts:
        same = {p["id"] for p in parts if p["kind"] == part["kind"] and p["id"] not in merged}
        own = STEMS.get(part["id"])
        siblings = {
            name for name, stem in STEMS.items() if own and own.part_of and stem.part_of == own.part_of
        }
        found[part["id"]] = StemId(part["id"]) if siblings and same == siblings else of_kind(part["kind"])
    return found


def recording(name: str) -> str:
    """Where a stem's recording is, from the song's folder."""
    return f"stages/{STEMS[name].stage}/{name}.wav"
