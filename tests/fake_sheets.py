"""Small PDFs, and stand-ins for the rules that read them.

The stand-ins find the same invented song in every sheet: two bars of a guitar with staff and tab, of a
piano with two staves, and of drums, in files as ``sheet/FORMATS.md`` describes them. So the tests of
everything around the reading do not change when a rule does.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import BinaryIO

from PIL import Image, ImageDraw

from music_maker import sheet
from music_maker.types import KINDS

STANDARD = [40, 45, 50, 55, 59, 64]
WIDTH, HEIGHT = 595, 842
TRACKS = [
    {"id": "t1", "name": "Guitar", "kind": "guitar", "staves": ["s1", "s2"], "strings": STANDARD, "capo": 0},
    {"id": "t2", "name": "Piano", "kind": "piano", "staves": ["s3", "s4"], "strings": None, "capo": 0},
    {"id": "t3", "name": "Drums", "kind": "drums", "staves": ["s5"], "strings": None, "capo": 0},
]
STAVES = [
    {"id": "s1", "kind": "staff", "name": "Guitar", "strings": None, "tuning": None, "capo": 0},
    {"id": "s2", "kind": "tab", "name": "Guitar", "strings": 6, "tuning": None, "capo": 0},
    {"id": "s3", "kind": "staff", "name": "Piano", "strings": None, "tuning": None, "capo": 0},
    {"id": "s4", "kind": "staff", "name": "Piano", "strings": None, "tuning": None, "capo": 0},
    {"id": "s5", "kind": "drums", "name": "Drums", "strings": None, "tuning": None, "capo": 0},
]
ASSUMED = {"what": "tempo", "track": None, "text": "No tempo is printed, so 120 was taken."}
DOUBT = {"id": "d1", "track": "t1", "bar": 1, "start": 12, "reason": "sign", "text": "An unknown sign."}
PROPOSAL = {
    "value": {"tempo": 120, "tracks": TRACKS},
    "staves": [{k: s[k] for k in ("id", "kind", "strings")} for s in STAVES],
    "assumed": [ASSUMED],
    "picture": {"page": 1, "top": 100, "bottom": 330, "staves": {"s1": [114, 142], "s2": [214, 242]}},
    "unsure": [0],
}
TITLE = "Printed Title"

ran: list[str] = []  # what was read, in order


def write_pdf(
    path: Path,
    pages: int = 1,
    staves: bool = True,
    pictures: tuple[int, ...] = (),
    shown: str = "",
    sharp: str = "",
    paper: str = f"/MediaBox [0 0 {WIDTH} {HEIGHT}]",
) -> Path:
    """A PDF with six staves on every page, or none. ``pictures`` are pages, from 1, that hold only one,
    ``shown`` says how a page is turned and cut, and ``sharp`` makes it another file."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    kids = []
    for number in range(1, pages + 1):
        rows = [y + 7 * line for y in range(100, 700, 100) for line in range(5)]
        lines = [f"60 {y} m 540 {y} l S" for y in rows] if staves and number not in pictures else []
        dot = "/W 1 /H 1 /BPC 8 /CS /G ID \x7f EI"
        lines += [f"q {WIDTH} 0 0 {HEIGHT} 0 0 cm BI {dot} Q"] if number in pictures else []
        drawn = "\n".join(["% " + sharp, "0.6 w", *lines]).encode()
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(drawn), drawn))
        page = f"{paper} {shown} /Contents {len(objects)} 0 R /Resources << >>"
        objects.append(f"<< /Type /Page /Parent 2 0 R {page} >>".encode())
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Count {pages} /Kids [{' '.join(kids)}] >>".encode()
    file, places = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        places.append(len(file))
        file += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    size = len(objects) + 1
    end = b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, len(file))
    path.write_bytes(file + b"xref\n0 %d\n0000000000 65535 f \n%s" % (size, table) + end)
    return path


