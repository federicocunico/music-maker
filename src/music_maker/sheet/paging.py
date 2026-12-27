"""Write what the pages of a PDF hold, in a process of its own: see ``limits``.

    run(file, name, out, seconds, read)

A page at a time, on a line of its own: together they would take a lot of memory.
"""

from __future__ import annotations

import json
import sys
import traceback
from collections.abc import Callable, Iterator
from pathlib import Path

from . import limits
from .page import Page


class Unread(Exception):
    """Why the reading stopped. The message is shown to the user, and the cause is for the log."""


def run(file: Path, name: str, out: Path, seconds: float | None, read: Callable[[int], None]) -> None:
    """``name`` is what the user calls the file, ``seconds`` how long a page may take, and ``read`` is
    told how many pages are done. Raises Unread."""
    told = {"read": 0}

    def heard(line: bytes) -> None:
        told.update(json.loads(line))
        read(told["read"])

    ended = limits.run(__name__, file, name, out, seconds or 0, heard=heard)
    if ended.code == limits.NO_MEMORY:
        raise Unread(limits.TOO_MUCH_MEMORY)
    page = told["read"] + 1
    if ended.code == limits.NO_TIME:
        raise Unread(f"Page {page} takes more than {seconds:g} seconds to read.")
    if ended.code:
        raise Unread(f"Page {page} of {name} could not be read. It may be damaged.") from ended.said
    if "why" in told:
        raise Unread(told["why"]) from ended.said


def write(file: Path, name: str, out: Path, seconds: float | None) -> None:
    from . import vector
    from .pictures import Pictures

    watch = limits.begin(seconds)
    try:
        with out.open("w", encoding="utf-8") as f:
            f.write("[")
            for page in vector.read_pdf(file, seconds, name=name, picture=Pictures(name).read):
                text = json.dumps(page.as_json(), ensure_ascii=False, separators=(",", ":"))
                f.write(("\n" if page.number == 1 else ",\n") + text)
                print(json.dumps({"read": page.number}), flush=True)
                watch.give(seconds)
            f.write("\n]\n")
    except vector.SheetError as e:
        if e.__cause__:
            traceback.print_exception(e)
        print(json.dumps({"why": str(e)}))


def pages_in(file: Path) -> Iterator[Page]:
    """The pages that ``write`` wrote. As text, all of them would take several times their own memory."""
    with file.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith("{"):
                yield Page.from_json(json.loads(line.rstrip(",\n")))


if __name__ == "__main__":
    write(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), float(sys.argv[4]) or None)
