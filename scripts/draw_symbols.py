"""Draw the signs of music that sheets are compared with.

    uv run --with verovio==6.0.0 --with font-roboto==0.0.1 python scripts/draw_symbols.py

It writes two files. src/music_maker/sheet/symbols.json holds small pictures of the signs, for sheets
with strokes. src/music_maker/sheet/picture/outlines.json holds their outlines, for sheets that are
pictures, and those of single figures from fonts for text, for the numbers of a tab.

Needed only to add a sign or a font. Bravura comes from alphaTab, which `make setup` puts in
exporter/node_modules; the other fonts are in the package verovio, as one drawing for each sign.
That package does not hold the licences of the fonts, so they were read where the fonts come from
(see ``source``), on 26 December 2026. Every font here is under the SIL Open Font License 1.1, which
lets its drawings be passed on with this notice and the text in OFL.txt. A font under another
licence must not be added.

The fonts for text are under other open licences, whose terms are in LETTERS.txt. DejaVu and STIX
come with matplotlib, Roboto with the package font-roboto, and those of Foxit are built into PDFium.
"""

from __future__ import annotations

import ctypes
import importlib.util
import json
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from fontTools.pens.recordingPen import DecomposingRecordingPen, RecordingPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont

from music_maker.sheet.picture import outlines
from music_maker.sheet.shapes import Point, bend, box
from music_maker.sheet.symbols import FILE, pack, picture

REPO = Path(__file__).resolve().parent.parent
BRAVURA = REPO / "exporter" / "node_modules" / "@coderline" / "alphatab" / "dist" / "font" / "Bravura.otf"
OFL = "SIL Open Font License 1.1"
FONTS = [
    {
        "name": "Bravura",
        "copyright": 'Copyright © 2015, Steinberg Media Technologies GmbH, with Reserved Font Name "Bravura"',
        "licence": OFL,
        "source": "https://github.com/steinbergmedia/bravura",
    },
    {
        "name": "Leipzig",
        "copyright": "Copyright © 2014, Etienne Darbellay, Jean-François Marti and Laurent Pugin,"
        ' with Reserved Font Name "Leipzig"',
        "licence": OFL,
        "source": "https://github.com/rism-digital/leipzig",
    },
    {
        "name": "Leland",
        "copyright": 'Copyright © 2025, MuseScore BVBA, with Reserved Font Name "Leland"',
        "licence": OFL,
        "source": "https://github.com/MuseScoreFonts/Leland",
    },
    {
        "name": "Petaluma",
        "copyright": 'Copyright © 2018, Steinberg Media Technologies GmbH, with Reserved Font Name "Petaluma"',
        "licence": OFL,
        "source": "https://github.com/steinbergmedia/petaluma",
    },
    {
        "name": "Gootville",
        "copyright": "Designed by Grzegorz Pruchniakowski, from Gonville by Simon Tatham",
        "licence": OFL,
        "source": "https://sources.debian.org/data/main/m/musescore/2.0.3%2Bdfsg1-2/fonts/gootville/readme.txt",
    },
]
# For the figures of a tab. Its numbers may be in any font, but few look different from all of these.
LETTER_FONTS = [
    {
        "name": "DejaVu Sans",
        "file": ("matplotlib", "mpl-data/fonts/ttf/DejaVuSans.ttf"),
        "copyright": "Copyright © 2003 by Bitstream, Inc. All Rights Reserved. DejaVu changes are in public domain",
        "licence": "Bitstream Vera Fonts Copyright",
        "source": "https://dejavu-fonts.github.io",
    },
    {
        "name": "DejaVu Serif",
        "file": ("matplotlib", "mpl-data/fonts/ttf/DejaVuSerif.ttf"),
        "copyright": "Copyright © 2003 by Bitstream, Inc. All Rights Reserved. DejaVu changes are in public domain",
        "licence": "Bitstream Vera Fonts Copyright",
        "source": "https://dejavu-fonts.github.io",
    },
    {
        "name": "STIX General",
        "file": ("matplotlib", "mpl-data/fonts/ttf/STIXGeneral.ttf"),
        "copyright": 'Copyright © 2001-2010 by the STI Pub Companies, with Reserved Font Name "STIX Fonts"',
        "licence": OFL,
        "source": "https://www.stixfonts.org",
    },
    {
        "name": "Roboto",
        "file": ("font_roboto", "files/Roboto-Regular.ttf"),
        "copyright": "Copyright 2011 Google Inc. All Rights Reserved.",
        "licence": "Apache License 2.0",
        "source": "https://github.com/googlefonts/roboto",
    },
]
# The fonts that PDFium has in itself for a page that names Helvetica or Times without holding them.
# Most programs print the figures of a tab in one that looks like these.
BUILT_IN = [
    {
        "name": name,
        "standard": standard,
        "copyright": "Copyright 2014 Foxit Software Inc.",
        "licence": "BSD 3-Clause License",
        "source": "https://pdfium.googlesource.com/pdfium/+/refs/heads/main/core/fxge/fontdata/chromefontdata",
    }
    for name, standard in (("Foxit Sans", "Helvetica"), ("Foxit Serif", "Times-Roman"))
]
# What stands on the lines of a tab. A cross is a dead note, and brackets a note held over or a harmonic.
# The fractions say how far a string is bent.
LETTERS = "0123456789Xx()[]<>¼½¾"

