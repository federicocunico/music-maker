"""Finding staves, bars and tracks, on pages made here and on the invented sheets of ``tests/sheets``."""

import json
from pathlib import Path

import pytest

from music_maker.sheet.page import Block, Flat, Letter, Page, Symbol, Upright
from music_maker.sheet.staves import find
from music_maker.sheet.vector import read_pdf
from music_maker.stages.sheet import check

SHEETS = Path(__file__).parent / "sheets"
DRAWN = sorted((SHEETS / "drawn").glob("*.pdf"))
SPACE = 6.0
LEFT, RIGHT = 80.0, 520.0
STANDARD, DROP_D = [40, 45, 50, 55, 59, 64], [38, 45, 50, 55, 59, 64]
BASS = [28, 33, 38, 43]
CLEFS = {
    "G": ("gClef", 3),
    "F": ("fClef", 1),
    "drums": ("unpitchedPercussionClef1", 2),
    "tab": ("6stringTabClef", 2),
}


class Drawing:
    """A page to draw on. All sizes are in the space between two lines of a staff."""

    def __init__(self, size=1.0, number=1):
        self.size = size
        self.space = SPACE * size
        self.left, self.right = LEFT * size, RIGHT * size
        self.page = Page(number, 600 * size, 850 * size)

    def staff(self, top, clef="G", lines=5):
        """A staff, or a tab, whose lines are farther apart. Returns the places of its lines."""
        gap = self.space * (1.45 if clef == "tab" else 1)
        places = [top * self.size + i * gap for i in range(lines)]
        self.page.flats += [Flat(y, self.left, self.right, 0.1 * self.space) for y in places]
        name, line = CLEFS[clef]
        self.sign(name, self.left + self.space, places[line], wide=2.5, high=5)
        return places

    def sign(self, name, x, y, wide=1.2, high=1.0, size=1.0):
        w, h = wide * self.space, high * self.space
        self.page.symbols.append(Symbol(name, x, y - h / 2, x + w, y + h / 2, y, size, 1.0))

    def upright(self, x, top, bottom, thick=0.12):
        self.page.uprights.append(Upright(x, top, bottom, thick * self.space))

    def write(self, text, x, base, size=1.4, **style):
        """A text, each letter half as wide as it is high. ``x`` is in points of the page."""
        high = size * self.space
        for letter in text:
            wide = 0.5 * high
            if letter != " ":
                place = (letter, x, base - 0.7 * high, x + wide, base, base, high, "Any")
                self.page.letters.append(Letter(*place, **style))
            x += wide

    def system(self, *staves, bars=2):
        """Bar lines through staves that are played together. Returns where the bars begin and end."""
        top, bottom = staves[0][0], staves[-1][-1]
        places = [self.left + i * (self.right - self.left) / bars for i in range(bars + 1)]
        for x in places:
            self.upright(x, top, bottom)
        for start in places[:-1]:
            self.sign("noteheadBlack", start + 12 * self.space, staves[0][2])
        return places

    def number(self, x, staff, number):
        self.write(str(number), x, staff[0] - 1.2 * self.space, size=1.2)


def one_guitar(size=1.0, bars=2):
    drawing = Drawing(size)
    staff, tab = drawing.staff(200), drawing.staff(260, "tab", 6)
    return drawing, staff, tab, drawing.system(staff, tab, bars=bars)


def read(*drawings):
    found, proposal = find([d.page for d in drawings])
    assert check(proposal["value"], proposal) is None
    return found, proposal


def only_track(proposal):
    (track,) = proposal["value"]["tracks"]
    return track


# --- staves and tracks -------------------------------------------------------------


@pytest.mark.parametrize("size", [0.7, 1.0, 1.3])
def test_a_staff_and_the_tab_under_it_are_one_guitar(size):
    drawing, *_ = one_guitar(size)
    found, proposal = read(drawing)
    track = only_track(proposal)
    assert (track["kind"], track["staves"], track["strings"]) == ("guitar", ["s1", "s2"], STANDARD)
    assert [(s["kind"], s["strings"]) for s in found["staves"]] == [("staff", None), ("tab", 6)]
    assert [(s["first"], s["bars"], s["unsure"]) for s in found["systems"]] == [(0, 2, False)]
    assert [b["number"] for b in found["bars"]] == [1, 2]


