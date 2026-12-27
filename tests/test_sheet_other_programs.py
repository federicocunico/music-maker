"""How other programs draw the same music than those that the rules were first written for.

Every page is drawn here, with invented music, and read from the first line to the last doubt. A form that no
rule can read has to end as a doubt: nothing may vanish without a word.
"""

from __future__ import annotations

import pytest

from fake_music import LEFT, RIGHT, SPACE, Paper
from music_maker.sheet import notes, score, staves
from music_maker.sheet.page import Block, Curve, Flat, Letter, Slanted, Symbol, Unknown, Upright

DRUMS = "unpitchedPercussionClef1"
HAT, SNARE, KICK, CRASH = 9, 5, 1, 10
CROSS = "noteheadXBlack"
FIRST = LEFT + 14 * SPACE  # where the music of the first bar of a line begins


class Sheet(Paper):
    """A page with whole bars on it."""

    def bars(self, *rows, ends=(RIGHT,), start=True):
        """The bar lines of staves that are played together."""
        top, bottom = rows[0][0], rows[-1][-1]
        for x in (*((LEFT,) if start else ()), *ends):
            self.page.uprights.append(Upright(x, top, bottom, 0.15 * self.space))

    def time(self, lines, upper=4, lower=4):
        x, middle = LEFT + 8 * self.space, (lines[0] + lines[-1]) / 2
        self.sign(f"timeSig{upper}", x, middle - self.space, 1.6, 2)
        self.sign(f"timeSig{lower}", x, middle + self.space, 1.6, 2)

    def tab(self, top, strings=6):
        lines = tuple(top + i * 1.5 * self.space for i in range(strings))
        self.page.flats += [Flat(y, LEFT, RIGHT, 0.1 * self.space) for y in lines]
        self.sign("6stringTabClef", LEFT + 2 * self.space, sum(lines) / strings, 2, 6)
        return lines

    def fret(self, lines, string, number, x, over=0.0, size=1.6):
        """A number on a string, counted from the first line. ``over``: how far over it, in its spaces."""
        high = size * self.space
        base = lines[string] - over * 1.5 * self.space + 0.358 * high
        for i, figure in enumerate(str(number)):
            left = x + (i - len(str(number)) / 2) * 0.5 * high
            box = left, base - 0.716 * high, left + 0.5 * high, base
            self.page.letters.append(Letter(figure, *box, base, high, "Any"))

    def bold(self, text, x, base, size=1.8):
        first = len(self.page.letters)
        for word in text.split():
            x = self.write(word, x, base, size) + 0.4 * size * self.space
        for i, q in enumerate(self.page.letters[first:], first):
            self.page.letters[i] = Letter(q.text, q.x0, q.y0, q.x1, q.y1, q.base, q.size, q.font, bold=True)

    def quarters(self, lines, start, places=(4, 4, 4, 4), step=24, up=True, name="noteheadBlack"):
        for i, place in enumerate(places):
            self.note(lines, place, start + i * step, up, name=name)

    def read(self):
        found, proposal = staves.find([self.page])
        return Result(found, proposal, notes.read([self.page], found))


class Result:
    def __init__(self, found, proposal, read):
        self.found, self.proposal, self.read = found, proposal, read

    def beats(self, staff="s1"):
        """Of each bar the beats of its first voice: value, and pitches, frets or drums."""
        return [
            [(b["value"], [self.of(n) for n in b["notes"]]) for b in bar["voices"][0]]
            for bar in self.read["staves"][staff]
        ]

    def of(self, note):
        if "string" in note:
            return note["string"], note["fret"]
        return note["drum"] if "drum" in note else note.get("pitch")

    def notes(self, bar=0, staff="s1"):
        return [n for v in self.read["staves"][staff][bar]["voices"] for b in v for n in b["notes"]]

    def doubts(self, bar=None):
        doubts = [*self.found["doubts"], *self.read["doubts"]]
        return [d["text"] for d in doubts if bar is None or d["bar"] == bar]


def on_staff(clef="gClef", time=True):
    sheet = Sheet()
    lines = sheet.staff(200, clef)
    if time:
        sheet.time(lines)
    return sheet, lines


# --- bars ------------------------------------------------------------------------------


def test_two_stems_in_line_on_the_staves_of_a_piano_are_no_bar_line():
    sheet = Sheet()
    upper, lower = sheet.staff(200), sheet.staff(260, "fClef")
    sheet.time(upper), sheet.time(lower)
    sheet.bars(upper, lower)
    for i in range(4):
        x = FIRST + 60 * i
        y = sheet.head(upper, -2, x)  # on its ledger line, with a stem over the whole staff
        sheet.page.uprights.append(Upright(x + 0.55 * SPACE, upper[0] - 1, y, 0.12 * SPACE))
        y = sheet.head(lower, 10, x + 1.1 * SPACE)
        sheet.page.uprights.append(Upright(x + 0.55 * SPACE, y, lower[-1] + 1, 0.12 * SPACE))
    read = sheet.read()
    assert len(read.found["bars"]) == 1
    assert [value for value, _ in read.beats()[0]] == [4] * 4


