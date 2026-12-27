"""Read what every staff of a sheet plays: the content of notes.json, as FORMATS.md describes it.

    read(pages, staves, report)

Every staff is read by itself, because which staves make a track is for the user to say. Only the
playing signs are shared by a staff and the tab under it: they are printed once and hold for both.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from itertools import groupby

from . import labels, leftover, rhythm, signs, tab, written
from .arcs import arcs_of, on_tab
from .beats import Group, beats_of
from .drums import sounds_of
from .filling import bar_rest
from .in_line import apart, moments_of
from .labels import Label
from .lengths import bar_ticks
from .notation import notation_of
from .numbers import columns_of, numbers_of, style_of
from .page import Page
from .pitches import Pitches
from .reading import BarNotes, Row, Space
from .same_again import doubts_again, same_again
from .strokes import without_signs
from .systems import TAB_LINES

# A tab shows lengths when it has more stems than this for each of its beats.
FEW_STEMS = 0.15
OUT_OF_LINE = "Notes that stand in line on two staves do not start together here: some lengths are wrong."

Report = Callable[[float, str], None]


@dataclass
class Readers:
    """What is remembered of each staff from one system to the next."""

    written: dict[str, written.State] = field(default_factory=lambda: defaultdict(written.State))
    tabs: dict[str, tab.State] = field(default_factory=lambda: defaultdict(tab.State))


def read(
    pages: Sequence[Page],
    staves: dict,
    report: Report = lambda fraction, message: None,
    systems: int | None = None,
) -> dict:
    """The notes of every staff, bar by bar, and what is doubtful in them. ``systems``: only so many."""
    count = len(staves["systems"]) if systems is None else systems
    by_system = [list(groups_of(rows_of(pages, staves, i))) for i in range(count)]
    groups = [group for own in by_system for group in own]
    sounds = sounds_of(pages)
    for group in groups:
        group.sounds = sounds
    texts = [labels.labels_of(group) for group in groups]
    leave_out_signs(pages, groups, texts)
    readers = Readers()
    look_at_tabs([group.tab for group in groups if group.tab], readers)
    found: dict[str, list] = {staff["id"]: [None] * len(staves["bars"]) for staff in staves["staves"]}
    keys = {name: [None] * len(bars) for name, bars in found.items()}
    clefs = {name: [None] * len(bars) for name, bars in found.items()}
    doubts: list[dict] = []
    for i, own in enumerate(by_system):
        report(0.8 * i / count, f"system {i + 1} of {count}")
        silence(staves, staves["systems"][i], found)
        for group in own:
            for row, bars in read_group(group, readers):
                doubts += keep(found[row.staff["id"]], row, bars)
            if group.staff and group.staff.staff["kind"] == "staff":
                name = group.staff.staff["id"]
                keep_signatures(readers.written[name].pitches, staves, i, keys[name], clefs[name])
        doubts += out_of_line(own, found)
    report(0.8, "playing signs")
    habits = signs.habits_of(groups, texts)
    for group, labels_here in zip(groups, texts, strict=True):
        signs.read(group, labels_here, habits)
    copies = same_again(groups, found, [tuple(bar["time"]) for bar in staves["bars"]])
    for _, own in groupby(groups if systems is None else (), key=lambda group: group.page.number):
        leftover.not_used(list(own), found)
    doubts += [doubt for group in groups for doubt in doubts_in(group)]
    doubts += doubts_again(doubts, copies)
    order = {staff["id"]: i for i, staff in enumerate(staves["staves"])}
    doubts.sort(key=lambda d: (d["bar"], order[d["staff"]], d.get("start", -1)))
    octaves = {staff: clef.octave for staff, state in readers.written.items() if (clef := state.pitches.clef)}
    return {
        "staves": found,
        "doubts": [{"id": f"n{i}", **d} for i, d in enumerate(doubts, 1)],
        # A clef with an 8 under it: the pitches of this staff are already an octave lower.
        "octaves": {staff: octave for staff, octave in octaves.items() if octave},
        "keys": {staff: own for staff, own in keys.items() if any(key is not None for key in own)},
        "clefs": {staff: own for staff, own in clefs.items() if any(own)},
    }


def keep(found: list, row: Row, bars: Sequence[BarNotes]) -> list[dict]:
    """Put the bars of a row in their place in the sheet. Returns their doubts."""
    doubts = []
    for space, bar in zip(row.bars, bars, strict=True):
        without_clef(bar)
        found[space.index] = {"voices": bar.voices} | ({"estimated": True} if bar.estimated else {})
        doubts += [{"staff": row.staff["id"], "bar": space.index, **doubt} for doubt in bar.doubts]
    return doubts


def keep_signatures(pitches: Pitches, staves: dict, system: int, keys: list, clefs: list) -> None:
    """Put the key and the clef of every bar of a system in their place, also of those it only counts."""
    first = staves["systems"][system]["first"]
    for index in range(first, first + staves["systems"][system]["bars"]):
        bar = staves["bars"][index]
        if signature := pitches.signature(bar["x0"], bar["x1"]):
            keys[index], clefs[index] = signature


# --- the rows ----------------------------------------------------------------------


def rows_of(pages: Sequence[Page], staves: dict, index: int) -> list[Row]:
    """The staves of one system from the top, with the bars that hold notes."""
    system = staves["systems"][index]
    page = pages[system["page"] - 1]
    by_id = {staff["id"]: staff for staff in staves["staves"]}
    first = system["first"]
    bars = tuple(
        Space(i, bar["x0"], bar["x1"], tuple(bar["time"]))
        for i, bar in enumerate(staves["bars"][first : first + system["bars"]], first)
        if not bar.get("empty")
    )
    shown = sorted(
        ((by_id[k], place) for k, place in system["staves"].items() if place["lines"]),
        key=lambda s: s[1]["lines"][0],
    )
    rows = []
    for i, (staff, place) in enumerate(shown):
        lines = tuple(place["lines"])
        over = shown[i - 1][1]["lines"][-1] if i else 0.0
        under = shown[i + 1][1]["lines"][0] if i + 1 < len(shown) else page.height
        top = (over + lines[0]) / 2 if i else over_system(staves, index)
        bottom = (under + lines[-1]) / 2 if i + 1 < len(shown) else under_system(staves, index, page)
        rows.append(Row(page, staff, lines, place["x0"], place["x1"], bars, top, bottom))
    return rows


def over_system(staves: dict, index: int) -> float:
    """Half way to the system over this one, or the edge of the page."""
    here = staves["systems"][index]
    over = [s["bottom"] for s in in_column(staves, here) if s["bottom"] < here["top"]]
    return (max(over) + here["top"]) / 2 if over else 0.0


def under_system(staves: dict, index: int, page: Page) -> float:
    here = staves["systems"][index]
    under = [s["top"] for s in in_column(staves, here) if s["top"] > here["bottom"]]
    return (min(under) + here["bottom"]) / 2 if under else page.height


def in_column(staves: dict, here: dict) -> list[dict]:
    """The systems of a page that are not beside this one, as on a sheet with two pages."""

    def ends(system: dict) -> tuple[float, float]:
        places = system["staves"].values()
        return min(place["x0"] for place in places), max(place["x1"] for place in places)

    left, right = ends(here)
    same_page = [s for s in staves["systems"] if s["page"] == here["page"]]
    return [s for s in same_page if ends(s)[0] < right and left < ends(s)[1]]


def groups_of(rows: Sequence[Row]) -> Iterator[Group]:
    """Each staff with the tab right under it, and every other staff alone."""
    spaces = [row.space for row in rows if row.staff["kind"] != "tab"]
    i = 0
    while i < len(rows):
        row = rows[i]
        after = rows[i + 1] if i + 1 < len(rows) else None
        pair = row.staff["kind"] == "staff" and after is not None and after.staff["kind"] == "tab"
        last = after if pair and after else row
        above = rows[i - 1].lines[-1] if i else 2 * row.top - row.lines[0] if row.top else 0.0
        is_tab = row.staff["kind"] == "tab"
        yield Group(
            page=row.page,
            staff=None if is_tab else row,
            tab=row if is_tab else after if pair else None,
            unit=min(spaces, default=row.space / TAB_LINES) if is_tab else row.space,
            above=above,
            below=last.bottom,
        )
        i += 2 if pair else 1


def leave_out_signs(pages: Sequence[Page], groups: Sequence[Group], texts: Sequence[list[Label]]) -> None:
    """Let the rows be read from pages without the strokes of the playing signs. The signs see them all."""
    hooks = [label.hook for labels_here in texts for label in labels_here if label.hook]
    without = {id(page): without_signs(page, hooks) for page in pages}
    for group in groups:
        group.staff = replace(group.staff, page=without[id(group.page)]) if group.staff else None
        group.tab = replace(group.tab, page=without[id(group.page)]) if group.tab else None


def look_at_tabs(rows: Sequence[Row], readers: Readers) -> None:
    """Whether a tab shows lengths, which one of its rows alone may not tell: it may hold whole notes only,
    and an arrow over the strings looks like a stem."""
    stems, columns, rings = Counter(), Counter(), Counter()
    for staff, own in groupby(sorted(rows, key=lambda r: r.staff["id"]), key=lambda r: r.staff["id"]):
        readers.tabs[staff].style = style_of(own)
    for row in rows:
        notation, staff = notation_of(row.page), row.staff["id"]
        stems[staff] += len(rhythm.stems_of_tab(notation, notation.staff_of(row)))
        here = columns_of(numbers_of(row, readers.tabs[staff].style))
        columns[staff] += len(here)
        rings[staff] += sum(column.ring for column in here)
    for staff in columns:
        readers.tabs[staff].stems = stems[staff] > FEW_STEMS * columns[staff]
        readers.tabs[staff].rings = rings[staff] > 0


# --- one group ---------------------------------------------------------------------


def read_group(group: Group, readers: Readers) -> Iterator[tuple[Row, list[BarNotes]]]:
    """The bars of a staff and of the tab under it, without their playing signs."""
    staff_bars: list[BarNotes] = []
    group.notation = notation_of(group.row.page)
    if group.staff:
        state = readers.written[group.staff.staff["id"]]
        state.sounds = group.sounds
        staff_bars = written.read_row(group.staff, state)
        yield group.staff, staff_bars
    if group.tab:
        state = readers.tabs[group.tab.staff["id"]]
        group.numbers = numbers_of(group.tab, state.style)
        group.joined = list(on_tab(group.tab, arcs_of(group.page, group.unit), group.numbers, group.unit))
        state.arcs = state.arcs or any(j.last is None or j.last.bracket == "(" for j in group.joined)
        group.tab_bars = tab.read_row(group.tab, group.numbers, group.joined, state, group.unit)
        yield group.tab, list(group.tab_bars)
    group.beats = beats_of(staff_bars, group.tab_bars, group.numbers, group.unit)


def out_of_line(groups: Sequence[Group], found: dict[str, list]) -> list[dict]:
    """A doubt for each bar of a system whose staves do not agree about when their notes start."""
    rows = [group.rows[0] for group in groups]  # a tab under a staff takes its lengths from there
    doubts = []
    for space in rows[0].bars if len(rows) > 1 else ():
        bars = [moments_of(found[row.staff["id"]][space.index]) for row in rows]
        doubts += [
            {"staff": rows[i].staff["id"], "bar": space.index, "reason": "length", "text": OUT_OF_LINE}
            for i in apart(bars, min(group.unit for group in groups))
        ]
    return doubts


def silence(staves: dict, system: dict, found: dict[str, list]) -> None:
    """A rest for every bar of the staves that a system shows, also for those it only counts."""
    for index in range(system["first"], system["first"] + system["bars"]):
        full = bar_ticks(tuple(staves["bars"][index]["time"]))
        for staff in system["staves"]:
            found[staff][index] = {"voices": [[bar_rest(full)]]}


def without_clef(bar: BarNotes) -> None:
    """Notes of a staff that has never shown a clef have no pitch, so they cannot be written."""
    beats = [beat for voice in bar.voices for beat in voice]
    if any("pitch" in note and note["pitch"] is None for beat in beats for note in beat["notes"]):
        bar.doubts.append({"reason": "sign", "text": "No clef was found, so the notes here are not known."})
        for beat in beats:
            beat["notes"] = [n for n in beat["notes"] if "pitch" not in n or n["pitch"] is not None]


def doubts_in(group: Group) -> list[dict]:
    """The signs of a group that were not understood, with the bar and the beat they are at."""
    row, doubts = group.row, []
    for x, text in group.doubts:
        bar = min(row.bars, key=lambda b: max(b.x0 - x, x - b.x1, 0))
        doubt = {"staff": row.staff["id"], "bar": bar.index, "reason": "sign", "text": text}
        beat = group.nearest(x)
        if beat and row.bars[beat.bar] is bar:
            doubt["start"] = beat.entries[-1]["start"]
        if doubt not in doubts:
            doubts.append(doubt)
    return doubts
