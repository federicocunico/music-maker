"""Read the words over the notes that say how to play them, such as P.M., with the line behind them."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise

from .beats import Group
from .page import Letter, Upright
from .words import HOLE, SPACE, lines_of, style

# What a label says: the sign, and its value.
LABELS = {
    r"P\. ?M\.?|\bPM\b|[Pp]alm[ -]?[Mm]ut(?:e|ing|ed)\b\.?": ("palm", True),
    r"[Ll]et ?[Rr]i?ng\b\.?": ("ring", True),  # the thin letter is easily lost in a picture
    r"N\. ?H\.?|\bNH\b|\b[Hh]arm\.": ("harmonic", "natural"),
    r"A\. ?H\.?|\bAH\b": ("harmonic", "artificial"),
    r"P\. ?H\.?|\bPH\b": ("harmonic", "pinch"),
    r"T\. ?H\.?|\bTH\b": ("harmonic", "tap"),
    r"S\. ?H\.?|\bSH\b": ("harmonic", "semi"),
    r"\b[Ff]dbk\b\.?|[Ff]eedback": ("harmonic", "feedback"),
    r"\bw/ ?bar\b\.?": ("bar", True),
    r"P\. ?S\.|[Pp]ick ?(?:slide|scrape)": ("pick slide", True),
}
LETTERS = {"S": "slap", "P": "pop", "T": "tap"}
PATTERN = re.compile("|".join(f"({text})" for text in LABELS))
# The dashed line behind a label: how far from it the line begins, the largest hole in it, and how
# long one dash is. All in spaces of the staves.
FIRST_DASH, NEXT_DASH, LONGEST_DASH = 5.5, 1.2, 3.0
# How high the small stroke is that ends the line.
HOOK = 1.6


@dataclass(eq=False)
class Label:
    kind: str
    value: object
    x0: float
    x1: float
    y: float  # the middle of its letters
    size: float
    dash: float | None = None  # where the line behind it begins
    end: float | None = None  # and where it ends
    hook: Upright | None = None  # the small stroke there


@dataclass
class Line:
    """The text of one line, and the letter that each of its characters stands for."""

    text: str
    letters: list[Letter | None]

    def part(self, start: int, end: int) -> list[Letter]:
        return [q for q in self.letters[start:end] if q]


def lines_in(group: Group, top: float, bottom: float) -> Iterator[Line]:
    """What is written between two heights over or under a row. A wide hole is a new line."""
    unit, row = group.unit, group.row
    styles: dict[tuple, list[Letter]] = defaultdict(list)
    for q in group.page.letters:
        inside = top < q.base - 0.25 * q.size < bottom and row.x0 - 3 * unit < q.x0 < row.x1 + 2 * unit
        if q.upright and inside and id(q) not in group.taken:
            styles[style(q)].append(q)
    for letters in styles.values():
        for line in (part for whole in lines_of(letters) for part in apart(whole)):
            text, found = "", []
            for i, letter in enumerate(line):
                hole = (letter.x0 - line[i - 1].x1) / letter.size if i else 0.0
                space = "\n" if hole > HOLE else " " if hole > SPACE else ""
                text += space + letter.text
                found += [None] * len(space) + [letter]
            yield Line(text, found)


def apart(line: Sequence[Letter]) -> list[Sequence[Letter]]:
    """Two texts printed over each other, such as a P.M. and the name of a chord, hardly ever stand on
    exactly the same height."""
    over = any(b.x0 < a.x1 - 0.3 * a.size for a, b in pairwise(line))
    if not over:
        return [line]
    texts: dict[float, list[Letter]] = defaultdict(list)
    for letter in line:
        texts[round(letter.base, 1)].append(letter)
    return list(texts.values())


def labels_of(group: Group) -> list[Label]:
    """The labels of a track. The same one over the staff and over the tab is one."""
    found: list[Label] = []
    for top, bottom in group.zones:
        here = []
        for line in lines_in(group, top, bottom):
            for match in PATTERN.finditer(line.text):
                letters = line.part(*match.span())
                kind, value = list(LABELS.values())[match.lastindex - 1]
                first, last = letters[0], letters[-1]
                label = Label(kind, value, first.x0, last.x1, first.base - 0.25 * first.size, first.size)
                group.taken |= {id(q) for q in letters}
                here.append(label)
        for label in here:
            follow_line(group, label, here)
        found += [label for label in here if not any(repeats(label, o, group.unit) for o in found)]
    return found


def repeats(label: Label, other: Label, unit: float) -> bool:
    if (label.kind, label.value) != (other.kind, other.value):
        return False
    return other.x0 < label.x1 + unit and (other.end or other.x1) > label.x0 - unit


def follow_line(group: Group, label: Label, others: Sequence[Label]) -> None:
    """Find the dashed line behind a label, and the small stroke at its end."""
    unit = group.unit
    stop = min(
        (o.x0 for o in others if o.x0 > label.x1 and abs(o.y - label.y) < 0.3 * label.size),
        default=float("inf"),
    )
    level = [
        f
        for f in group.page.flats
        if abs(f.y - label.y) < 0.3 * label.size and label.x1 - 0.2 * label.size < f.x0 < stop
    ]
    # A line that is drawn whole must begin close by: a ledger line may lie on the same height.
    dashes = sorted(
        (f for f in level if f.x1 - f.x0 < LONGEST_DASH * unit or f.x0 - label.x1 < NEXT_DASH * unit),
        key=lambda f: f.x0,
    )
    for flat in dashes:
        hole = flat.x0 - (label.x1 if label.end is None else label.end)
        if hole < (FIRST_DASH if label.end is None else NEXT_DASH) * unit:
            group.taken.add(id(flat))
            label.dash = flat.x0 if label.dash is None else label.dash
            label.end = max(flat.x1, label.end or 0)
    at = label.x1 if label.end is None else label.end
    reach = (FIRST_DASH if label.end is None else NEXT_DASH) * unit
    hooks = [
        u
        for u in group.page.uprights
        if u.y0 < label.y < u.y1
        and u.y1 - u.y0 < HOOK * unit
        and -0.3 * unit < u.x - at < reach
        and u.x < stop
    ]
    if hooks:
        label.hook = min(hooks, key=lambda u: u.x)
        label.end = label.hook.x


def single_letters(group: Group) -> Iterator[tuple[str, float]]:
    """S, P and T alone over a beat: slap, pop and tapping."""
    for top, bottom in group.zones:
        for line in lines_in(group, top, bottom - 0.2 * group.row.space):
            for match in re.finditer(r"(?<!\S)[SPT](?!\S)", line.text):
                letter = line.part(*match.span())[0]
                x = (letter.x0 + letter.x1) / 2
                near = group.nearest(x)
                if near and abs(near.x - x) < 0.7 * group.unit:
                    group.taken.add(id(letter))
                    yield LETTERS[letter.text], near.x