def test_a_tab_of_five_lines_is_not_a_staff():
    drawing = Drawing()
    staff, tab = drawing.staff(200, "F"), drawing.staff(260, "tab", 5)
    drawing.system(staff, tab)
    track = only_track(read(drawing)[1])
    assert (track["kind"], track["strings"]) == ("bass", [23, *BASS])


def test_the_two_staves_of_a_piano_are_one_track_without_strings():
    drawing = Drawing()
    upper, lower = drawing.staff(200), drawing.staff(260, "F")
    drawing.system(upper, lower)
    drawing.sign("brace", drawing.left - 9, (upper[0] + lower[-1]) / 2, 1, (lower[-1] - upper[0]) / SPACE)
    track = only_track(read(drawing)[1])
    assert (track["kind"], track["staves"], track["strings"]) == ("piano", ["s1", "s2"], None)


def band(drawing, top, staves):
    """A system of these staves, each with a name at its left."""
    drawn = []
    for i, (name, clef, lines) in enumerate(staves):
        drawn.append(drawing.staff(top + 55 * i, clef, lines))
        if name:
            drawing.write(name, drawing.left - 60, sum(drawn[-1]) / lines + 2, size=1.2)
    return drawing.system(*drawn)


def test_a_band_has_a_track_for_every_name():
    drawing = Drawing()
    band(drawing, 100, [("Guitar", "tab", 6), ("Bass", "tab", 4), ("Drums", "drums", 5)])
    tracks = read(drawing)[1]["value"]["tracks"]
    assert [(t["name"], t["kind"]) for t in tracks] == [
        ("Guitar", "guitar"),
        ("Bass", "bass"),
        ("Drums", "drums"),
    ]
    assert [t["strings"] for t in tracks] == [STANDARD, BASS, None]


def test_a_hidden_staff_is_found_by_the_names():
    drawing = Drawing()
    band(drawing, 100, [("Lead", "tab", 6), ("Bass", "tab", 4), ("Drums", "drums", 5)])
    band(drawing, 400, [("Bass", "tab", 4), ("Drums", "drums", 5)])
    found, proposal = read(drawing)
    assert len(proposal["value"]["tracks"]) == 3
    assert [list(s["staves"]) for s in found["systems"]] == [["s1", "s2", "s3"], ["s2", "s3"]]
    assert proposal["unsure"] == []


def test_a_hidden_staff_that_can_be_one_of_two_is_a_doubt():
    drawing = Drawing()
    band(drawing, 100, [("", "tab", 6), ("", "tab", 6), ("", "drums", 5)])
    band(drawing, 400, [("", "tab", 6), ("", "drums", 5)])
    found, proposal = read(drawing)
    assert [s["unsure"] for s in found["systems"]] == [False, True]
    assert proposal["unsure"] == [1]
    assert {d["reason"] for d in found["doubts"]} == {"staves"}


def two_staves_with_a_hole(numbers):
    """The line at the left goes down from the upper staff, stops, and begins again at the lower one."""
    drawing = Drawing()
    upper, lower = drawing.staff(200), drawing.staff(248)
    drawing.system(upper, bars=2)
    drawing.system(lower, bars=2)
    drawing.upright(drawing.left, upper[-1], lower[0] - 2 * SPACE)
    for staff, number in zip((upper, lower), numbers, strict=False):
        drawing.number(drawing.left, staff, number)
    return drawing


def test_a_hole_in_the_line_at_the_left_is_a_hidden_staff():
    found, _ = read(two_staves_with_a_hole([1]))
    assert [len(s["staves"]) for s in found["systems"]] == [2]


def test_a_number_over_the_lower_staff_begins_another_system():
    found, _ = read(two_staves_with_a_hole([1, 3]))
    assert [len(s["staves"]) for s in found["systems"]] == [1, 1]
    assert [b["number"] for b in found["bars"]] == [1, 2, 3, 4]


def test_a_page_without_staves_has_no_tracks():
    found, proposal = find([Drawing().page])
    assert (found["bars"], proposal["value"]["tracks"]) == ([], [])


# --- bars --------------------------------------------------------------------------


