"""The sheets of a folder as pictures, to measure how those are read.

    as_pictures(sheet, to, dpi=200, quality=0)

The pages keep their size. With a ``quality`` they are JPEG, which leaves shadows around everything.
"""

from __future__ import annotations

import io
from pathlib import Path

import pypdfium2 as pdfium


def as_pictures(sheet: Path, to: Path, dpi: int, quality: int = 0) -> None:
    """Write a PDF whose pages are pictures of those of this one."""
    drawn = pdfium.PdfDocument.new()
    with pdfium.PdfDocument(sheet) as document:
        for page in document:
            width, height = page.get_size()
            bitmap = page.render(scale=dpi / 72, grayscale=True)
            image = pdfium.PdfImage.new(drawn)
            if quality:
                file = io.BytesIO()
                bitmap.to_pil().save(file, "JPEG", quality=quality)
                image.load_jpeg(file, inline=True)
            else:
                image.set_bitmap(bitmap)
            image.set_matrix(pdfium.PdfMatrix().scale(width, height))
            copy = drawn.new_page(width, height)
            copy.insert_obj(image)
            copy.gen_content()
            for used in (copy, bitmap, page):
                used.close()
    with to.open("wb") as file:
        drawn.save(file)
    drawn.close()
