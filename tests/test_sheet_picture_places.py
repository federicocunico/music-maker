"""Signs in places where the invented sheets never put them, drawn on a page of their own.

Each of these was found on a real sheet: a number that the lines of a staff cut, a capital cross, a tempo
written like a word, and short lines that the end of a tie touches.
"""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from music_maker.sheet.page import Page
from music_maker.sheet.picture import PictureReader, Refused, read_picture
from music_maker.sheet.picture.outlines import Shapes
from music_maker.sheet.picture.pixels import Seen

SPACE, GAP = 14, 20  # pixels from line to line of the staff and of the tab
STAFF, TAB = 400, 560  # their highest lines
LEFT, RIGHT = 200, 1450
TEXT = "Foxit Sans"


class Paper:
    """An A4 page at 200 dots per inch with a staff over a tab, both with their clefs."""

    def __init__(self):
        self.dark = np.zeros((2339, 1654), np.float32)
        self.signs = Shapes("Bravura", SPACE)
        for i in range(5):
            self.level(LEFT, RIGHT, STAFF + i * SPACE)
        for i in range(6):
            self.level(LEFT, RIGHT, TAB + i * GAP)
        for x in (LEFT, RIGHT - 2):
            self.dark[STAFF : TAB + 5 * GAP + 2, x : x + 2] = 1
        self.sign("gClef", LEFT + 15, STAFF + 3 * SPACE + 1)

    def level(self, x0, x1, y):
        self.dark[y : y + 2, x0:x1] = 1

    def sign(self, name, x, y, size=1.0, shapes=None):
        sign, left, top = (shapes or self.signs).at(name, x, y, size)
        high, wide = sign.ink.shape
        there = self.dark[top : top + high, left : left + wide]
        np.maximum(there, sign.ink, out=there)

    def text(self, letters, x, foot, size, font=TEXT):
        shapes = Shapes(font, size)
        for letter in letters:
            self.sign(letter, x, foot, shapes=shapes)
            x += (shapes.boxes[letter][2] + 0.08) * size

    def fret(self, letter, x, string):
        """A figure in the middle of a line, which is left out behind it."""
        y = TAB + string * GAP + 1
        self.dark[y - 1 : y + 1, x - 3 : x + 14] = 0
        self.text(letter, x, y + 7, 20)

    def tie(self, x0, x1, y, deep):
        """A crescent that hangs from here, and gets thin at its ends."""
        for x in range(x0, x1):
            t = (x + 0.5 - x0) / (x1 - x0)
            bulge = 4 * t * (1 - t)
            self.stroke([(x, y + deep * bulge), (x + 0.4, y + deep * bulge)], 0.4 + 2 * bulge)

    def stroke(self, points, thick):
        """A line through these points."""
        for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
            for t in np.linspace(0, 1, 2 * int(abs(x1 - x0) + abs(y1 - y0)) + 2):
                x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                rows = np.arange(int(y - thick), int(y + thick) + 2)
                cover = np.clip(thick / 2 + 0.5 - np.abs(rows + 0.5 - y), 0, 1)
                self.dark[rows, int(x)] = np.maximum(self.dark[rows, int(x)], cover)

    def note(self, x, y, foot):
        """A head with its stem up from it."""
        self.sign("noteheadBlack", x, y)
        right = int(x + 1.18 * SPACE)
        self.dark[int(foot) : int(y), right - 2 : right] = 1

    def read(self) -> Page:
        return read_picture((255 * (1 - self.dark)).astype(np.uint8), 1, (595.0, 842.0))


def names(page):
    return [q.name for q in page.symbols]


@pytest.mark.parametrize("rises", [0, 6])
def test_the_number_of_a_tuplet_is_found_where_the_lines_of_the_staff_cut_it(rises):
    paper = Paper()
    y, x = STAFF + 3 * SPACE + 5, 500
    paper.stroke([(x, y), (x + 60, y - rises * 60 / 150)], 2)
    paper.stroke([(x + 90, y - rises * 90 / 150), (x + 150, y - rises)], 2)
    paper.sign("timeSig3", x + 63, y - rises / 2 + 2)
    page = paper.read()
    found = [q for q in page.symbols if q.name in ("timeSig3", "tuplet3")]
    assert len(found) == 1 and "augmentationDot" not in names(page)
    assert found[0].x0 * 200 / 72 == pytest.approx(x + 63, abs=3)