def test_a_dashed_bar_line_parts_two_bars():
    sheet, lines = on_staff()
    sheet.bars(lines)
    middle = 320
    for i in range(4):
        y = lines[0] + (0.1 + 1.1 * i) * SPACE
        sheet.page.uprights.append(Upright(middle, y, y + 0.5 * SPACE, 0.15 * SPACE))
    sheet.quarters(lines, FIRST)
    sheet.quarters(lines, middle + 20)
    assert [len(beats) for beats in sheet.read().beats()] == [4, 4]


def test_a_time_belongs_to_its_bar_though_a_note_of_the_next_line_is_near():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, FIRST)
    for figure, side in ((3, -1), (4, 1)):
        sheet.sign(f"timeSig{figure}", 318, sheet.at(lines, 4) + side * SPACE, 1.6, 2)
    sheet.quarters(lines, 340, (4, 4, 4))
    under = sheet.staff(260)
    sheet.bars(under)
    sheet.quarters(under, 308, (14, 4, 4))  # over the staff, between the line and the time above it
    assert [bar["time"] for bar in sheet.read().found["bars"]] == [[4, 4], [3, 4], [3, 4]]


def test_the_border_of_a_page_joins_no_lines():
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.quarters(lines, FIRST)
    under = sheet.staff(300)
    sheet.bars(under)
    sheet.quarters(under, FIRST)
    sheet.page.uprights += [Upright(x, 30, 800, 0.1 * SPACE) for x in (LEFT - 20, RIGHT + 20)]
    read = sheet.read()
    assert len(read.found["systems"]) == 2 and len(read.found["bars"]) == 2


def test_old_signs_for_a_rest_of_many_bars_are_counted():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(240, 400, RIGHT))
    sheet.quarters(lines, FIRST, step=20)
    sheet.sign("restDoubleWhole", 310, (lines[1] + lines[2]) / 2, 0.6, 1)
    sheet.sign("restDoubleWhole", 320, (lines[1] + lines[2]) / 2, 0.6, 1)
    sheet.sign("timeSig4", 315, lines[0] - 1.6 * SPACE, 1.6, 2)
    sheet.quarters(lines, 420)
    read = sheet.read()
    assert [bar["number"] for bar in read.found["bars"]] == [1, 2, 3, 4, 5, 6]
    assert not read.doubts()


def test_a_beam_at_the_middle_of_a_staff_is_no_rest_of_many_bars():
    """The heads are all under the staff, on their ledger lines."""
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, FIRST)
    middle = (lines[0] + lines[-1]) / 2
    for start in (330, 400):
        for i in range(3):
            sheet.stem(start + 20 * i, sheet.head(lines, -3, start + 20 * i), middle)
        sheet.beam(start + 0.55 * SPACE, start + 40 + 0.55 * SPACE, middle)
    sheet.sign("timeSig3", 388, lines[0] - 1.6 * SPACE, 1.4, 2)
    assert len(sheet.read().found["bars"]) == 2


def test_the_number_of_a_rest_of_many_bars_is_no_tuplet_of_the_line_above():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, FIRST)
    for start in (330, 430):  # eighths, four under each beam
        top = sheet.at(lines, 4) - 3.5 * SPACE
        for i in range(4):
            sheet.stem(start + 25 * i, sheet.head(lines, 4, start + 25 * i), top)
        sheet.beam(start + 0.55 * SPACE, start + 75 + 0.55 * SPACE, top)
    sheet.note(lines, 1, 330, up=False)
    for i in (1, 2, 3):
        sheet.rest(lines, 330 + 50 * i, place=0)
    under = sheet.staff(260)
    sheet.bars(under)
    middle = (under[0] + under[-1]) / 2
    sheet.beam(330, 430, middle)  # drawn, and no sign of music
    sheet.sign("timeSig8", 380, under[0] - 1.6 * SPACE, 1.4, 2)
    read = sheet.read()
    assert not any(b["tuplet"] for v in read.read["staves"]["s1"][1]["voices"] for b in v)
    assert [bar["number"] for bar in read.found["bars"]] == list(range(1, 11))
    assert not read.doubts()