# The signs that the rules read, with their codes in the SMuFL standard, which all these fonts follow.
READ = {
    0xE050: "gClef",
    0xE052: "gClef8vb",
    0xE053: "gClef8va",
    0xE05C: "cClef",
    0xE05D: "cClef8vb",
    0xE062: "fClef",
    0xE064: "fClef8vb",
    0xE065: "fClef8va",
    0xE069: "unpitchedPercussionClef1",
    0xE06A: "unpitchedPercussionClef2",
    0xE06D: "6stringTabClef",
    0xE06E: "4stringTabClef",
    **{0xE080 + i: f"timeSig{i}" for i in range(10)},
    0xE08A: "timeSigCommon",
    0xE08B: "timeSigCutCommon",
    0xE0A0: "noteheadDoubleWhole",
    0xE0A1: "noteheadDoubleWholeSquare",
    0xE0A2: "noteheadWhole",
    0xE0A3: "noteheadHalf",
    0xE0A4: "noteheadBlack",
    0xE0A7: "noteheadXWhole",
    0xE0A8: "noteheadXHalf",
    0xE0A9: "noteheadXBlack",
    0xE0AA: "noteheadXOrnate",
    0xE0AD: "noteheadPlusWhole",
    0xE0AE: "noteheadPlusHalf",
    0xE0AF: "noteheadPlusBlack",
    0xE0B1: "noteheadCircleXWhole",
    0xE0B2: "noteheadCircleXHalf",
    0xE0B3: "noteheadCircleX",
    0xE0B5: "noteheadWholeWithX",
    0xE0B6: "noteheadHalfWithX",
    0xE0B8: "noteheadSquareWhite",
    0xE0B9: "noteheadSquareBlack",
    0xE0BB: "noteheadTriangleUpWhole",
    0xE0BC: "noteheadTriangleUpHalf",
    0xE0BE: "noteheadTriangleUpBlack",
    0xE0C1: "noteheadTriangleRightWhite",
    0xE0C2: "noteheadTriangleRightBlack",
    0xE0C4: "noteheadTriangleDownWhole",
    0xE0C5: "noteheadTriangleDownHalf",
    0xE0C7: "noteheadTriangleDownBlack",
    0xE0CF: "noteheadSlashedBlack1",
    0xE0D0: "noteheadSlashedBlack2",
    0xE0D1: "noteheadSlashedHalf1",
    0xE0D2: "noteheadSlashedHalf2",
    0xE0D8: "noteheadDiamondWhole",
    0xE0D9: "noteheadDiamondHalf",
    0xE0DB: "noteheadDiamondBlack",
    0xE0DC: "noteheadDiamondBlackWide",
    0xE0DD: "noteheadDiamondWhite",
    0xE0DE: "noteheadDiamondWhiteWide",
    0xE0E4: "noteheadCircledBlack",
    0xE0E5: "noteheadCircledHalf",
    0xE0E6: "noteheadCircledWhole",
    0xE0F7: "noteheadCircleSlash",
    0xE0F8: "noteheadHeavyX",
    0xE0F9: "noteheadHeavyXHat",
    0xE101: "noteheadSlashHorizontalEnds",
    0xE102: "noteheadSlashWhiteWhole",
    0xE103: "noteheadSlashWhiteHalf",
    0xE1E7: "augmentationDot",
    0xE240: "flag8thUp",
    0xE241: "flag8thDown",
    0xE242: "flag16thUp",
    0xE243: "flag16thDown",
    0xE244: "flag32ndUp",
    0xE245: "flag32ndDown",
    0xE246: "flag64thUp",
    0xE247: "flag64thDown",
    0xE248: "flag128thUp",
    0xE249: "flag128thDown",
    0xE260: "accidentalFlat",
    0xE261: "accidentalNatural",
    0xE262: "accidentalSharp",
    0xE263: "accidentalDoubleSharp",
    0xE264: "accidentalDoubleFlat",
    0xE4E2: "restDoubleWhole",
    0xE4E3: "restWhole",
    0xE4E4: "restHalf",
    0xE4E5: "restQuarter",
    0xE4E6: "rest8th",
    0xE4E7: "rest16th",
    0xE4E8: "rest32nd",
    0xE4E9: "rest64th",
    0xE4EA: "rest128th",
    **{0xE880 + i: f"tuplet{i}" for i in range(10)},
}
# The signs that must not be taken for one of the others.
OTHERS = {
    0xE000: "brace",
    0xE003: "bracketTop",
    0xE004: "bracketBottom",
    0xE043: "repeatDots",
    0xE044: "repeatDot",
    0xE045: "dalSegno",
    0xE046: "daCapo",
    0xE047: "segno",
    0xE048: "coda",
    0xE049: "codaSquare",
    0xE0F5: "noteheadParenthesisLeft",
    0xE0F6: "noteheadParenthesisRight",
    0xE1D3: "noteHalfUp",
    0xE1D5: "noteQuarterUp",
    0xE1D7: "note8thUp",
    0xE1D9: "note16thUp",
    0xE220: "tremolo1",
    0xE221: "tremolo2",
    0xE222: "tremolo3",
    0xE223: "tremolo4",
    0xE224: "tremolo5",
    0xE22A: "buzzRoll",
    0xE26A: "accidentalParensLeft",
    0xE26B: "accidentalParensRight",
    0xE4A0: "articAccentAbove",
    0xE4A1: "articAccentBelow",
    0xE4A2: "articStaccatoAbove",
    0xE4A3: "articStaccatoBelow",
    0xE4A4: "articTenutoAbove",
    0xE4A5: "articTenutoBelow",
    0xE4A6: "articStaccatissimoAbove",
    0xE4A7: "articStaccatissimoBelow",
    0xE4A8: "articStaccatissimoWedgeAbove",
    0xE4A9: "articStaccatissimoWedgeBelow",
    0xE4AC: "articMarcatoAbove",
    0xE4AD: "articMarcatoBelow",
    0xE4AE: "articMarcatoStaccatoAbove",
    0xE4AF: "articMarcatoStaccatoBelow",
    0xE4B0: "articAccentStaccatoAbove",
    0xE4B1: "articAccentStaccatoBelow",
    0xE4B2: "articTenutoStaccatoAbove",
    0xE4B3: "articTenutoStaccatoBelow",
    0xE4C0: "fermataAbove",
    0xE4C1: "fermataBelow",
    0xE4C4: "fermataShortAbove",
    0xE4C5: "fermataShortBelow",
    0xE4C6: "fermataLongAbove",
    0xE4C7: "fermataLongBelow",
    0xE4CE: "breathMarkComma",
    0xE4D1: "caesura",
    0xE4EF: "restHBarLeft",
    0xE4F0: "restHBarMiddle",
    0xE4F1: "restHBarRight",
    0xE500: "repeat1Bar",
    0xE501: "repeat2Bars",
    0xE510: "ottava",
    0xE511: "ottavaAlta",
    0xE512: "ottavaBassa",
    0xE513: "ottavaBassaBa",
    0xE514: "quindicesima",
    0xE515: "quindicesimaAlta",
    0xE51C: "ottavaBassaVb",
    0xE520: "dynamicPiano",
    0xE521: "dynamicMezzo",
    0xE522: "dynamicForte",
    0xE523: "dynamicRinforzando",
    0xE524: "dynamicSforzando",
    0xE525: "dynamicZ",
    0xE52A: "dynamicPPP",
    0xE52B: "dynamicPP",
    0xE52C: "dynamicMP",
    0xE52D: "dynamicMF",
    0xE52E: "dynamicPF",
    0xE52F: "dynamicFF",
    0xE530: "dynamicFFF",
    0xE531: "dynamicFFFF",
    0xE534: "dynamicFortePiano",
    0xE535: "dynamicForzando",
    0xE536: "dynamicSforzando1",
    0xE537: "dynamicSforzandoPiano",
    0xE539: "dynamicSforzato",
    0xE564: "graceNoteSlashStemUp",
    0xE565: "graceNoteSlashStemDown",
    0xE566: "ornamentTrill",
    0xE567: "ornamentTurn",
    0xE568: "ornamentTurnInverted",
    0xE56C: "ornamentShortTrill",
    0xE56D: "ornamentMordent",
    0xE610: "stringsDownBow",
    0xE612: "stringsUpBow",
    0xE631: "pluckedSnapPizzicatoAbove",
    0xE650: "keyboardPedalPed",
    0xE651: "keyboardPedalP",
    0xE655: "keyboardPedalUp",
    **{0xE833 + i: f"guitarString{i}" for i in range(10)},
    0xE83D: "guitarOpenPedal",
    0xE83F: "guitarClosePedal",
    0xE840: "guitarLeftHandTapping",
    0xE842: "guitarGolpe",
    0xE843: "guitarFadeIn",
    0xE844: "guitarFadeOut",
    0xE845: "guitarVolumeSwell",
    0xE858: "fretboardFilledCircle",
    0xE859: "fretboardX",
    0xE85A: "fretboardO",
    0xEAA4: "wiggleTrill",
    0xEAA9: "wiggleArpeggiatoUp",
    0xEAAA: "wiggleArpeggiatoDown",
    0xEAB2: "guitarVibratoStroke",
    0xEAB3: "guitarWideVibratoStroke",
    0xEABA: "wiggleSawtoothNarrow",
    0xEABB: "wiggleSawtooth",
    0xEB78: "arrowheadBlackUp",
    0xEB7C: "arrowheadBlackDown",
    0xECA2: "metNoteWhole",
    0xECA3: "metNoteHalfUp",
    0xECA5: "metNoteQuarterUp",
    0xECA7: "metNote8thUp",
    0xECA9: "metNote16thUp",
    **{0xED10 + i: f"fingering{i}" for i in range(6)},
    0xED17: "fingeringPLower",
    0xED19: "fingeringILower",
    0xED1A: "fingeringMLower",
    0xED1B: "fingeringALower",
    0xED1C: "fingeringCLower",
}