def test_repeats_with_how_often_they_are_played_and_double_bars():
    drawing, staff, tab, places = one_guitar(bars=3)
    start, end = places[0], places[1]
    for x, side in ((start, 1), (end, -1)):
        drawing.upright(x + side * 0.5 * SPACE, staff[0], tab[-1])
        for lines in (staff, tab):
            middle, gap = (lines[0] + lines[-1]) / 2, lines[1] - lines[0]
            for y in (middle - gap / 2, middle + gap / 2):
                drawing.sign("augmentationDot", x + side * 1.2 * SPACE - 0.2 * SPACE, y, 0.4, 0.4)
    drawing.upright(places[2] - 0.5 * SPACE, staff[0], tab[-1])
    drawing.write("x4", end - 2 * SPACE, staff[0] - SPACE)
    first, second, last = read(drawing)[0]["bars"]
    assert first["repeat_start"] is True
    assert first["repeat_end"] == 4
    assert second["double"] is True
    assert not {"repeat_start", "repeat_end", "double"} & set(last)


def test_two_lines_at_the_very_end_are_no_double_bar():
    drawing, staff, tab, places = one_guitar()
    drawing.upright(places[-1] - 0.5 * SPACE, staff[0], tab[-1])
    assert not any("double" in b for b in read(drawing)[0]["bars"])


@pytest.mark.parametrize(("off", "bars"), [(0, 2), (2, 4)])
def test_a_stroke_that_ends_in_a_beam_is_no_bar_line_even_without_a_head(off, bars):
    """In a small picture the head may be a sign that is not known."""
    drawing = Drawing()
    staff = drawing.staff(200, "drums")
    drawing.system(staff)
    space = drawing.space
    for i in range(2):
        drawing.upright(170 + 7 * space * i, staff[0], staff[-1])
    drawing.sign("noteheadBlack", 188, staff[2])
    left, right, foot = 170 + off * space, 170 + (7 - off) * space, staff[-1]
    drawing.page.blocks.append(
        Block(((left, foot - 0.5 * space), (right, foot - 0.5 * space), (right, foot), (left, foot)))
    )
    assert len(read(drawing)[0]["bars"]) == bars


def test_a_spot_between_a_bar_line_and_the_foot_of_a_stem_is_no_beam():
    drawing = Drawing()
    staff = drawing.staff(200, "drums")
    middle = drawing.system(staff)[1]
    top, away = staff[0], middle + 2.5 * drawing.space
    drawing.upright(away, top - 3 * drawing.space, top)
    low = top + 0.5 * drawing.space
    drawing.page.blocks.append(Block(((middle, top), (away, top), (away, low), (middle, low))))
    assert len(read(drawing)[0]["bars"]) == 2


def test_a_stem_as_long_as_the_staff_is_no_bar_line():
    drawing = Drawing()
    staff = drawing.staff(200)
    drawing.system(staff)
    x = drawing.left + 20 * SPACE
    drawing.sign("noteheadBlack", x, staff[-1])
    drawing.upright(x + 1.2 * SPACE, staff[0], staff[-1])
    assert len(read(drawing)[0]["bars"]) == 2


def test_endings_have_the_numbers_of_their_brackets():
    drawing, staff, _, places = one_guitar(bars=3)
    y = staff[0] - 4 * SPACE
    for x0, x1, text in ((places[0], places[1], "1."), (places[1], places[2], "2.")):
        drawing.page.flats.append(Flat(y, x0, x1 - 3, 0.5))
        drawing.upright(x0, y, y + 2 * SPACE)
        drawing.write(text, x0 + 0.6 * SPACE, y + 1.6 * SPACE)
    assert [b.get("endings") for b in read(drawing)[0]["bars"]] == [[1], [2], None]


def test_a_time_holds_until_the_next_one():
    drawing, staff, tab, places = one_guitar(bars=3)
    for x, over, under in ((places[0] + 5 * SPACE, 3, 4), (places[2] + SPACE, 6, 8)):
        drawing.sign(f"timeSig{over}", x, staff[1], 1.5, 2)
        drawing.sign(f"timeSig{under}", x, staff[3], 1.5, 2)
    found, proposal = read(drawing)
    assert [b["time"] for b in found["bars"]] == [[3, 4], [3, 4], [6, 8]]
    assert "time" not in {a["what"] for a in proposal["assumed"]}


def test_numbers_begin_with_the_printed_ones():
    drawing = Drawing()
    for top, number in ((100, 17), (300, 19)):
        staff = drawing.staff(top)
        drawing.number(drawing.system(staff)[0], staff, number)
    assert [b["number"] for b in read(drawing)[0]["bars"]] == [17, 18, 19, 20]


