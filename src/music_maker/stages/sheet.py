"""The steps of a song made from a sheet, and the question about its tracks.

The rules are in the package ``sheet``. Here they are only called, page by page where that is
possible, and what they find is written in the files that ``sheet/FORMATS.md`` describes.
"""

from __future__ import annotations

from ..config import page_seconds
from ..pipeline import PROPOSAL, Context
from ..storage import read_json, write_json
from ..types import KINDS, MAX_FRET, TUNINGS

PAGES, STAVES, NOTES = "pages.json", "staves.json", "notes.json"
# Quarter notes a minute. A Guitar Pro file holds any number, and a MIDI file none below 3.6.
SLOWEST, FASTEST = 5, 1000
FEWEST_STRINGS, MOST_STRINGS = 3, 10
LONGEST_NAME, LONGEST_TITLE = 100, 150


class SheetProblem(Exception):
    """The sheet cannot be read any further. The message is shown to the user."""


def run_pages(ctx: Context) -> None:
    from ..sheet import paging

    info = ctx.project.info
    count = info["pages"]
    # A song made before the name was kept has its title, which is the same until the pages are read.
    name = info.get("file") or f"{info['title']}.pdf"

    def read(pages: int) -> None:
        ctx.report(pages / count, f"page {min(pages + 1, count)} of {count}")

    read(0)
    try:
        paging.run(ctx.project.sheet, name, ctx.out / PAGES, page_seconds(), read)
    except paging.Unread as e:
        raise SheetProblem(str(e)) from e.__cause__


def read_pages(ctx: Context) -> list:
    from ..sheet import paging

    return list(paging.pages_in(ctx.stage("pages") / PAGES))


def run_staves(ctx: Context) -> None:
    from ..sheet import staves

    pages = read_pages(ctx)
    ctx.report(0.2, "looking for staves and bars")
    found, proposal = staves.find(pages)
    hold_tempos(found, proposal)
    # So that a bar can be shown in a picture of its page without reading the strokes again.
    found["pages"] = [{"width": page.width, "height": page.height} for page in pages]
    unread = [page for page in pages if page.unread]
    if unread and not found["bars"]:
        raise SheetProblem(f"Page {unread[0].number} cannot be read. {unread[0].unread}")
    found["unread"] = [page.number for page in unread]
    proposal["assumed"] += [
        {"what": "page", "track": None, "text": f"Nothing was read from page {page.number}. {page.unread}"}
        for page in unread
    ]
    proposal["assumed"] += [
        {"what": "page", "track": None, "text": f"Page {page.number}: {text}"}
        for page in pages
        for text in page.unsure
    ]
    write_json(ctx.out / STAVES, found)
    write_json(ctx.out / PROPOSAL, proposal)
    if title := " ".join((found["title"] or "").split())[:LONGEST_TITLE]:
        ctx.project.rename(title)


def hold_tempos(found: dict, proposal: dict) -> None:
    """Bring a tempo that no file can hold to the nearest that one can, and say so. It may be misread."""
    first = True
    for bar in (bar for bar in found["bars"] if "tempo" in bar):
        printed, number = bar["tempo"], bar["number"]
        held = min(max(printed, SLOWEST), FASTEST)
        if held != printed:
            bar["tempo"] = held
            text = f"Bar {number} has a tempo of {printed:g}, which a tab cannot hold, so {held} was taken."
            what = "tempo" if first else f"tempo of bar {number}"
            proposal["assumed"].append({"what": what, "track": None, "text": text})
        if first:
            proposal["value"]["tempo"] = held
        first = False


def run_notes(ctx: Context) -> None:
    from ..sheet import notes

    write_json(
        ctx.out / NOTES, notes.read(read_pages(ctx), read_json(ctx.stage("staves") / STAVES), ctx.report)
    )


def run_arrange(ctx: Context) -> None:
    from ..sheet import score

    staves, notes = read_json(ctx.stage("staves") / STAVES), read_json(ctx.stage("notes") / NOTES)
    answer, proposal = ctx.decisions["tracks"], read_json(ctx.stage("staves") / PROPOSAL)
    tab, report = score.arrange(staves, notes, answer, ctx.project.info["title"])
    report["assumed"] = [
        item for item in proposal["assumed"] if still_assumed(item, answer, proposal["value"])
    ]
    report["doubts"] += missing_pages(staves, tab)
    report["doubtful"] = len(report["doubts"])
    # Read for every song of the list, where the whole tab would take too long.
    report["duration"] = round(tab["bar_times"][-1], 3)
    write_json(ctx.out / "score.json", tab)
    write_json(ctx.out / "report.json", report)


def missing_pages(staves: dict, tab: dict) -> list[dict]:
    """A doubt where the bars of a page are missing: on the last bar before it, or on the first of the sheet."""
    page_of = [staves["systems"][bar["system"]]["page"] for bar in staves["bars"]]
    doubts = []
    for page in staves["unread"]:
        before = [i for i, p in enumerate(page_of) if p < page]
        where = "after this bar" if before else "before this bar"
        text = f"Page {page} could not be read. What is printed on it is missing {where}."
        track = tab["tracks"][0]["id"]
        doubts.append(
            {"id": f"p{page}", "track": track, "bar": max(before, default=0), "reason": "page", "text": text}
        )
    return doubts


