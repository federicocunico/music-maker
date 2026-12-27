"""Draws the pieces with Verovio, a second engraver with other shapes, as sheets for the tests of the reader.

    uv run --no-project --with verovio==6.0.0 python tests/sheets/engrave.py [NAME...]

Writes the same two files as draw.mjs, and needs Google Chrome too. The place of a bar goes from the first
line of its staves to the last, where alphaTab counts what stands above and below them as well. 6.0.0 is the
last version that brings five music fonts. Verovio has no words for most signs of a guitar: those it leaves
out are in ``left_out``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

import verovio

HERE = Path(__file__).parent
CHROMES = [
    os.environ.get("CHROME", ""),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
]
PAPERS = {"a4": (595, 842), "letter": (612, 792), "wide": (842, 595), "a3": (842, 1191)}  # points
TENTHS = 254 / 72  # tenths of a millimetre in a point, the unit of Verovio
# piece, what it shows, font, paper, half the distance between two lines, and whether the clef has an 8
SHEETS = [
    ("guitar-scales", "both", "Leland", "a4", 8, True),
    ("guitar-short-notes", "staff", "Petaluma", "letter", 9, False),
    ("guitar-triplets", "staff", "Gootville", "a4", 7, True),
    ("guitar-tuplets", "both", "Leipzig", "wide", 9, False),
    ("guitar-two-voices", "staff", "Leland", "letter", 9.5, True),
    ("guitar-ties-and-repeats", "staff", "Bravura", "a4", 8, False),
    ("guitar-keys", "staff", "Petaluma", "a4", 8, True),
    ("guitar-times", "both", "Gootville", "letter", 7.5, False),
    ("bass-five-strings", "both", "Leipzig", "a4", 8, False),
    ("piano-two-staves", "staff", "Leland", "a4", 9, False),
    ("piano-voices-and-clefs", "staff", "Gootville", "letter", 8, False),
    ("viola-clefs", "staff", "Leipzig", "a4", 10, False),
    ("drums-groove", "staff", "Petaluma", "a4", 8, False),
    ("drums-two-voices", "staff", "Leland", "letter", 8.5, False),
    ("band", "staff", "Gootville", "a3", 8, False),
]
DRAWN = {"dead", "ghost", "staccato", "accent"}
NOT_SIGNS = {"id", "tie", "confidence", "pitch", "string", "fret", "drum", "percussion"}
STEPS, SHARPS = (0, 2, 4, 5, 7, 9, 11), (3, 0, 4, 1, 5, 2, 6)
CLEFS = {"G2": ("G", 2), "F4": ("F", 4), "C3": ("C", 3), "C4": ("C", 4)}
# The cross of a dead note or a cymbal, black, open and whole. A font without open ones has only the first,
# and then a half note looks like a quarter.
CROSS, OPEN_CROSS, WHOLE_CROSS = "#xE0A9", "#xE0B6", "#xE0B5"
OPEN_CROSSES = {"Bravura", "Leipzig", "Petaluma"}
# Where a drum stands, counted down from the top line in half spaces, and its head. Verovio's fonts have
# no heavy crosses, so a crash has the plain one that most programs give it.
PLACES = {
    36: (7, None),
    38: (3, None),
    37: (3, CROSS),
    42: (-1, CROSS),
    46: (-1, "#xE0B3"),
    44: (9, CROSS),
    50: (1, None),
    48: (2, None),
    47: (4, None),
    45: (5, None),
    43: (6, None),
    51: (0, CROSS),
    53: (0, "diamond"),
    49: (-2, CROSS),
}
SVG = "{http://www.w3.org/2000/svg}"


def spelled(pitch: int, key: int) -> tuple[int, int]:
    """Step counted from the C of octave 0, and its alteration: as in the key, else natural, else as the key bends."""
    choices = []
    for octave in range(pitch // 12 - 2, pitch // 12 + 1):
        for step, semitone in enumerate(STEPS):
            change = pitch - 12 * (octave + 1) - semitone
            if abs(change) <= 1:
                cost = (
                    0
                    if change == in_key(step, key)
                    else 1
                    if not change
                    else 2
                    if (change > 0) == (key >= 0)
                    else 3
                )
                choices.append((cost, octave * 7 + step, change))
    return min(choices)[1:]


def in_key(step: int, key: int) -> int:
    altered = SHARPS[:key] if key > 0 else SHARPS[::-1][:-key] if key < 0 else ()
    return (key > 0) - (key < 0) if step % 7 in altered else 0


class Staff:
    """One staff of the sheet: a voice or two on five lines, or a tab."""

    def __init__(self, number: int, track: dict, data: dict, clef: str, tab: bool, score: dict, look: dict):
        self.number, self.track, self.tab, self.keys, self.look = number, track, tab, score["keys"], look
        self.voices = [data["bars"], *data.get("voices", [])]
        self.clefs = data.get("clefs") or [clef] * len(data["bars"])
        fretted = bool(track["strings"])
        self.eight = look["eight"] and fretted
        self.lift = 12 if fretted and not self.eight else 0
        self.ties: dict[int, str] = {}
        for voice in self.voices:
            self.find_ties(voice)

    def find_ties(self, voice: list) -> None:
        last: dict[int, int] = {}
        for note in (n for bar in voice for beat in bar for n in beat["notes"]):
            sound = note.get("percussion", note.get("pitch"))
            if note["tie"] and sound in last:
                before = last[sound]
                self.ties[before] = "m" if self.ties.get(before) == "t" else "i"
                self.ties[note["id"]] = "t"
            last[sound] = note["id"]

    def definition(self) -> str:
        n = f'n="{self.number}"'
        if self.tab:
            courses = ""
            for k, pitch in enumerate(reversed(self.track["strings"]), 1):
                step, change = spelled(pitch, 0)
                accid = f' accid="{"nsf"[change]}"' if change else ""
                courses += f'<course n="{k}" pname="{"cdefgab"[step % 7]}" oct="{step // 7}"{accid}/>'
            lines = len(self.track["strings"])
            return (
                f'<staffDef {n} lines="{lines}" notationtype="tab.guitar"><clef shape="TAB"/>'
                f"<tuning>{courses}</tuning></staffDef>"
            )
        if self.track["percussion"]:
            return f'<staffDef {n} lines="5" clef.shape="perc"/>'
        shape, line = CLEFS[self.clefs[0]]
        octave = ' clef.dis="8" clef.dis.place="below"' if self.eight else ""
        key = keysig(self.keys[0])
        return f'<staffDef {n} lines="5" clef.shape="{shape}" clef.line="{line}"{octave} {key}/>'

    def bar(self, i: int, cell: int) -> str:
        """The content of a bar. ``cell`` is the length that one beam may cover."""
        self.signs = {} if self.tab or self.track["percussion"] else self.accidentals(i)
        layers = ""
        for n, voice in enumerate(self.voices, 1):
            if voice[i]:
                body = self.beats(voice[i], cell)
                if n == 1 and i + 1 < len(self.clefs) and self.clefs[i + 1] != self.clefs[i]:
                    shape, line = CLEFS[self.clefs[i + 1]]
                    body += f'<clef shape="{shape}" line="{line}"/>'
                layers += f'<layer n="{n}">{body}</layer>'
        return f'<staff n="{self.number}">{layers}</staff>'

    def accidentals(self, i: int) -> dict[int, str]:
        """The accidentals to print in a bar, in the order the notes are played, whatever their voice."""
        beats = sorted((beat for voice in self.voices for beat in voice[i]), key=lambda beat: beat["start"])
        valid: dict[int, int | None] = {}
        printed = {}
        for note in (note for beat in beats for note in beat["notes"]):
            step, change = spelled(note["pitch"] + self.lift, self.keys[i])
            if valid.get(step, in_key(step, self.keys[i])) != change:
                # A held note is printed without its sign, and the next one like it has to say it again.
                valid[step] = None if note["tie"] else change
                if not note["tie"]:
                    printed[note["id"]] = "nsf"[change]
        return printed

    def beats(self, beats: list[dict], cell: int) -> str:
        if len(beats) == 1 and beats[0]["value"] == 1 and not beats[0]["notes"]:
            return "" if self.tab else "<mRest/>"
        out, i = "", 0
        while i < len(beats):
            size = tuplet_size(beats, i)
            group = beats[i : i + size]
            if size > 1:
                n = group[0]["tuplet"]
                numbers = f'num="{n}" numbase="{ {3: 2, 9: 8}.get(n, 4) }"'
                # On a tab it would stand on the lowest string, like a fret.
                numbers += ' num.visible="false" bracket.visible="false"' if self.tab else ""
                out += f"<tuplet {numbers}>{self.beamed(group, 10**6)}</tuplet>"
            else:
                size = next((k for k, b in enumerate(beats[i:]) if b["tuplet"]), len(beats) - i)
                out += self.beamed(beats[i : i + size], cell)
            i += size
        return out

    def beamed(self, beats: list[dict], cell: int) -> str:
        """The beats, those short enough and in one cell under a beam."""
        out, beam, graces = "", [], []
        for beat in [*beats, None]:
            if beat and beat.get("grace"):
                graces.append(beat)
                continue
            joins = beat and beat["value"] >= 8 and beat["notes"] and not self.tab
            if beam and not (joins and beat["start"] // cell == beam[0][0] // cell):
                inside = "".join(text for _, text in beam)
                out += f"<beam>{inside}</beam>" if len(beam) > 1 else inside
                beam = []
            if beat:
                text = self.grace(graces) + self.beat(beat)
                graces = []
                beam, out = ([*beam, (beat["start"], text)], out) if joins else (beam, out + text)
        return out

    def grace(self, beats: list[dict]) -> str:
        if not beats or self.tab:
            return ""
        inside = "".join(self.beat(beat, ' grace="unacc"') for beat in beats)
        return f"<graceGrp>{f'<beam>{inside}</beam>' if len(beats) > 1 else inside}</graceGrp>"

    def beat(self, beat: dict, more: str = "") -> str:
        length = f'dur="{beat["value"]}"' + (f' dots="{beat["dots"]}"' if beat["dots"] else "") + more
        if self.tab:
            numbers = "".join(self.number_of(note) for note in beat["notes"] if not note["tie"])
            return f"<tabGrp {length}>{numbers}</tabGrp>" if numbers else f"<space {length}/>"
        if not beat["notes"]:
            return f"<rest {length}/>"
        notes = beat["notes"]
        signs = [word for word, on in (("stacc", "staccato"),) if any(note.get(on) for note in notes)]
        signs += [{1: "acc", 2: "marc"}[note["accent"]] for note in notes if note.get("accent")]
        length += f' artic="{" ".join(signs)}"' if signs else ""
        if len(notes) == 1:
            return self.note(notes[0], beat["value"], length)
        return f"<chord {length}>{''.join(self.note(note, beat['value']) for note in notes)}</chord>"

    def head(self, note: dict, value: int) -> str:
        head = PLACES[note["drum"]][1] if self.track["percussion"] else CROSS if note.get("dead") else None
        if head == CROSS and value <= 2 and self.look["font"] in OPEN_CROSSES:
            head = OPEN_CROSS if value == 2 else WHOLE_CROSS
        return f' head.shape="{head}"' if head else ""

    def note(self, note: dict, value: int, length: str = "") -> str:
        tie = f' tie="{self.ties[note["id"]]}"' if note["id"] in self.ties else ""
        more = self.head(note, value) + tie + (' enclose="paren"' if note.get("ghost") else "")
        if self.track["percussion"]:
            return f'<note {length} loc="{8 - PLACES[note["drum"]][0]}"{more}/>'
        step, _ = spelled(note["pitch"] + self.lift, self.keys[self.at(note)])
        sign = f' accid="{self.signs[note["id"]]}"' if note["id"] in self.signs else ""
        return f'<note {length} pname="{"cdefgab"[step % 7]}" oct="{step // 7}"{sign}{more}/>'

    def at(self, note: dict) -> int:
        """The bar of a note, for its key."""
        if not hasattr(self, "bars"):
            bars = [(i, bar) for voice in self.voices for i, bar in enumerate(voice)]
            self.bars = {n["id"]: i for i, bar in bars for beat in bar for n in beat["notes"]}
        return self.bars[note["id"]]

    def number_of(self, note: dict) -> str:
        fret = 88 if note.get("dead") else note["fret"]  # Verovio takes numbers only: changed to an X later
        return f'<note tab.course="{len(self.track["strings"]) - note["string"]}" tab.fret="{fret}"/>'


def keysig(key: int) -> str:
    return f'keysig="{abs(key)}{"s" if key > 0 else "f"}"' if key else 'keysig="0"'


def tuplet_size(beats: list[dict], i: int) -> int:
    """How many beats from ``i`` make a whole tuplet: until they last as many of its shortest notes as it has."""
    n, written = beats[i]["tuplet"], 0.0
    if not n:
        return 1
    for size, beat in enumerate(beats[i:], 1):
        written += 48 / beat["value"] * (2 - 0.5 ** beat["dots"])
        if written / n in {48 / b["value"] for b in beats[i : i + size]}:
            return size
    raise ValueError("A tuplet has no end")


def staves_of(score: dict, layout: str, look: dict) -> list[list[Staff]]:
    groups, number = [], 0
    for track in score["tracks"]:
        clef = "F4" if track["kind"] == "bass" else "G2"
        parts = [(track, clef, False)]
        parts += [(track["lower"], "F4", False)] if "lower" in track else []
        parts += [(track, clef, True)] if layout == "both" and track["strings"] else []
        groups.append([])
        for data, name, tab in parts:
            number += 1
            groups[-1].append(Staff(number, track, data, name, tab, score, look))
    return groups


def mei(score: dict, groups: list[list[Staff]]) -> str:
    """The score in the language of Verovio."""
    definitions = ""
    for group in groups:
        symbol = "brace" if len(group) == 2 and not group[1].tab else "bracket"
        label = f"<label>{escape(group[0].track['name'])}</label>" if len(groups) > 1 else ""
        inside = "".join(staff.definition() for staff in group)
        definitions += f'<staffGrp bar.thru="true" symbol="{symbol}">{label}{inside}</staffGrp>'
    beats, unit = score["times"][0]
    head = (
        f'<scoreDef meter.count="{beats}" meter.unit="{unit}"><staffGrp>{definitions}</staffGrp></scoreDef>'
    )
    marks = {mark["bar"]: mark for mark in score["marks"]}
    body, ending = "", None
    for i in range(len(score["times"])):
        here = marks.get(i, {}).get("endings")
        if ending and here != ending:
            body += "</ending>"
        body += changes(score, i)
        if here and here != ending:
            body += f'<ending n="{", ".join(map(str, here))}.">'
        ending = here
        body += measure(score, i, marks.get(i, {}), [staff for group in groups for staff in group])
    body += "</ending>" if ending else ""
    title = f"<fileDesc><titleStmt><title>{escape(score['title'])}</title></titleStmt><pubStmt/></fileDesc>"
    return (
        '<?xml version="1.0"?><mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.1">'
        f"<meiHead>{title}</meiHead><music><body><mdiv><score>{head}<section>{body}</section></score>"
        "</mdiv></body></music></mei>"
    )


def changes(score: dict, i: int) -> str:
    """A new time or key before a bar."""
    if not i or (score["times"][i], score["keys"][i]) == (score["times"][i - 1], score["keys"][i - 1]):
        return ""
    beats, unit = score["times"][i]
    time = f' meter.count="{beats}" meter.unit="{unit}"' if score["times"][i] != score["times"][i - 1] else ""
    key = f" {keysig(score['keys'][i])}" if score["keys"][i] != score["keys"][i - 1] else ""
    return f"<scoreDef{time}{key}/>"


def measure(score: dict, i: int, mark: dict, staves: list[Staff]) -> str:
    beats, unit = score["times"][i]
    cell = 18 if unit == 8 and beats % 3 == 0 else 12
    last = i + 1 == len(score["times"])
    right = "rptend" if "repeat_end" in mark else "end" if last else "dbl" if mark.get("double") else "single"
    left = ' left="rptstart"' if mark.get("repeat_start") else ""
    words = ""
    if i == 0 or score["tempos"][i] != score["tempos"][i - 1]:
        quarter = '<rend glyph.auth="smufl">&#xECA5;</rend>'
        words += f'<tempo place="above" staff="1" tstamp="1" vo="2">{quarter} = {score["tempos"][i]}</tempo>'
    if "section" in mark:
        bold = f'<rend fontweight="bold" fontstyle="normal">{escape(mark["section"])}</rend>'
        words += f'<dir place="above" staff="1" tstamp="1">{bold}</dir>'
    if mark.get("repeat_end", 2) > 2:
        words += f'<dir place="above" staff="1" tstamp="{beats + 0.5}">x{mark["repeat_end"]}</dir>'
    inside = "".join(staff.bar(i, cell) for staff in staves)
    return f'<measure n="{i + 1}" xml:id="m{i}"{left} right="{right}">{inside}{words}</measure>'


def places(svg: str, page: int, width: float) -> list[dict]:
    """Where each bar is on the page, in points, from the lines of its staves."""
    root = ET.fromstring(svg)
    scale = width / float(next(root.iter(f"{SVG}svg")).find(f"{SVG}svg").get("viewBox").split()[2])
    margin = next(g for g in root.iter(f"{SVG}g") if g.get("class") == "page-margin")
    dx, dy = map(float, re.findall(r"-?[\d.]+", margin.get("transform")))
    found = []
    for bar in (g for g in root.iter(f"{SVG}g") if (g.get("class") or "").split(" ")[0] == "measure"):
        lines = []
        for staff in (g for g in bar.iter(f"{SVG}g") if (g.get("class") or "").split(" ")[0] == "staff"):
            lines += [
                list(map(float, re.findall(r"-?[\d.]+", p.get("d")))) for p in staff.findall(f"{SVG}path")
            ]
        x = [round((at + dx) * scale, 1) for line in lines for at in line[::2]]
        y = [round((at + dy) * scale, 1) for line in lines for at in line[1::2]]
        box = {"x": [min(x), max(x)], "y": [min(y), max(y)]}
        found.append({"bar": int(bar.get("id")[1:]), "page": page, **box})
    return found


def print_pages(pages: list[str], size: tuple[int, int], out: Path) -> None:
    width, height = size
    box = f'<svg style="width:{width}pt;height:{height}pt" viewBox="0 0 {int(width * TENTHS)} {int(height * TENTHS)}"'
    drawn = [re.sub(r'<svg width="[\d.]+px" height="[\d.]+px"', box, page, count=1) for page in pages]
    style = (
        f"@page{{size:{width}pt {height}pt;margin:0}}body{{margin:0}}"
        f".page{{width:{width}pt;height:{height - 0.5}pt;overflow:hidden;break-after:page}}"
        ".page:last-child{break-after:auto}"
    )
    # The note of a tempo: Gootville has none among its letters and Leland's falls on the staff.
    drawn = [
        re.sub('<tspan font-family="(Gootville|Leland)"', '<tspan font-family="Leipzig"', page)
        for page in drawn
    ]
    style += (Path(verovio.__file__).parent / "data" / "Leipzig.css").read_text(encoding="utf-8")
    body = "".join(f'<div class="page">{page.replace(">88<", ">X<")}</div>' for page in drawn)
    chrome = next(file for file in CHROMES if file and Path(file).exists())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page = Path(folder) / "page.html"
        page.write_text(
            f'<!doctype html><meta charset="utf-8"><style>{style}</style>{body}', encoding="utf-8"
        )
        options = ["--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--disable-pdf-tagging"]
        cmd = [chrome, *options, f"--user-data-dir={folder}/chrome", f"--print-to-pdf={out}", page.as_uri()]
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    # The same day in every file, so that drawing again changes nothing that did not change.
    out.write_bytes(re.sub(rb"\(D:\d{14}", b"(D:20260101000000", out.read_bytes()))


def signs_in(score: dict) -> set[str]:
    staves = [staff for t in score["tracks"] for staff in (t, t.get("lower")) if staff]
    bars = [bar for s in staves for voice in [s["bars"], *s.get("voices", [])] for bar in voice]
    return {name for bar in bars for beat in bar for note in beat["notes"] for name in note} - NOT_SIGNS


def engrave(piece: str, layout: str, font: str, paper: str, unit: float, eight: bool) -> None:
    score = json.loads((HERE / f"{piece}.json").read_text(encoding="utf-8"))
    width, height = PAPERS[paper]
    toolkit = verovio.toolkit()
    options = {"font": font, "unit": unit, "footer": "none", "breaks": "auto", "svgViewBox": False}
    options |= {"pageWidth": int(width * TENTHS), "pageHeight": int(height * TENTHS)}
    options |= {f"pageMargin{side}": 120 for side in ("Left", "Right", "Top", "Bottom")}
    toolkit.setOptions(options)
    if not toolkit.loadData(mei(score, staves_of(score, layout, {"font": font, "eight": eight}))):
        raise SystemExit(f"{piece} was not read by Verovio: {toolkit.getLog()}")
    pages = [toolkit.renderToSVG(page + 1) for page in range(toolkit.getPageCount())]
    name = f"{piece}-{layout}-{font.lower()}"
    about = {
        "piece": piece,
        "engraver": "Verovio",
        "layout": layout,
        "size": [width, height],
        "font": font,
        "left_out": sorted(signs_in(score) - DRAWN),
        "plain_crosses": True,
        "bars": [bar for n, page in enumerate(pages, 1) for bar in places(page, n, width)],
    }
    print_pages(pages, (width, height), HERE / "drawn" / f"{name}.pdf")
    text = json.dumps(about, ensure_ascii=False, separators=(",", ":"))
    (HERE / "drawn" / f"{name}.json").write_text(text + "\n", encoding="utf-8")
    print(name, len(pages), "pages", len(about["bars"]), "bars", toolkit.getLog().strip())


if __name__ == "__main__":
    (HERE / "drawn").mkdir(exist_ok=True)
    for sheet in SHEETS:
        if len(sys.argv) == 1 or sheet[0] in sys.argv[1:]:
            engrave(*sheet)
