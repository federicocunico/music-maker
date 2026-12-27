"""Read the pages of a PDF that a notation program made.

    check(path)      number of pages, and which of them are only a picture
    read_pdf(path)   the pages, one after the other

pdfminer follows what a page draws. It knows the outlines of Type 3 letters, which are small
drawings; ``fonts.py`` finds those of the other fonts. A PDF comes from anybody: nothing in it is
executed, links and attachments are not looked at, and what is too large is refused.
"""

from __future__ import annotations

import logging
import math
import time
import zlib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from io import BytesIO
from itertools import islice
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from pdfminer.ascii85 import ascii85decode, asciihexdecode
from pdfminer.pdfdevice import PDFTextDevice
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdffont import PDFFont, PDFType3Font, PDFUnicodeNotDefined
from pdfminer.pdfinterp import PDFPageInterpreter
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import PDFStream, dict_value, list_value, num_value, resolve1, stream_value
from pdfminer.psparser import literal_name
from pdfminer.utils import apply_matrix_pt, mult_matrix

from .fonts import Fonts
from .limits import TOO_MUCH_MEMORY
from .lines import staves_of
from .page import NO_STAFF, Page, Point
from .shapes import Drawing, Drawn, Glyph, Matrix, Outline, Part, bend, part
from .sorting import sort
from .symbols import Symbols, symbols

# It warns about every oddity of a file, and here these are expected.
logging.getLogger("pdfminer").setLevel(logging.ERROR)

# A full page of a band has about 5,000 shapes, 2,000 letters and 0.5 MB of drawing.
MAX_SHAPES = 100_000
MAX_POINTS = 2_000_000
MAX_LETTERS = 50_000
MAX_BYTES = 50_000_000
MAX_DRAWINGS_INSIDE = 5_000
# The steps that follow hold all pages at once. This is what 200 full pages of a band leave for them.
MAX_IN_ALL = {"shapes": 1_500_000, "letters": 500_000, "points": 6_000_000}
# Points on a side: the largest page that the format has. Past it no picture of a line can be drawn.
LARGEST = 14_400
# A page is only a picture when images cover this much of it and it has fewer strokes than this.
PICTURE, FEW_STROKES = 0.4, 10
# With images that cover less it may still be one, which shows when its strokes make no staff.
SOME_PICTURE = 0.02
# Ways to write bytes as letters. They are often around another way, and grow four times at most.
PLAIN = {
    "ASCIIHexDecode": asciihexdecode,
    "AHx": asciihexdecode,
    "ASCII85Decode": ascii85decode,
    "A85": ascii85decode,
}
# Ways to write a letter that nobody sees, such as the text that a scanner found in a picture.
HIDDEN_TEXT = (3, 7)


class SheetError(ValueError):
    """The file cannot be read as a sheet. The message is for the user."""


class NotAPdf(SheetError):
    pass


class Protected(SheetError):
    pass


class Damaged(SheetError):
    pass


class TooMuch(SheetError):
    """It holds more than a sheet can, or takes too long."""


@dataclass(frozen=True)
class About:
    pages: int
    pictures: tuple[int, ...]  # pages that hold nothing but a picture, from 1


def check(path: Path | str, name: str | None = None) -> About:
    """Look at a file without reading it. Raises NotAPdf, Protected or Damaged. ``name`` is what the user
    calls it."""
    path, name = Path(path), name or Path(path).name
    with opened(path.read_bytes(), name) as document:
        try:
            pictures = tuple(
                i for i, page in enumerate(document, 1) if few_strokes(page) and covered(page) > SOME_PICTURE
            )
        except pdfium.PdfiumError as e:
            raise Damaged(f"{name} is damaged.") from e
        return About(len(document), pictures)