def still_assumed(item: dict, answer: dict, proposed: dict) -> bool:
    """Whether the answer has what was taken for something that is not printed, and not a choice of the user."""
    before, now = proposed, answer
    if item["track"] is not None:
        before, now = (
            next((t for t in v["tracks"] if t["id"] == item["track"]), None) for v in (proposed, answer)
        )
        if now is None:
            return False  # left out, or now part of another track
    field = {"tuning": "strings"}.get(item["what"], item["what"])
    return not before or before.get(field) == now.get(field)


# --- the question ---------------------------------------------------------------


def check(value: dict, proposal: dict) -> str | None:
    """Why an answer cannot be used, or None. It may come from anyone, so nothing in it is taken for granted."""
    if not isinstance(value, dict) or not isinstance(value.get("tracks"), list):
        return "The answer needs a tempo and a list of tracks."
    if not number_in(value.get("tempo"), SLOWEST, FASTEST):
        return f"The tempo must be between {SLOWEST} and {FASTEST} quarter notes a minute."
    if not value["tracks"]:
        return "The tab needs at least one track."
    if not all(isinstance(t, dict) and isinstance(t.get("id"), str) and t["id"] for t in value["tracks"]):
        return "Every track needs its own id."
    if len({t["id"] for t in value["tracks"]}) < len(value["tracks"]):
        return "Every track needs its own id."
    sheet, taken = {s["id"]: s for s in proposal["staves"]}, set()
    for track in value["tracks"]:
        name = track.get("name")
        if not isinstance(name, str) or not 0 < len(name.strip()) <= LONGEST_NAME:
            return f"Every track needs a name of up to {LONGEST_NAME} letters."
        staves = track.get("staves")
        if not isinstance(staves, list) or not staves or not all(isinstance(s, str) for s in staves):
            return f"{name} needs at least one staff."
        for staff in staves:
            if staff not in sheet:
                return f"The sheet has no staff {staff!r}."
            if staff in taken:
                return f"Staff {staff} can be in one track only."
            taken.add(staff)
        if problem := track_problem(track, [sheet[s] for s in staves]):
            return f"{name}: {problem}"
    return None


def track_problem(track: dict, staves: list[dict]) -> str | None:
    """What is wrong with one track, given the staves it is made of."""
    if not {"strings", "capo"} <= track.keys():
        return "its strings and its capo must be given, also when it has none."
    kind, strings = track.get("kind"), track["strings"]
    if not isinstance(kind, str) or kind not in KINDS:
        return f"unknown instrument {kind!r}. Use one of: {', '.join(KINDS)}."
    kinds = [s["kind"] for s in staves]
    # Drums may be written with the clef of notes, but notes never with that of drums.
    if "drums" in kinds and (kind != "drums" or set(kinds) != {"drums"}):
        return "a staff of drums cannot stand for one of notes."
    if kind == "drums" and "drums" not in kinds and kinds != ["staff"]:
        return "drums are written on one staff, and have no tab."
    if len(kinds) - kinds.count("tab") > 2 or kinds.count("tab") > 1:
        return "a track has at most two staves of notes, as a piano, and one tab."
    if type(track["capo"]) is not int or not 0 <= track["capo"] <= MAX_FRET:
        return f"the capo is a fret from 0 to {MAX_FRET}."
    tab = next((s for s in staves if s["kind"] == "tab"), None)
    if strings is None:
        needed = tab or KINDS[kind].fretted
        return "give the tuning of its strings, which its frets are counted on." if needed else None
    if kind == "drums":
        return "drums have no strings."
    fits = isinstance(strings, list) and FEWEST_STRINGS <= len(strings) <= MOST_STRINGS
    if not fits or not all(type(p) is int and 12 <= p <= 90 for p in strings):
        return f"a tuning lists {FEWEST_STRINGS} to {MOST_STRINGS} open strings from low to high, as MIDI pitches."
    if tab and tab.get("strings") and len(strings) != tab["strings"]:
        return f"its tab has {tab['strings']} strings, and this tuning {len(strings)}."
    return None


def number_in(value: object, low: float, high: float) -> bool:
    return type(value) in (int, float) and low <= value <= high  # so neither NaN nor an endless number


def usual_tuning(kind: str, strings: int | None = None) -> list[int] | None:
    """The open strings an instrument has when nothing says otherwise. None when it has no strings."""
    known = [list(open_) for k, open_ in TUNINGS.values() if k == kind]
    return next((t for t in known if strings in (None, len(t))), known[0] if known else None)


def tuning_name(strings: list[int]) -> str | None:
    return next((name for name, (_, open_) in TUNINGS.items() if list(open_) == strings), None)