@pytest.mark.parametrize("printed, doubted", [(4, False), (6, True)])
def test_the_number_of_the_next_line_tells_when_the_bars_were_miscounted(printed, doubted):
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, 330)
    for top, number in ((200, None), (300, 3), (400, printed)):
        row = lines if top == 200 else sheet.staff(top)
        sheet.quarters(row, FIRST)
        if number:
            sheet.bars(row)
            sheet.write(str(number), LEFT, top - 1.2 * SPACE, 1.2)
    text = f"The next line begins with bar {printed} and not 4: this one has other bars."
    assert (text in sheet.read().doubts(2)) == doubted


def test_two_pages_on_one_sheet_are_read_one_after_the_other():
    sheet = Sheet()
    for side, (left, right) in enumerate(((40, 280), (320, 560))):
        for line in range(2):
            lines = tuple(100 + 100 * line + i * SPACE for i in range(5))
            sheet.page.flats += [Flat(y, left, right, 0.6) for y in lines]
            sheet.page.uprights += [Upright(x, lines[0], lines[-1], 0.9) for x in (left, right)]
            sheet.sign("gClef", left + SPACE, lines[3], 2.5, 5)
            sheet.write(str(1 + line + 2 * side), left, lines[0] - 1.2 * SPACE, 1.2)
            sheet.quarters(lines, left + 80, [line + 2 * side] * 4)
    read = sheet.read()
    firsts = [beats[0][1][0] for beats in read.beats()]
    assert firsts == [64, 65, 67, 69]  # E, F, G and A: the left page first


# --- signs that repeat ------------------------------------------------------------------


def test_a_sign_repeats_the_bar_before():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(260, 400, RIGHT))
    sheet.quarters(lines, FIRST, (2, 3, 4, 5), step=20)
    middle = (lines[0] + lines[-1]) / 2
    for number, x in ((2, 330), (3, 470)):
        sheet.sign("repeat1Bar", x, middle, 2, 2)
        sheet.sign(f"timeSig{number}", x, lines[0] - 1.6 * SPACE, 1.2, 1.5)  # how often it was played
    read = sheet.read()
    assert read.beats()[1] == read.beats()[2] == read.beats()[0] != []
    assert not read.doubts()


@pytest.mark.parametrize("at_line", [True, False])
def test_a_sign_repeats_two_bars(at_line):
    """It stands on the line between its two bars or, in one program, in the first of them."""
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(220, 320, 430, RIGHT))
    sheet.quarters(lines, FIRST, (2, 3, 4, 5), step=15)
    sheet.quarters(lines, 235, (5, 4, 3, 2), step=18)
    x = 430 if at_line else 375
    sheet.sign("repeat2Bars", x, (lines[0] + lines[-1]) / 2, 3, 2)
    if not at_line:  # with a stroke through it that is no bar line
        sheet.page.uprights.append(Upright(x, lines[0], lines[-1], 0.15 * SPACE))
    read = sheet.read()
    assert len(read.beats()) == 4
    assert read.beats()[2:] == read.beats()[:2]
    assert not read.doubts()


def test_a_sign_that_can_repeat_nothing_is_a_doubt():
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.sign("repeat1Bar", 300, (lines[0] + lines[-1]) / 2, 2, 2)
    assert sheet.read().doubts() == [
        "This sign repeats the bar before, and there is none that it could repeat."
    ]


# --- notes ------------------------------------------------------------------------------


def test_slashes_keep_their_rhythm_and_are_doubtful():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    for i in range(2):
        sheet.note(lines, 4, FIRST + 20 * i, up=False, name="noteheadSlashHorizontalEnds")
    sheet.note(lines, 4, FIRST + 60, up=False, name="noteheadSlashWhiteHalf")
    sheet.quarters(lines, 330)
    read = sheet.read()
    assert read.beats()[0] == [(4, []), (4, []), (2, [])]
    assert "Only the rhythm is printed here" in read.doubts(0)[0]
    assert not read.doubts(1)


@pytest.mark.parametrize("letters", [False, True])
def test_a_plain_eight_before_a_dashed_line_moves_an_octave(letters):
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.quarters(lines, FIRST, step=40)
    y = lines[0] - 3 * SPACE
    if letters:
        sheet.write("8", FIRST - 4, y + 0.5 * SPACE)
    else:
        sheet.sign("timeSig8", FIRST, y, 1.2, 1.6)
    sheet.dashes(FIRST + 10, FIRST + 130, y, hook=1)
    read = sheet.read()
    assert read.beats()[0] == [(4, [71 + 12])] * 4
    assert not read.doubts()


def test_the_number_of_a_bar_before_ledger_lines_moves_nothing():
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.write("8", FIRST - 14, lines[0] - 0.6 * SPACE, 1.2)
    sheet.quarters(lines, FIRST, (10, 10, 10, 10))
    assert sheet.read().beats()[0] == [(4, [81])] * 4


