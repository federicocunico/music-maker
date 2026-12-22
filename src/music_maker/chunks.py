"""How far a model has got through the audio, counted from its progress bar.

audio-separator counts the chunks it has processed with a tqdm bar. ``counting``
turns the steps of that bar into calls to a listener.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterator

from .downloads import _Nowhere

# A bar younger than this is preparation, over at once: its count is not progress.
AFTER = 1.0


@contextlib.contextmanager
def counting(listener: Callable[[float], None]) -> Iterator[None]:
    """Report the share of chunks done, from 0 to 1, of the bars that run inside."""
    from tqdm import std

    original_init, original_update = std.tqdm.__init__, std.tqdm.update

    def init(self, *args, **kwargs) -> None:
        # A bar that is turned off never counts. Every step, and nothing printed.
        kwargs |= {"disable": False, "file": _Nowhere(), "mininterval": 0, "miniters": 1}
        original_init(self, *args, **kwargs)
        self.since = time.monotonic()

    def update(self, n=1):
        result = original_update(self, n)
        items = self.iterable
        if (
            self.unit not in ("B", "iB")  # a download
            and not (isinstance(items, range) and items.step < 0)  # VR models loading their bands
            and self.total
            and time.monotonic() - getattr(self, "since", float("inf")) >= AFTER
        ):
            listener(min(self.n / self.total, 1.0))
        return result

    std.tqdm.__init__, std.tqdm.update = init, update
    try:
        yield
    finally:
        std.tqdm.__init__, std.tqdm.update = original_init, original_update
