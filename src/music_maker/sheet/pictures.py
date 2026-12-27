"""Pages that are pictures: where they come from, and what is done with one that cannot be read.

    Pictures(name).read(page, number)   the Page of a page of a PDF that holds only a picture
    Pictures(name).look(page, number)   whether it has staves, without reading them
    as_pdf(files, to)                   PNG and JPEG files as the pages of one PDF

Everything after the import knows only PDFs, so picture files become one. What the pixels hold is found
by the package ``picture``.
"""

from __future__ import annotations

import ctypes
import io
import math
import sys
import traceback
import warnings
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image, ImageOps

from .page import Flat, Page
from .picture import MARGIN, NoStaff, PictureReader, Refused, space_of, staves_of
from .vector import SheetError, TooMuch, area, images_of

KINDS = ("PNG", "JPEG")
# A file with more is not opened: on a side, and in all. 40 million are an A4 page at 600 dots per inch.
LONGEST, MOST = 20_000, 40_000_000
# A page is read with so many at most, which are 300 dots per inch on A4. More would take more memory than a
# sheet is given, and tell nothing. Fewer than the file has are worse, so it is made smaller only for this.
ENOUGH = 9_000_000
# Dots per inch of a page whose picture is not found, and those tried on a file, which rarely tells its own.
USUAL, TRIED = 200, (200, 100, 300)
# The size that the lines of a staff are given on the page of a file, in points from one to the next.
STAFF = 5.5
# How much more finely a picture may be drawn across than down.
SQUARE = 0.01
# A picture is drawn this much of a pixel inside its own, and its place is told in so many parts of a page.
INSIDE, FINE = 0.01, 10_000_000
# How much of a page a picture covers at least to say how finely it is drawn.
COVERS = 0.1
# A picture that is more than so many times as high as it is wide is cut into pages.
LONG = 2
# A row of pixels is blank when none is darker than this share of the paper.
PAPER = 0.8
# Of 255: a picture whose reds, greens and blues differ less has no colours but the shadows of a JPEG.
COLOURED = 40


class Pictures:
    """The pages of one sheet that are pictures. They are all printed alike, so one reader is for all."""

    def __init__(self, name: str = ""):
        self.name, self.reader = name, PictureReader()

    def read(self, page: pdfium.PdfPage, number: int) -> Page:
        return self._try(self.reader.read, page, number)

    def look(self, page: pdfium.PdfPage, number: int) -> Page:
        return self._try(only_lines, page, number)

    def _try(self, read: Callable, page: pdfium.PdfPage, number: int) -> Page:
        """One page that cannot be read does not cost the others: it says why, and is empty."""
        size = page.get_size()
        try:
            return read(pixels_of(page), number, size)
        except (Refused, TooMuch) as e:
            why = str(e)
        except MemoryError:
            raise
        except Exception:
            # Whatever a page can hold, it is no reason to lose the sheet. The log tells what it was.
            print(f"Page {number} of {self.name}:", file=sys.stderr)
            traceback.print_exc()
            why = "The picture of this page could not be read."
        return Page(number, *size, unread=why)


def only_lines(pixels: np.ndarray, number: int, points: tuple[float, float]) -> Page:
    """The page with the lines of its staves and nothing else."""
    _, staves, _ = staves_of(pixels, points)
    across, down = points[0] / pixels.shape[1], points[1] / pixels.shape[0]
    lines = [
        Flat((y - MARGIN) * down, (row.x0 - MARGIN) * across, (row.x1 - MARGIN) * across, 0.5)
        for row in staves
        for y in row.ys
    ]
    return Page(number, *points, flats=lines)


def pixels_of(page: pdfium.PdfPage) -> np.ndarray:
    """The picture of a page in grey, as fine as the file holds it and pixel by pixel where that can be."""
    (across, left), (down, top) = fitted(page)
    width, height = page.get_size()
    wide, high = (max(1, math.ceil(n - 2 * INSIDE)) for n in (width * across + left, height * down + top))
    bitmap = pdfium.PdfBitmap.new_native(wide, high, raw.FPDFBitmap_Gray)
    try:
        bitmap.fill_rect((255, 255, 255, 255), 0, 0, wide, high)
        matrix, whole = raw.FS_MATRIX(across, 0, 0, down, left, top), raw.FS_RECTF(0, 0, wide, high)
        raw.FPDF_RenderPageBitmapWithMatrix(bitmap, page, matrix, whole, raw.FPDF_GRAYSCALE)
        return bitmap.to_numpy().reshape(high, wide, -1)[..., 0].copy()
    finally:
        bitmap.close()


