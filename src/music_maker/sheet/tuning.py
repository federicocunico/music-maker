"""Find how the strings of a track are tuned: from what is printed, or from its staff and its tab.

Tunings go from the lowest string to the highest, in MIDI pitches.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from .page import Symbol
from .systems import Row, System
from .words import Word

PITCHES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
CHANGES = {"": 0, "#": 1, "♯": 1, "b": -1, "♭": -1}
NOTE = r"([A-G][#b♯♭]?)"
STEPS = {"half": 1, "1/2": 1, "½": 1, "whole": 2, "one": 2, "a": 2, "1": 2, "1½": 3, "two": 4, "2": 4, "3": 6}
OPEN = {
    "dadgad": "DADGAD",
    "open a": "EAEAC#E",
    "open am": "EAEACE",
    "open c": "CGCGCE",
    "open d": "DADF#AD",
    "open dm": "DADFAD",
    "open e": "EBEG#BE",
    "open em": "EBEGBE",
    "open f": "FACFCF",
    "open g": "DGDGBD",
    "open gm": "DGDGA#D",
    "double drop d": "DADGBD",
}
DOWN = re.compile(
    r"(?:(half|1/2|½|whole|one|two|a|1½|[123])[ -]*steps?(?: down)?|down (half|1/2|½|a|one|two|1½|[123]) steps?)"
)
DROP = re.compile(r"^(?:\w+ )?drop(?:p?ed)?[ -]*([a-g][#b♯♭]?)(?: tuning)?$")
STANDARD = re.compile(
    r"^(?:(?:guitar|bass) )?(?:([a-g][#b♯♭]?)[ -])?(?:standard(?: tuning)?|\d[ -]strings?(?: tuning)?)$"
)
CAPO = re.compile(r"(?<!da )\bcapo\w*\b[^\dIVX]{0,12}(\d{1,2}|[IVX]+)\b", re.I)
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")
# Clefs: the step that each names, counted in steps from the C at the bottom of the keyboard, and
# where that is on a staff, in half spaces from the last line, when the clef itself was not read.
CLEFS = {"G": (32, 2), "F": (24, 6), "C": (28, 4)}
SCALE = (0, 2, 4, 5, 7, 9, 11)
SHARPS = (3, 0, 4, 1, 5, 2, 6)  # the order in which a key adds them, as steps from C
SIGNS = {
    "accidentalSharp": 1,
    "accidentalFlat": -1,
    "accidentalNatural": 0,
    "accidentalDoubleSharp": 2,
    "accidentalDoubleFlat": -2,
}
# A chord alone can be matched with its strings in more than one way, so a single note counts more.
ALONE, IN_CHORD = 3, 1
# So many heads must say that a string is not tuned as usual.
SEVERAL = 3


# --- what is printed -------------------------------------------------------------


@dataclass
class Printed:
    """A tuning in the head of a sheet, with the name over it if there is one."""

    word: Word
    name: str = ""
    letters: list[str] = field(default_factory=list)  # from the highest string down


def printed_tunings(words: Sequence[Word]) -> list[Printed]:
    """The tunings in the head of a sheet, in reading order."""
    named = [w for w in words if is_tuning(w.text)]
    lone = [w for w in words if re.fullmatch(rf"\W*[=:]\s*{NOTE}", w.text)]
    if not named and lone:
        named = [min(lone, key=lambda w: (w.base, w.x0))]
    found = []
    for word in named:
        beside = [w.x0 for w in named if abs(w.base - word.base) < word.size and w.x0 > word.x1]
        right = min(beside, default=float("inf"))
        over = [
            w
            for w in words
            if abs(w.x0 - word.x0) < word.size and 0.3 * word.size < word.base - w.base < 2 * word.size
        ]
        name = max(over, key=lambda w: w.base).text if over else ""
        under = [w for w in lone if -1 < w.base - word.base < 9 * word.size and word.x0 - 1 < w.x0 < right]
        under.sort(key=lambda w: (round(w.x0 / word.size), w.base))
        letters = [re.search(NOTE + "$", w.text)[1] for w in under]
        found.append(Printed(word, "" if is_tuning(name) else name, letters))
    return found


def is_tuning(text: str) -> bool:
    return bool(named_tuning(text, [40, 45, 50, 55, 59, 64])) or bool(
        re.search(r"\btuning\b", text, re.I) or spelled(text)
    )


def tuning_of(printed: Printed, usual: list[int]) -> list[int] | None:
    """What a printed tuning means for an instrument that usually has these strings."""
    if len(printed.letters) == len(usual):
        return nearest(printed.letters[::-1], usual)
    found = named_tuning(printed.word.text, usual)
    if found is None and len(printed.letters) == 1:
        return [*nearest(printed.letters, usual[:1]), *usual[1:]]  # only the lowest string is changed
    return found


def named_tuning(text: str, usual: list[int]) -> list[int] | None:
    """A tuning by its name, such as Drop D, or by its letters, such as DADGAD."""
    plain = re.sub(r"^(guitar|bass|tuning|tune)\b[: ]*", "", " ".join(text.lower().split())).strip(" .:")
    if found := STANDARD.match(plain):
        return shifted(usual, found[1]) if found[1] else usual
    if len(usual) == 6 and (letters := OPEN.get(plain.removesuffix(" tuning").replace("dropped", "drop"))):
        return nearest(re.findall(NOTE, letters), usual)
    if found := DROP.match(plain):
        lowest = nearest([found[1].capitalize()], usual[:1])[0]
        others = (lowest + 2 - usual[0] + 6) % 12 - 6  # so D leaves them alone, and C takes a tone away
        return [usual[0] + others - 2, *(p + others for p in usual[1:])]
    if "down" in plain and (found := DOWN.search(plain)):
        steps = STEPS[found[1] or found[2]]
        return [p - steps for p in usual]
    letters = spelled(text)
    return nearest(letters, usual) if len(letters) == len(usual) else None


def shifted(usual: Sequence[int], lowest: str) -> list[int]:
    """All strings moved by as much as the lowest one, as in Eb standard."""
    move = nearest([lowest.capitalize()], usual[:1])[0] - usual[0]
    return [p + move for p in usual]


def spelled(text: str) -> list[str]:
    """The strings when a text is nothing but their letters: E A D G B E."""
    text = re.sub(r"^\s*(?:tuning|accordatura|stimmung|afinaci[oó]n|accordage)\W*", "", text, flags=re.I)
    if not re.fullmatch(rf"(?:{NOTE}[\s,\-–]*){{4,10}}", text.strip()):
        return []
    return re.findall(NOTE, text)


def nearest(letters: Sequence[str], usual: Sequence[int]) -> list[int]:
    """The pitch of each letter that is nearest to the usual one of its string."""
    found = []
    for letter, pitch in zip(letters, usual, strict=True):
        tone = PITCHES[letter[0].upper()] + CHANGES[letter[1:]]
        found.append(pitch + (tone - pitch + 6) % 12 - 6)
    return found


def beside_lines(system: System, row: Row) -> list[str]:
    """Letters at the left of a tab, one on each line, from the lowest string to the highest."""
    space = row.space
    found = []
    for line in reversed(row.staff.lines):
        near = [
            w
            for w in system.words
            if w.upright
            and re.fullmatch(NOTE, w.text)
            and abs(w.y - line) < 0.35 * space
            and -4 * space < w.x - row.staff.x0 < 1.5 * space
        ]
        if len(near) != 1:
            return []
        found.append(near[0].text)
    return found


def capo_in(words: Sequence[Word]) -> int | None:
    for word in words:
        if found := CAPO.search(word.text):
            text = found[1].upper()
            fret = int(text) if text.isdigit() else ROMAN.index(text) + 1 if text in ROMAN else 0
            if 0 < fret <= 12:
                return fret
    return None


# --- what a staff alone says ----------------------------------------------------


def lowest_note(rows: Sequence[tuple[System, Sequence[Row]]]) -> int | None:
    """The lowest pitch that a guitar or a bass plays, seen more than once."""
    seen: Counter[int] = Counter()
    for system, group in rows:
        for row in group:
            # They sound an octave lower than they are written, unless the clef says so itself.
            lower = 0 if row.octave else 12
            seen.update(pitch - lower for _, pitch in heads_of(system, row))
    return min((pitch for pitch, times in seen.items() if times > 1), default=None)


# --- what staff and tab say together ---------------------------------------------


def compared(
    pairs: Sequence[tuple[System, Row, Row]], usual: list[int], capo: int
) -> tuple[list[int] | None, bool]:
    """The tuning with which a staff and its tab agree, and whether every string of it is certain.

    None when they do not say enough, or do not agree on anything. A string that nobody plays is as
    far from the usual one as the others are, which no note can contradict.
    """
    votes: dict[int, Counter[int]] = defaultdict(Counter)
    for system, staff, tab in pairs:
        for string, pitch, weight in open_strings(system, staff, tab):
            votes[string][pitch] += weight
    best = {string: count.most_common(1)[0] for string, count in votes.items()}
    sure = {s: pitch for s, (pitch, n) in best.items() if n >= ALONE and n > 0.6 * votes[s].total()}
    if not sure:
        return None, False
    # Guitar and bass are written an octave higher than they sound, unless the clef says so.
    moves = [octave - fret for octave in (0, -12, 12) for fret in dict.fromkeys((capo, 0))]
    move = min(moves, key=lambda m: sum(abs(p + m - usual[s]) for s, p in sure.items()))
    away = {s: p + move - usual[s] for s, p in sure.items()}
    if max(map(abs, away.values())) > 7:
        return None, False
    upper: Counter[int] = Counter()
    for string, distance in away.items():
        upper[distance] += best[string][1] if string > 0 else 0
    others, voices = upper.most_common(1)[0]
    others = others if voices >= SEVERAL * ALONE else 0
    # One head that was read wrong must not make a new tuning.
    weak = {s for s, d in away.items() if d != others and best[s][1] < SEVERAL * ALONE}
    strings = [p + (others if s in weak else away.get(s, others)) for s, p in enumerate(usual)]
    if strings != sorted(set(strings)):
        return None, False  # no string is lower than the one under it: the heads were not understood
    return strings, not weak


def open_strings(system: System, staff: Row, tab: Row) -> Iterator[tuple[int, int, int]]:
    """For each number under a head: its string, the pitch of the head less the fret, and its weight."""
    heads = heads_of(system, staff)
    reach = 0.9 * staff.space
    for x, numbers in columns_of(system, tab):
        over = sorted(pitch for at, pitch in heads if abs(at - x) < reach)
        if len(over) == len(numbers):
            for (string, fret), pitch in zip(sorted(numbers), over, strict=True):
                yield string, pitch - fret, ALONE if len(over) == 1 else IN_CHORD


def columns_of(system: System, tab: Row) -> list[tuple[float, list[tuple[int, int]]]]:
    """The numbers of a tab that stand one over the other, as string and fret, with their place."""
    found: list[tuple[float, int, int]] = []
    for string, line in enumerate(reversed(tab.staff.lines)):
        figures = sorted(
            (q.x0, q.x1, q.text, q.size)
            for q in system.page.letters
            if q.text.isdigit()
            and abs((q.y0 + q.y1) / 2 - line) < 0.3 * tab.space
            and tab.staff.x0 < q.x0 < tab.staff.x1
        )
        number: list[tuple[float, float, str, float]] = []
        for figure in [*figures, None]:
            if number and (figure is None or figure[0] - number[-1][1] > 0.12 * figure[3]):
                text = "".join(f[2] for f in number)
                found.append(((number[0][0] + number[-1][1]) / 2, string, int(text)))
                number = []
            if figure:
                number.append(figure)
    columns: list[tuple[float, list[tuple[int, int]]]] = []
    for x, string, fret in sorted(found):
        if columns and x - columns[-1][0] < 0.5 * tab.space:
            columns[-1][1].append((string, fret))
        else:
            columns.append((x, [(string, fret)]))
    return columns


def heads_of(system: System, row: Row) -> list[tuple[float, int]]:
    """Place and written pitch of the heads on a staff, with the signs before them and those of the key.

    The rules of the notes do this with more care. Here most of the heads are enough.
    """
    if row.clef not in CLEFS:
        return []
    step, usual_line = CLEFS[row.clef]
    line = row.line or usual_line
    signs = [q for q in system.page.symbols if on_row(row, q)]
    place = {id(q): round(2 * (row.bottom - q.y) / row.space) - line + step for q in signs}
    key = key_of([q for q in signs if q.name in SIGNS], place, row)
    found = []
    changed: dict[int, int] = {}
    bars = iter([*(b.x1 for b in system.bars), float("inf")])
    end = next(bars)
    for sign in sorted(signs, key=lambda q: q.x0):
        while sign.x0 > end:
            end, changed = next(bars), {}
        at = place[id(sign)]
        if sign.name in SIGNS:
            changed[at] = SIGNS[sign.name]
        elif sign.name.startswith("notehead") and "Parenthesis" not in sign.name and sign.size > 0.8:
            pitch = 12 * (at // 7 + 1 + row.octave) + SCALE[at % 7] + changed.get(at, key.get(at % 7, 0))
            found.append(((sign.x0 + sign.x1) / 2, pitch))
    return found


def on_row(row: Row, sign: Symbol) -> bool:
    level = row.top - 5 * row.space < sign.y < row.bottom + 5 * row.space
    return level and row.staff.x0 < sign.x0 < row.staff.x1


def key_of(signs: Sequence[Symbol], place: dict[int, int], row: Row) -> dict[int, int]:
    """The sharps or flats at the start of a staff, which come in a fixed order."""
    first = sorted((q for q in signs if q.x0 < row.staff.x0 + 14 * row.space), key=lambda q: q.x0)
    key: dict[int, int] = {}
    for sign, step in zip(
        first, SHARPS if first and SIGNS[first[0].name] > 0 else SHARPS[::-1], strict=False
    ):
        if place[id(sign)] % 7 != step or SIGNS[sign.name] != SIGNS[first[0].name]:
            break
        key[step] = SIGNS[sign.name]
    return key