def test_frets_on_the_first_line_of_a_tab_are_no_numbers_of_bars():
    drawing = Drawing()
    for top, fret in ((100, 7), (300, 9)):
        tab = drawing.staff(top, "tab", 6)
        places = drawing.system(tab)
        for x, number in zip(places, (fret, fret + 1), strict=False):
            drawing.write(str(number), x + 5 * SPACE, tab[0] + 0.49 * SPACE)
    assert [b["number"] for b in read(drawing)[0]["bars"]] == [1, 2, 3, 4]


def test_a_rest_of_several_bars_is_as_many_bars():
    drawing = Drawing()
    staff = drawing.staff(200)
    places = drawing.system(staff)
    drawing.page.symbols.pop()  # the head in the second bar
    x0, x1 = places[1] + 8 * SPACE, places[1] + 24 * SPACE
    y0, y1 = staff[2] - 0.4 * SPACE, staff[2] + 0.4 * SPACE
    drawing.page.blocks.append(Block(((x0, y0), (x1, y0), (x1, y1), (x0, y1))))
    drawing.sign("timeSig3", (x0 + x1) / 2 - 0.6 * SPACE, staff[0] - 2 * SPACE, 1.2, 2)
    bars = read(drawing)[0]["bars"]
    assert [b["number"] for b in bars] == [1, 2, 3, 4]
    assert [b.get("empty") for b in bars] == [None, 3, 3, 3]


# --- what is written ---------------------------------------------------------------


def test_title_tempo_and_sections():
    drawing, staff, _, places = one_guitar()
    drawing.write("Invented", 230, 60, size=3.5)
    drawing.write("= 96", places[0] + 3 * SPACE, staff[0] - 7 * SPACE)
    drawing.write("Chorus", places[1], staff[0] - 5 * SPACE, size=1.8, bold=True)
    found, proposal = read(drawing)
    assert found["title"] == "Invented"
    assert proposal["value"]["tempo"] == 96
    assert [b.get("section") for b in found["bars"]] == [None, "Chorus"]
    assert "tempo" not in {a["what"] for a in proposal["assumed"]}


@pytest.mark.parametrize(("text", "section"), [("A2", "A2"), ("Am7", None), ("D.C. al Fine", None)])
def test_a_chord_or_a_jump_is_no_section(text, section):
    drawing, staff, _, places = one_guitar()
    drawing.write(text, places[1], staff[0] - 5 * SPACE, size=1.8, bold=True)
    assert read(drawing)[0]["bars"][1].get("section") == section


def test_what_is_not_printed_is_reported_as_assumed():
    drawing, *_ = one_guitar()
    proposal = read(drawing)[1]
    assert proposal["value"]["tempo"] == 120
    assert {a["what"] for a in proposal["assumed"]} == {"tempo", "time", "tuning"}


# --- tunings -----------------------------------------------------------------------


def play(drawing, staff, tab, notes):
    """Heads on the staff with their numbers on the tab. A note is steps under the last line, string, fret."""
    for i, (steps, string, fret) in enumerate(notes):
        x = drawing.left + (14 + 3 * i) * SPACE
        drawing.sign("noteheadBlack", x, staff[-1] + steps * SPACE / 2)
        line = tab[-1 - string]
        drawing.write(str(fret), x + 0.2 * SPACE, line + 0.49 * SPACE)


@pytest.mark.parametrize(
    ("steps", "strings", "certain"),
    [
        (8, DROP_D, True),  # an open lowest string written as D
        (7, STANDARD, True),
    ],
)
def test_the_tuning_is_found_where_heads_and_numbers_meet(steps, strings, certain):
    drawing, staff, tab, _ = one_guitar(bars=1)
    play(drawing, staff, tab, [(steps, 0, 0)] * 4 + [(4, 1, 0)] * 4)
    proposal = read(drawing)[1]
    assert only_track(proposal)["strings"] == strings
    assert ("tuning" not in {a["what"] for a in proposal["assumed"]}) is certain


