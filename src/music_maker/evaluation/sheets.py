"""How well sheets are read, on a folder of them whose content is known.

    found, others = sheets_in(folder)
    outcomes = list(measure(spread(found, 60)))

docs/evaluation.md describes such a folder. ``sheet_figures`` adds the outcomes up. With an ``As`` the
same sheets are read from pictures of their pages.
"""

from __future__ import annotations

import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

from ..sheet import notes, score, staves
from ..sheet.page import Page
from ..sheet.pictures import Pictures
from ..sheet.vector import read_pdf
from ..storage import read_json
from .sheet_bars import Shown, Voices, compare
from .sheet_marks import compare_marks, compare_strings
from .sheet_pictures import as_pictures

KINDS = ("guitar", "bass", "piano", "drums", "other")
# By the name in the description of a sheet: what it is called, and whether it has a staff and a tab.
LAYOUTS = {
    "both": ("staff and tab", True, True),
    "staff": ("staff", True, False),
    "stems": ("tab with stems", False, True),
    "tab": ("tab alone", False, True),
}

Group = tuple[str, str]  # a kind of track, and a kind of sheet
# For each element of a bar: how many were right, missed and invented. For "bars": how many were right,
# wrong with a mark, wrong without one, and right with a mark.
Figures = dict[str, list[int]]


class SheetProblem(Exception):
    """The folder is not as docs/evaluation.md says."""


@dataclass(frozen=True)
class Sheet:
    path: Path
    name: str  # its path in the folder
    layout: str
    content: Path
    kept_apart: bool = False
    left_out: frozenset[str] = frozenset()
    plain_crosses: bool = False


@dataclass(frozen=True)
class As:
    """How the pages are read: from what draws them, or from pictures with so many dots to an inch."""

    dpi: int = 0
    quality: int = 0  # of a JPEG, and 0 for a picture that keeps every pixel

    def __str__(self) -> str:
        return "" if not self.dpi else f"-{self.dpi}" + (f"-jpeg-{self.quality}" if self.quality else "")


@dataclass
class Outcome:
    """What was found in one sheet."""

    name: str
    kept_apart: bool
    problem: str | None = None  # why no bar of it could be compared
    groups: dict[Group, Figures] = field(default_factory=dict)
    wrong: list[dict] = field(default_factory=list)  # "bar", "track", "reason", "marked"
    around: Figures = field(default_factory=dict)  # what stands around the notes, by element
    strings: list[int] = field(default_factory=lambda: [0, 0, 0])  # see compare_strings
    in_own_key: int = 0  # staves that are written higher or lower than they sound


STROKES = As()

# --- the folder --------------------------------------------------------------------


def sheets_in(folder: Path) -> tuple[list[Sheet], int]:
    """The sheets whose content is known, and how many others there are."""
    paths = sorted(folder.rglob("*.pdf"))
    found = [sheet for path in paths if (sheet := described(path, folder))]
    return found, len(paths) - len(found)


def described(path: Path, folder: Path) -> Sheet | None:
    files = (path.with_suffix(".content.json"), path.with_suffix(".json"))
    about = next((read_json(file) for file in files if file.exists()), {})
    if "piece" not in about:
        return None
    name, layout = path.relative_to(folder).as_posix(), about.get("layout")
    content = folder / f"{about['piece']}.json"
    if layout not in LAYOUTS:
        raise SheetProblem(f"The layout of {name} is {layout!r}. It must be one of: {', '.join(LAYOUTS)}.")
    if not content.exists():
        raise SheetProblem(f"The content of {name} is missing: {content}")
    left_out = frozenset(about.get("left_out", ()))
    apart, crosses = (about.get(key, False) for key in ("kept_apart", "plain_crosses"))
    return Sheet(path, name, layout, content, apart, left_out, crosses)


