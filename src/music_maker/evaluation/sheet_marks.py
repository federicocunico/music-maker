"""What stands around the notes of a sheet, compared with what it is known to hold.

These are the times, the keys, the tempo, the repeats with their endings, and the sections. The strings and the
capo are counted apart: the figures of the bars are those of a user who corrected them, and hide what the
program itself would have taken.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence

FOR_EACH_BAR = ("times", "keys", "tempos")
MARKS = ("repeats", "endings", "sections")
AROUND = (*FOR_EACH_BAR, *MARKS)

Counts = dict[str, list[int]]


def compare_marks(content: dict, tab: dict, with_staff: bool) -> Counts:
    """Of each element how many were right, missed and invented. What the content does not say is passed over."""
    found = {}
    for name in FOR_EACH_BAR:
        # A tab alone prints no key.
        if name in content and (name != "keys" or with_staff):
            found[name] = in_each_bar(content[name], tab.get(name, []))
    if "marks" in content:
        last = max(len(content.get("times", ())), 1)
        for name in MARKS:
            want, have = (Counter(marks_of(score["marks"], name)) for score in (content, tab))
            # What is known may end before the sheet does.
            have = Counter({mark: n for mark, n in have.items() if mark[0] < last})
            found[name] = [(want & have).total(), (want - have).total(), (have - want).total()]
    return found


def in_each_bar(known: Sequence, read: Sequence) -> list[int]:
    """A value that holds in every bar cannot be invented, only wrong. None is where nothing is known."""
    pairs = [(want, read[i] if i < len(read) else None) for i, want in enumerate(known) if want is not None]
    right = sum(alike(want, have) for want, have in pairs)
    return [right, len(pairs) - right, 0]


def alike(known, read) -> bool:
    """A tempo is printed with three decimals at most."""
    numbers = all(isinstance(value, float | int) for value in (known, read))
    return abs(known - read) < 0.001 if numbers else known == read


def marks_of(marks: Sequence[dict], name: str) -> Iterator[tuple]:
    for mark in marks:
        bar = mark["bar"]
        if name == "repeats":
            if mark.get("repeat_start"):
                yield bar, "from"
            if mark.get("repeat_end"):
                yield bar, mark["repeat_end"]
        elif name == "endings" and mark.get("endings"):
            yield bar, tuple(mark["endings"])
        elif name == "sections" and mark.get("section"):
            yield bar, " ".join(mark["section"].split())


def compare_strings(known: Sequence[dict | None], proposal: dict, with_capo: bool) -> list[int]:
    """How many tunings and capos the program would have taken right, wrong but said to be assumed, and wrong
    without a word. ``known`` are the tracks of the content, one for each of the answer. Some sheets print no
    capo, and nothing else on them says that there is one."""
    counts = [0, 0, 0]
    assumed = {item["track"] for item in proposal["assumed"] if item["what"] in ("tuning", "kind")}
    for here, track in zip(known, proposal["value"]["tracks"], strict=True):
        if here is None or not here["strings"] or not track["strings"]:
            continue
        right = here["strings"] == track["strings"] and (not with_capo or here["capo"] == track["capo"])
        counts[0 if right else 1 if track["id"] in assumed else 2] += 1
    return counts
