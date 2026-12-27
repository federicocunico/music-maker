"""The invented sheets of ``tests/sheets``, read as far as the score, and what they are known to hold."""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path

from music_maker.sheet import notes, score, staves
from music_maker.sheet.vector import read_pdf

SHEETS = Path(__file__).parent / "sheets"
NOTE_SIGNS = (
    *("palm", "slide", "slide_in", "legato", "bend", "ring", "vibrato", "harmonic", "harmonic_at"),
    *("ghost", "staccato", "accent", "tap"),
)
BEAT_SIGNS = ("slap", "pop", "stroke", "brush", "tremolo", "fade", "bar")


@lru_cache(maxsize=4)
def _reading(name: str) -> tuple[dict, dict, dict]:
    pages = list(read_pdf(SHEETS / "drawn" / f"{name}.pdf"))
    found, proposal = staves.find(pages)
    return found, proposal["value"], notes.read(pages, found)


def reading(name: str) -> tuple[dict, dict, dict]:
    """The staves of a sheet, the answer it proposes and its notes, to be changed at will."""
    return copy.deepcopy(_reading(name))


def scored(name: str) -> tuple[dict, dict]:
    """The score and the report when the user confirms what is proposed."""
    found, answer, read = reading(name)
    return score.arrange(found, read, answer, "A Title")


def piece(name: str) -> dict:
    """What a sheet was drawn from."""
    drawn = json.loads((SHEETS / "drawn" / f"{name}.json").read_text())
    return json.loads((SHEETS / f"{drawn['piece']}.json").read_text())


def voices(tab: dict) -> list[list[list[dict]]]:
    """Every voice of every staff, as bars of beats."""
    parts = [part for track in tab["tracks"] for part in (track, track.get("lower")) if part]
    return [voice for part in parts for voice in (part["bars"], *part.get("voices", []))]


def beats(tab: dict) -> list[tuple[int, dict]]:
    """Every beat that plays something, with its bar."""
    return [
        (i, beat) for voice in voices(tab) for i, bar in enumerate(voice) for beat in bar if beat["notes"]
    ]


def places(notes_: list[dict]) -> list[tuple]:
    """Where notes are played: string and fret, or a cross, and what is held over."""
    return sorted((n["string"], "x" if n.get("dead") else str(n["fret"]), n["tie"]) for n in notes_)


def shape(beat: dict) -> tuple:
    return beat["start"], beat["value"], beat["dots"], beat["tuplet"], beat.get("grace", False)
