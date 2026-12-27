"""The outlines of the letters in the fonts of a PDF.

PDFium knows every kind of font, but gives an outline only for a Unicode letter, and the signs of
music often have none, or one that is wrong. So each font goes into a small PDF of its own, whose
table says that every code is the Unicode letter of the same number.
"""

from __future__ import annotations

import ctypes
from collections.abc import Callable

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from pdfminer.pdffont import PDFCIDFont, PDFFont
from pdfminer.pdfinterp import PDFResourceManager
from pdfminer.pdftypes import PDFStream, dict_value, resolve1
from pdfminer.psparser import PSLiteral, literal_name

from .page import Point
from .shapes import Outline, bend

FONT_FILES = ("FontFile", "FontFile2", "FontFile3")
# Code 0 stands for "no letter" in PDFium, and the fonts with codes of one byte do use it.
SHIFT = 256


class Manager(PDFResourceManager):
    """pdfminer's, which forgets what the file says about a font."""

    def __init__(self) -> None:
        super().__init__()
        self.specs: dict[PDFFont, dict] = {}

    def get_font(self, objid, spec) -> PDFFont:
        font = super().get_font(objid, spec)
        self.specs.setdefault(font, spec)
        return font


class Fonts:
    """The fonts of a document. Outlines are in letter sizes with y upwards, each found once."""

    def __init__(self) -> None:
        self.manager = Manager()
        self.outlines: dict[tuple[PDFFont, int], Outline] = {}
        self.styles: dict[PDFFont, tuple[str, bool, bool]] = {}
        self.handles: dict[PDFFont, object] = {}
        self.pages: list[pdfium.PdfPage] = []  # PDFium forgets a font when its page is closed

    def __enter__(self) -> Fonts:
        return self

    def __exit__(self, *_: object) -> None:
        self.handles.clear()
        for page in self.pages:
            page.close()
            page.pdf.close()

    def style(self, font: PDFFont) -> tuple[str, bool, bool]:
        """Name, bold, italic."""
        if font not in self.styles:
            name = str(literal_name(font.fontname) or "").split("+")[-1]
            low = name.lower()
            flags = font.flags if isinstance(font.flags, int) else 0
            weight = resolve1(font.descriptor.get("FontWeight"))
            heavy = isinstance(weight, (int, float)) and weight >= 600
            bold = heavy or bool(flags & 1 << 18) or any(w in low for w in ("bold", "black", "heavy"))
            italic = bool(flags & 1 << 6) or "italic" in low or "oblique" in low
            self.styles[font] = (name, bold, italic)
        return self.styles[font]

    def outline(self, font: PDFFont, code: int, weigh: Callable[[PDFStream], None]) -> Outline:
        """The outline of a letter, empty when the file has none. ``weigh`` may refuse a font."""
        if (font, code) not in self.outlines:
            if font not in self.handles:
                self.handles[font] = self.open(font, weigh)
            handle, shift = self.handles[font], 0 if isinstance(font, PDFCIDFont) else SHIFT
            path = raw.FPDFFont_GetGlyphPath(handle, code + shift, 1.0) if handle else None
            self.outlines[font, code] = glyph_outline(path) if path else ()
        return self.outlines[font, code]

    def open(self, font: PDFFont, weigh: Callable[[PDFStream], None]) -> object | None:
        """The font in PDFium. None when it is not in the file: another would come from this computer."""
        stream = next((s for k in FONT_FILES if (s := resolve1(font.descriptor.get(k)))), None)
        if not isinstance(stream, PDFStream):
            return None
        weigh(stream)
        spec = {k: v for k, v in self.manager.specs[font].items() if k != "ToUnicode"}
        page = pdfium.PdfDocument(alone(spec, isinstance(font, PDFCIDFont)))[0]
        self.pages.append(page)
        letter = raw.FPDFPage_GetObject(page, 0)
        handle = raw.FPDFTextObj_GetFont(letter) if letter else None
        return handle if handle and raw.FPDFFont_GetIsEmbedded(handle) == 1 else None


