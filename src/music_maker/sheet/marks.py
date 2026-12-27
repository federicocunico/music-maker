"""Read what is written over the bars: their numbers, sections, tempo, endings, and the title.

Distances are in the space between two lines of a staff.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence

from .bars import long_rests
from .labels import PATTERN as LABEL
from .page import Flat, Symbol
from .systems import Bar, System, under_top
from .words import Word, words_of

# Over the first bar of a line stand its clef, key and time, so its texts begin farther to the right.
IN_FIRST_BAR, IN_BAR = 24, 8
# A title is larger than anything else on its page, and than this.
TITLE = 2.2
SPEED = re.compile(r"[=≈]\s*(?:ca?\.?\s*)?(\d{2,3}(?:[.,]\d+)?)")
IN_WORDS = re.compile(r"\b(\d{2,3}(?:[.,]\d+)?)\s*bpm\b|\b(?:tempo|bpm)\s*[:=]?\s*(\d{2,3})\b", re.I)
PLAYS = re.compile(r"\(?(?:play\s*)?(?:[x×]\s*(\d+)|(\d+)\s*(?:[x×]|times|volte|mal|fois|veces))\.?\)?", re.I)
# Bold texts over a bar that are no name of a section: jumps, numbers of endings, chords.
JUMP = re.compile(r"(d\.? ?[cs]\.?|da capo|dal segno|fine|to coda|al coda)\b", re.I)
ENDING = re.compile(r"[\d\s.,\-–]+")
# A letter and a figure, such as A2, is a section more often than a chord.
CHORD = re.compile(r"[A-G][#b♯♭]?(?=.)(?!\d$)(?:m|maj|min|dim|aug|sus|add|\d|/[A-G]|[#b♯♭+°ø()])+|[A-G][79]")
ROOT = re.compile(r"[A-G][#b♯♭]?[1-9]?")
# Words that only say how fast or in which manner, as they stand over the first bar.
HOW_FAST = re.compile(
    r"(?:(?:largo|larghetto|lento|adagio|adagietto|andante|andantino|moderato|allegro|allegretto|vivace|presto"
    r"|prestissimo|grave|maestoso|cantabile|rubato|swing|shuffle|slow(?:ly)?|fast|medium|moderate(?:ly)?"
    r"|very|molto|poco|assai|non|troppo|ma|con|brio|moto|espressione|a tempo)\b[ ,.]*)+",
    re.I,
)
# How far under the last staff a word can stand that says where to go on.
UNDER = 8
# Beats that a tempo is counted in, in quarter notes, by the names of their signs.
BEATS = {"8th": 0.5, "Half": 2.0, "Quarter": 1.0, "Black": 1.0}


def read_marks(systems: Sequence[System]) -> None:
    """Fill what is printed over the bars of every system."""
    opened: list[int] = []
    each = [[w for w in system.words if w.upright and in_zone(system, w)] for system in systems]
    chords = styles_of_chords([word for over in each for word in over])
    for system, over in zip(systems, each, strict=True):
        read_tempo(system, over)
        read_sections(system, [w for w in over if style_of(w) not in chords])
        read_jumps(system)
        read_plays(system, over)
        opened = read_endings(system, over, opened)
    number_bars(systems)
    time = (4, 4)
    for bar in (b for s in systems for b in s.bars):
        time = bar.times[0][1] if bar.times else time
        bar.time = time


def in_zone(system: System, word: Word) -> bool:
    """Is this over the system, and not beside it?"""
    top, bottom = system.zone
    reach = 6 * system.space
    return top < word.y < bottom + 0.3 * system.space and system.x0 - reach < word.x0 < system.x1


# --- tempo -----------------------------------------------------------------------


def read_tempo(system: System, words: Sequence[Word]) -> None:
    for word in words:
        text = "".join(w.text for w in after(words, word)) if word.text[0] in "=≈" else word.text
        found = SPEED.search(text) or IN_WORDS.search(text)
        if not found:
            continue
        beat, start = beat_before(system, word)
        named = name_before(system, words, word, start)
        bar = system.bar_at(named.x0 if named else start) or system.bars[0]
        speed = float(next(g for g in found.groups() if g).replace(",", ".")) * beat
        bar.tempo = bar.tempo or (int(speed) if speed.is_integer() else round(speed, 3))


def after(words: Sequence[Word], word: Word) -> list[Word]:
    """A word with those of its size that follow it closely on the same line."""
    line = [word]
    for other in sorted(words, key=lambda w: w.x0):
        level = abs(other.base - word.base) < 0.4 * word.size and 0.6 < other.size / word.size < 1.6
        if level and 0 <= other.x0 - line[-1].x1 < 1.5 * word.size:
            line.append(other)
    return line


def beat_before(system: System, word: Word) -> tuple[float, float]:
    """The note before the sign =, in quarter notes, and where it begins."""
    space = system.space
    near = [
        q
        for q in system.page.symbols
        if 0 < word.x0 + 0.3 * space - q.x0 < 4 * space and q.y0 < word.y1 + space and q.y1 > word.y0 - space
    ]
    note = next((q for q in near if "note" in q.name.lower() and beat_of(q)), None)
    if note is None:
        return 1.0, word.x0 - (1.5 * space if word.text[0] in "=≈" else 0)
    dotted = any(
        q.name == "augmentationDot"
        and -0.2 * space < q.x0 - note.x1 < 1.5 * space
        and note.y1 - 1.5 * space < q.y < note.y1 + 0.2 * space
        for q in near
    )
    return beat_of(note) * (1.5 if dotted else 1), note.x0


def beat_of(note: Symbol) -> float:
    return next((beat for name, beat in BEATS.items() if name in note.name), 0.0)


def name_before(system: System, words: Sequence[Word], speed: Word, start: float) -> Word | None:
    """The word that a tempo begins with, such as Moderate. The mark stands where this begins."""
    if speed.text[0] not in "=≈":
        return None
    before = [
        w
        for w in words
        if abs(w.base - speed.base) < 0.4 * speed.size
        and w.x1 <= start + 0.5 * system.space
        and start - w.x1 < 6 * system.space
        and re.search(r"[^\W\d_]{3}", w.text)
    ]
    return max(before, key=lambda w: w.x1, default=None)


# --- sections --------------------------------------------------------------------


def read_sections(system: System, words: Sequence[Word]) -> None:
    """Bold text over the start of a bar, unless it is part of a tempo or stands in the title."""
    space = system.space
    title = title_of(system) if not system.above else None
    for word in words:
        centered = title and abs(word.x - title.x) < 0.8 * space
        if centered or not word.bold or word.italic or word.size < 1.2 * space or no_section(word):
            continue
        behind = (w for w in words if abs(w.base - word.base) < 0.4 * word.size and w.x0 > word.x1)
        if any(w.x0 - word.x1 < 7 * space and w.text[0] in "=≈" for w in behind):
            continue
        bar = system.bar_at(word.x0 + 0.3 * space)
        if bar and word.x0 < section_end(system, bar):
            bar.section = f"{bar.section} {word.text}" if bar.section else word.text


def section_end(system: System, bar: Bar) -> float:
    """Up to where a name still belongs to the start of a bar, and not to a beat in it."""
    space = system.space
    end = max(bar.inside, *(x for x, _ in bar.times)) if bar.times else bar.inside
    wide = IN_FIRST_BAR * space if bar is system.bars[0] else 0.4 * (bar.x1 - bar.inside)
    return max(end + IN_BAR * space, bar.inside + wide)


def no_section(word: Word) -> bool:
    text = word.text
    fits = JUMP.match(text) or ENDING.fullmatch(text) or CHORD.fullmatch(text) or PLAYS.fullmatch(text)
    fits = fits or LABEL.match(text) or HOW_FAST.fullmatch(text)
    return bool(fits) or SPEED.search(text) is not None or not re.search(r"\w", text)


def style_of(word: Word) -> tuple[float, bool, bool]:
    return round(word.size, 1), word.bold, word.italic


def styles_of_chords(words: Sequence[Word]) -> set[tuple[float, bool, bool]]:
    """The styles that a sheet writes the names of chords in. There a lone letter is a chord too, and not
    the name of a section."""
    by_style: dict[tuple, list[str]] = defaultdict(list)
    for word in words:
        by_style[style_of(word)].append(word.text)
    return {
        style
        for style, texts in by_style.items()
        if sum(bool(CHORD.fullmatch(t)) for t in texts) > 1
        and sum(bool(CHORD.fullmatch(t) or ROOT.fullmatch(t)) for t in texts) > 0.7 * len(texts)
    }


def read_jumps(system: System) -> None:
    """Words that say where to go on, over the staves or under them."""
    top, bottom = system.zone[0], system.bottom + UNDER * system.space
    for word in system.words:
        inside = top < word.y < bottom and system.x0 < word.x < system.x1 + system.space
        if word.upright and inside and JUMP.match(word.text):
            system.jumps.append((word.x, word.text))


def title_of(system: System) -> Word | None:
    """The largest text of a page that has a title."""
    largest = max((w for w in system.words if w.upright), key=lambda w: w.size, default=None)
    return largest if largest and largest.size > TITLE * system.space else None


def find_title(systems: Sequence[System], pages: Sequence) -> str | None:
    """The largest text over the first system, or on a page before it."""
    if not systems:
        return None
    first = systems[0]
    for page in (p for p in pages if p.number <= first.page.number):
        words = [w for w in words_of(page) if w.upright and re.search(r"\w", w.text)]
        if page.number == first.page.number:
            words = [w for w in words if w.y1 < first.top]
        largest = max(words, key=lambda w: (round(w.size, 1), -w.base), default=None)
        if largest and largest.size > TITLE * first.space and not SPEED.search(largest.text):
            line = [w for w in words if abs(w.base - largest.base) < 0.2 * largest.size]
            return " ".join(w.text for w in line if w.size > 0.9 * largest.size)
    return None


# --- repeats and endings ---------------------------------------------------------


def read_plays(system: System, words: Sequence[Word]) -> None:
    """How often a repeat is played, written over its end as "x5"."""
    for bar in (b for b in system.bars if b.repeat_end):
        for word in words:
            found = PLAYS.fullmatch(word.text)
            if found and abs(word.x1 - bar.x1) < 3.5 * system.space:
                bar.repeat_end = max(int(found[1] or found[2]), 1)


def read_endings(system: System, words: Sequence[Word], opened: list[int]) -> list[int]:
    """Give the bars under a bracket its numbers. Returns those of one that goes on in the next line."""
    space, bars = system.space, system.bars
    left_open: list[int] = []
    for line in level_lines(system):
        start = bar_under(bars, line.x0, space)
        if start is None:
            continue
        if has_hook(system, line, line.x0):
            numbers = ending_numbers(words, line, space)
        else:
            goes_on = start == 0 and line.x1 > bars[0].x1 - 1.7 * space
            numbers = opened if goes_on else []
        if not numbers:
            continue
        for i, bar in enumerate(bars):
            if i >= start and bar.x0 < line.x1 - 1.5 * space:
                bar.endings = sorted({*bar.endings, *numbers})
                if bar.repeat_end and 1 in bar.endings:  # after 1. and 2. there is a third time
                    bar.repeat_end = max(bar.repeat_end, len(bar.endings) + 1)
        if line.x1 > bars[-1].x1 - 1.5 * space and not has_hook(system, line, line.x1):
            left_open = numbers
    return left_open


def bar_under(bars: Sequence[Bar], x: float, space: float) -> int | None:
    """The bar that a bracket begins with. In the first of a line it may begin after the clef and key."""
    # A wide bar line, such as the end of a repeat, has its bar begin at its right side.
    away = [min(abs(bar.x0 - x), abs(bar.inside - x)) for bar in bars]
    if min(away) < 1.7 * space:
        return away.index(min(away))
    first = min(IN_FIRST_BAR * space, 0.5 * (bars[0].x1 - bars[0].x0))
    return 0 if 0 < x - bars[0].x0 < first else None


def level_lines(system: System) -> Iterator[Flat]:
    """Long level lines over the first staff, each in one piece."""
    space = system.space
    top, bottom = system.zone
    flats = sorted(
        (f for f in system.page.flats if top + 0.5 * space < f.y < bottom - 1.2 * space),
        key=lambda f: (round(f.y, 1), f.x0),
    )
    line: Flat | None = None
    for flat in flats:
        if line and abs(line.y - flat.y) < 0.15 * space and flat.x0 - line.x1 < 0.3 * space:
            line = Flat(line.y, line.x0, max(line.x1, flat.x1), line.thick)
            continue
        if line and line.x1 - line.x0 > 3 * space:
            yield line
        line = flat
    if line and line.x1 - line.x0 > 3 * space:
        yield line


def has_hook(system: System, line: Flat, x: float) -> bool:
    """Does an upright stroke go down from this end of the line?"""
    space = system.space
    return any(
        abs(u.x - x) < 0.35 * space
        and abs(u.y0 - line.y) < 0.35 * space
        and 0.8 * space < u.y1 - u.y0 < 4 * space
        for u in system.page.uprights
    )


def ending_numbers(words: Sequence[Word], line: Flat, space: float) -> list[int]:
    """The numbers written at the start of a bracket: 1. or 1. 2. or 1.-3."""
    text, at = "", line.x0 + 0.4 * space
    inside = (
        w
        for w in words
        if line.x0 - 0.1 * space < w.x0 < line.x1 and line.y - 0.4 * space < w.y < line.y + 3 * space
    )
    for word in sorted(inside, key=lambda w: w.x0):
        if word.x0 - at > 1.2 * space:
            break
        text, at = f"{text} {word.text}", word.x1
    numbers: set[int] = set()
    for first, last in re.findall(r"(\d+)(?:\.?\s*[-–]\s*(\d+))?", text):
        numbers.update(range(int(first), min(int(last or first), 99) + 1))
    return sorted(n for n in numbers if 0 < n < 100)


# --- numbers of bars -------------------------------------------------------------


def number_bars(systems: Sequence[System]) -> None:
    """What most numbers of a system agree on. Without them the counting goes on.

    A number that does not go on from the line before says that a rest of many bars was counted as one, or
    that a bar line there was missed or invented.
    """
    votes = [printed_numbers(system) for system in systems]
    look = usual_look(systems, votes)
    expected = 1
    for i, system in enumerate(systems):
        start = expected
        if votes[i]:
            best, voices = votes[i].most_common(1)[0]
            after = votes[i + 1] if i + 1 < len(systems) else {}
            count = sum(b.count for b in system.bars)
            confirmed = after.get(best + count, 0) > 0
            goes_on = after.get(expected + count, 0) > 0
            as_usual = look is not None and look == look_of(system, first_number(system))
            if voices > 1 or confirmed or (as_usual and not goes_on) or (i == 0 and not goes_on):
                start = best
        if i and start != expected and not fill_rest(systems[i - 1], start - expected):
            systems[i - 1].miscounted = start, expected
        for bar in system.bars:
            bar.number = start
            start += bar.count
        expected = start


def fill_rest(system: System, missing: int) -> bool:
    """Let the one rest of many bars in a line whose number was not read last as many bars as its numbers miss."""
    odd = [bar for bar in system.bars if bar.count == 1 and long_rests(system, bar)]
    if missing < 1 or len(odd) != 1:
        return False
    odd[0].count += missing
    for bar in system.bars[system.bars.index(odd[0]) + 1 :]:
        bar.number += missing
    return True


def usual_look(systems: Sequence[System], votes: Sequence[Counter[int]]) -> tuple | None:
    """How the number over the first bar of a line is written, where lines agree with their counting."""
    looks: Counter[tuple] = Counter()
    start = 1
    for system, printed in zip(systems, votes, strict=True):
        word = first_number(system)
        if word and (int(word.text) == start or printed.most_common(1)[0][1] > 1):
            looks[look_of(system, word)] += 1
            start = int(word.text)
        start += sum(b.count for b in system.bars)
    return looks.most_common(1)[0][0] if looks else None


def look_of(system: System, word: Word | None) -> tuple | None:
    """Two numbers of bars look alike and stand at the same place of their lines."""
    if word is None:
        return None
    x, y = (word.x0 - system.x0) / system.space, (system.top - word.base) / system.space
    return round(word.size, 1), word.bold, word.italic, round(x / 2), round(y)


def first_number(system: System) -> Word | None:
    return next(numbers_over(system, system.bars[0]), None)


def printed_numbers(system: System) -> Counter[int]:
    """The number that the first bar would have, by each number printed over a bar."""
    votes: Counter[int] = Counter()
    before = 0
    for bar in system.bars:
        for word in numbers_over(system, bar):
            votes[int(word.text) - before] += 1
            break
        before += bar.count
    return votes


def numbers_over(system: System, bar: Bar) -> Iterator[Word]:
    """The numbers over the start of a bar, from the left."""
    space = system.space
    wide = IN_FIRST_BAR if bar is system.bars[0] else 3
    near = [
        w
        for w in system.words
        if w.upright
        and w.text.isdigit()
        and w.y1 < system.top + under_top(system.rows[0].staff)
        and w.y0 > system.top - 4.5 * space
        and bar.x0 - 1.6 * space < w.x0 < min(bar.x0 + wide * space, bar.x1 - 0.5 * space)
    ]
    return iter(sorted(near, key=lambda w: w.x0))