def read_pdf(
    path: Path | str,
    seconds: float | None = None,
    known: Symbols | None = None,
    name: str | None = None,
    picture: Callable[[pdfium.PdfPage, int], Page] | None = None,
) -> Iterator[Page]:
    """The pages of a PDF from the first. ``seconds`` is how long a page may take, and ``name`` what
    the user calls the file. ``picture`` reads those that hold only one, which are empty without it.

    A page without staves has only its letters. Raises SheetError as ``check`` does, and TooMuch.
    """
    data, name = Path(path).read_bytes(), name or Path(path).name
    known, left = known or symbols(), dict(MAX_IN_ALL)
    with opened(data, name) as document, Fonts() as fonts:
        for number, page in enumerate(pages_of(data, name, len(document)), 1):
            images = covered(document[number - 1]) if picture else 0
            if images > PICTURE and few_strokes(document[number - 1]):
                yield picture(document[number - 1], number)
                continue
            try:
                drawn = draw(number, page, shown(document, number), fonts, Limit(number, seconds))
                result = sort(drawn, known)
            except SheetError:
                raise
            except MemoryError as e:
                raise TooMuch(TOO_MUCH_MEMORY) from e
            except RecursionError as e:
                raise TooMuch(f"Page {number} of {name} holds more than a sheet can.") from e
            except Exception as e:  # pdfminer raises whatever it stumbles over
                raise Damaged(f"Page {number} of {name} is damaged.") from e
            weigh(result, left)
            if images > SOME_PICTURE and not staves_of(result):
                # The last lines of a sheet, or a title drawn over a picture of the music. A page of words
                # with a picture beside them stays what it is.
                seen = picture(document[number - 1], number)
                result = seen if seen.flats or seen.unread != NO_STAFF else result
            yield result


def weigh(page: Page, left: dict[str, int]) -> None:
    """Take what a page keeps from what is ``left`` for all of them."""
    lines = [*page.blocks, *page.curves]
    others = (page.flats, page.uprights, page.slanted, page.symbols, page.unknown)
    left["shapes"] -= len(lines) + sum(map(len, others))
    left["letters"] -= len(page.letters)
    left["points"] -= sum(len(line.points) for line in lines)
    if what := next((what for what, count in left.items() if count < 0), None):
        raise TooMuch(f"The first {page.number} pages have more {what} than a sheet of 200 full pages.")


def opened(data: bytes, name: str) -> pdfium.PdfDocument:
    if b"%PDF-" not in data[:1024]:
        raise NotAPdf(f"{name} is not a PDF.")
    try:
        return pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        if e.err_code in (raw.FPDF_ERR_PASSWORD, raw.FPDF_ERR_SECURITY):
            raise Protected(f"{name} is protected by a password.") from None
        raise Damaged(f"{name} is damaged.") from e


def pages_of(data: bytes, name: str, count: int) -> list[PDFPage]:
    """The pages as pdfminer sees them, which must be the ones that PDFium counted."""
    try:
        pages = list(PDFPage.create_pages(PDFDocument(PDFParser(BytesIO(data)))))
    except MemoryError as e:
        raise TooMuch(TOO_MUCH_MEMORY) from e
    except Exception as e:
        raise Damaged(f"{name} is damaged.") from e
    if len(pages) != count:
        raise Damaged(f"{name} is damaged: its list of pages is broken.")
    return pages


@dataclass(frozen=True)
class Shown:
    """The part of a page that is seen, in the units of the file, and how far it is turned."""

    box: tuple[float, float, float, float]  # left, bottom, right, top
    turned: int  # 0, 90, 180 or 270


def shown(document: pdfium.PdfDocument, number: int) -> Shown:
    """As PDFium shows it, which draws its picture. The file may give boxes with their corners the other
    way round, one larger than the paper or none, and an angle that is no quarter of a turn."""
    page = document[number - 1]
    # Its numbers have about seven figures: what comes after them is noise.
    x0, y0, x1, y1 = (round(side, 4) for side in page.get_bbox())
    turned = page.get_rotation()
    page.close()
    if not (x0 < x1 and y0 < y1):
        raise Damaged(f"Page {number} shows nothing: the part to be seen is outside its paper.")
    if max(x1 - x0, y1 - y0) > LARGEST:
        raise TooMuch(f"Page {number} is larger than {LARGEST / 72:.0f} inches, the most for a PDF.")
    return Shown((x0, y0, x1, y1), turned)


def few_strokes(page: pdfium.PdfPage) -> bool:
    """Is next to nothing drawn on this page? The text that a scanner finds in a picture does not count."""
    paths = page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH])
    return sum(1 for _ in islice(paths, FEW_STROKES)) < FEW_STROKES


def covered(page: pdfium.PdfPage) -> float:
    """Which share of a page is under images."""
    return sum(area(image) for image in images_of(page)) / (page.get_width() * page.get_height())


def images_of(page: pdfium.PdfPage) -> Iterator[pdfium.PdfImage]:
    return page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE])