def test_an_accidental_printed_into_its_head():
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.quarters(lines, FIRST)
    sheet.sign("accidentalSharp", FIRST - 0.6 * SPACE, sheet.at(lines, 4), 1, 2.7)
    read = sheet.read()
    assert read.beats()[0] == [(4, [72])] * 4 and not read.doubts()


def test_a_chord_held_over_only_in_part_is_doubtful():
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.note(lines, (2, 4), FIRST, name="noteheadHalf")
    sheet.note(lines, (2, 4), FIRST + 100, name="noteheadHalf")
    sheet.tie(FIRST + 6, FIRST + 94, sheet.at(lines, 2) + 3, over=False)
    assert "Only some notes of this chord are held over" in sheet.read().doubts()[0]


def test_a_rest_far_from_its_staff_stays_in_its_system():
    """Under it, in the next line, a head stands in line with it."""
    sheet = Sheet()
    lines = sheet.staff(200, DRUMS)
    sheet.time(lines)
    under = sheet.staff(278, DRUMS)
    for row in (lines, under):
        sheet.bars(row)
        for i in range(4):
            sheet.note(row, HAT, FIRST + 40 * i, name=CROSS)
    sheet.note(lines, KICK, FIRST, up=False)
    for i in (1, 2, 3):
        sheet.rest(lines, FIRST + 40 * i, place=-6)
    read = sheet.read()
    assert [b["value"] for b in read.read["staves"]["s1"][0]["voices"][1]] == [4] * 4
    assert len(read.read["staves"]["s1"][1]["voices"]) == 1
    assert not read.doubts()


def test_notes_in_line_that_do_not_start_together_are_doubtful():
    sheet = Sheet()
    upper, lower = sheet.staff(200), sheet.staff(260, "fClef")
    sheet.time(upper), sheet.time(lower)
    sheet.bars(upper, lower)
    sheet.quarters(upper, FIRST, step=60)
    for x, name in ((0, "noteheadHalf"), (60, "noteheadBlack"), (180, "noteheadBlack")):
        sheet.note(lower, 4, FIRST + x, name=name)
    assert any("do not start together" in text for text in sheet.read().doubts())


def two_voices(under):
    """A beam of a triplet in the first voice, or a quarter and a rest under its bracket, and the second one."""
    sheet, lines = on_staff()
    sheet.bars(lines)
    top = sheet.at(lines, 7) - 3.5 * SPACE
    if under == "beam":
        for i in range(3):
            sheet.stem(FIRST + 20 * i, sheet.head(lines, 7, FIRST + 20 * i), top)
        sheet.beam(FIRST + 0.55 * SPACE, FIRST + 40 + 0.55 * SPACE, top)
        sheet.sign("timeSig3", FIRST + 24, top - 1.5 * SPACE, 1.0, 1.4)
        # The second voice has a rest under the beam, as if it were part of it.
        sheet.note(lines, 1, FIRST, up=False, flags=1)
        sheet.rest(lines, FIRST + 30, value=8, place=-3)
    else:
        y = top - 2 * SPACE
        sheet.note(lines, 7, FIRST)
        sheet.rest(lines, FIRST + 34, value=8, place=8)
        sheet.sign("timeSig3", FIRST + 18, y, 1.0, 1.4)
        for x0, x1, hook in ((FIRST - 4, FIRST + 12, FIRST - 4), (FIRST + 24, FIRST + 40, FIRST + 40)):
            sheet.page.flats.append(Flat(y, x0, x1, 0.1 * SPACE))
            sheet.page.uprights.append(Upright(hook, y, y + SPACE, 0.1 * SPACE))
        sheet.note(lines, 1, FIRST, up=False)
    for i in (1, 2, 3):
        sheet.note(lines, 7, FIRST + 60 * i)
        sheet.note(lines, 1, FIRST + 60 * i, up=False)
    return sheet.read()


@pytest.mark.parametrize("under", ["beam", "bracket"])
def test_the_number_of_one_voice_leaves_the_other_alone(under):
    read = two_voices(under)
    upper, lower = read.read["staves"]["s1"][0]["voices"]
    assert [b["tuplet"] for b in upper][:-3] == [3] * (3 if under == "beam" else 2)
    assert not any(b["tuplet"] for b in lower)
    assert not read.doubts()


# --- drums ------------------------------------------------------------------------------


def groove(sheet, lines, *places):
    for i, place in enumerate(places):
        sheet.note(lines, place, FIRST + 60 * i, name=CROSS if place > 7 else "noteheadBlack")


