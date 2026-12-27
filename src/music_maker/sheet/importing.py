"""Whether a file is a sheet that can be read, asked before a song is made of it.

It is looked at in a process of its own, because it may come from anyone: a file that never ends, that
takes all the memory, or that brings down what opens it, is refused like any other. Pictures are made
into a PDF there too.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import traceback
from collections.abc import Sequence
from pathlib import Path

from . import limits

# For a PDF or a picture, and for each further picture.
SECONDS, EACH = 120, 3


class Unreadable(Exception):
    """Why the file cannot become a song. The message is shown to the user, and the cause is for the log."""


def look(files: Sequence[Path], to: Path, most_pages: int | None = None) -> dict:
    """The number of ``pages``, and the numbers of those that are only ``pictures``, or Unreadable.

    ``files`` is one PDF, which is copied to ``to``, or pictures, which become the pages of one there.
    ``most_pages`` are the most accepted.
    """
    file, seconds = files[0], SECONDS + EACH * (len(files) - 1)
    with tempfile.TemporaryDirectory() as folder:
        # Hundreds of names are more than a command may have on Windows.
        names = Path(folder) / "files.json"
        names.write_text(json.dumps([str(file.absolute()) for file in files]), encoding="utf-8")
        ended = limits.run(__name__, to, most_pages or 0, names, seconds, seconds=seconds)
    if ended.code == limits.NO_MEMORY:
        raise Unreadable(limits.TOO_MUCH_MEMORY)
    if ended.code == limits.NO_TIME:
        raise Unreadable(f"{file.name} takes too long to read.")
    if ended.code or not ended.out:
        # A file can bring down what opens it, but so can a mistake of ours: the log tells which.
        raise Unreadable(f"{file.name} could not be read. It may be damaged.") from ended.said
    found = json.loads(ended.out)
    if "why" in found:
        raise Unreadable(found["why"]) from ended.said
    return found


def examine(files: Sequence[Path], to: Path, most_pages: int) -> dict:
    """The answer of ``look``, or ``why`` there is none."""
    from . import vector
    from .pictures import Pictures, as_pdf

    name, unread = files[0].name, []
    try:
        if is_pdf(files[0]):
            shutil.copyfile(files[0], to)
        elif most_pages and len(files) > most_pages:
            return too_many(f"These are {len(files)} pictures", most_pages)
        else:
            as_pdf([(file, file.name) for file in files], to)
        about = vector.check(to, name)
        if most_pages and about.pages > most_pages:
            return too_many(f"{name} has {about.pages} pages", most_pages)
        # Mostly the first page tells. One without staves comes with its letters only.
        for page in vector.read_pdf(to, name=name, picture=Pictures(name).look):
            if page.flats:
                return {"pages": about.pages, "pictures": about.pictures}
            unread += [page.unread] if page.unread else []
    except vector.SheetError as e:
        if e.__cause__:
            traceback.print_exception(e)
        return {"why": str(e)}
    if unread and len(unread) == about.pages:
        return {"why": f"{name} cannot be read. {unread[0]}"}
    return {"why": f"No staff was found in {name}. It must hold sheet music or a tab."}


def is_pdf(file: Path) -> bool:
    return file.suffix.lower() == ".pdf"


def too_many(what: str, most: int) -> dict:
    return {"why": f"{what}, and this server reads sheets of up to {most}."}


if __name__ == "__main__":
    limits.begin(float(sys.argv[4]))
    those = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    print(json.dumps(examine([*map(Path, those)], Path(sys.argv[1]), int(sys.argv[2]))))
