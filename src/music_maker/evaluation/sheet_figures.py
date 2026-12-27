"""The figures of a folder of sheets: added up, shown, and compared with the recorded ones."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

from ..storage import read_json, write_json
from .sheet_bars import ELEMENTS
from .sheet_marks import AROUND
from .sheets import KINDS, LAYOUTS, STROKES, As, Figures, Group, Outcome, add

# In the folder that was measured, because it says how each sheet was read. Git leaves it out.
RECORD = "sheet-figures{}.json"  # with how the pages were read, when that was from pictures
BARS = (
    "Track, sheet",
    "Bars",
    "Right",
    "Share",
    "Wrong, marked",
    "Wrong, not marked",
    "Right, but marked",
)
NAMES = ("Track, sheet", *(name.capitalize() for name in ELEMENTS))
AROUND_NAMES = ("Sheets", "Times", "Keys", "Tempo", "Repeats", "Endings", "Sections")
STRINGS = ("Sheets", "Tunings right", "Wrong, and said to be assumed", "Wrong, without a word")
APART = "Kept apart from the writing of the rules"

Groups = dict[Group, Figures]


def totals(outcomes: Iterable[Outcome], kept_apart: bool) -> Groups:
    """The figures by kind of track and kind of sheet, in one order."""
    found: Groups = {}
    for outcome in outcomes:
        if outcome.kept_apart == kept_apart:
            for group, figures in outcome.groups.items():
                add(found.setdefault(group, {}), figures)
    sheets = [name for name, *_ in LAYOUTS.values()]
    order = sorted(found, key=lambda group: (KINDS.index(group[0]), sheets.index(group[1])))
    return {group: found[group] for group in order}


def tables(outcomes: Sequence[Outcome]) -> Iterator[tuple[str, tuple[str, ...], list[list[str]]]]:
    """The title, the columns and the rows of every table: bars and elements, twice if some are kept apart."""
    for apart in (False, True):
        groups = totals(outcomes, apart)
        if not groups:
            continue
        everything: Figures = {}
        for figures in groups.values():
            add(everything, figures)
        named = [(", ".join(group), figures) for group, figures in groups.items()] + [("all", everything)]
        title = APART if apart else "Sheets"
        yield f"{title}, by bar", BARS, [[name, *bar_cells(figures["bars"])] for name, figures in named]
        yield (
            f"{title}, by element",
            NAMES,
            [[name, *(cell(figures[e]) for e in ELEMENTS)] for name, figures in named],
        )
    yield from around_tables(outcomes)


def around_tables(outcomes: Sequence[Outcome]) -> Iterator[tuple[str, tuple[str, ...], list[list[str]]]]:
    """What stands around the notes, and the tunings that the program took by itself."""
    marks, strings = [], []
    for apart, name in ((False, "used for the rules"), (True, "kept apart")):
        some = [outcome for outcome in outcomes if outcome.kept_apart == apart]
        total, tunings = around(some), {"": [0, 0, 0]}
        for outcome in some:
            add(tunings, {"": outcome.strings})
        if any(map(any, total.values())):
            marks.append([name, *(cell(total.get(e, [0, 0, 0])) for e in AROUND)])
        if any(tunings[""]):
            strings.append([name, *(f"{n:,}" for n in tunings[""])])
    if marks:
        yield "Around the notes", AROUND_NAMES, marks
    if strings:
        yield "Strings and capo, before anyone corrects them", STRINGS, strings


def around(outcomes: Iterable[Outcome]) -> Figures:
    total: Figures = {}
    for outcome in outcomes:
        add(total, outcome.around)
    return total


def bar_cells(bars: Sequence[int]) -> list[str]:
    right, marked, not_marked, needless = bars
    count = right + marked + not_marked
    return [
        f"{count:,}",
        f"{right:,}",
        f"{right / count:.2%}",
        *(f"{n:,}" for n in (marked, not_marked, needless)),
    ]


def cell(counts: Sequence[int]) -> str:
    """How many were right, then with their signs those missed and those invented."""
    right, missed, invented = counts
    if not any(counts):
        return ""
    return f"{right:,}" + (f" -{missed:,}" if missed else "") + (f" +{invented:,}" if invented else "")


def markdown(outcomes: Sequence[Outcome]) -> str:
    """The tables as in the terminal, for docs/evaluation.md. They name no sheet."""
    lines = []
    for title, columns, rows in tables(outcomes):
        lines += [
            f"{title}:",
            "",
            "| " + " | ".join(columns) + " |",
            "| --- |" + " --- |" * (len(columns) - 1),
        ]
        lines += ["| " + " | ".join(row) + " |" for row in rows] + [""]
    return "\n".join(lines)


def wrong_bars(outcomes: Iterable[Outcome], marked: bool) -> list[str]:
    """One line for each wrong bar, or for a sheet of which every bar is lost."""
    lines = []
    for outcome in outcomes:
        if outcome.problem:
            lines += [] if marked else [f"{outcome.name}, every bar: {outcome.problem}"]
            continue
        lines += [
            f"{outcome.name}, bar {bar['bar']}, {bar['track']}: {bar['reason']}"
            for bar in outcome.wrong
            if bar["marked"] == marked
        ]
    return lines


# --- the record --------------------------------------------------------------------


def recorded(folder: Path, how: As = STROKES) -> dict[str, Outcome]:
    """What was found in each sheet when it was recorded, by its name."""
    file = folder / RECORD.format(how)
    kept = read_json(file) if file.exists() else {"sheets": {}}
    around, strings = kept.get("around", {}), kept.get("strings", {})
    return {
        name: Outcome(
            name,
            False,
            groups={tuple(group.split(", ")): figures for group, figures in groups.items()},
            around=around.get(name, {}),
            strings=strings.get(name, [0, 0, 0]),
        )
        for name, groups in kept["sheets"].items()
    }


def record(folder: Path, outcomes: Iterable[Outcome], how: As = STROKES) -> Path:
    """Keep the figures of these sheets. Those of sheets that were not measured now stay."""
    kept = {name: outcome for name, outcome in recorded(folder, how).items() if (folder / name).exists()}
    kept |= {outcome.name: outcome for outcome in outcomes}
    kept = dict(sorted(kept.items()))
    sheets = {name: {", ".join(k): v for k, v in o.groups.items()} for name, o in kept.items()}
    around, strings = ({name: getattr(o, what) for name, o in kept.items()} for what in ("around", "strings"))
    file = folder / RECORD.format(how)
    write_json(file, {"sheets": sheets, "around": around, "strings": strings})
    return file


def worse(before: dict[str, Outcome], outcomes: Iterable[Outcome]) -> list[str]:
    """What fell below the recorded figures, on the sheets that both hold."""
    both = [outcome for outcome in outcomes if outcome.name in before]
    old = [replace(before[o.name], kept_apart=o.kept_apart) for o in both]
    lines = []
    for apart in (False, True):
        then, now = totals(old, apart), totals(both, apart)
        said = ", kept apart" if apart else ""
        for group in (group for group in now if group in then):
            lines += [f"{', '.join(group)}{said}: {line}" for line in fallen(then[group], now[group])]
        then, now = (around([o for o in some if o.kept_apart == apart]) for some in (old, both))
        for name in (name for name in now if name in then):
            lines += [f"around the notes{said}: {line}" for line in less(name, then[name], now[name])]
    return lines


def less(what: str, old: Sequence[int], now: Sequence[int]) -> Iterator[str]:
    if share(now[0], sum(now)) < share(old[0], sum(old)):
        yield f"{what} {old[0]:,} of {sum(old):,} before, {now[0]:,} of {sum(now):,} now"


def fallen(then: Figures, now: Figures) -> Iterator[str]:
    for (what, old, old_count), (_, new, count) in zip(shares(then), shares(now), strict=True):
        if share(new, count) < share(old, old_count):
            yield f"{what} {old:,} of {old_count:,} before, {new:,} of {count:,} now"


def shares(figures: Figures) -> Iterator[tuple[str, int, int]]:
    """How many are right and out of how many, where what is invented counts as wrong."""
    right, marked, not_marked, _ = figures["bars"]
    count = right + marked + not_marked
    yield "bars entirely right", right, count
    yield "bars right or marked", right + marked, count
    for name in ELEMENTS:
        yield name, figures[name][0], sum(figures[name])


def share(right: int, count: int) -> Fraction:
    """Nothing to find and nothing invented is as good as everything right."""
    return Fraction(right, count) if count else Fraction(1)