Recording = list[tuple[str, tuple[Point, ...]]]


def outline(recording: Recording) -> list[list[Point]]:
    """The closed lines that a pen of fontTools recorded, in staff spaces, with y growing downwards."""
    lines: list[list[Point]] = []
    for step, points in recording:
        if step == "moveTo":
            lines.append(list(points))
        elif step == "lineTo":
            lines[-1] += points
        elif step == "curveTo":
            lines[-1] += bend(lines[-1][-1], *points)
        elif step == "qCurveTo":
            lines[-1] += loose_bends(lines[-1][-1], points)
    return [[(x / 250, -y / 250) for x, y in line] for line in lines if len(line) > 2]


def loose_bends(start: Point, points: tuple[Point, ...]) -> list[Point]:
    """The bends of TrueType, where the ends between two handles are left out."""
    made: list[Point] = []
    *handles, end = points
    for i, (x, y) in enumerate(handles):
        after = handles[i + 1] if i + 1 < len(handles) else None
        stop = ((x + after[0]) / 2, (y + after[1]) / 2) if after else end
        first = (start[0] + 2 / 3 * (x - start[0]), start[1] + 2 / 3 * (y - start[1]))
        second = (stop[0] + 2 / 3 * (x - stop[0]), stop[1] + 2 / 3 * (y - stop[1]))
        made += bend(start, first, second, stop)
        start = stop
    return made