def test_a_capital_cross_on_a_tab_leaves_nothing_behind():
    paper = Paper()
    for x in range(300, 1300, 200):
        for string, letter in enumerate("33X0"):
            paper.fret(letter, x, string + 1)
    page = paper.read()
    assert sorted(q.text.lower() for q in page.letters) == sorted("33x0" * 5)
    # What was left of it had looked like a slide.
    assert not page.slanted and not page.unknown


@pytest.mark.parametrize("name", ["noteQuarterUp", "noteHalfUp"])
def test_a_tempo_that_is_written_like_a_word_before_an_indented_staff(name):
    paper = Paper()
    x, foot = LEFT - 50, STAFF - 70
    paper.sign(name, x, foot - 4, 0.53)
    for y in (foot - 11, foot - 6):
        paper.dark[y : y + 2, x + 30 : x + 44] = 1
    paper.text("136", x + 56, foot, 26)
    page = paper.read()
    assert name in names(page)
    assert "".join(q.text for q in sorted(page.letters, key=lambda q: q.x0)) == "=136"


def test_short_lines_that_the_end_of_a_tie_touches_are_no_part_of_it():
    paper = Paper()
    under = [STAFF + (5 + i) * SPACE for i in range(2)]
    for x in (500, 640):
        for y in under:
            paper.dark[y, x - 5 : x + 22] = 1
        paper.note(x, under[1] + 1 + SPACE / 2, STAFF)
        paper.note(x, under[0] + 1 - SPACE / 2, STAFF)
    for y in under:
        # It ends over the next short line, and goes through its height right before it.
        paper.tie(520, 640, y - 4, 8)
    page = paper.read()
    dots = 200 / 72
    for x in (500, 640):
        for y in under:
            assert any(
                abs(q.y * dots - y - 1) < 2 and q.x0 * dots < x and q.x1 * dots > x + 1.2 * SPACE
                for q in page.flats
            )
    assert len(page.curves) == 2


def test_the_quick_look_at_a_place_asks_for_the_same_share_of_points():
    ink = np.random.default_rng(1).random((120, 160)).astype(np.float32)
    ink[30:60, 40:90] = 1
    seen, shapes = Seen(ink, np.ones_like(ink)), Shapes("Bravura", 9)
    x, y = (v.ravel().astype(float) for v in np.meshgrid(np.arange(-3, 163), np.arange(-3, 123)))
    for name in ("noteheadBlack", "accidentalSharp", "restQuarter"):
        inside, outside, thin = shapes.points(name)
        expected = np.ones(len(x), bool)
        for points, picture, least in (
            (inside, seen.near_dark if thin else seen.dark, 0.9),
            (outside, seen.pale, 0.6),
        ):
            row = np.clip(points[0] + y.astype(int)[:, None], 0, 119)
            column = np.clip(points[1] + x.astype(int)[:, None], 0, 159)
            expected &= picture[row, column].mean(1) >= least
        assert expected.any() and (shapes.may_be(seen, name, x, y) == expected).all()


def crossed(paper, places, drums):
    """Small crosses on the first line over the staff, which some programs draw for a dead note."""
    clef = ("unpitchedPercussionClef1", 2) if drums else ("gClef", 3)
    paper.dark[STAFF - 30 : STAFF + 110, LEFT + 10 : LEFT + 60] = 0
    for i in range(5):
        paper.level(LEFT, RIGHT, STAFF + i * SPACE)
    paper.sign(clef[0], LEFT + 15, STAFF + clef[1] * SPACE + 1)
    for x in places:
        paper.level(x - 6, x + 20, STAFF - SPACE)
        paper.sign("accidentalDoubleSharp", x, STAFF - SPACE + 1)
        if not drums:
            paper.dark[STAFF - 5 * SPACE : STAFF - SPACE - 5, x + 16 : x + 18] = 1
    return paper


