"""Read the playing signs of a track and give each to the notes it covers.

    labels = labels_of(group)              the words over a track, for every system of the sheet
    habits = habits_of(groups, labels)     how this sheet places them
    read(group, labels, habits)            all signs of one system, written on its beats and notes

``labels`` finds the words, ``slides`` what joins two numbers, ``bends`` the arrows. A sign for which the
tab has no place goes to ``group.doubts``, and ``leftover`` adds what no rule has used.
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from . import bends, hats, slides, staff_signs, whammy
from .beats import Beat, Group
from .heads import Head
from .labels import Label, single_letters
from .notation import is_stroke
from .page import Block, Symbol, Unknown
from .reading import Row

# A sign without a length stands this near to its beat, a label that begins one within this, and a
# line that ends just before a beat still reaches it. In spaces of the staves.
OVER, OF_LABEL, REACHES = 1.5, 2.5, 0.35

WAVES = {
    "guitarVibratoStroke": 1,
    "wiggleSawtoothNarrow": 1,
    "wiggleVibrato": 1,
    "guitarWideVibratoStroke": 2,
    "wiggleSawtooth": 2,
}
OF_BEAT = {
    "stringsDownBow": ("stroke", "down"),
    "stringsUpBow": ("stroke", "up"),
    "guitarFadeIn": ("fade", "in"),
    "guitarFadeOut": ("fade", "out"),
    "guitarVolumeSwell": ("fade", "swell"),
    "tremolo1": ("tremolo", 8),
    "tremolo2": ("tremolo", 16),
    "tremolo3": ("tremolo", 32),
}
# By how many short strokes a stem has.
TREMOLOS = {1: 8, 2: 16, 3: 32}
# So many equal signs side by side are a wave, whatever they look like. A wide one is higher than this.
WAVE, WIDE = 3, 0.8
# Signs over or under a head.
OF_NOTES = {
    "articAccentAbove": [("accent", 1)],
    "articMarcatoAbove": [("accent", 2)],
    "augmentationDot": [("staccato", True)],
    "articStaccatissimoAbove": [("staccato", True)],
    "articStaccatissimoWedgeAbove": [("staccato", True)],
    "articAccentStaccatoAbove": [("accent", 1), ("staccato", True)],
    "articMarcatoStaccatoAbove": [("accent", 2), ("staccato", True)],
    "articTenutoStaccatoAbove": [("staccato", True)],
}
# Read, but a tab of this program has no place for them.
NOT_KEPT = {
    "articTenutoAbove": "tenuto",
    "guitarGolpe": "golpe",
    "guitarLeftHandTapping": "tapping of the left hand",
    "ornamentTrill": "trill",
    "ornamentShortTrill": "trill",
    "ornamentMordent": "mordent",
    "ornamentTurn": "turn",
    "ornamentTurnInverted": "turn",
    "pluckedSnapPizzicatoAbove": "snap pizzicato",
    "wiggleArpeggiatoUp": "arpeggio",
    "wiggleArpeggiatoDown": "arpeggio",
    "tremolo4": "tremolo",
    "tremolo5": "tremolo",
    "buzzRoll": "buzz roll",
}


# How far a sign can be from the head or the stem that it is for, and a dot over a tab from its first line.
FARTHEST, OVER_TAB = 5, 3


@dataclass
class Habits:
    """How the program that made a sheet places its labels."""

    beat_at: float = 0.5  # where in a label its beat is: 0 at the left end, 1 at the right
    # By kind, how far from the start of a label its line begins, in letter sizes. Beats that are
    # nearer leave no room for a line, so a label without one may cover them too.
    line_at: dict[str, float] = field(default_factory=dict)


def habits_of(groups: Sequence[Group], labels: Sequence[Sequence[Label]]) -> Habits:
    """What most labels of a sheet agree on."""
    places, lines = [], {}
    for group, own in zip(groups, labels, strict=True):
        for label in own:
            wide = label.x1 - label.x0
            reach = label.x0 - group.unit, label.x1 + group.unit
            places.append([(b.x - label.x0) / wide for b in group.beats if reach[0] < b.x < reach[1]])
            if label.dash is not None:
                lines.setdefault(label.kind, []).append((label.dash - label.x0) / label.size)
    return Habits(agreed(places), {kind: statistics.median(found) for kind, found in lines.items()})


def agreed(places: Sequence[Sequence[float]]) -> float:
    """The place that most labels have a beat at. Without a clear answer, their middle."""

    def votes(at: float) -> float:
        return sum(any(abs(v - at) < 0.1 for v in own) for own in places) - 0.8 * abs(at - 0.5)

    best = max((i * 0.05 for i in range(-3, 24)), key=votes)
    near = [min(own, key=lambda v: abs(v - best)) for own in places if own]
    near = [v for v in near if abs(v - best) < 0.1]
    return statistics.median(near) if near else 0.5


def read(group: Group, labels: Iterable[Label], habits: Habits) -> None:
    """Every sign of a track in one system."""
    if not group.beats:
        return
    kinds: dict[int, object] = {}
    bars: list[tuple[float, float]] = []
    for label in labels:
        place(group, label, habits, kinds, bars)
    waves(group)
    hats.read(group)
    for name, x in single_letters(group):
        beat = group.nearest(x)
        if beat and name == "tap":
            beat.sign_notes("tap")
        elif beat:
            beat.sign(name)
    over_beats(group)
    over_heads(group)
    if group.tab:
        harmonics(group, kinds)
        slides.read(group)
        bends.read(group)
        whammy.read(group, bars)
    else:
        staff_signs.read(group)
        group.doubts += [(b.x, staff_signs.HARMONIC) for b in group.beats if id(b) in kinds]
    if group.staff:
        staff_signs.brackets(group)


# --- signs with a length ---------------------------------------------------------


def place(
    group: Group,
    label: Label,
    habits: Habits,
    kinds: dict[int, object],
    bars: list[tuple[float, float]],
) -> None:
    """Give what a label says to its beats. The harmonics and the bar are told apart later."""
    first = beat_of_label(group, label, habits)
    if first is None:
        group.doubts.append((label.x0, f"There is no note under {said(label)}."))
        return
    if label.kind == "bar":
        bars.append((first.x, label.end or first.x))
        return
    if label.kind == "pick slide":
        group.doubts.append((first.x, "The tab has no place for a pick slide."))
        return
    covered = stretch(group, first, first.x, label.end)
    if label.end is None and label.kind == "palm" and label.kind in habits.line_at:
        right = label.x0 + (habits.line_at[label.kind] + 0.03) * label.size
        covered += [b for b in group.beats if b.x > first.x and b.x0 <= right]
    for beat in covered:
        if label.kind == "harmonic":
            kinds[id(beat)] = label.value
        else:
            beat.sign_notes(label.kind, label.value)


def said(label: Label) -> str:
    return {"palm": "P.M.", "ring": "let ring", "bar": "w/bar"}.get(label.kind, f"this sign ({label.value})")


def beat_of_label(group: Group, label: Label, habits: Habits) -> Beat | None:
    x = label.x0 + habits.beat_at * (label.x1 - label.x0)
    near = OF_LABEL * group.unit
    beat = group.nearest(x)
    if beat and abs(beat.x - x) > near and label.end is not None:
        beat = next((b for b in group.beats if x < b.x < label.end + REACHES * group.unit), beat)
        return beat if x < beat.x < label.end + REACHES * group.unit else None
    return beat if beat and abs(beat.x - x) <= near else None


def stretch(group: Group, first: Beat, start: float, end: float | None) -> list[Beat]:
    """The beats from the first one under a sign to the last that begins before the sign ends."""
    last = first.x0 if end is None else end + REACHES * group.unit
    return [b for b in group.beats if b is first or (b.x > max(first.x, start) and b.x0 <= last)]


def waves(group: Group) -> None:
    """Vibrato: signs side by side are one wave."""
    runs: list[list[Symbol | Unknown]] = []
    for top, bottom in group.zones:
        signs = [
            q
            for q in (*group.page.symbols, *group.page.unknown)
            if (name_of(q) in WAVES or name_of(q).startswith("wiggle"))
            and top < (q.y0 + q.y1) / 2 < bottom + 0.3 * group.row.space
            and group.row.x0 < q.x0 < group.row.x1 + group.unit
        ]
        for sign in sorted(signs, key=lambda q: (name_of(q), round(q.y0), q.x0)):
            last = runs[-1][-1] if runs else None
            beside = last and name_of(last) == name_of(sign) and abs(last.y0 - sign.y0) < 0.2 * group.unit
            if beside and abs(sign.x0 - last.x1) < 0.5 * group.unit:
                runs[-1].append(sign)
            else:
                runs.append([sign])
    for run in (r for r in runs if len(r) >= WAVE or isinstance(r[0], Symbol) and r[0].name in WAVES):
        group.taken |= {id(q) for q in run}
        high = run[0].y1 - run[0].y0 > WIDE * group.unit
        value = WAVES.get(name_of(run[0]), 2 if high else 1)
        first = group.nearest(run[0].x0 + 0.2 * group.unit)
        if first:
            wide = max(0.95 * group.unit, run[-1].x1 - run[-1].x0)
            for beat in stretch(group, first, first.x, run[-1].x1 - wide):
                beat.sign_notes("vibrato", value)


def name_of(sign: Symbol | Unknown) -> str:
    """The name of a sign, or of the one that it resembles."""
    return sign.name if isinstance(sign, Symbol) else sign.nearest or ""


# --- signs of one beat -------------------------------------------------------------


def over_beats(group: Group) -> None:
    """Strokes, fades and tremolos."""
    for sign in group.page.symbols:
        if sign.name not in OF_BEAT or not in_reach(group, sign):
            continue
        name, value = OF_BEAT[sign.name]
        x = (sign.x0 + sign.x1) / 2
        beat = group.nearest(x)
        group.taken.add(id(sign))
        if beat and abs(beat.x - x) < OVER * group.unit:
            beat.sign(name, value)
        else:
            group.doubts.append((x, f"There is no note at this sign ({name})."))
    for beat in group.beats:
        if count := max((strokes_at(group, beat, row) for row in group.rows), default=0):
            beat.sign("tremolo", TREMOLOS.get(count, 32))


def strokes_at(group: Group, beat: Beat, row: Row) -> int:
    """How many short beams cross the stem of a beat, or stand right under its number."""
    assert group.notation
    if row is group.staff:
        staff, x = group.notation.staff_of(row), beat.x
        stems = [h.stem for h in group.notation.heads if h.staff is staff and h.stem and h.x0 < x < h.x1]
        return max((len(stem.strokes) for stem in stems), default=0)
    if not beat.numbers or group.staff:
        return 0  # a staff over the tab shows them
    foot = max(number.y for number in beat.numbers)
    strokes = [block for block in group.page.blocks if is_stroke(block, beat.numbers[-1].x, group.unit)]
    strokes = [block for block in strokes if not has_stem_at_end(group, block)]
    return sum(foot < min(y for _, y in block.points) < row.bottom for block in strokes)


def has_stem_at_end(group: Group, block: Block) -> bool:
    """Is a short shape a beam, which leads from one stem to another?"""
    left, right = min(block.points), max(block.points)
    near = 0.15 * group.unit
    return any(
        abs(u.x - x) < near and u.y0 - near < y < u.y1 + near
        for u in group.page.uprights
        for x, y in (left, right)
    )


def over_heads(group: Group) -> None:
    """Accents and staccato, over or under the heads of a staff or the numbers of a tab alone."""
    for sign in group.page.symbols:
        name = sign.name.replace("Below", "Above")
        if name not in OF_NOTES and name not in NOT_KEPT or not group.row.x0 < sign.x0 < group.row.x1:
            continue
        if id(sign) in group.taken:
            continue  # part of a wave
        x = (sign.x0 + sign.x1) / 2
        beat = group.nearest(x)
        if beat is None or abs(beat.x - x) > 0.8 * group.unit or not is_own(group, sign):
            continue
        if name == "augmentationDot" and not is_staccato(group, sign):
            continue
        group.taken.add(id(sign))
        for note in staff_signs.beside(group, beat, x, (sign.y0 + sign.y1) / 2):
            note.update(OF_NOTES.get(name, []))
        if name in NOT_KEPT:
            group.doubts.append((beat.x, f"The tab has no place for this sign: {NOT_KEPT[name]}."))


def is_own(group: Group, sign: Symbol) -> bool:
    """Is a sign for a note of this track? A low note has it far below its staff, near the next one."""
    heads = heads_at(group, sign)
    if not group.staff or not heads:
        return in_reach(group, sign)
    assert group.notation
    # Most stand at the head, and not at the end of the stem.
    unit, y = group.unit, (sign.y0 + sign.y1) / 2
    nearest = min(heads, key=lambda h: min(abs(h.y - y), away(h, y) + unit))
    return nearest.staff is group.notation.staff_of(group.staff) and away(nearest, y) < FARTHEST * unit


def heads_at(group: Group, sign: Symbol) -> list[Head]:
    """The heads right over or under a sign, on any staff."""
    x, unit = (sign.x0 + sign.x1) / 2, group.unit
    return [
        h
        for h in (group.notation.heads if group.notation else ())
        if abs(h.x - x) < 0.5 * unit or (h.stem and abs(h.stem.x - x) < 0.2 * unit)
    ]


def away(head: Head, y: float) -> float:
    """How far something is from a head or from the end of its stem."""
    return min(abs(end - y) for end in (head.y, *([head.stem.end] if head.stem else [])))


def is_staccato(group: Group, dot: Symbol) -> bool:
    """A dot right over or under a head, or beyond its stem, shortens it. One beside it makes it longer."""
    heads, unit = heads_at(group, dot), group.unit
    if not group.staff:
        assert group.tab
        return 0.3 * unit < group.tab.lines[0] - dot.y1 < OVER_TAB * unit
    if not heads:
        return False
    assert group.notation
    x = (dot.x0 + dot.x1) / 2
    if any(dot is q for q in group.notation.dots):  # none that is over a head
        beside = any(
            -0.2 < (dot.x0 - h.x1) / unit < 3 and abs(dot.y - h.y) < 0.7 * unit for h in group.notation.heads
        )
        if beside or not any(h.stem and abs(h.stem.x - x) < 0.2 * unit for h in heads):
            return False
    if any(u.y0 < dot.y0 and dot.y1 < u.y1 and abs(u.x - x) < 0.2 * unit for u in group.page.uprights):
        return False  # a finger on a string, in the picture of a chord
    clear = min(abs(h.y - dot.y) for h in heads) > 0.6 * unit
    return clear and min(away(h, dot.y) for h in heads) < 2.6 * unit


def in_reach(group: Group, sign: Symbol) -> bool:
    """Is a sign beside the rows of this track?"""
    y = (sign.y0 + sign.y1) / 2
    top, bottom = group.zones[-1][0], group.below
    return top < y < bottom and group.row.x0 < sign.x0 < group.row.x1


def harmonics(group: Group, kinds: dict[int, object]) -> None:
    """A number in pointed brackets is a natural harmonic. A small one behind a number is where it is touched."""
    for beat in group.beats:
        kind = kinds.get(id(beat))
        for number in beat.numbers:
            note, behind = number.note, number.behind
            if number.bracket == "<":
                note["harmonic"] = "natural"
                if number.tenth:
                    note["harmonic_at"] = number.fret + number.tenth / 10
            elif behind and behind.bracket == "<":
                note["harmonic"] = kind if kind and kind != "natural" else "artificial"
                away = behind.fret + behind.tenth / 10 - number.fret
                if away != 12:
                    note["harmonic_at"] = away
            elif behind:
                group.doubts.append((beat.x, "The tab has no place for this sign: trill."))
        if kind and not any("harmonic" in n.note for n in beat.numbers):
            beat.sign_notes("harmonic", kind)