def test_a_cross_on_the_first_ledger_line_is_a_crash():
    sheet, lines = on_staff(DRUMS)
    sheet.bars(lines)
    groove(sheet, lines, CRASH, HAT, SNARE, HAT)
    read = sheet.read()
    assert [drums for _, drums in read.beats()[0]] == [[49], [42], [38], [42]]
    assert not read.doubts()


@pytest.mark.parametrize("said", ["head", "name"])
def test_it_is_a_splash_where_a_crash_has_its_own_head(said):
    sheet, lines = on_staff(DRUMS)
    sheet.bars(lines)
    groove(sheet, lines, CRASH, HAT, SNARE)
    if said == "head":
        sheet.note(lines, CRASH, FIRST + 180, name="noteheadHeavyX")
    else:
        sheet.note(lines, HAT, FIRST + 180, name=CROSS)
        sheet.write("renderedbyalphaTab", 200, 800)
    assert [drums for _, drums in sheet.read().beats()[0]] == [
        [55],
        [42],
        [38],
        [49 if said == "head" else 42],
    ]


def test_a_cross_over_the_crash_is_doubtful():
    sheet, lines = on_staff(DRUMS)
    sheet.bars(lines)
    groove(sheet, lines, 11, HAT, SNARE, HAT)
    (text,) = sheet.read().doubts()
    assert text.startswith("A cross this high is another cymbal in each program")


@pytest.mark.parametrize("drawn", ["sign", "letter", "circle"])
def test_a_circle_over_a_hihat_opens_it_and_a_plus_closes_it(drawn):
    sheet, lines = on_staff(DRUMS)
    sheet.bars(lines)
    for i in range(4):
        sheet.note(lines, HAT, FIRST + 60 * i, up=False, name=CROSS)
    x, y = FIRST + 60, lines[0] - 3 * SPACE
    if drawn == "sign":
        sheet.sign("guitarOpenPedal", x, y)
        sheet.sign("noteheadPlusBlack", x + 60, y)
    elif drawn == "letter":
        sheet.write("o", x - 2, y)
        sheet.write("+", x + 58, y)
    else:
        around = ((3, 0), (2, 2), (0, 3), (-2, 2), (-3, 0), (-2, -2), (0, -3), (2, -2), (3, 0))
        sheet.page.curves.append(Curve(tuple((x + a, y + b) for a, b in around), False))
    read = sheet.read()
    assert [drums for _, drums in read.beats()[0]] == [[42], [46], [42], [42]]
    assert not read.doubts()


def test_the_letters_of_a_word_open_no_hihat():
    sheet, lines = on_staff(DRUMS)
    sheet.bars(lines)
    groove(sheet, lines, HAT, HAT, HAT, HAT)
    sheet.write("oooo", FIRST - 4, lines[0] - 4 * SPACE)
    assert [drums for _, drums in sheet.read().beats()[0]] == [[42]] * 4


@pytest.mark.parametrize("drawn", ["sign", "unknown", "letter"])
def test_brackets_drawn_as_signs_are_a_ghost_note(drawn):
    sheet, lines = on_staff(DRUMS)
    sheet.bars(lines)
    groove(sheet, lines, SNARE, SNARE, SNARE, SNARE)
    x, y = FIRST + 60, sheet.at(lines, SNARE)
    for side, letter, at in (("Left", "(", x - 7), ("Right", ")", x + 7)):
        box = at - 1, y - 5, at + 1, y + 5
        if drawn == "sign":
            sheet.page.symbols.append(Symbol(f"noteheadParenthesis{side}", *box, y, 1.0, 1.0))
        elif drawn == "unknown":  # two signs have this shape
            sheet.page.unknown.append(Unknown(*box, f"noteheadParenthesis{side}", 0.98))
        else:
            sheet.page.letters.append(Letter(letter, *box, y + 3, 10, "Any"))
    read = sheet.read()
    assert [bool(n.get("ghost")) for n in read.notes()] == [False, True, False, False]
    assert not read.doubts()


def test_brackets_around_an_accidental_are_no_ghost_note():
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.quarters(lines, FIRST, step=60)
    x, y = FIRST + 45, sheet.at(lines, 4)
    sheet.sign("accidentalNatural", x, y, 0.8, 2.7)
    sheet.sign("accidentalParensLeft", x - 5, y, 0.4, 2)
    sheet.sign("accidentalParensRight", x + 5, y, 0.4, 2)
    read = sheet.read()
    assert not any(n.get("ghost") for n in read.notes()) and not read.doubts()


def drums_with_a_clef_of_notes(name):
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    for start in (FIRST, 330):
        for i, place in enumerate((HAT, SNARE, HAT, KICK)):
            sheet.note(lines, place, start + 30 * i, name=CROSS if place == HAT else "noteheadBlack")
    if name:
        sheet.write(name, LEFT - 45, sum(lines) / 5 + 3, 1.2)
    return sheet.read()