def area(image: pdfium.PdfImage) -> float:
    """How much of the page it covers, also inside a drawing that has units of its own."""
    x0, y0, x1, y1 = image.get_bounds()
    size, around = (x1 - x0) * (y1 - y0), image.container
    while around:
        a, b, c, d, _, _ = around.get_matrix().get()
        size, around = size * abs(a * d - b * c), around.container
    return size


# What a page draws


@dataclass
class Limit:
    """Stops the reading of a page that holds too much or takes too long."""

    page: int
    seconds: float | None = None
    left: dict[str, int] = field(
        default_factory=lambda: {
            "shapes": MAX_SHAPES,
            "points": MAX_POINTS,
            "letters": MAX_LETTERS,
            "bytes": MAX_BYTES,
            "drawings inside others": MAX_DRAWINGS_INSIDE,
        }
    )

    def __post_init__(self) -> None:
        self.end = time.monotonic() + self.seconds if self.seconds else math.inf

    def take(self, what: str, count: int = 1) -> None:
        self.left[what] -= count
        if self.left[what] < 0:
            raise TooMuch(f"Page {self.page} has too many {what} for a sheet.")
        if time.monotonic() > self.end:
            raise TooMuch(f"Page {self.page} takes more than {self.seconds:g} seconds to read.")


def draw(number: int, page: PDFPage, seen: Shown, fonts: Fonts, limit: Limit) -> Drawn:
    """Everything that is visible on a page, in points from its top left."""
    x0, y0, x1, y1 = seen.box
    pen = Pen(fonts, limit)
    # Not process_page, which measures from the paper instead of the part of it that is shown.
    Interpreter(fonts.manager, pen).render_contents(page.resources, page.contents, ctm=to_page(seen))
    width, height = (y1 - y0, x1 - x0) if seen.turned % 180 else (x1 - x0, y1 - y0)
    return Drawn(number, width, height, pen.drawings, pen.glyphs)


def to_page(seen: Shown) -> Matrix:
    """From the units of the file to points from the top left of the page as it is shown."""
    x0, y0, x1, y1 = seen.box
    return {
        0: (1, 0, 0, -1, -x0, y1),
        90: (0, 1, 1, 0, -y0, -x0),
        180: (-1, 0, 0, 1, x1, -y0),
        270: (0, -1, -1, 0, y1, x1),
    }[seen.turned]


class Interpreter(PDFPageInterpreter):
    """pdfminer's, with limits."""

    def execute(self, streams: Sequence[object]) -> None:
        for stream in streams:
            self.device.limit.take("bytes", length(stream_value(stream)))
        super().execute(streams)

    def do_w(self, linewidth: object) -> None:
        # pdfminer's own makes it larger at once, which ``paint_path`` does when the pen is used.
        self.graphicstate.linewidth = num_value(linewidth)

    def do_gs(self, name: object) -> None:
        """The width of the pen can also come from a named state, which pdfminer leaves out."""
        states = dict_value(self.resources.get("ExtGState", {}))
        state = dict_value(states.get(literal_name(name), {}))
        if "LW" in state:
            self.do_w(resolve1(state["LW"]))

    def do_Do(self, name: object) -> None:
        self.device.limit.take("drawings inside others")
        super().do_Do(name)
        # The drawing inside moved the pen, and only a restored state moves it back.
        self.device.set_ctm(self.ctm)


def length(stream: PDFStream) -> int:
    """How long a stream is when unpacked, or longer than is allowed when it is packed several times. A
    small file can hold one that fills the memory."""
    data = stream.rawdata
    if data is None:
        return len(stream.get_data())
    longest = len(data)
    for name, _ in stream.get_filters():
        if literal_name(name) in ("FlateDecode", "Fl"):
            try:
                data = zlib.decompressobj().decompress(data, MAX_BYTES + 1)
            except zlib.error:
                break
        elif unpack := PLAIN.get(literal_name(name)):
            data = unpack(data)
        else:
            break  # pictures, and what nobody packs a drawing with
        longest = max(longest, len(data))
        if longest > MAX_BYTES:
            break
    return longest