def fitted(page: pdfium.PdfPage) -> tuple[tuple[float, float], tuple[float, float]]:
    """How many pixels a point gets across and down, and how far all is moved, so that the pixels of the page
    are those of its picture. A picture that is drawn half a pixel beside them is blurred."""
    scale, finest = fineness(page)
    most = math.sqrt(ENOUGH / math.prod(page.get_size()))
    if finest and scale < most:
        box, pixels = shown_at(page, finest), finest.get_px_size()
        sides = [(box[2] - box[0], box[0]), (box[3] - box[1], box[1])]
        for one in (pixels, pixels[::-1]):  # the page or the picture may be turned
            if all(abs(n / (long * scale) - 1) < SQUARE for n, (long, _) in zip(one, sides, strict=True)):
                return tuple(on_pixels(n, *side) for n, side in zip(one, sides, strict=True))
    return (min(scale, most), 0.0), (min(scale, most), 0.0)


def on_pixels(count: int, long: float, start: float) -> tuple[float, float]:
    """The scale and the shift that give a side of so many pixels, from its length and start in points, just
    these pixels. It ends a little inside them: what reaches over by any fraction is given one more."""
    scale = (count - 2 * INSIDE) / long
    return scale, round(start * count / long) + INSIDE - start * scale


def shown_at(page: pdfium.PdfPage, image: pdfium.PdfImage) -> tuple[float, float, float, float]:
    """Where a picture is seen on its page, in points from the top left, whichever way the page is turned."""
    x0, y0, x1, y1 = image.get_bounds()
    width, height = page.get_size()
    xs, ys = [], []
    for x, y in ((x0, y0), (x1, y1)):
        across, down = ctypes.c_int(), ctypes.c_int()
        raw.FPDF_PageToDevice(page, 0, 0, FINE, FINE, 0, x, y, across, down)
        xs.append(across.value / FINE * width)
        ys.append(down.value / FINE * height)
    return min(xs), min(ys), max(xs), max(ys)


def fineness(page: pdfium.PdfPage) -> tuple[float, pdfium.PdfImage | None]:
    """How many pixels a point has in the finest pictures of the page, and the largest of these. A page may
    consist of many strips."""
    found = []
    for image in images_of(page):
        across, down = image.get_px_size()
        refuse_huge(across, down)
        if under := area(image):
            found.append((math.sqrt(across * down / under), under, image))
    least = COVERS * page.get_width() * page.get_height()
    for scale, under, _ in sorted(found, key=lambda f: -f[0]):
        least -= under
        if least < 0:
            # Inside a drawing its place is told in units of that drawing.
            alike = [f for f in found if f[0] > scale * (1 - SQUARE) and not f[2].container]
            return scale, max(alike, key=lambda f: f[1], default=(0, 0, None))[2]
    return USUAL / 72, None


def refuse_huge(across: int, down: int) -> None:
    if max(across, down) > LONGEST or across * down > MOST:
        raise TooMuch(too_large(f"This picture has {across} x {down} pixels."))


def too_large(what: str) -> str:
    most = f"At most {LONGEST} on a side and {MOST // 1_000_000} million in all can be read"
    return f"{what} {most}: 200 dots per inch are enough."


# --- files --------------------------------------------------------------------------------


def as_pdf(files: Sequence[tuple[Path, str]], to: Path) -> None:
    """Write pictures as the pages of a PDF, in this order. Each file comes with what the user calls it."""
    document = pdfium.PdfDocument.new()
    try:
        for file, name in files:
            for page in pages_from(file, name):
                # PDFium keeps every picture that is put into a document unpacked until that is closed.
                with pdfium.PdfDocument(page) as one:
                    document.import_pages(one)
        with to.open("wb") as f:
            document.save(f)
    finally:
        document.close()


def pages_from(file: Path, name: str) -> Iterator[bytes]:
    """The pages that a picture makes, each as a PDF: one, or several when it is a long strip."""
    picture, original = opened(file, name)
    parts = cut(picture)
    scale = next((found for part in parts if (found := pixels_a_point(part))), USUAL / 72)
    for part in parts:
        document = pdfium.PdfDocument.new()
        image = pdfium.PdfImage.new(document)
        if original:
            image.load_jpeg(io.BytesIO(original), inline=True)
        else:
            image.set_bitmap(pdfium.PdfBitmap.from_pil(part))
        across, down = part.width / scale, part.height / scale
        image.set_matrix(pdfium.PdfMatrix().scale(across, down))
        page = document.new_page(across, down)
        page.insert_obj(image)
        page.gen_content()
        page.close()
        out = io.BytesIO()
        document.save(out)
        document.close()
        yield out.getvalue()