def test_the_tuning_of_a_bass_may_be_that_of_another_instrument():
    drawing = Drawing()
    upper, lower = drawing.staff(200, "tab", 6), drawing.staff(260, "tab", 4)
    for staff, name in ((upper, "Synth"), (lower, "Bass")):
        drawing.write(name, drawing.left - 60, sum(staff) / len(staff) + 2, size=1.2)
    drawing.system(upper, lower)
    drawing.write("Bass 6 Strings Tuning", drawing.left, 100)
    for i, letter in enumerate("CGDAEB"):  # in two columns
        drawing.write(f"={letter}", drawing.left + 90 * (i // 3), 112 + 12 * (i % 3))
    synth, bass = read(drawing)[1]["value"]["tracks"]
    assert synth["strings"] == [23, 28, 33, 38, 43, 48] and bass["strings"] == BASS


def test_one_head_alone_does_not_change_the_tuning():
    drawing, staff, tab, _ = one_guitar(bars=1)
    play(drawing, staff, tab, [(8, 0, 0)] + [(4, 1, 0)] * 4)
    proposal = read(drawing)[1]
    assert only_track(proposal)["strings"] == STANDARD
    assert "tuning" in {a["what"] for a in proposal["assumed"]}


def test_a_capo_over_the_tab():
    drawing, staff, *_ = one_guitar()
    drawing.write("Capo fret 3", drawing.left, staff[0] - 6 * SPACE)
    assert only_track(read(drawing)[1])["capo"] == 3


@pytest.mark.parametrize(("low", "strings"), [(2, BASS), (5, [23, *BASS])])
def test_a_bass_with_a_staff_only_gets_the_strings_it_needs(low, strings):
    """An open E is on the first short line under the staff, two steps down, and a B three steps lower."""
    drawing = Drawing()
    staff = drawing.staff(200, "F")
    drawing.system(staff, bars=1)
    for i in range(3):
        drawing.sign("noteheadBlack", drawing.left + (16 + 4 * i) * SPACE, staff[-1] + low * SPACE / 2)
    assert only_track(read(drawing)[1])["strings"] == strings


@pytest.mark.parametrize(("name", "kind", "certain"), [("fl.bs.", "bass", True), ("acc.", "organ", False)])
def test_a_name_that_can_mean_two_instruments_is_reported(name, kind, certain):
    drawing = Drawing()
    band(drawing, 100, [(name, "G", 5), ("drm.", "drums", 5)])
    proposal = read(drawing)[1]
    assert proposal["value"]["tracks"][0]["kind"] == kind
    assert ("kind" not in {a["what"] for a in proposal["assumed"]}) is certain


# --- the invented sheets of both engravers -------------------------------------------


@pytest.mark.skipif(not DRAWN, reason="the invented sheets are not drawn here")
@pytest.mark.parametrize("path", DRAWN, ids=lambda p: p.stem)
def test_an_invented_sheet_has_the_bars_and_tracks_of_its_piece(path):
    sheet = json.loads(path.with_suffix(".json").read_text())
    piece = json.loads((SHEETS / f"{sheet['piece']}.json").read_text())
    found, proposal = find(list(read_pdf(path)))
    tracks = proposal["value"]["tracks"]
    assert check(proposal["value"], proposal) is None
    assert [t["kind"] for t in tracks] == [t["kind"] for t in piece["tracks"]]
    assert [t["strings"] for t in tracks if t["strings"]] == [
        t["strings"] for t in piece["tracks"] if t["strings"]
    ]
    assert [b["number"] for b in found["bars"]] == [b["bar"] + 1 for b in sheet["bars"]]
    assert [b["time"] for b in found["bars"]] == piece["times"][: len(sheet["bars"])]
    assert proposal["value"]["tempo"] == piece["tempos"][0]
    assert found["title"] == piece["title"]
    marks = {m["bar"]: m for m in piece["marks"]}
    for i, bar in enumerate(found["bars"]):
        for what in ("repeat_start", "repeat_end", "endings", "section"):
            assert bar.get(what) == (marks.get(i, {}).get(what) or None)


def tabs(*lines):
    """A page of tabs only, one row under the other, with so many lines each."""
    drawing = Drawing()
    for i, count in enumerate(lines):
        drawing.system(drawing.staff(150 + 110 * i, "tab", count))
    return drawing


@pytest.mark.parametrize("odd", [0, 1, 2])
def test_a_row_that_misses_a_line_does_not_change_the_strings(odd):
    """In a picture a line may be too pale to be found."""
    lines = [6, 6, 6]
    lines[odd] = 5
    found, proposal = read(tabs(*lines))
    assert only_track(proposal)["strings"] == STANDARD
    assert [system["unsure"] for system in found["systems"]] == [i == odd for i in range(3)]
