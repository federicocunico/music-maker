"""The pitch of every head of a staff: clefs, keys, accidentals, ties and octave lines.

A place on the staff is counted from the last line up, one for each line and space. A letter is a note
without its accidental, counted from C0, seven to the octave.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .heads import SMALL, Beat, Head, sizes
from .notation import Notation
from .octaves import OctaveLine, octave_lines, octaves_at
from .page import Symbol
from .reading import Row

SEMITONES = (0, 2, 4, 5, 7, 9, 11)
OCTAVE = 12
ACCIDENTALS = {
    "accidentalFlat": -1,
    "accidentalNatural": 0,
    "accidentalSharp": 1,
    "accidentalDoubleSharp": 2,
    "accidentalDoubleFlat": -2,
}
# The letters that a key makes sharp, in order; flats come from the other end.
SHARPS = (3, 0, 4, 1, 5, 2, 6)
# The letter of the line that a clef names, and the place where that line usually is.
G, C, F = 4 * 7 + 4, 4 * 7, 3 * 7 + 3
CLEFS = {"gClef": (G, 2), "cClef": (C, None), "fClef": (F, 6)}
OCTAVES = {"": 0, "8va": 1, "8vb": -1}
# How far, in spaces, an accidental may cover the head that it belongs to.
OVERLAPS = 0.9
# So far behind a bar line, in spaces, its clef has begun.
CLEF_WITHIN = 4


# A pitch, and the one its string has without the bend that led there.
Sound = tuple[int | None, int | None]


@dataclass(frozen=True)
class Clef:
    x: float
    place: int  # of the line it names
    letter: int
    octave: int = 0

    @property
    def name(self) -> str:
        """As Guitar Pro calls it: the letter and the line that it names, counted from the last one."""
        if self.letter == C:
            return "C3" if self.place <= 4 else "C4"  # it knows no other lines
        return "G2" if self.letter == G else "F4"


@dataclass(frozen=True)
class Key:
    x: float
    count: int  # sharps, or flats when negative

    def alters(self, letter: int) -> int:
        order = SHARPS if self.count > 0 else SHARPS[::-1]
        return (1 if self.count > 0 else -1) if letter % 7 in order[: abs(self.count)] else 0


@dataclass
class Pitches:
    """What goes on from one line of a staff to the next."""

    clef: Clef | None = None
    key: Key = field(default_factory=lambda: Key(0.0, 0))
    # What sounded last in each voice, by letter. A tie is held at that pitch.
    last: dict[int, dict[int, Sound]] = field(default_factory=dict)
    lines: list[OctaveLine] = field(default_factory=list)  # those of this row
    line: OctaveLine | None = None  # one that no hook has ended yet
    keys: list[Key] = field(default_factory=list)  # those of this row, after the one it begins with

    def read(self, notation: Notation, row: Row, beats: Sequence[Beat]) -> None:
        """Give every head its letter and pitch. ``beats`` have their bars. Ties come after: see ``hold``."""
        self.beats, self.row, self.space = beats, row, row.space
        self.heads = [head for beat in beats for head in beat.heads]
        self.clefs = self.clefs_of(notation)
        if not self.clefs:
            return
        signs = [q for q in notation.page.symbols if q.name in ACCIDENTALS and row.x0 < q.x0 < row.x1]
        signs.sort(key=lambda q: q.x0)
        small = sizes(signs, lambda q: q.name)
        # When all of a page are small beside its heads, there may be none but those of grace notes.
        usual = max((h.size for h in self.heads if not h.grace), default=1.0)
        small |= {id(q): None for q in signs if small[id(q)] is False and q.size < SMALL * usual}
        mine = [q for q in signs if self.on_staff(q, 1.8)]
        self.keys, used = self.keys_of([q for q in mine if not small[id(q)]])
        used |= self.give_accidentals([q for q in signs if id(q) not in used], small)
        notation.used |= used
        first = min((h.x0 for h in self.heads), default=row.x1)
        self.lines = octave_lines(row, first, self.line)
        self.sound(self.keys)
        for beat in beats:
            finger_only(beat)
        self.clef = self.clefs[-1]
        self.key = self.keys[-1]
        self.line = self.lines[-1] if self.lines and not self.lines[-1].ends else None

    def signature(self, x0: float, x1: float) -> tuple[int, str] | None:
        """The key and the clef that a bar of the row begins with, or None when no clef was ever printed."""
        if not self.clefs:
            return None
        first = min((b.x0 for b in self.beats if x0 <= b.x < x1), default=x0 + CLEF_WITHIN * self.space)
        key = next((k for k in reversed(self.keys) if k.x < x0 + self.space), self.keys[0])
        return key.count, self.clef_at(first).name

    def on_staff(self, symbol: Symbol, over: float) -> bool:
        reach = over * self.space
        return self.row.lines[0] - reach < symbol.y < self.row.lines[-1] + reach

    def place_of(self, y: float) -> int:
        return round(2 * (self.row.lines[-1] - y) / self.space)

    # --- clefs and keys ----------------------------------------------------------

    def clefs_of(self, notation: Notation) -> list[Clef]:
        """The clefs of the row, after the one it began with if it prints none at its start."""
        found = []
        for q in notation.page.symbols:
            base = next((name for name in CLEFS if q.name.startswith(name)), None)
            inside = self.row.x0 - 0.5 * self.space < q.x0 < self.row.x1 + self.space
            if base is None or not inside or not self.on_staff(q, 1.5):
                continue
            letter, home = CLEFS[base]
            at = 2 * (self.row.lines[-1] - q.y) / self.space
            # A clef names a line and never a space, so a small error of its place does not matter.
            place = home if home is not None and abs(at - home) < 1.2 else 2 * round(at / 2)
            found.append(Clef(q.x0, place, letter, OCTAVES.get(q.name[len(base) :], 0)))
            notation.used.add(id(q))
        found.sort(key=lambda c: c.x)
        first = self.beats[0].x0 if self.beats else self.row.x1
        if self.clef and (not found or found[0].x > first):
            found.insert(0, Clef(self.row.x0, self.clef.place, self.clef.letter, self.clef.octave))
        return found

    def clef_at(self, x: float) -> Clef:
        return next((c for c in reversed(self.clefs) if c.x <= x), self.clefs[0])

    def letter_at(self, place: int, x: float) -> int:
        clef = self.clef_at(x)
        return place - clef.place + clef.letter

    def keys_of(self, signs: Sequence[Symbol]) -> tuple[list[Key], set[int]]:
        """The keys: a row of equal signs in the fixed order that opens a bar, away from the first note."""
        printed_clef = any(c.x > self.row.x0 for c in self.clefs)
        keys = [Key(self.row.x0, 0 if printed_clef else self.key.count)]
        used: set[int] = set()
        for left, right in self.spans():
            first = min((b.x0 for b in self.beats if left - self.space < b.x < right), default=right)
            here = [q for q in signs if left - 0.5 * self.space < q.x0 < first]
            row, naturals = self.row_of_signs(here)
            others = [q for q in here if q not in row and q not in naturals]
            if row and any(row[0].x0 < q.x0 < row[-1].x1 + 0.8 * self.space for q in others):
                row = []  # the signs of a chord, side by side
            while row and not self.alone(row[-1]):
                row.pop()
            if row:
                keys.append(Key(left, ACCIDENTALS[row[0].name] * len(row)))
                used |= {id(q) for q in [*row, *naturals]}
            elif self.end_key(naturals, keys[-1]) and self.alone(self.last_beside(naturals[-1], here)):
                keys.append(Key(left, 0))
                used |= {id(q) for q in naturals}
        return keys, used

    def spans(self) -> list[tuple[float, float]]:
        """The bars, and what lies between them: rests of many bars, which can begin with a key too."""
        found, at = [], self.row.x0
        for bar in self.row.bars:
            if bar.x0 - at > 2 * self.space:
                found.append((at, bar.x0))
            found.append((bar.x0, bar.x1))
            at = bar.x1
        return found + ([(at, self.row.x1)] if self.row.x1 - at > 2 * self.space else [])

    def row_of_signs(self, signs: Sequence[Symbol]) -> tuple[list[Symbol], list[Symbol]]:
        """The sharps or flats of a key, and the naturals before them that end the last key."""
        row: list[Symbol] = []
        naturals: list[Symbol] = []
        for q in signs:
            alter = ACCIDENTALS[q.name]
            if alter == 0:
                if not row and (not naturals or q.x0 - naturals[-1].x1 < 0.9 * self.space):
                    naturals.append(q)
                continue
            if abs(alter) != 1 or len(row) == 7:
                break
            order = SHARPS if alter > 0 else SHARPS[::-1]
            before = row or naturals
            near = not before or q.x0 - before[-1].x1 < (0.9 if row else 1.6) * self.space
            in_order = self.letter_at(self.place_of(q.y), q.x0) % 7 == order[len(row)]
            if not (in_order and near and (not row or row[0].name == q.name)):
                break
            row.append(q)
        return row, naturals

    def end_key(self, naturals: Sequence[Symbol], key: Key) -> bool:
        """Do these naturals end a key? Then there is one for each of its signs."""
        letters = {self.letter_at(self.place_of(q.y), q.x0) for q in naturals}
        return bool(naturals) and len(letters) == abs(key.count) and all(key.alters(n) for n in letters)

    def last_beside(self, symbol: Symbol, signs: Sequence[Symbol]) -> Symbol:
        """The last of the signs that stand side by side from this one on, as before a chord."""
        for q in signs:
            if 0 <= q.x0 - symbol.x0 and q.x0 - symbol.x1 < 0.9 * self.space:
                symbol = q
        return symbol

    def alone(self, symbol: Symbol) -> bool:
        """Is there no head right after this sign that it could belong to?"""
        return not any(
            -0.2 * self.space < h.x0 - symbol.x1 < 0.8 * self.space and abs(h.y - symbol.y) < 3.6 * self.space
            for h in self.heads
        )

    # --- heads -------------------------------------------------------------------

    def give_accidentals(self, signs: Sequence[Symbol], small: dict[int, bool | None]) -> set[int]:
        """An accidental belongs to the first head on its right in the same place. Returns those that have
        one."""
        space, used = self.space, set()
        for q in signs:
            place = self.place_of(q.y)
            after = [
                h
                for h in self.heads
                if h.place == place
                and h.accidental is None
                and small[id(q)] in (None, h.grace)
                and abs(h.y - q.y) < 0.4 * space
                # In a chord with heads on both sides of the stem, some programs print it into the head.
                and h.x0 > q.x0
                and -OVERLAPS * space < h.x0 - q.x1 < 6 * space
            ]
            head = min(after, key=lambda h: h.x0, default=None)
            if head and not any(
                b.x1 < head.x0 - 0.3 * space and b.x0 > q.x1 and head not in b.heads for b in self.beats
            ):
                head.accidental, head.left = ACCIDENTALS[q.name], q.x0
                used.add(id(q))
        return used

    def sound(self, keys: Sequence[Key]) -> None:
        """The pitch of every head from its clef, its key and the accidentals in force in its bar."""
        in_force: dict[int, int] = {}
        bar = None
        for beat in self.beats:
            if beat.bar != bar:
                bar, in_force = beat.bar, {}
                key = [k for k in keys if k.x < beat.x][-1]
            for head in sorted(beat.heads, key=lambda h: h.place):
                head.letter = letter = self.letter_at(head.place, head.x)
                if head.accidental is not None:
                    in_force[letter] = head.accidental
                alter = in_force.get(letter, key.alters(letter))
                octave = letter // 7 + 1 + self.clef_at(head.x).octave
                octave += octaves_at(self.lines, head.x, self.space)
                head.pitch = OCTAVE * octave + SEMITONES[letter % 7] + alter

    def hold(self, beats: Sequence[Beat], two: set[int]) -> None:
        """A tied note without its own accidental sounds like the one it comes from, also in the next bar.

        ``two`` are the bars with two voices.
        """
        for beat in (b for b in beats if b.heads and not b.grace):
            before: dict[int, Sound] = {}
            for voice in sorted((1, 2, 0), key=lambda v: v == beat.voice):
                before |= self.last.get(voice, {})
            for head in (h for h in beat.heads if h.tie and h.bent_from is None):
                pitch, bent_from = before.get(head.letter, (None, None))
                if pitch is None:
                    head.tie = not head.from_before
                elif head.accidental is not None and head.pitch != pitch:
                    head.tie = False  # the same place and another sound: a slur
                else:
                    head.pitch, head.bent_from = pitch, bent_from
            tie_diamonds(beat)
            self.last[beat.voice] = {h.letter: (h.pitch, h.bent_from) for h in beat.heads}
            if beat.bar not in two:
                self.last.pop(0, None)
                self.last.pop(2, None)


def finger_only(beat: Beat) -> None:
    """A diamond over an ordinary head sounds. The head under it only tells where the finger is."""
    diamonds = [h for h in beat.heads if h.shape == "diamond"]
    if len(diamonds) == len(beat.heads):
        return
    for diamond in diamonds:
        under = [
            h
            for h in beat.heads
            if h.shape != "diamond" and not h.dead and not h.finger and h.place < diamond.place
        ]
        if under:
            best = max(under, key=lambda h: (diamond.place - h.place in (7, 14, 11, 4, 9), h.place))
            best.finger = True


def tie_diamonds(beat: Beat) -> None:
    """The tie of a chord with a diamond is drawn at the head where the finger is."""
    if any(h.finger and h.tie for h in beat.heads):
        for head in (h for h in beat.heads if h.shape == "diamond"):
            head.tie = True


def heads_that_sound(beat: Beat) -> list[Head]:
    return sorted((h for h in beat.heads if not h.finger), key=lambda h: (h.place, h.x))