def spread(sheets: Sequence[Sheet], number: int) -> list[Sheet]:
    """So many sheets from all over the folder, always the same ones."""
    if number >= len(sheets):
        return list(sheets)
    return [sheets[i * len(sheets) // number] for i in range(number)]


def parts_of(tab: dict) -> list[tuple[dict, dict]]:
    """Every staff of notes, with its track."""
    return [(track, part) for track in tab["tracks"] for part in (track, track.get("lower")) if part]


def bars_of(part: dict) -> list[Voices]:
    """The voices of each bar that hold something."""
    voices = [part["bars"], *part.get("voices", [])]
    return [[voice[i] for voice in voices if voice[i]] for i in range(len(part["bars"]))]


# --- reading -----------------------------------------------------------------------


def pages_of(path: Path, how: As) -> list[Page]:
    if not how.dpi:
        return list(read_pdf(path))
    with tempfile.TemporaryDirectory() as folder:
        drawn = Path(folder) / "sheet.pdf"
        as_pictures(path, drawn, how.dpi, how.quality)
        return list(read_pdf(drawn, picture=Pictures(path.name).read))


def read(
    path: Path, content: dict, with_capo: bool = True, how: As = STROKES
) -> tuple[dict, dict, list[int]]:
    """The score and its report, when someone who knows the instruments answers the question, and how many
    tunings had been right without."""
    pages = pages_of(path, how)
    found, proposal = staves.find(pages)
    answer = proposal["value"]
    known = [track for track, _ in parts_of(content)]
    kinds = {staff["id"]: staff["kind"] for staff in found["staves"]}
    at, those = 0, []
    for track in answer["tracks"]:
        those.append(known[at] if at < len(known) else None)
        # A tab shows the notes of the staff over it once more.
        at += max(1, sum(kinds[staff] != "tab" for staff in track["staves"]))
    strings = compare_strings(those, proposal, with_capo)
    for here, track in zip(those, answer["tracks"], strict=True):
        of_tab = [s["strings"] for s in found["staves"] if s["id"] in track["staves"] and s["strings"]]
        # The strings are for the user to say, but not other than the lines of the tab.
        if here and here["strings"] and track["strings"] and of_tab in ([], [len(here["strings"])]):
            track["strings"], track["capo"] = here["strings"], here["capo"]
    tab, report = score.arrange(found, notes.read(pages, found), answer, "")
    return tab, report, strings


def lost(known: Sequence[tuple[dict, dict]], ours: Sequence[tuple[dict, dict]]) -> str | None:
    """Why the bars that were read cannot be laid beside the known ones."""
    if len(ours) != len(known):
        return f"{len(ours)} staves instead of {len(known)}"
    for (_, part), (_, found) in zip(known, ours, strict=True):
        want, have = len(part["bars"]), bars_of(found)
        # What is known may end inside a rest of many bars.
        if len(have) < want or any(beat["notes"] for bar in have[want:] for voice in bar for beat in voice):
            return f"{len(have)} bars instead of {want}"
    return None


# --- comparing ---------------------------------------------------------------------


def measure(sheets: Sequence[Sheet], processes: int = 2, how: As = STROKES) -> Iterator[Outcome]:
    """What was found in each sheet, one after the other as they are done."""
    one = partial(outcome_of, how=how)
    if processes < 2:
        yield from map(one, sheets)
        return
    with ProcessPoolExecutor(processes) as pool:
        yield from pool.map(one, sheets)


def outcome_of(sheet: Sheet, how: As = STROKES) -> Outcome:
    outcome = Outcome(sheet.name, sheet.kept_apart)
    content = read_json(sheet.content)
    known = parts_of(content)
    try:
        tab, report, outcome.strings = read(sheet.path, content, "capo" not in sheet.left_out, how)
        ours, doubts = parts_of(tab), report["doubts"]
        outcome.problem = lost(known, ours)
    except Exception as e:  # a sheet that stops the rules is all wrong, and the others are still measured
        outcome.problem = f"not read, {type(e).__name__}: {e}"
    # A sheet of drums or tabs only has no keys.
    with_staff = LAYOUTS[sheet.layout][1] and any(track["kind"] != "drums" for track, _ in known)
    read_well = tab if not outcome.problem else {"marks": []}
    outcome.around = compare_marks(content, read_well, with_staff)
    if outcome.problem:
        ours, doubts = [(track, {"bars": [[] for _ in part["bars"]]}) for track, part in known], []
    reasons: dict[tuple[str, int], set[str]] = defaultdict(set)
    for doubt in doubts:
        reasons[doubt["track"], doubt["bar"]].add(doubt["reason"])
    for (track, part), (own, found) in zip(known, ours, strict=True):
        want, have = bars_of(part), bars_of(found)
        if track["kind"] not in KINDS:
            outcome.in_own_key += to_sound(want, have)
        marks = [reasons.get((own.get("id"), i), set()) for i in range(len(want))]
        compare_part(outcome, sheet, track, want, have, marks)
    return outcome


def compare_part(
    outcome: Outcome,
    sheet: Sheet,
    track: dict,
    want: Sequence[Voices],
    have: Sequence[Voices],
    marks: Sequence[set[str]],
) -> None:
    """Add every bar of a staff to the figures of its kind."""
    name, staff, tab = LAYOUTS[sheet.layout if track["strings"] else "staff"]
    shown = Shown(staff, tab, track["kind"] == "drums", True, sheet.left_out, sheet.plain_crosses)
    kind = track["kind"] if track["kind"] in KINDS else "other"
    figures = outcome.groups.setdefault((kind, name), {})
    for i, (bar, found, reasons) in enumerate(zip(want, have, marks, strict=False), 1):
        compared = compare(bar, found, replace(shown, lengths="estimated" not in reasons))
        reason, marked = outcome.problem or compared.reason, bool(reasons - {"estimated"})
        wrong = reason is not None
        bars = [not wrong, wrong and marked, wrong and not marked, marked and not wrong]
        add(figures, {"bars": bars} | compared.counts)
        if wrong:
            outcome.wrong.append({"bar": i, "track": track["name"], "reason": reason, "marked": marked})


def add(total: Figures, more: Figures) -> None:
    for name, counts in more.items():
        have = total.get(name, [0] * len(counts))
        total[name] = [a + b for a, b in zip(have, counts, strict=True)]


def to_sound(known: Sequence[Voices], read: Sequence[Voices]) -> bool:
    """Move a staff that is written in the key of its instrument, such as a trumpet, to how it sounds.

    Nothing on the page says so, and its notes are right. Was it moved?
    """
    steps: Counter[int] = Counter()
    for bars in zip(known, read, strict=False):
        highest = [max(pitches_in(bar), default=0) for bar in bars]
        if all(highest):
            steps[highest[0] - highest[1]] += 1
    step = steps.most_common(1)[0][0] if steps else 0
    for note in (n for bar in read for voice in bar for beat in voice for n in beat["notes"]):
        note["pitch"] += step
    return step != 0


def pitches_in(bar: Voices) -> list[int]:
    return [note["pitch"] for voice in bar for beat in voice for note in beat["notes"]]
