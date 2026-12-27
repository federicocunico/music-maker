"""A small model that reads one line of printed text. It is told nothing about music.

    letters = read(ink)     ink: the line alone, 1 where it is black

The model is a file of rapidocr-onnxruntime, made by PaddleOCR. It was taught Chinese and English, so most
of what it can answer is left out here. It runs on the processor, and the same picture always gives
the same letters.
"""

from __future__ import annotations

import importlib.util
import unicodedata
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

NAME = "ch_PP-OCRv4_rec_infer.onnx"
# Lines are this high for the model, and at least this wide: it does not see a letter that fills the picture.
HIGH, NARROWEST = 48, 96
# Letters of European languages, and what stands beside them.
OTHERS = "‘’“”–—…•°♭♯"


@dataclass(frozen=True)
class Heard:
    """A letter, where its middle is from the left of the ink, in pixels, and how sure the model is of it."""

    text: str
    x: float
    sure: float


@cache
def loaded():
    """The model, and which of its answers count: their places, and the letter for each."""
    import onnxruntime

    folder = importlib.util.find_spec("rapidocr_onnxruntime").submodule_search_locations[0]
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False  # it would keep the memory of the longest line
    session = onnxruntime.InferenceSession(
        str(Path(folder) / "models" / NAME), options, providers=["CPUExecutionProvider"]
    )
    letters = ["", *session.get_modelmeta().custom_metadata_map["character"].split("\n"), " "]
    kept = [i for i, letter in enumerate(letters) if not i or is_european(letter)]
    return session, np.array(kept), [unicodedata.normalize("NFKC", letters[i]) for i in kept]


def is_european(letter: str) -> bool:
    return len(letter) == 1 and (" " <= letter < "\x7f" or "\xa1" <= letter < "ɐ" or letter in OTHERS)


def read(ink: np.ndarray, white: float = 0.1) -> tuple[Heard, ...]:
    """The letters of a line, spaces included. ``white`` is what to add above and below, for its height."""
    return answered(((1 - ink) * 255).astype(np.uint8).tobytes(), ink.shape, white)


@lru_cache(maxsize=128)
def answered(paper: bytes, shape: tuple[int, int], white: float) -> tuple[Heard, ...]:
    """The answer is kept, as a line that is not taken at first is looked at again later."""
    session, kept, letters = loaded()
    margin = max(1, round(white * shape[0]))
    page = np.pad(np.frombuffer(paper, np.uint8).reshape(shape), margin, constant_values=255)
    scale = HIGH / page.shape[0]
    wide = max(1, round(page.shape[1] * scale))
    small = Image.fromarray(page).resize((wide, HIGH), Image.Resampling.BICUBIC)
    picture = np.ones((HIGH, max(wide, NARROWEST)), np.float32)
    picture[:, :wide] = np.asarray(small, np.float32) / 127.5 - 1
    answer = session.run(None, {session.get_inputs()[0].name: np.repeat(picture[None, None], 3, 1)})[0][0]
    answer = answer[:, kept]
    step = picture.shape[1] / len(answer) / scale
    best = answer.argmax(1)
    # One letter is said as long as it lasts, and nothing between two that are the same.
    starts = np.flatnonzero(np.diff(best, prepend=-1))
    found = []
    for start, stop in zip(starts, [*starts[1:], len(best)], strict=True):
        if best[start]:
            x = (start + stop) / 2 * step - margin
            found.append(Heard(letters[best[start]], x, float(answer[start:stop, best[start]].max())))
    return tuple(found)