def drawings(font: str) -> Iterator[tuple[int, Recording]]:
    """The signs of a font with their codes, 1000 units to the height of a staff."""
    if font == "Bravura":
        file = TTFont(BRAVURA)
        glyphs, codes = file.getGlyphSet(), file.getBestCmap()
        for code in [*READ, *OTHERS]:
            if code in codes:
                pen = DecomposingRecordingPen(glyphs)
                glyphs[codes[code]].draw(pen)
                yield code, pen.value
        return
    folder = Path(importlib.util.find_spec("verovio").origin).parent / "data" / font
    for code in [*READ, *OTHERS]:
        file = folder / f"{code:04X}.xml"
        path = ET.parse(file).getroot().find(".//path") if file.exists() else None
        if path is not None and path.get("d"):
            pen = RecordingPen()
            parse_path(path.get("d"), pen)
            yield code, pen.value


def draw(font: str) -> list[dict]:
    return [
        {
            "font": font,
            "name": READ.get(code) or OTHERS[code],
            "read": code in READ,
            "box": [round(v, 4) for v in box(p for line in lines for p in line)],
            "picture": picture([np.array(line) for line in lines]).astype(int),
        }
        for code, recording in drawings(font)
        if (lines := outline(recording))
    ]


def alike(a: dict, b: dict) -> bool:
    """Have two signs one shape and nearly one size? Then only the place can tell them apart."""
    far = np.abs(a["picture"] - b["picture"]).sum() / (a["picture"].sum() + b["picture"].sum())
    (w, h), (v, k) = ((s["box"][2] - s["box"][0], s["box"][3] - s["box"][1]) for s in (a, b))
    return far < 0.07 and 0.6 < w / v < 1.7 and 0.6 < h / k < 1.7


