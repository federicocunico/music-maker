"""Short text commands that change a proposal, shared by prompts and scripts."""

from __future__ import annotations

import copy

import numpy as np

from .grid import Grid
from .stages.lineup import entry
from .stages.rhythm import scale_tempo
from .types import KINDS, REPEATABLE, TUNINGS


class EditError(Exception):
    """The command was not understood. The message is shown to the user."""


HELP = {
    "lineup": [
        ("+trumpet", "add an instrument"),
        ("-piano", "remove an instrument"),
        ("winds=sax", "replace one with another"),
    ],
    "rhythm": [
        ("half / double", "count at half or double tempo"),
        ("bpm 121.5", "set a constant tempo"),
        ("meter 3", "beats per bar"),
        ("shift 1", "move every bar line by beats (-1 for earlier)"),
        ("first 2.35", "second at which a bar starts"),
    ],
    "parts": [
        ("answer 1 winds", "settle a question from the list"),
        ("move guitar winds 10-14", "move the notes of some bars"),
        ("swap guitar guitar-2 10-14", "exchange two parts in some bars"),
        ("copy guitar guitar-2 10-14", "play some bars in both parts, for doubled guitars"),
        ("merge winds guitar", "put the first part into the second"),
        ("remove winds", "leave a part out"),
        ("rename winds Horns", "change a track name"),
        ("tuning bass bass-5-string", "or open strings as MIDI pitches: tuning bass 23,28,33,38,43"),
    ],
}


def edit(checkpoint: str, value: dict, command: str, proposal: dict, grid: Grid | None = None) -> dict:
    """Return the value changed by one command."""
    value = copy.deepcopy(value)
    words = command.split()
    if not words:
        return value
    if checkpoint == "lineup":
        return edit_lineup(value, command.strip())
    if checkpoint == "rhythm":
        return edit_rhythm(value, words)
    return edit_parts(value, words, proposal, grid)


def edit_lineup(value: dict, command: str) -> dict:
    parts = value["parts"]
    ids = [p["id"] for p in parts]

    def known(kind: str) -> str:
        if kind not in KINDS:
            raise EditError(f"Unknown instrument {kind!r}. Use one of: {', '.join(KINDS)}.")
        if kind in ids:
            raise EditError(f"{kind} is already in the lineup.")
        return kind

    def index(name: str) -> int:
        if name not in ids:
            raise EditError(f"{name!r} is not in the lineup: {', '.join(ids)}.")
        return ids.index(name)

    if command.startswith("+"):
        kind = command[1:].strip()
        if kind in REPEATABLE and kind in ids:
            # A second guitar: its notes are divided from the first one's in parts.
            number = next(n for n in range(2, 99) if f"{kind}-{n}" not in ids)
            first = next(p for p in parts if p["id"] == kind)
            if first["name"] == entry(kind)["name"]:
                first["name"] += " 1"
            parts.append({**entry(kind), "id": f"{kind}-{number}", "name": f"{entry(kind)['name']} {number}"})
        else:
            parts.append(entry(known(kind)))
    elif command.startswith("-"):
        del parts[index(command[1:].strip())]
    elif "=" in command:
        old, new = (s.strip() for s in command.split("=", 1))
        parts[index(old)] = entry(known(new))
    else:
        raise EditError("Use +instrument, -instrument or old=new.")
    if not parts:
        raise EditError("The lineup needs at least one instrument.")
    return value


def number(text: str) -> float:
    try:
        return float(text.replace(",", "."))
    except ValueError:
        raise EditError(f"{text!r} is not a number.") from None


def edit_rhythm(value: dict, words: list[str]) -> dict:
    match words:
        case ["half"]:
            return scale_tempo(value, 0.5)
        case ["double"]:
            return scale_tempo(value, 2)
        case ["bpm", bpm]:
            value.pop("beats", None)
            return {**value, "tempo": "constant", "bpm": number(bpm)}
        case ["meter", beats]:
            return {**value, "beats_per_bar": int(number(beats))}
        case ["first", seconds]:
            return {**value, "first_downbeat": number(seconds)}
        case ["shift", count]:
            steps = int(number(count))
            if value["tempo"] == "constant":
                first = value["first_downbeat"] + steps * 60 / value["bpm"]
            else:
                beats = np.asarray(value["beats"])
                at = int(np.argmin(np.abs(beats - value["first_downbeat"]))) + steps
                first = float(beats[at % value["beats_per_bar"] if at < 0 else min(at, len(beats) - 1)])
            return {**value, "first_downbeat": round(first, 4)}
    raise EditError("Use half, double, bpm N, meter N, shift N or first SECONDS.")


def edit_parts(value: dict, words: list[str], proposal: dict, grid: Grid | None) -> dict:
    parts = {p["id"]: p for p in value["parts"]}

    def part(name: str) -> str:
        if name not in parts:
            raise EditError(f"There is no part {name!r}. Parts: {', '.join(parts)}.")
        return name

    def pitched(name: str) -> str:
        if parts[part(name)]["kind"] == "drums":
            raise EditError("Notes cannot be moved to or from drums.")
        return name

    def span(bars: str) -> tuple[float, float]:
        if grid is None:
            raise EditError("The bars are not known yet.")
        first, _, last = bars.partition("-")
        first, last = int(number(first)), int(number(last or first))
        if not 1 <= first <= last <= grid.bar_count:
            raise EditError(f"Bars go from 1 to {grid.bar_count}.")
        return grid.bar_range(first, last)

    def move(source: str, target: str, start: float, end: float) -> None:
        if source != target:
            value["operations"].append(
                {"op": "reassign", "part": pitched(source), "to": pitched(target), "start": start, "end": end}
            )

    match words:
        case ["rename", name, *title] if title:
            parts[part(name)]["name"] = " ".join(title)
        case ["tuning", name, tuning]:
            kind = parts[part(name)]["kind"]
            names = [t for t, (k, _) in TUNINGS.items() if k == kind]
            if not names:
                raise EditError(f"{name} has no strings to tune.")
            if tuning[0].isdigit():
                parts[name]["tuning"] = [int(number(p)) for p in tuning.split(",")]
            elif tuning in names:
                parts[name]["tuning"] = tuning
            else:
                raise EditError(f"Unknown tuning {tuning!r}. Use one of: {', '.join(names)}.")
        case ["merge", source, target] if source != target:
            value["operations"].append({"op": "merge", "part": pitched(source), "to": pitched(target)})
        case ["remove", name]:
            value["operations"].append({"op": "remove", "part": part(name)})
        case ["move", source, target, bars] if grid is not None:
            move(source, target, *span(bars))
        case ["swap" | "copy" as op, source, target, bars] if source != target:
            start, end = span(bars)
            value["operations"].append(
                {"op": op, "part": pitched(source), "to": pitched(target), "start": start, "end": end}
            )
        case ["answer", which, choice]:
            questions = [q for q in proposal["uncertain"] if q["about"] == "instrument"]
            at = int(number(which)) - 1
            if not 0 <= at < len(questions) or choice not in questions[at]["options"]:
                raise EditError("Use: answer NUMBER PART, with a number and a part from the list.")
            question = questions[at]
            other = next(o for o in question["options"] if o != choice)
            # Only the doubtful notes move; the rest of the part was clear.
            move(other, choice, question["from"], question["to"])
            value["operations"][-1]["doubtful"] = True
        case _:
            raise EditError("Use: " + ", ".join(command for command, _ in HELP["parts"]) + ".")
    return value