@pytest.mark.parametrize("name", ["Drums", None])
def test_drums_may_have_the_clef_of_a_guitar(name):
    read = drums_with_a_clef_of_notes(name)
    (track,) = read.proposal["value"]["tracks"]
    assert (track["kind"], track["strings"]) == ("drums", None)
    assert read.beats()[0] == [(4, [42]), (4, [38]), (4, [42]), (4, [36])]
    assert not read.doubts()


def test_a_staff_of_notes_can_be_called_drums_afterwards():
    read = drums_with_a_clef_of_notes("Voice")
    answer = read.proposal["value"]
    (track,) = answer["tracks"]
    assert track["kind"] == "voice"
    track.update(kind="drums", strings=None)
    made, _ = score.arrange(read.found, read.read, answer, "")
    first = made["tracks"][0]["bars"][0]
    assert [n["drum"] for beat in first for n in beat["notes"]] == [42, 38, 42, 36]


def test_a_staff_with_one_line_is_named_and_gives_nothing_to_the_others():
    sheet, lines = on_staff()
    single = lines[-1] + 8 * SPACE
    sheet.page.flats.append(Flat(single, LEFT, RIGHT, 0.1 * SPACE))
    sheet.page.uprights += [Upright(x, lines[0], single + SPACE, 0.15 * SPACE) for x in (LEFT, RIGHT)]
    sheet.sign(DRUMS, LEFT + SPACE, single, 1, 2)
    sheet.quarters(lines, FIRST, step=40)
    for i in range(2):
        sheet.sign("noteheadBlack", FIRST + 40 * i, single)
        sheet.rest((*lines[:-1], single), FIRST + 80 + 40 * i, place=0)
    read = sheet.read()
    assert read.beats()[0] == [(4, [71])] * 4 and not read.doubts()
    assert any("fewer than four lines" in item["text"] for item in read.proposal["assumed"])


# --- tabs -------------------------------------------------------------------------------


def on_tab(over=0.0, odd=None):
    """A tab alone. ``odd``: how large a number is that is no number of the tab."""
    sheet = Sheet()
    lines = sheet.tab(200)
    sheet.time(lines)
    sheet.bars(lines, ends=(300, RIGHT))
    for i, (string, fret) in enumerate(((5, 3), (4, 2), (3, 12), (0, 5))):
        sheet.fret(lines, string, fret, FIRST + 30 * i, over)
        sheet.fret(lines, string, fret, 330 + 40 * i, over)
    if odd:
        for y in (1, 3):
            sheet.fret(lines, y, 4, FIRST - 24, size=odd)
    return sheet.read()


FRETS = [(0, 3), (1, 2), (2, 12), (5, 5)]


@pytest.mark.parametrize("over", [0.0, 0.4, 0.5, 0.65])
def test_numbers_may_stand_over_their_lines(over):
    read = on_tab(over)
    assert [notes for bar in read.beats() for _, notes in bar if notes] == [[f] for f in FRETS * 2]
    assert not read.doubts()


def test_a_time_in_letters_makes_no_grace_notes_of_the_others():
    read = on_tab(odd=2.2)
    assert [notes for bar in read.beats() for _, notes in bar if notes] == [[f] for f in FRETS * 2]
    assert not any(beat.get("grace") for beat in read.read["staves"]["s1"][0]["voices"][0])


def test_a_number_that_no_rule_reads_is_a_doubt():
    sheet = Sheet()
    lines = sheet.tab(200)
    sheet.bars(lines)
    for i in range(4):
        sheet.fret(lines, 2, 5, FIRST + 60 * i)
    sheet.fret(lines, 3, 7, FIRST + 90, over=0.5)
    assert "There is a number on the lines here that was not understood." in sheet.read().doubts()


def test_numbers_in_circles_are_halves():
    """As Guitar Pro writes a tab alone: the stem of a half is short, and begins under the tab."""
    sheet = Sheet()
    lines = sheet.tab(200)
    sheet.time(lines)
    sheet.bars(lines)
    bottom = lines[-1]
    for i, (x, half) in enumerate(((FIRST, True), (FIRST + 120, False), (FIRST + 180, False))):
        sheet.fret(lines, 2, 5 + i, x)
        end = bottom + 5 * SPACE
        sheet.page.uprights.append(Upright(x, bottom + (2.3 if half else 1.0) * SPACE, end, 0.12 * SPACE))
        if half:
            around = ((5, 0), (4, 4), (0, 5), (-4, 4), (-5, 0), (-4, -4), (0, -5), (4, -4), (5, 0))
            points = tuple((x + a, lines[2] + b) for a, b in around)
            sheet.page.curves.append(Curve(points, False))
    read = sheet.read()
    assert [value for value, _ in read.beats()[0]] == [2, 4, 4] and not read.doubts()


