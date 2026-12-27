"""Put the letters of a page together again as the words that were written.

A PDF keeps every letter by itself, and leaves out the spaces. A word here is everything that is
written on one line in one style, up to a wide hole, so a name of two words is one.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from .page import Letter, Page

# Between two letters, in letter sizes: a space, and a hole that parts two texts.
SPACE, HOLE = 0.13, 0.8


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    base: float  # the line it is written on
    size: float
    bold: bool = False
    italic: bool = False
    upright: bool = True  # False for a name that is written along the edge of the page

    @property
    def x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def y(self) -> float:
        return (self.y0 + self.y1) / 2


def words_of(page: Page) -> list[Word]:
    """The words of a page from the top, and those of one line from the left."""
    styles: dict[tuple, list[Letter]] = defaultdict(list)
    for letter in page.letters:
        if letter.upright:
            styles[style(letter)].append(letter)
    words = [word for letters in styles.values() for line in lines_of(letters) for word in parted(line)]
    words += turned([q for q in page.letters if not q.upright])
    return sorted(words, key=lambda w: (round(w.base), w.x0))


def lines_of(letters: Iterable[Letter]) -> Iterator[list[Letter]]:
    """Letters of one style on the same height, from the left."""
    line: list[Letter] = []
    for letter in sorted(letters, key=lambda q: q.base):
        if line and letter.base - line[0].base > 0.1 * letter.size:
            yield sorted(line, key=lambda q: q.x0)
            line = []
        line.append(letter)
    if line:
        yield sorted(line, key=lambda q: q.x0)


def parted(line: Sequence[Letter]) -> Iterator[Word]:
    """The words of one line."""
    word: list[Letter] = []
    for letter in line:
        if word and letter.x0 - word[-1].x1 > HOLE * letter.size:
            yield level_word(word)
            word = []
        word.append(letter)
    if word:
        yield level_word(word)


def level_word(word: Sequence[Letter]) -> Word:
    return joined(word, [q.x0 for q in word], [q.x1 for q in word])


def turned(letters: Sequence[Letter]) -> Iterator[Word]:
    """Words written upwards or downwards, in the order in which their letters were drawn."""
    word: list[Letter] = []
    for letter in letters:
        if word and not follows(word, letter):
            yield turned_word(word)
            word = []
        word.append(letter)
    if word:
        yield turned_word(word)


def follows(word: Sequence[Letter], letter: Letter) -> bool:
    last = word[-1]
    beside = min(last.x1, letter.x1) - max(last.x0, letter.x0) > 0
    hole = max(letter.y0 - last.y1, last.y0 - letter.y1)
    back = len(word) > 1 and (last.y0 - word[-2].y0) * (letter.y0 - last.y0) < 0
    return beside and not back and style(letter) == style(last) and hole < HOLE * letter.size


def turned_word(word: Sequence[Letter]) -> Word:
    if word[-1].y0 < word[0].y0:  # upwards
        return joined(word, [-q.y1 for q in word], [-q.y0 for q in word])
    return joined(word, [q.y0 for q in word], [q.y1 for q in word])


def style(letter: Letter) -> tuple[int, bool, bool]:
    return round(letter.size * 4), letter.bold, letter.italic


def joined(word: Sequence[Letter], starts: Sequence[float], ends: Sequence[float]) -> Word:
    """One word, with spaces where the next letter does not begin at the end of the one before."""
    text = word[0].text
    for i in range(1, len(word)):
        text += " " * (starts[i] - ends[i - 1] > SPACE * word[i].size) + word[i].text
    first = word[0]
    return Word(
        text,
        min(q.x0 for q in word),
        min(q.y0 for q in word),
        max(q.x1 for q in word),
        max(q.y1 for q in word),
        first.base,
        first.size,
        first.bold,
        first.italic,
        first.upright,
    )
