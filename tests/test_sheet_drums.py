"""Reading the staff of the drums, on pages made here and on the invented sheets of ``tests/sheets``."""

import pytest

from fake_music import DRAWN, Paper, content, in_one_form, known, lengths, read
from music_maker.sheet.drums import SOUNDS
from music_maker.sheet.tidy import tidy
from music_maker.sheet.written import State, read_row

CLEF = "unpitchedPercussionClef1"
QUARTERS = [120, 220, 320, 420]
SHEETS = [p for p in DRAWN if content(p)["piece"].startswith("drums")]


def drums(bar):
    return [[sorted(n["drum"] for n in b["notes"]) for b in voice] for voice in bar.voices]


@pytest.mark.parametrize("path", SHEETS, ids=lambda p: p.stem)
def test_every_drum_of_the_invented_sheets_is_found(path):
    crosses_alike = content(path)["engraver"] == "Verovio"
    ((_, bars),) = read(path).values()
    (staff,) = known(path)
    for index, (have, want) in enumerate(zip(bars, staff["bars"], strict=True)):
        one, other = in_one_form(have.voices, 0, crosses_alike), in_one_form(want, 0, crosses_alike)
        assert one == other, f"bar {index}"
        assert not have.doubts


def test_no_drum_is_there_twice():
    assert len({drum for drum, _ in SOUNDS.values()}) == len(SOUNDS)


def test_a_groove_in_two_voices():
    paper = Paper()
    lines = paper.staff(100, CLEF)
    for i in range(8):
        x = 120 + 50 * i
        if i in (2, 6):
            paper.head(lines, 5, x)
        y = paper.head(lines, 9, x, "noteheadXBlack")
        paper.stem(x, paper.at(lines, 5) if i in (2, 6) else y, y - 21)
        paper.sign("flag8thUp", x + 6, y - 13, 1.0, 3)
    for x in (120, 320):
        paper.note(lines, 1, x, up=False, name="noteheadBlack")
        paper.rest(lines, x + 100, place=-2)
    (bar,) = read_row(paper.row(lines, kind="drums"), State())
    assert drums(bar)[0] == [[42], [42], [38, 42], [42]] * 2
    assert drums(bar)[1] == [[36], [], [36], []]
    assert lengths(bar)[1] == [(i, 4, 0) for i in range(4)]
    assert not bar.doubts


def test_a_kick_without_the_rests_of_its_voice_starts_with_the_hands():
    paper = Paper()
    lines = paper.staff(100, CLEF)
    for x in QUARTERS:
        paper.note(lines, 9, x, name="noteheadXBlack")
    for x in (220, 420):
        paper.note(lines, 1, x, up=False)
    (bar,) = read_row(paper.row(lines, kind="drums"), State())
    assert lengths(bar)[1] == [(1, 4, 0), (3, 4, 0)]
    assert not bar.doubts


@pytest.mark.parametrize("x, start, doubts", [(270, 1.5, []), (225, 1, ["length"])])
def test_a_note_after_a_silence_is_doubtful_where_two_starts_fit(x, start, doubts):
    paper = Paper()
    lines = paper.staff(100, CLEF)
    for at in (120, 320):
        paper.note(lines, 5, at, name="noteheadHalf")
        paper.note(lines, 1, at, up=False)
    paper.note(lines, 1, x, up=False, flags=1)
    (bar,) = read_row(paper.row(lines, kind="drums"), State())
    assert lengths(bar)[1][1] == (start, 8, 0)
    assert [d["reason"] for d in bar.doubts] == doubts


def test_voices_side_by_side_on_one_place_start_together():
    paper = Paper()
    lines = paper.staff(100, CLEF)
    for x in (120, 220, 320, 420):
        paper.note(lines, 5, x, up=False)
        paper.note(lines, 5, x + 1.3 * paper.space, name="noteheadXBlack")
    (bar,) = read_row(paper.row(lines, kind="drums"), State())
    assert lengths(bar) == [[(i, 4, 0) for i in range(4)]] * 2
    assert not bar.doubts


def test_a_dot_over_the_head_of_the_other_voice_is_no_lengthening():
    paper = Paper()
    lines = paper.staff(100, CLEF)
    for x in (120, 220, 320, 420):
        paper.note(lines, 5, x)
        paper.note(lines, 1, x, up=False)
        paper.sign("augmentationDot", x, paper.at(lines, 3), 0.4, 0.4)
    (bar,) = read_row(paper.row(lines, kind="drums"), State())
    assert lengths(bar) == [[(i, 4, 0) for i in range(4)]] * 2


def test_a_cross_is_a_quarter_or_a_half_as_the_bar_needs():
    paper = Paper()
    lines = paper.staff(100, CLEF)
    for x in (120, 200, 280):
        paper.note(lines, 9, x, name="noteheadXBlack")
    (bar,) = read_row(paper.row(lines, kind="drums"), State())
    assert lengths(bar) == [[(0, 4, 0), (1, 4, 0), (2, 2, 0)]]
    assert not bar.doubts


def test_a_head_that_stands_for_no_drum_is_reported():
    paper = Paper()
    lines = paper.staff(100, CLEF)
    for x, name in zip(QUARTERS, ["noteheadBlack"] * 3 + ["noteheadSquareBlack"], strict=True):
        paper.note(lines, 5, x, name=name)
    (bar,) = read_row(paper.row(lines, kind="drums"), State())
    assert bar.voices[0][3]["notes"] == [{"tie": False, "place": 5, "shape": "square"}]
    doubts = tidy([bar.voices[0]], [(4, 4)], True)
    assert [(d["reason"], d["start"]) for d in doubts] == [("drum", 36)]