@pytest.mark.parametrize("drums", [False, True])
def test_a_small_cross_is_a_note_at_a_stem_and_on_a_staff_of_drums(drums):
    page = crossed(Paper(), range(400, 1300, 150), drums).read()
    assert names(page).count("noteheadXBlack") == 6 and "accidentalDoubleSharp" not in names(page)


def test_a_double_sharp_before_a_head_with_its_stem_down_is_no_note():
    paper = Paper()
    for x in range(400, 1300, 150):
        paper.sign("accidentalDoubleSharp", x, STAFF + 2 * SPACE + 1)
        paper.sign("noteheadBlack", x + 20, STAFF + 2 * SPACE + 1)
        paper.dark[STAFF + 2 * SPACE : STAFF + 6 * SPACE, x + 20 : x + 22] = 1
    page = paper.read()
    assert names(page).count("accidentalDoubleSharp") == 6 and "noteheadXBlack" not in names(page)


def test_a_figure_that_its_line_cuts_in_two_is_read_once():
    paper = Paper()
    for x in range(300, 1300, 200):
        for string, letter in enumerate("2580"):
            paper.fret(letter, x, string + 1)
    assert sorted(q.text for q in paper.read().letters) == sorted("2580" * 5)


def test_a_number_in_brackets_that_touches_a_stem_keeps_both():
    paper = Paper()
    for x in range(300, 1300, 200):
        y = TAB + 2 * GAP + 1
        paper.dark[y - 1 : y + 1, x - 10 : x + 24] = 0
        paper.text("(5)", x - 7, y + 7, 20)
        paper.dark[y + 7 : y + 80, x + 16 : x + 18] = 1
    letters = sorted(paper.read().letters, key=lambda q: q.x0)
    assert "".join(q.text for q in letters) == "(5)" * 5


def test_brackets_one_over_the_other_are_no_stem():
    paper = Paper()
    for x in range(300, 1300, 200):
        for string in (1, 2, 3):
            y = TAB + string * GAP + 1
            paper.dark[y - 1 : y + 1, x - 10 : x + 24] = 0
            paper.text("(7)", x - 7, y + 8, 22)
    page = paper.read()
    assert sorted(q.text for q in page.letters) == sorted("(7)" * 15)


def test_what_is_left_of_a_number_on_a_string_is_a_doubt():
    paper = Paper()
    for x in range(300, 1300, 200):
        paper.fret("5", x, 2)
    y = TAB + 4 * GAP + 1
    paper.dark[y - 1 : y + 1, 640:660] = 0
    # A thin ring with a slit where its line went through: no figure of any font.
    rows, columns = np.mgrid[y - 9 : y + 9, 638:662]
    away = np.hypot((rows + 0.5 - y) / 7.5, (columns + 0.5 - 650) / 7)
    ring = np.clip(1.4 - 9 * np.abs(away - 0.9), 0, 1) * (np.abs(rows + 0.5 - y) > 1)
    paper.dark[y - 9 : y + 9, 638:662] = ring
    page = paper.read()
    assert [q.text for q in page.letters] == ["5"] * 5
    assert page.unknown


def test_a_dot_after_a_small_note_of_a_tempo_counts():
    paper = Paper()
    x, foot = LEFT + 20, STAFF - 70
    paper.sign("noteQuarterUp", x, foot - 3, 0.47)
    paper.sign("augmentationDot", x + 10, foot - 3, 0.47)
    for y in (foot - 9, foot - 5):
        paper.dark[y : y + 2, x + 22 : x + 32] = 1
    paper.text("90", x + 40, foot, 20)
    page = paper.read()
    assert {"noteQuarterUp", "augmentationDot"} <= set(names(page))


@pytest.mark.parametrize("cut", [0.5, 1.5, 2.5])
@pytest.mark.parametrize("where", ["upper", "lower"])
def test_a_staff_that_the_edge_cuts_is_said_and_not_read(where, cut):
    paper = Paper()
    second = 1100
    for i in range(5):
        paper.level(LEFT, RIGHT, second + i * SPACE)
    off = int(cut * SPACE)
    place = slice(STAFF + off, None) if where == "upper" else slice(0, second + 4 * SPACE - off)
    page = read_picture((255 * (1 - paper.dark[place])).astype(np.uint8), 1, (595.0, 842.0 * 0.6))
    assert f"A staff is cut off at the {where} edge of this picture, so its music is missing." in page.unsure