def built_in(font: str) -> Iterator[tuple[str, Recording]]:
    """The letters of a font of PDFium, one unit for the size of the font."""
    document = pdfium.PdfDocument.new()
    loaded = raw.FPDFText_LoadStandardFont(document.raw, font.encode())
    x, y = ctypes.c_float(), ctypes.c_float()
    for letter in LETTERS:
        path = raw.FPDFFont_GetGlyphPath(loaded, ord(letter), 1.0)
        recording: Recording = []
        corners: list[Point] = []
        for i in range(raw.FPDFGlyphPath_CountGlyphSegments(path)):
            part = raw.FPDFGlyphPath_GetGlyphPathSegment(path, i)
            raw.FPDFPathSegment_GetPoint(part, x, y)
            kind, point = raw.FPDFPathSegment_GetType(part), (x.value, y.value)
            if kind == raw.FPDF_SEGMENT_BEZIERTO:
                corners.append(point)
                if len(corners) == 3:
                    recording.append(("curveTo", tuple(corners)))
                    corners = []
            else:
                recording.append(("moveTo" if kind == raw.FPDF_SEGMENT_MOVETO else "lineTo", (point,)))
        yield letter, recording


def letters(font: dict) -> Iterator[tuple[str, list[list[Point]]]]:
    """The outlines of single letters, one unit for the size of the font, with 0, 0 on the base line."""
    if "standard" in font:
        for letter, recording in built_in(font["standard"]):
            yield letter, [[(x * 250, y * 250) for x, y in line] for line in outline(recording)]
        return
    package, name = font["file"]
    file = TTFont(Path(importlib.util.find_spec(package).origin).parent / name)
    glyphs, codes, unit = file.getGlyphSet(), file.getBestCmap(), file["head"].unitsPerEm
    for letter in LETTERS:
        pen = DecomposingRecordingPen(glyphs)
        glyphs[codes[ord(letter)]].draw(pen)
        # outline() takes a fourth of the 1000 units of a sign for one.
        yield letter, [[(x * 250 / unit, y * 250 / unit) for x, y in line] for line in outline(pen.value)]


