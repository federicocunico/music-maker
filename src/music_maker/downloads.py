"""What the program is downloading, and how far it has got, for the studio to show.

Libraries report their downloads with tqdm progress bars. ``follow`` turns the
bars into calls to a listener; only bars counting bytes inside ``downloading``
are passed on, under the name given there.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterator

# {"name", "done", "total", "checking"} while something is downloaded, None when it ends.
Listener = Callable[[dict | None], None]
EVERY = 0.25  # seconds between two reports

_listener: Listener | None = None
_name: str | None = None
_told = False  # whether anything was reported inside the outermost ``downloading``


@contextlib.contextmanager
def downloading(name: str) -> Iterator[None]:
    """Downloads inside are reported as ``name``; an outer name wins over an inner one.

    Nothing is reported when nothing had to be downloaded."""
    global _name, _told
    outer = _name
    if outer is None:
        _told = False
    _name = outer or name
    try:
        yield
    finally:
        _name = outer
        if outer is None and _told and _listener:
            _listener(None)


def _tell(done: int, total: int | None, checked: bool = False) -> None:
    global _told
    if _name and _listener:
        _told = True
        _listener({"name": _name, "done": done, "total": total, "checking": checked})


def starting() -> None:
    """Before the first byte, and while another run downloads the same: the size is not known yet."""
    _tell(0, None)


def checking() -> None:
    """The download is over and its files are being checked: no bar can say how long."""
    _tell(0, None, checked=True)


class _Nowhere:
    def write(self, text: str) -> None:
        pass

    def flush(self) -> None:
        pass


def follow(listener: Listener) -> Callable[[], None]:
    """Send downloads to ``listener``; the bars are no longer printed. Returns what undoes it."""
    global _listener
    from tqdm import std

    _listener = listener
    original_init, original_update = std.tqdm.__init__, std.tqdm.update
    last = [0.0]

    def init(self, *args, **kwargs) -> None:
        # Counted even where bars are turned off, and never printed.
        original_init(self, *args, **{**kwargs, "disable": False, "file": _Nowhere()})

    def update(self, n=1):
        result = original_update(self, n)
        if _name is not None and getattr(self, "unit", "") in ("B", "iB"):
            now, total = time.monotonic(), self.total
            if now - last[0] >= EVERY or (total and self.n >= total):
                last[0] = now
                _tell(int(self.n), int(total) if total else None)
        return result

    std.tqdm.__init__, std.tqdm.update = init, update

    def undo() -> None:
        global _listener
        std.tqdm.__init__, std.tqdm.update = original_init, original_update
        _listener = None

    return undo