@pytest.mark.parametrize("edge", ["left", "right", "upper", "lower"])
def test_a_staff_may_reach_to_the_edge_of_its_picture(edge):
    paper = Paper()
    for x in range(400, 1300, 150):
        paper.note(x, STAFF + 2 * SPACE + 1, STAFF - SPACE)
    rows, columns = slice(0, None), slice(0, None)
    if edge == "left":
        columns = slice(LEFT, None)
    elif edge == "right":
        columns = slice(0, RIGHT)
    elif edge == "upper":
        rows = slice(STAFF - 1, None)
        paper.dark[:, LEFT + 10 : LEFT + 60] = 0  # what is left of the clef would be a head or two
    else:
        rows = slice(0, TAB + 5 * GAP + 2)
    dark = paper.dark[rows, columns]
    page = read_picture((255 * (1 - dark)).astype(np.uint8), 1, (dark.shape[1] * 0.36, dark.shape[0] * 0.36))
    assert names(page).count("noteheadBlack") == 6 and not page.unsure
    assert min(f.x0 for f in page.flats) == pytest.approx(0 if edge == "left" else LEFT * 0.36, abs=1)


def test_a_page_of_figures_does_not_choose_the_font_of_the_next_one():
    """The first page is a tab without any sign, and the second one tells."""
    bare, signs = Paper(), Paper()
    bare.dark[STAFF - 60 : TAB - 10] = 0
    for x in range(300, 1300, 200):
        bare.fret("5", x, 2)
        signs.sign("restQuarter", x, STAFF + 2 * SPACE + 1)
        signs.sign("timeSig3", x + 60, STAFF + SPACE + 1)
    reader = PictureReader()
    for number, paper in enumerate((bare, signs), 1):
        page = reader.read((255 * (1 - paper.dark)).astype(np.uint8), number, (595.0, 842.0))
        assert bool(reader.look) == (number == 2)
    assert names(page).count("restQuarter") == 5


def test_a_pale_print_is_refused():
    paper = Paper()
    with pytest.raises(Refused, match="too pale"):
        read_picture((255 - 50 * paper.dark).astype(np.uint8), 1, (595.0, 842.0))


# Heads and rests that something hides


def test_short_lines_under_heads_that_touch_each_other_are_found_by_their_ends():
    paper = Paper()
    x, foot = 600, STAFF + 4 * SPACE + 1
    for step in (1, 2, 3):  # heads on all three lines and in the spaces between them, one over the other
        paper.level(x - 5, x + 23, foot - 1 + step * SPACE)
    for half in range(1, 7):
        paper.sign("noteheadBlack", x, foot + half * SPACE / 2)
    page = paper.read()
    scale = 72 / 200
    lines = {
        round((flat.y / scale - foot) / SPACE)
        for flat in page.flats
        if flat.x0 / scale < x + 8 < flat.x1 / scale and flat.x1 - flat.x0 < 30
    }
    assert lines >= {1, 2, 3}


def drums(paper):
    """The same page with the clef of drums."""
    paper.dark[STAFF - 40 : STAFF + 5 * SPACE + 30, LEFT + 4 : LEFT + 90] = 0
    for i in range(5):
        paper.level(LEFT, RIGHT, STAFF + i * SPACE)
    paper.sign("unpitchedPercussionClef1", LEFT + 15, STAFF + 2 * SPACE + 1)
    return paper


def under(paper, name, x, y, down=60):
    """A head with its stem down from its left side."""
    paper.sign(name, x, y)
    x0, _, x1, _ = paper.signs.boxes[name]
    if "Slashed" in name:  # the bar goes on beyond the head, which has the stem
        x += round(((x0 + x1) / 2 - 0.59) * SPACE)
    paper.dark[int(y) : int(y) + down, x : x + 2] = 1