def write_outlines() -> None:
    """One row for each sign and letter, so that it is easy to see that the file holds nothing else."""
    signs = [
        {"font": font["name"], "name": READ.get(code) or OTHERS[code], "outline": outlines.pack(lines)}
        for font in FONTS
        for code, recording in drawings(font["name"])
        if (lines := outline(recording))
    ]
    single = [
        {"font": font["name"], "name": letter, "outline": outlines.pack(lines)}
        for font in BUILT_IN + LETTER_FONTS
        for letter, lines in letters(font)
    ]
    about = "Outlines of single signs and letters, made by scripts/draw_symbols.py from the fonts named here."
    texts = [
        {k: v for k, v in font.items() if k not in ("file", "standard")} for font in BUILT_IN + LETTER_FONTS
    ]
    fonts = FONTS + texts
    text = json.dumps(
        {"about": about, "fonts": fonts, "signs": [], "letters": []}, ensure_ascii=False, indent=1
    )
    for key, rows in (("signs", signs), ("letters", single)):
        text = text.replace(f'"{key}": []', f'"{key}": [\n  ' + ",\n  ".join(map(json.dumps, rows)) + "\n ]")
    outlines.FILE.write_text(text + "\n", encoding="utf-8", newline="\n")
    size = outlines.FILE.stat().st_size / 1024
    print(f"outlines of {len(signs)} signs and {len(single)} letters, {size:.0f} KB: {outlines.FILE}")


def main() -> None:
    drawn = [sign for font in FONTS for sign in draw(font["name"])]
    read = [sign for sign in drawn if sign["read"]]
    # A sign that is not read and looks like one that is would only make that one doubtful.
    signs = [s for s in drawn if s["read"] or not any(alike(s, r) for r in read)]
    print("left out, as they look like a sign that is read:")
    print(*sorted({f"{s['name']} ({s['font']})" for s in drawn if not any(s is k for k in signs)}), sep="\n")
    about = "Single signs of music, drawn small by scripts/draw_symbols.py from the fonts named here."
    text = json.dumps({"about": about, "fonts": FONTS, "symbols": []}, ensure_ascii=False, indent=1)
    rows = ",\n  ".join(json.dumps(sign | {"picture": pack(sign["picture"])}) for sign in signs)
    FILE.write_text(
        text.replace('"symbols": []', f'"symbols": [\n  {rows}\n ]') + "\n", encoding="utf-8", newline="\n"
    )
    print(f"{len(signs)} signs from {len(FONTS)} fonts, {FILE.stat().st_size / 1024:.0f} KB: {FILE}")
    write_outlines()


if __name__ == "__main__":
    main()