class Pen(PDFTextDevice):
    """Keeps the visible shapes and letters that pdfminer meets."""

    def __init__(self, fonts: Fonts, limit: Limit):
        super().__init__(fonts.manager)
        self.fonts = fonts
        self.limit = limit
        self.drawings: list[Drawing] = []
        self.glyphs: list[Glyph] = []
        self.hidden = False
        self.last_filled: Sequence[tuple] = ()

    def paint_path(self, graphicstate, stroke, fill, evenodd, path) -> None:
        fill = fill and not is_white(graphicstate.ncolor, graphicstate.ncs.name)
        stroke = stroke and not is_white(graphicstate.scolor, graphicstate.scs.name)
        # Some programs fill a shape and then draw its edge: that is one shape.
        if not (fill or stroke) or (not fill and path == self.last_filled):
            return
        if fill:
            self.last_filled = path
        self.limit.take("shapes")
        self.limit.take("points", len(path))
        parts = tuple(parts_of(path, self.ctm, fill))
        if parts:
            a, b, c, d, _, _ = self.ctm
            wide = graphicstate.linewidth * math.sqrt(abs(a * d - b * c))
            self.drawings.append(Drawing(parts, 0.0 if fill else max(wide, 0.05), evenodd))

    def render_string(self, textstate, seq, ncs, graphicstate) -> None:
        # Letters that are not shown still move the ones after them.
        self.hidden = textstate.render in HIDDEN_TEXT or is_white(graphicstate.ncolor, ncs.name)
        super().render_string(textstate, seq, ncs, graphicstate)

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate) -> float:
        advance = font.char_width(cid)
        if not self.hidden:
            self.limit.take("letters")
            try:
                text = font.to_unichr(cid)
            except PDFUnicodeNotDefined:
                text = None
            if text is None or text.strip():
                place = mult_matrix((fontsize * scaling, 0, 0, fontsize, 0, rise), matrix)
                name, bold, italic = self.fonts.style(font)
                self.glyphs.append(Glyph(text, name, bold, italic, self.outline(font, cid), place, advance))
        return advance * fontsize * scaling

    def outline(self, font: PDFFont, code: int) -> Outline:
        if not isinstance(font, PDFType3Font):
            return self.fonts.outline(font, code, lambda file: self.limit.take("bytes", length(file)))
        if (font, code) not in self.fonts.outlines:
            self.fonts.outlines[font, code] = self.small_drawing(font, code)
        return self.fonts.outlines[font, code]

    def small_drawing(self, font: PDFType3Font, code: int) -> Outline:
        """The outline of a Type 3 letter."""
        spec = self.fonts.manager.specs[font]
        stream = resolve1(procedures(spec).get(code))
        if stream is None:
            return ()
        pen = Pen(self.fonts, self.limit)
        resources = resolve1(spec.get("Resources")) or {}
        Interpreter(self.fonts.manager, pen).render_contents(resources, [stream], ctm=font.matrix)
        filled = [d for d in pen.drawings if d.filled]
        return tuple(np.array(p.points) for d in filled for p in d.parts if len(p.points) > 2)


def procedures(spec: dict) -> dict[int, object]:
    """The drawing of each code of a Type 3 font."""
    encoding = resolve1(spec.get("Encoding"))
    streams = resolve1(spec.get("CharProcs")) or {}
    found, code = {}, 0
    for item in list_value(encoding.get("Differences", [])) if isinstance(encoding, dict) else []:
        if isinstance(item, int):
            code = item
        else:
            found[code] = streams.get(literal_name(item))
            code += 1
    return found


def is_white(color: object, space: str) -> bool:
    values = color if isinstance(color, (tuple, list)) else (color,)
    if not values or not all(isinstance(v, (int, float)) for v in values):
        return False  # a pattern
    if len(values) == 4 or space in ("Separation", "DeviceN"):
        return max(values) < 0.07  # no ink
    return space != "Indexed" and min(values) > 0.93


def parts_of(path: Sequence[tuple], matrix: Matrix, closed: bool) -> Iterator[Part]:
    """The parts of a path of pdfminer. A shape that is filled is closed even when its path is not."""
    points: list[Point] = []
    bends = 0

    def finish(close: bool) -> Part | None:
        return part(points, bends, close) if len(points) > 1 else None

    for step, *numbers in path:
        to = [apply_matrix_pt(matrix, (numbers[i], numbers[i + 1])) for i in range(0, len(numbers), 2)]
        if step == "m":
            if made := finish(closed):
                yield made
            points, bends = to, 0
        elif step == "h":
            if made := finish(True):
                yield made
            points, bends = points[:1], 0
        elif step == "l":
            points += to
        elif points:
            first = points[-1] if step == "v" else to[0]
            points += bend(points[-1], first, to[-2] if step != "y" else to[-1], to[-1])
            bends += 1
    if made := finish(closed):
        yield made