def write_picture(
    path: Path | BinaryIO, width: int = 1600, height: int = 700, gap: int = 14
) -> Path | BinaryIO:
    """A PNG or JPEG with two staves and nothing else, which is quick to look at."""
    page = Image.new("L", (width, height), 255)
    pen = ImageDraw.Draw(page)
    for top in (150, height // 2 + 50):
        for y in range(top, top + 5 * gap, gap):
            pen.rectangle((100, y, width - 101, y + 1), fill=0)
    page.save(path)
    return path


def find(pages: list) -> tuple[dict, dict]:
    ran.append("staves")
    # The guitar alone has its lines, as if the others were hidden.
    lines = {"s1": [214 + 7 * n for n in range(5)], "s2": [314 + 7 * n for n in range(5)]}
    shown = {s["id"]: {"lines": lines.get(s["id"], []), "x0": 60, "x1": 540} for s in STAVES}
    system = {"page": 1, "top": 100, "bottom": 330, "staves": shown}
    staves = {
        "title": TITLE,
        "staves": STAVES,
        "systems": [{**system, "first": 0, "bars": 2, "unsure": True}],
        "bars": [
            {"number": 1, "system": 0, "x0": 60, "x1": 300, "time": [4, 4], "repeat_start": True},
            {"number": 2, "system": 0, "x0": 300, "x1": 540, "time": [2, 4], "repeat_end": 2},
        ],
        "doubts": [],
    }
    return copy.deepcopy((staves, PROPOSAL))


def read(pages: list, staves: dict, report: Callable = lambda fraction, message="": None) -> dict:
    ran.append("notes")
    report(0.5, "")
    return {"staves": {s["id"]: [None, None] for s in staves["staves"]}, "doubts": []}


def arrange(staves: dict, notes: dict, answer: dict, title: str) -> tuple[dict, dict]:
    """Quarter notes on the lowest string, or one low key or drum, with the tuning and tempo of the answer."""
    ran.append("arrange")
    ids = iter(range(1, 1000))

    def beat(track: dict, start: int, fret: int) -> dict:
        note = {"id": next(ids), "tie": False, "confidence": 1}
        if track["kind"] == "drums":
            note |= {"percussion": 38, "drum": 38}
        elif track["strings"]:
            note |= {"pitch": track["strings"][0] + track["capo"] + fret, "string": 0, "fret": fret}
        else:
            note |= {"pitch": 60 + fret}
        return {"start": start, "ticks": 12, "value": 4, "dots": 0, "tuplet": 0, "notes": [note]}

    def bars(track: dict) -> list[list[dict]]:
        return [[beat(track, 12 * n, n) for n in range(count)] for count in (4, 2)]

    tracks = [
        {
            **{k: t[k] for k in ("id", "kind", "name", "strings", "capo")},
            "program": KINDS[t["kind"]].program,
            "percussion": t["kind"] == "drums",
            "bars": bars(t),
        }
        for t in answer["tracks"]
    ]
    beat_takes = 60 / answer["tempo"]
    score = {
        "source": "sheet",
        "title": title,
        "beats_per_bar": 4,
        "times": [[4, 4], [2, 4]],
        "tempos": [answer["tempo"]] * 2,
        "bar_times": [0, 4 * beat_takes, 6 * beat_takes],
        "marks": [{"bar": 0, "repeat_start": True}, {"bar": 1, "repeat_end": 2}],
        "tracks": tracks,
    }
    report = {"tracks": len(tracks), "bars": 2, "notes": 6 * len(tracks), "doubtful": 1, "repeats": True}
    return score, {**report, "assumed": [ASSUMED], "doubts": [DOUBT]}


def install(patch: Callable) -> None:
    """Replace the rules. ``patch`` is ``setattr`` or pytest's version of it."""
    ran.clear()
    # A module that was not imported yet is no attribute of its package, which only pytest minds.
    more = {} if patch is setattr else {"raising": False}
    for name, rule in (("staves", find), ("notes", read), ("score", arrange)):
        patch(sheet, name, SimpleNamespace(**{rule.__name__: rule}), **more)