def opened(file: Path, name: str) -> tuple[Image.Image, bytes | None]:
    """The picture in grey or colours on white, and the bytes of a JPEG that needs no change."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # it warns of large pictures, which are refused here
            with Image.open(file, formats=KINDS) as picture:
                refuse_huge(*picture.size)
                turned = picture.getexif().get(0x0112, 1) != 1
                as_it_is = picture.format == "JPEG" and picture.mode in ("L", "RGB") and not turned
                clear = no_finer(on_white(ImageOps.exif_transpose(picture) if turned else picture))
                as_it_is = as_it_is and clear.size == picture.size and not is_long(clear)
                return clear, file.read_bytes() if as_it_is else None
    except TooMuch as e:
        raise TooMuch(f"{name}: {e}") from None
    except Image.DecompressionBombError:  # so many that Pillow does not even tell how many
        raise TooMuch(f"{name}: {too_large('This picture is too large.')}") from None
    except Image.UnidentifiedImageError:
        raise SheetError(f"{name} is no PNG or JPEG picture.") from None
    except (OSError, SyntaxError, ValueError) as e:
        raise SheetError(f"{name} is damaged.") from e


def on_white(picture: Image.Image) -> Image.Image:
    """With paper where it is transparent, and in grey when it has no colours or would take much memory."""
    if picture.mode.startswith("I"):  # 16 bits, which Pillow would cut off at 255
        return in_eight_bits(np.asarray(picture))
    large = picture.width * picture.height > ENOUGH
    if picture.has_transparency_data:
        whole = picture if picture.mode in ("RGBA", "LA") else picture.convert("RGBA")
        ink = whole.convert("L" if large else "RGB")
        paper = Image.new(ink.mode, ink.size, "white")
        paper.paste(ink, mask=whole.getchannel("A"))
        picture = paper
    elif large or picture.mode in ("1", "L"):
        return picture.convert("L")
    picture = picture.convert("RGB") if picture.mode != "L" else picture
    return picture if large or has_colours(picture) else picture.convert("L")


def in_eight_bits(numbers: np.ndarray) -> Image.Image:
    grey, most = np.empty(numbers.shape, np.uint8), max(int(numbers.max()), 1)
    for start in range(0, len(numbers), 256):
        grey[start : start + 256] = numbers[start : start + 256].astype(np.float32) * (255 / most)
    return Image.fromarray(grey)


def has_colours(picture: Image.Image) -> bool:
    if picture.mode == "L":
        return False
    some = np.asarray(picture)[::3, ::3].astype(np.int16)
    return bool((some.max(2) - some.min(2)).max() > COLOURED)


def is_long(picture: Image.Image) -> bool:
    return picture.width * picture.height > ENOUGH and picture.height > LONG * picture.width


def no_finer(picture: Image.Image) -> Image.Image:
    """With no more pixels than a page is read with, so that the file is small too. A long one is cut instead."""
    share = math.sqrt(ENOUGH / (picture.width * picture.height))
    if share >= 1 or is_long(picture):
        return picture
    size = (max(int(side * share), 1) for side in picture.size)
    return picture.resize(tuple(size), Image.Resampling.BOX)


def cut(picture: Image.Image) -> list[Image.Image]:
    """A long strip, such as a cutting of a whole web page, in pages: between two lines of music."""
    if not is_long(picture):
        return [picture]
    grey = np.asarray(picture)
    blank = grey.min(1) > PAPER * int(np.median(grey))
    most, start, parts = ENOUGH // picture.width, 0, []
    while picture.height - start > most:
        there = np.flatnonzero(np.diff(np.pad(blank[start + most // 2 : start + most], 1).astype(np.int8)))
        gaps = there.reshape(-1, 2)
        first, last = max(gaps, key=lambda gap: gap[1] - gap[0], default=(most // 2,) * 2)
        end = start + most // 2 + int(first + last) // 2
        parts.append(picture.crop((0, start, picture.width, end)))
        start = end
    return [*parts, picture.crop((0, start, *picture.size))]


def pixels_a_point(picture: Image.Image) -> float | None:
    """So many that the staves get the size they have in print, or None without staves. What a file says of
    itself is seldom so: a cutting of the screen has 72 dots per inch whatever it shows."""
    pixels = np.asarray(picture.convert("L"))
    for dots in TRIED:
        try:
            _, staves, _ = staves_of(pixels, (pixels.shape[1] * 72 / dots, pixels.shape[0] * 72 / dots))
        except NoStaff:
            continue
        except Refused:
            return dots / 72  # so that it is refused for the same reason when it is read
        return space_of(staves) / STAFF
    return None