def test_the_strings_of_a_picture_of_a_chord_are_no_stems():
    sheet = Sheet()
    lines = sheet.tab(200)
    sheet.bars(lines)
    for i in range(4):
        sheet.fret(lines, 2, 5, FIRST + 60 * i)
        for string in range(6):
            x = FIRST + 60 * i + 0.6 * SPACE * string
            sheet.page.uprights.append(Upright(x, lines[0] - 5 * SPACE, lines[0] - 2 * SPACE, 0.3))
    assert sheet.read().read["staves"]["s1"][0].get("estimated")


def stemmed_tab(sheet, top, up):
    lines = sheet.tab(top)
    sheet.bars(lines)
    for i in range(3):
        sheet.fret(lines, 2, 5, FIRST + 60 * i)
        ends = (lines[0] - 4 * SPACE, lines[0]) if up else (lines[-1], lines[-1] + 4 * SPACE)
        sheet.page.uprights.append(Upright(FIRST + 60 * i, *ends, 0.12 * SPACE))
    return lines


def test_the_hook_of_a_bracket_is_no_stem():
    sheet = Sheet()
    lines = stemmed_tab(sheet, 200, up=True)
    sheet.rest(lines, FIRST + 180, place=5)
    x, bottom = FIRST + 210, lines[0] - 2.2 * SPACE
    sheet.page.uprights.append(Upright(x, bottom - 2.4 * SPACE, bottom, 0.1 * SPACE))
    sheet.page.flats.append(Flat(bottom - 2.4 * SPACE, x, x + 60, 0.1 * SPACE))
    (beats,) = sheet.read().beats()
    assert [value for value, _ in beats] == [4] * 4


def test_the_stem_of_the_next_tab_is_none_of_this_one():
    """It is drawn in pieces between the numbers of its chord, and begins near this tab."""
    sheet = Sheet()
    lines = stemmed_tab(sheet, 200, up=False)
    sheet.rest(lines, FIRST + 180, place=5)
    under = stemmed_tab(sheet, lines[-1] + 2.4 * SPACE, up=False)
    x = FIRST + 210
    sheet.page.uprights.append(Upright(x, under[0], under[0] + 1.1 * SPACE, 0.12 * SPACE))
    sheet.page.uprights.append(Upright(x, under[-1], under[-1] + 4 * SPACE, 0.12 * SPACE))
    beats = sheet.read().beats("s1")[0]
    assert [value for value, _ in beats] == [4] * 4


# --- words ------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["Moderato", "Allegro ma non troppo", "Slowly"])
def test_how_fast_is_no_section(text):
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.quarters(lines, FIRST)
    sheet.bold(text, LEFT + 10, lines[0] - 5 * SPACE)
    assert "section" not in sheet.read().found["bars"][0]


def test_letters_beside_chords_are_chords_and_alone_they_are_sections():
    for others, section in ((("Am7", "F#m"), False), ((), True)):
        sheet, lines = on_staff()
        sheet.bars(lines, ends=(260, 400, RIGHT))
        for x, text in zip((LEFT, 260, 400), ("D", *others), strict=False):
            sheet.bold(text, x + 6, lines[0] - 5 * SPACE)
        for x in (FIRST, 280, 420):
            sheet.quarters(lines, x, step=20)
        assert ("section" in sheet.read().found["bars"][0]) == section


def test_where_to_go_on_is_a_doubt():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, FIRST)
    sheet.quarters(lines, 330)
    sheet.sign("segno", FIRST, lines[0] - 5 * SPACE, 2, 3)
    sheet.write("D.S.", RIGHT - 50, lines[0] - 4 * SPACE)
    sheet.sign("fermataAbove", 330, lines[0] - 5 * SPACE, 2, 1)
    read = sheet.read()
    said = "The tab has no place for this sign: "
    assert read.doubts(0) == [f"{said}segno."]
    assert sorted(read.doubts(1)) == [f"{said}D.S.", f"{said}fermata."]


# --- what is left over ------------------------------------------------------------------


def test_a_sign_that_no_rule_has_used_is_a_doubt():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, FIRST)
    sheet.quarters(lines, 330)
    sheet.sign("flag8thUp", 420, lines[0] - 5 * SPACE, 1, 3)
    read = sheet.read()
    assert read.doubts() == ["There is a sign here that was not understood."] == read.doubts(1)


