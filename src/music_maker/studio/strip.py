"""A strip of a page of a sheet as a picture, to be looked at beside the tab.

It is drawn in a process of its own. The PDF may come from anyone, and what draws it is not written
in Python: a file that brings it down, never ends or takes all the memory, costs one picture and not
the studio. Nor can it be used from several threads, which the studio has.
"""

from __future__ import annotations

import sys
from pathlib import Path

from ..sheet import limits

NARROWEST, WIDEST = 100, 2400  # pixels
MOST = 10_000_000  # pixels of a picture: a whole page as wide as that
SECONDS = 20
KIND = "image/png"


class NotDrawn(Exception):
    """The message is shown to the user."""


def draw(file: Path, page: int, top: float, bottom: float | None, width: int) -> bytes:
    """A PNG of a page, counted from 1, between two heights in points from its top."""
    end = "end" if bottom is None else bottom
    ended = limits.run(__name__, file, page, top, end, width, seconds=SECONDS)
    if ended.code == limits.NO_MEMORY:
        raise NotDrawn(limits.TOO_MUCH_MEMORY)
    if ended.code == limits.NO_TIME:
        raise NotDrawn(f"Page {page} takes too long to draw.")
    if ended.code or not ended.out:
        raise NotDrawn(f"Page {page} could not be drawn.") from ended.said
    return ended.out


def main() -> None:
    import pypdfium2

    file, page, top, bottom, width = sys.argv[1:]
    with pypdfium2.PdfDocument(file) as pdf:
        drawn = pdf[int(page) - 1]
        across, down = drawn.get_size()
        first = min(max(float(top), 0.0), down - 1)
        last = down if bottom == "end" else min(max(float(bottom), first + 1), down)
        # A little less, because a picture of 1400.0000001 pixels is given 1401.
        scale = (min(max(int(width), NARROWEST), WIDEST) - 0.001) / across
        scale = min(scale, (MOST / (across * (last - first))) ** 0.5)
        crop = (0, down - last, 0, first)
        picture = drawn.render(scale=scale, crop=crop, may_draw_forms=False, draw_annots=False)
        picture.to_pil().save(sys.stdout.buffer, "PNG")


if __name__ == "__main__":
    limits.begin(SECONDS)
    main()
