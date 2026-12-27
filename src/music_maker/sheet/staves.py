"""Find the staves, tracks and bars of a sheet, and propose what the user is asked about them.

    find(pages)   the content of staves.json and of proposal.json, as FORMATS.md describes them

``systems`` joins staves, ``bars`` and ``marks`` read what is in and over them, ``tracks`` follows each
track through the sheet, and ``instruments`` and ``tuning`` say what plays it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .bars import find_bars
from .drums import looks_like_drums
from .instruments import display_names, kind_of_track, low_enough, strings_of, usual_strings
from .lines import single_lines, staves_of
from .marks import find_title, read_marks
from .page import Page
from .systems import Bar, Row, System, systems_of
from .tracks import Shown, Track, find_tracks
from .tuning import (
    beside_lines,
    capo_in,
    compared,
    is_tuning,
    lowest_note,
    nearest,
    printed_tunings,
    tuning_of,
)
from .unprinted import USUAL as USUAL_TIME
from .unprinted import time_that_fits
from .words import Word

USUAL_TEMPO = 120
NOT_FIVE = "There is a staff with fewer than four lines, such as that of a tambourine. It was not read."
FRETTED = ("guitar", "bass")


@dataclass
class Part:
    """A track of the sheet with everything the question says about it."""

    id: str
    track: Track
    staves: list[str]
    kind: str
    said: bool  # does the sheet say which instrument it is?
    name: str = ""
    strings: list[int] | None = None
    printed: bool = False  # is the tuning on the sheet?
    capo: int = 0
    assumed: list[dict] = field(default_factory=list)


def find(pages: list[Page]) -> tuple[dict, dict]:
    """What staves.json and proposal.json hold."""
    systems = [system for system in systems_of(pages) if add_bars(system)]
    if not systems:
        found = {"title": None, "staves": [], "systems": [], "bars": [], "doubts": []}
        value = {"tempo": USUAL_TEMPO, "tracks": []}
        return found, {"value": value, "staves": [], "assumed": [], "picture": None, "unsure": []}
    systems[-1].bars[-1].double = False  # two lines at the very end are a final line, thick or not
    read_marks(systems)
    tracks, shown = find_tracks(systems)
    parts = parts_of(tracks)
    find_drums(parts, shown)
    name_parts(parts, systems[0])
    tune_parts(parts, shown)
    found = {
        "title": find_title(systems, pages),
        "staves": [staff for part in parts for staff in staff_entries(part)],
        "systems": system_entries(shown, parts),
        "bars": [entry for i, system in enumerate(systems) for entry in bar_entries(system, i)],
    }
    found["doubts"] = doubts_of(shown, parts, found["systems"])
    untimed = bars_without_time(systems)
    fits = time_that_fits(pages, found, untimed) if untimed else None
    for bar in found["bars"][:untimed]:
        bar["time"] = list(fits or USUAL_TIME)
    return found, proposal(shown, parts, found, no_time_text(fits) if untimed else None)


def bars_without_time(systems: Sequence[System]) -> int:
    """How many bars there are before the first printed time signature."""
    count = 0
    for bar in (bar for system in systems for bar in system.bars):
        if bar.times:
            break
        count += bar.count
    return count


def add_bars(system: System) -> bool:
    system.bars = find_bars(system)
    return bool(system.bars)


# --- the tracks ------------------------------------------------------------------


def parts_of(tracks: Sequence[Track]) -> list[Part]:
    parts, count = [], 0
    for i, track in enumerate(tracks, 1):
        ids = [f"s{count + k}" for k in range(1, len(track.kinds) + 1)]
        count += len(ids)
        parts.append(Part(f"t{i}", track, ids, *kind_of_track(track)))
    return parts


def find_drums(parts: Sequence[Part], shown: Sequence[Shown]) -> None:
    """Drums that have the clef of a guitar, and no name that says so."""
    for i, part in enumerate(parts):
        if part.said or part.kind != "guitar" or [kind for kind, _ in part.track.kinds] != ["staff"]:
            continue
        rows = [(s.system.page, s.rows_of(g)[0]) for s in shown for g in s.groups if g.track == i]
        if looks_like_drums((page.symbols, row.top, row.bottom) for page, row in rows):
            part.kind = "drums"


def head_of(system: System) -> list[Word]:
    """What is written over the first system of a sheet."""
    return [w for w in system.words if w.upright and w.y1 < system.top]


def name_parts(parts: Sequence[Part], first: System) -> None:
    head = [w.text for w in head_of(first) if not is_tuning(w.text)]
    names = display_names([p.track for p in parts], [p.kind for p in parts], head)
    for part, name in zip(parts, names, strict=True):
        part.name = name
        if not part.said:
            shown = part.kind.replace("_", " ")
            text = f"The sheet does not say for certain what {name} is, so it was taken as {shown}."
            part.assumed.append({"what": "kind", "track": part.id, "text": text})


def tune_parts(parts: Sequence[Part], shown: Sequence[Shown]) -> None:
    """Give every track with strings its tuning: printed, found by comparing, or the usual one."""
    stringed = [p for p in parts if strings_of(p.track) or p.kind in FRETTED]
    printed = tunings_by_part(stringed, head_of(shown[0].system))
    for part in stringed:
        i = parts.index(part)
        rows = [
            (s.system, [s.system.rows[r] for r in g.rows]) for s in shown for g in s.groups if g.track == i
        ]
        usual = usual_strings(part.kind, strings_of(part.track))
        if not strings_of(part.track):
            usual = low_enough(part.kind, usual, lowest_note(rows))
        part.capo = capo_of(part, len(stringed) == 1, rows, shown[0].system)
        part.strings = printed.get(part.id) or letters_of(rows, usual)
        part.printed = part.strings is not None
        if part.strings:
            continue
        found, certain = by_comparing(rows, usual, part.capo)
        part.strings = found or usual
        if not certain:
            text = f"The tuning of {part.name} is not printed, so the usual one was taken."
            if part.strings != usual:
                text = f"The tuning of {part.name} is not printed, and only a few notes show it."
            part.assumed.append({"what": "tuning", "track": part.id, "text": text})


def tunings_by_part(parts: Sequence[Part], head: Sequence[Word]) -> dict[str, list[int]]:
    """The tunings in the head of the sheet, by the name over each, or else in order."""
    found = printed_tunings(head)
    pairs = []
    for printed in found:
        name = printed.name.lower()
        same = [
            p for p in parts if name and (p.name.lower() == name or name in map(str.lower, p.track.names))
        ]
        pairs += [(printed, same[0])] if len(same) == 1 else []
    if len(pairs) < len(found) and len(found) == len(parts):
        pairs = list(zip(found, parts, strict=True))
    if not pairs and len(found) == 1:  # the number of its letters may tell whose it is
        fit = [p for p in parts if strings_of(p.track) == len(found[0].letters)]
        pairs = [(found[0], fit[0])] if len(fit) == 1 else []
    result = {}
    for printed, part in pairs:
        # A synthesizer may be played on the strings of a bass, and the tuning then says so.
        kind = "bass" if printed.word.text.lower().startswith("bass") else part.kind
        strings = tuning_of(printed, usual_strings(kind, strings_of(part.track)))
        if strings:
            result[part.id] = strings
    return result


def letters_of(rows: Sequence[tuple[System, list[Row]]], usual: list[int]) -> list[int] | None:
    """The tuning written at the left of the lines of a tab."""
    for system, group in rows:
        for row in group:
            letters = beside_lines(system, row) if row.kind == "tab" else []
            if len(letters) == len(usual):
                return nearest(letters, usual)
    return None


def by_comparing(
    rows: Sequence[tuple[System, list[Row]]], usual: list[int], capo: int
) -> tuple[list[int] | None, bool]:
    pairs = []
    for system, group in rows:
        staff = next((r for r in group if r.kind == "staff"), None)
        tab = next((r for r in group if r.kind == "tab" and r.strings == len(usual)), None)
        if staff and tab:
            pairs.append((system, staff, tab))
    return compared(pairs, usual, capo)


def capo_of(part: Part, alone: bool, rows: Sequence[tuple[System, list[Row]]], first: System) -> int:
    """The capo written over the staves of a track, or in the head of a sheet with one such track."""
    for system, group in rows:
        over = max((r.bottom for r in system.rows if r.bottom < group[0].top), default=system.zone[0])
        near = [w for w in system.words if w.upright and over < w.y < group[0].top]
        if fret := capo_in(near):
            return fret
    return (capo_in(head_of(first)) or 0) if alone else 0


# --- what is written -------------------------------------------------------------


def staff_entries(part: Part) -> list[dict]:
    entries = []
    for staff, (kind, strings) in zip(part.staves, part.track.kinds, strict=True):
        entry = {"id": staff, "kind": "drums" if part.kind == "drums" else kind, "name": part.name}
        tuning = part.strings if strings and part.printed else None
        entries.append({**entry, "strings": strings, "tuning": tuning, "capo": part.capo})
    return entries


def system_entries(shown: Sequence[Shown], parts: Sequence[Part]) -> list[dict]:
    entries, first = [], 0
    for each in shown:
        system = each.system
        staves = {}
        for group in each.groups:
            for row, k in zip(each.rows_of(group), group.staves, strict=True):
                place = {"lines": [round(y, 2) for y in row.staff.lines]}
                place |= {"x0": round(row.staff.x0, 2), "x1": round(row.staff.x1, 2)}
                staves[parts[group.track].staves[k]] = place
        bars = sum(b.count for b in system.bars)
        entries.append(
            {
                "page": system.page.number,
                "top": round(system.top, 2),
                "bottom": round(system.bottom, 2),
                "staves": staves,
                "first": first,
                "bars": bars,
                "unsure": any(g.unsure for g in each.groups),
            }
        )
        first += bars
    return entries


def bar_entries(system: System, index: int) -> list[dict]:
    """The bars of a system. A rest of several bars is as many of them, side by side."""
    entries = []
    for bar in system.bars:
        wide = (bar.x1 - bar.x0) / bar.count
        for k in range(bar.count):
            entry = {
                "number": bar.number + k,
                "system": index,
                "x0": round(bar.x0 + k * wide, 2),
                "x1": round(bar.x0 + (k + 1) * wide, 2),
                "time": list(bar.time),
            }
            if bar.count > 1:
                entry["empty"] = bar.count
            entries.append(entry | marks_of(bar, first=k == 0, last=k == bar.count - 1))
    return entries


def marks_of(bar: Bar, first: bool, last: bool) -> dict:
    marks: dict = {}
    if first and bar.tempo:
        marks["tempo"] = bar.tempo
    if first and bar.section:
        marks["section"] = bar.section
    if first and bar.repeat_start:
        marks["repeat_start"] = True
    if last and bar.repeat_end:
        marks["repeat_end"] = bar.repeat_end
    if bar.endings:
        marks["endings"] = bar.endings
    if last and bar.double:
        marks["double"] = True
    return marks


def doubts_of(shown: Sequence[Shown], parts: Sequence[Part], entries: Sequence[dict]) -> list[dict]:
    """Every bar where it is a guess which track a staff belongs to, or that may be one too many or too few."""
    doubts: list[dict] = []
    for each, entry in zip(shown, entries, strict=True):
        for group in (g for g in each.groups if g.unsure):
            part = parts[group.track]
            for bar in range(entry["first"], entry["first"] + entry["bars"]):
                doubt = {"id": f"d{len(doubts) + 1}", "staff": part.staves[group.staves[0]], "bar": bar}
                text = f"Some staves are hidden here. That this one is {part.name} is a guess."
                doubts.append({**doubt, "reason": "staves", "text": text})
        if each.system.order_unsure:
            text = "Lines stand side by side on this page, and nothing says which is played first."
            doubts += on_every_bar(each, parts, entry, text, len(doubts))
        for x, said in each.system.jumps:
            bar = entry["first"] + sum(b.count for b in each.system.bars if b.x1 <= x)
            staff = parts[each.groups[0].track].staves[each.groups[0].staves[0]]
            place = {"staff": staff, "bar": min(bar, entry["first"] + entry["bars"] - 1)}
            text = f"The tab has no place for this sign: {said.rstrip('.')}."
            doubts.append({"id": f"d{len(doubts) + 1}", **place, "reason": "sign", "text": text})
        if each.system.miscounted:
            printed, counted = each.system.miscounted
            text = f"The next line begins with bar {printed} and not {counted}: this one has other bars."
            doubts += on_every_bar(each, parts, entry, text, len(doubts))
    return doubts


def on_every_bar(each: Shown, parts: Sequence[Part], entry: dict, text: str, before: int) -> list[dict]:
    """The same doubt about the bars of a line, for all its tracks. ``before``: how many doubts there are."""
    places = [
        (parts[group.track].staves[group.staves[0]], bar)
        for group in each.groups
        for bar in range(entry["first"], entry["first"] + entry["bars"])
    ]
    return [
        {"id": f"d{i}", "staff": staff, "bar": bar, "reason": "bars", "text": text}
        for i, (staff, bar) in enumerate(places, before + 1)
    ]


# --- the question ----------------------------------------------------------------


def no_time_text(fits: tuple[int, int] | None) -> str:
    if fits is None:
        return "No time signature is printed at the start, so 4/4 was taken."
    time = f"{fits[0]}/{fits[1]}"
    return f"No time signature is printed at the start. The bars add up to {time}, so that was taken."


def proposal(shown: Sequence[Shown], parts: Sequence[Part], found: dict, no_time: str | None) -> dict:
    tempo = next((b["tempo"] for b in found["bars"] if "tempo" in b), None)
    assumed = [item for part in parts for item in part.assumed]
    if tempo is None:
        text = f"No tempo is printed, so {USUAL_TEMPO} was taken."
        assumed.insert(0, {"what": "tempo", "track": None, "text": text})
    if any(
        single_lines(page, staves_of(page))
        for page in {id(s.system.page): s.system.page for s in shown}.values()
    ):
        assumed.append({"what": "staves", "track": None, "text": NOT_FIVE})
    if no_time:
        assumed.append({"what": "time", "track": None, "text": no_time})
    tracks = [
        {
            "id": part.id,
            "name": part.name,
            "kind": part.kind,
            "staves": part.staves,
            "strings": part.strings,
            "capo": part.capo,
        }
        for part in parts
    ]
    return {
        "value": {"tempo": tempo or USUAL_TEMPO, "tracks": tracks},
        "staves": [{k: staff[k] for k in ("id", "kind", "strings")} for staff in found["staves"]],
        "assumed": assumed,
        "picture": picture_of(shown, found["systems"]),
        "unsure": [i for i, entry in enumerate(found["systems"]) if entry["unsure"]],
    }


def picture_of(shown: Sequence[Shown], entries: Sequence[dict]) -> dict:
    """Where the first system with the most staves is, with some room for what stands around it."""
    most = max(len(entry["staves"]) for entry in entries)
    i = next(i for i, entry in enumerate(entries) if len(entry["staves"]) == most)
    system, entry = shown[i].system, entries[i]
    room = 5 * system.space
    return {
        "page": entry["page"],
        "top": round(max(system.top - 2 * room, 0), 2),
        "bottom": round(min(system.bottom + room, system.page.height), 2),
        "staves": {k: [v["lines"][0], v["lines"][-1]] for k, v in entry["staves"].items()},
    }
