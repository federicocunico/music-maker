"""Playing techniques suggested for the fretted parts of the tab.

Only suggestions are written here: the studio shows them, and the tab changes
when the user accepts one. Each suggestion is checked against the strings the
part has: a slide or hammer-on needs both notes on one string, a bend or
vibrato a fretted note. When the tab has them elsewhere, the suggestion carries
the positions that make it playable; when no position does, it is not made.
"""

from __future__ import annotations

from ..audio import read_audio
from ..evaluation.notes import bar_seconds
from ..pipeline import Context
from ..quantize import TICKS
from ..refine.techniques import Found, analyse
from ..storage import read_json, write_json
from ..types import KINDS, MAX_FRET

# Frets a hammer-on or pull-off can span.
REACH = 5
# Less sure suggestions are left out: on the sample song they were mostly noise.
LEAST = 0.3


def run(ctx: Context) -> None:
    score = read_json(ctx.stage("arrange") / "score.json")
    found = []
    tracks = [t for t in score["tracks"] if not t["percussion"] and t.get("strings") and fretted(t)]
    for i, track in enumerate(tracks):
        ctx.report(i / max(len(tracks), 1), track["name"])
        file = ctx.stage("separate") / f"{stem_of(track['kind'])}.wav"
        if not file.exists():
            continue
        notes = timed(score, track)
        audio, rate = read_audio(file)
        by_id = {n["id"]: n for n in notes}
        for item in analyse(audio, rate, notes, KINDS[track["kind"]].name != "bass"):
            if item.confidence < LEAST:
                continue
            suggestion = playable(item, by_id, track["strings"])
            if suggestion:
                found.append({"track": track["id"], **suggestion})
    write_json(ctx.out / "techniques.json", {"found": found})


def fretted(track: dict) -> bool:
    kind = KINDS.get(track["kind"])
    return bool(kind and kind.fretted)


def stem_of(kind: str) -> str:
    stems = KINDS[kind].stems
    return max(stems, key=stems.get)


def timed(score: dict, track: dict) -> list[dict]:
    """The notes of a track in seconds, with their place on the strings."""
    times = bar_seconds(score["bar_times"], len(track["bars"]))
    size = score["beats_per_bar"] * TICKS
    notes = []
    for number, bar in enumerate(track["bars"]):
        step = (times[number + 1] - times[number]) / size
        for beat in bar:
            onset = times[number] + beat["start"] * step
            for n in beat["notes"]:
                if n["tie"]:
                    # A tied note lengthens the note it continues.
                    for held in reversed(notes):
                        if held["pitch"] == n["pitch"] and held["string"] == n["string"]:
                            held["offset"] = onset + beat["ticks"] * step
                            break
                    continue
                notes.append(
                    {
                        "id": n["id"],
                        "onset": onset,
                        "offset": onset + beat["ticks"] * step,
                        "pitch": n["pitch"],
                        "string": n["string"],
                        "fret": n["fret"],
                    }
                )
    return notes


def frets(strings: list[int], pitch: int) -> dict[int, int]:
    """Fret of a pitch on each string that has it."""
    return {s: pitch - low for s, low in enumerate(strings) if 0 <= pitch - low <= MAX_FRET}


def playable(item: Found, notes: dict[int, dict], strings: list[int]) -> dict | None:
    """The suggestion as the studio shows it, with positions when the tab needs other ones."""
    result = {
        "technique": item.technique,
        "notes": list(item.notes),
        "confidence": round(item.confidence, 2),
        "amount": item.amount,
        "positions": {},
    }
    first = notes[item.notes[0]]
    if item.technique == "palm_mute":
        return result
    if item.technique in ("bend", "vibrato"):
        # An open string cannot be bent or shaken.
        if first["fret"] > 0:
            return result
        places = {s: f for s, f in frets(strings, first["pitch"]).items() if f > 0}
        if not places:
            return None
        string = min(places, key=lambda s: abs(s - first["string"]))
        result["positions"] = {str(first["id"]): [string, places[string]]}
        return result
    second = notes[item.notes[1]]
    here, there = frets(strings, first["pitch"]), frets(strings, second["pitch"])
    shared = [
        s
        for s in here
        if s in there
        and (item.technique == "slide" or abs(here[s] - there[s]) <= REACH)
        # A hammer-on lands on a fretted note; a pull-off starts from one.
        and (item.technique != "hammer" or there[s] > 0)
        and (item.technique != "pull" or here[s] > 0)
    ]
    if not shared:
        return None
    if first["string"] == second["string"] and first["string"] in shared:
        return result
    string = min(
        shared, key=lambda s: (s not in (first["string"], second["string"]), abs(s - first["string"]))
    )
    result["positions"] = {
        str(first["id"]): [string, here[string]],
        str(second["id"]): [string, there[string]],
    }
    return result