def test_what_changes_nothing_is_no_doubt():
    sheet, lines = on_staff()
    sheet.bars(lines)
    sheet.quarters(lines, FIRST, step=40)
    sheet.sign("dynamicForte", FIRST, lines[-1] + 5 * SPACE)
    sheet.sign("breathMarkComma", FIRST + 60, lines[0] - 2 * SPACE)
    for i, finger in enumerate((1, 2, 3, 5)):
        sheet.sign(f"timeSig{finger}", FIRST + 40 * i, lines[0] - 3 * SPACE, 0.7, 1.0)
    read = sheet.read()
    assert read.beats()[0] == [(4, [71])] * 4 and not read.doubts()


def test_stems_in_a_bar_without_notes_are_a_doubt():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, FIRST)
    for i in range(4):  # the heads are of a shape that is not even a sign
        sheet.page.uprights.append(Upright(330 + 40 * i, lines[0] + 3, lines[-1] + 9, 0.12 * SPACE))
    read = sheet.read()
    assert read.doubts() == ["Something is drawn in this bar, but no note was read in it."] == read.doubts(1)


def test_an_empty_bar_is_no_doubt():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(300, RIGHT))
    sheet.quarters(lines, FIRST)
    assert not sheet.read().doubts()


# --- as Guitar Pro prints them ------------------------------------------------------------


def test_a_third_time_has_its_own_number_of_plays():
    sheet, lines = on_staff()
    sheet.bars(lines, ends=(220, 320, 430))
    middle = (lines[0] + lines[-1]) / 2
    for i, x in enumerate((FIRST, 235, 335, 445)):
        sheet.quarters(lines, x, step=18 if i else 15)
    sheet.page.uprights.append(Upright(323, lines[0], lines[-1], 0.5 * SPACE))
    for y in (middle - SPACE / 2, middle + SPACE / 2):
        sheet.sign("augmentationDot", 313, y, 0.4, 0.4)
    sheet.bars(lines, ends=(RIGHT,), start=False)
    y = lines[0] - 6 * SPACE
    sheet.page.flats.append(Flat(y, 222, 318, 0.6))
    sheet.page.uprights.append(Upright(222, y, y + 2 * SPACE, 0.6))
    sheet.write("1.2.", 226, y + 1.6 * SPACE)
    bar = sheet.read().found["bars"][1]
    assert (bar["endings"], bar["repeat_end"]) == ([1, 2], 3)


@pytest.mark.parametrize("on_staff_too", [False, True])
def test_short_strokes_at_a_stem_are_a_tremolo(on_staff_too):
    sheet = Sheet()
    if on_staff_too:
        lines = sheet.staff(200)
        x, y = FIRST + 0.55 * SPACE, lines[0]
        sheet.quarters(lines, FIRST, step=60)
    else:
        lines = sheet.tab(200)
        x, y = FIRST, lines[-1] + 2 * SPACE
        for i in range(4):
            sheet.fret(lines, 2, 5, FIRST + 60 * i)
    sheet.bars(lines)
    for i in range(3):
        a, b = x - 0.7 * SPACE, x + 0.7 * SPACE
        at = y - i * 0.8 * SPACE if on_staff_too else y + i * 0.8 * SPACE
        sheet.page.blocks.append(Block(((a, at + 2), (b, at), (b, at + 2), (a, at + 4))))
    beats = sheet.read().read["staves"]["s1"][0]["voices"][0]
    assert [b.get("tremolo") for b in beats] == [32, None, None, None]


def grace_note(sheet, lines, place):
    """Before the first note, with a stem that goes up. Returns where its head is."""
    sheet.quarters(lines, FIRST + 14, (5, 4, 4, 4), step=60)
    x, y = FIRST, sheet.at(lines, place)
    sheet.sign("noteheadBlack", x, y, size=0.6)
    sheet.page.uprights.append(Upright(x + 0.33 * SPACE, y - 13, y, 0.5))
    return x, y


def test_a_steep_arc_from_a_grace_note_is_a_slur():
    sheet, lines = on_staff()
    sheet.bars(lines)
    x, y = grace_note(sheet, lines, 1)
    sheet.page.curves.append(Curve(((x + 3, y + 1), (x + 8, y), (x + 11, y - 6), (x + 7, y - 1)), True))
    first, second = sheet.read().read["staves"]["s1"][0]["voices"][0][:2]
    assert first["grace"] and second["value"] == 4
    assert first["notes"][0].get("legato")


def test_a_line_through_the_stem_of_a_grace_note_is_no_slide():
    sheet, lines = on_staff()
    sheet.bars(lines)
    x, y = grace_note(sheet, lines, 4)
    stem = x + 0.33 * SPACE
    sheet.page.slanted.append(Slanted(stem - 3, y - 4, stem + 4, y - 11, 0.5))
    assert not any("slide" in name for note in sheet.read().notes() for name in note)
