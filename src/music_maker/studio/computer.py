"""Which device runs will use, asked once and in another process.

PyTorch takes hundreds of megabytes and several seconds to load. The server does
not need it, so it only asks.
"""

from __future__ import annotations

import subprocess
import sys
import threading

ASK = "from music_maker.models.registry import device; print(device())"
_answer: list[str] = []
_asking = threading.Lock()


def device(wait: bool = True) -> str | None:
    """ "cuda" or "cpu"; None when it is not known yet and ``wait`` is off."""
    if not wait:
        return _answer[0] if _answer else None
    with _asking:
        if not _answer:
            found = subprocess.run([sys.executable, "-c", ASK], capture_output=True, text=True).stdout.split()
            # When PyTorch does not even load, the run itself will say why.
            _answer.append(found[-1] if found else "cuda")
    return _answer[0]