def alone(spec: dict, wide: bool) -> bytes:
    """A PDF with nothing but one letter of a font. ``wide`` is a font with codes of two bytes."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 9 9] /Contents 4 0 R"
        b" /Resources << /Font << /F 6 0 R >> >> >>",
        in_file(b"BT /F 1 Tf <0041> Tj ET"),
        in_file(own_numbers(wide)),
        b"",
    ]
    if wide:
        # pdfminer has turned the codes into the numbers of the letters, whatever the encoding was.
        inner = written({k: v for k, v in spec.items() if k != "Encoding"}, objects)
        name = written(spec.get("BaseFont"), objects)
        outer = b"/Type /Font /Subtype /Type0 /Encoding /Identity-H /ToUnicode 5 0 R"
        objects[5] = b"<< %s /BaseFont %s /DescendantFonts [%s] >>" % (outer, name, inner)
    else:
        objects[5] = written(spec, objects)[:-2] + b"/ToUnicode 5 0 R >>"
    data, places = b"%PDF-1.7\n", []
    for number, text in enumerate(objects, 1):
        places.append(len(data))
        data += b"%d 0 obj\n%s\nendobj\n" % (number, text)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    size = len(objects) + 1
    end = b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\n" % (size, table, size)
    return data + end + b"startxref\n%d\n%%%%EOF\n" % len(data)


def own_numbers(wide: bool) -> bytes:
    """The table that gives every code the Unicode letter of its number."""
    if wide:  # a range stays within one leading byte
        ranges = [b"<%04X> <%04X> <%04X>" % (i, i + 255, i) for i in range(0, 1 << 16, 256)]
        codes = b"<0000> <FFFF>"
    else:
        ranges, codes = [b"<00> <FF> <%04X>" % SHIFT], b"<00> <FF>"
    space = b"1 begincodespacerange %s endcodespacerange" % codes
    table = b"%d beginbfrange\n%s\nendbfrange" % (len(ranges), b"\n".join(ranges))
    return b"/CIDInit /ProcSet findresource begin begincmap %s\n%s endcmap end" % (space, table)


def in_file(data: bytes, words: bytes = b"") -> bytes:
    return b"<< /Length %d %s >>\nstream\n%s\nendstream" % (len(data), words, data)


def written(value: object, objects: list[bytes]) -> bytes:
    """A value of pdfminer as it is written in a PDF. A stream becomes one more of the ``objects``."""
    value = resolve1(value)
    if isinstance(value, bool):
        return b"true" if value else b"false"
    if isinstance(value, (int, float)):
        return f"{value:f}".rstrip("0").rstrip(".").encode() if isinstance(value, float) else b"%d" % value
    if isinstance(value, bytes):
        return b"<%s>" % value.hex().encode()
    if isinstance(value, PSLiteral):
        return name_of(value.name)
    if isinstance(value, (list, tuple)):
        return b"[%s]" % b" ".join(written(v, objects) for v in value)
    if isinstance(value, dict):
        return b"<< %s >>" % b" ".join(name_of(k) + b" " + written(v, objects) for k, v in value.items())
    if isinstance(value, PDFStream):
        packed = ("Length", "Filter", "DecodeParms", "F", "DP")
        words = {k: v for k, v in dict_value(value.attrs).items() if k not in packed}
        text = in_file(value.get_data(), written(words, objects)[2:-2])
        objects.append(text)
        return b"%d 0 R" % len(objects)
    return b"null"


def name_of(name: str | bytes) -> bytes:
    data = name if isinstance(name, bytes) else name.encode("utf-8")
    return b"/" + b"".join(bytes([c]) if chr(c).isalnum() and c < 128 else b"#%02X" % c for c in data)


def glyph_outline(path: object) -> Outline:
    """An outline of PDFium as closed lines."""
    x, y = ctypes.c_float(), ctypes.c_float()
    lines: list[list[Point]] = []
    handles: list[Point] = []
    for i in range(raw.FPDFGlyphPath_CountGlyphSegments(path)):
        segment = raw.FPDFGlyphPath_GetGlyphPathSegment(path, i)
        kind = raw.FPDFPathSegment_GetType(segment)
        raw.FPDFPathSegment_GetPoint(segment, x, y)
        point = (x.value, y.value)
        if kind == raw.FPDF_SEGMENT_MOVETO:
            lines.append([point])
        elif kind == raw.FPDF_SEGMENT_LINETO and lines:
            lines[-1].append(point)
        elif lines:
            handles.append(point)  # a bend comes as three points
            if len(handles) == 3:
                lines[-1] += bend(lines[-1][-1], *handles)
                handles = []
    return tuple(np.array(line) for line in lines if len(line) > 2)