@pytest.mark.parametrize(
    "name",
    [
        *("noteheadBlack", "noteheadXBlack", "noteheadDiamondBlack", "noteheadCircleX"),
        *("noteheadSlashedBlack2", "noteheadCircleSlash"),
    ],
)
def test_each_head_of_drums_is_told_from_those_like_it(name):
    paper = drums(Paper())
    for i in range(6):
        under(paper, name, 400 + 100 * i, STAFF + 1 + i % 3 * SPACE / 2)
    assert [n for n in names(paper.read()) if n.startswith("notehead")] == [name] * 6


@pytest.mark.parametrize("name", ["rest8th", "rest16th"])
def test_a_rest_keeps_its_hooks_where_a_head_hides_its_foot(name):
    paper = drums(Paper())
    for x in (500, 700, 900):
        paper.sign(name, x, STAFF + 2 * SPACE + 1)
        under(paper, "noteheadBlack", x - 1, STAFF + 3.5 * SPACE + 1)
    assert [n for n in names(paper.read()) if n.startswith("rest")] == [name] * 3


@pytest.mark.parametrize("name", ["flag8thDown", "flag16thDown"])
def test_a_flag_keeps_its_hooks_where_a_head_hides_its_end(name):
    paper = drums(Paper())
    for x in (500, 700, 900):
        under(paper, "noteheadBlack", x, STAFF + 2.5 * SPACE + 1, 44)
        paper.sign(name, x, STAFF + 2.5 * SPACE + 45)
    found = names(paper.read())
    assert [n for n in found if n.startswith("flag")] == [name] * 3
    assert found.count("noteheadBlack") == 3


def test_two_beams_are_two_where_a_line_of_the_staff_fills_the_space_between_them():
    paper = drums(Paper())
    line = STAFF + 4 * SPACE
    for x in (500, 580, 660):
        paper.sign("noteheadBlack", x, STAFF + 1.5 * SPACE + 1)
        paper.dark[STAFF + int(1.5 * SPACE) : line + 8, x : x + 2] = 1
    paper.dark[line - 7 : line, 500:662] = 1
    paper.dark[line + 2 : line + 9, 500:662] = 1
    page = paper.read()
    assert len({round(block.points[0][1]) for block in page.blocks}) == 2
    assert names(page).count("noteheadBlack") == 3


def test_a_nearly_empty_page_is_not_said_to_be_blurred():
    assert not any("blurred" in text for text in Paper().read().unsure)


def test_the_name_of_a_piano_between_two_staves_that_are_far_apart_is_read():
    """It stands in the middle of the two, more than a staff away from both."""
    paper = Paper()
    paper.dark[TAB - 10 : TAB + 5 * GAP + 10] = 0
    paper.dark[STAFF + 4 * SPACE + 2 : TAB] = 0
    lower = STAFF + 17 * SPACE
    for i in range(5):
        paper.level(LEFT, RIGHT, lower + i * SPACE)
    paper.dark[STAFF : lower + 4 * SPACE + 2, LEFT : LEFT + 2] = 1
    paper.sign("fClef", LEFT + 15, lower + SPACE + 1)
    word = Image.new("L", (200, 60))
    ImageDraw.Draw(word).text((10, 10), "Piano", 255, ImageFont.load_default(26))
    name = np.rot90(np.asarray(word.crop(word.getbbox())) / 255)
    top = STAFF + 10 * SPACE - name.shape[0] // 2
    paper.dark[top : top + name.shape[0], LEFT - 60 : LEFT - 60 + name.shape[1]] = name
    letters = sorted(paper.read().letters, key=lambda q: -q.y0)
    assert "".join(q.text for q in letters) == "Piano"


def test_a_font_that_lacks_a_head_of_drums_is_no_obstacle():
    for name in ("Bravura", "Leland", "Leipzig", "Gootville", "Petaluma"):
        paper = Paper()
        paper.signs = Shapes(name, SPACE)
        drums(paper)
        for i in range(6):
            under(paper, "noteheadBlack", 400 + 100 * i, STAFF + 1 + i % 3 * SPACE / 2)
        assert names(paper.read()).count("noteheadBlack") == 6, name


def test_a_small_clef_where_it_changes_is_read():
    paper = Paper()
    for x in (500, 900):
        paper.sign("gClef", x, STAFF + 3 * SPACE + 1, 0.8)
    assert names(paper.read()).count("gClef") == 3
