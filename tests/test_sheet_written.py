"""Reading the notes of a staff, on pages made here and on the invented sheets of ``tests/sheets``."""

import pytest

from fake_music import DRAWN, LEFT, Paper, content, in_one_form, known, lengths, pitches, read, written_higher
from music_maker.sheet.joining import Joining
from music_maker.sheet.page import Curve, Slanted, Upright
from music_maker.sheet.written import State, read_row

STAVES = [p for p in DRAWN if content(p)["layout"] not in ("tab", "stems")]
# The notes that these show are those that sound at the end of a bend, a dive or a harmonic.
SOUNDS_OTHERWISE = ("bend", "harmonic")
QUARTERS = [120, 220, 320, 420]


def moved(voices):
    beats = [beat for voice in voices for beat in voice]
    return any("bar" in b or any(s in n for s in SOUNDS_OTHERWISE for n in b["notes"]) for b in beats)


# --- the invented sheets --------------------------------------------------------------


@pytest.mark.parametrize("path", STAVES, ids=lambda p: p.stem)
def test_every_bar_of_the_invented_sheets_is_read_as_it_was_written(path):
    crosses_alike = content(path)["engraver"] == "Verovio"
    for (state, bars), staff in zip(read(path).values(), known(path), strict=True):
        higher = written_higher(state, staff["kind"])
        before = False
        for index, (have, want) in enumerate(zip(bars, staff["bars"], strict=True)):
            if have is None:
                assert not any(beat["notes"] for voice in want for beat in voice), f"bar {index} is hidden"
                continue
            one, other = in_one_form(have.voices, 0, crosses_alike), in_one_form(want, higher, crosses_alike)
            now = moved(want)
            if now or before:  # only the lengths, and how many notes there are
                one, other = ([(*b[:-1], len(b[-1])) for b in beats] for beats in (one, other))
            before = now
            silent = not any(beat["notes"] for voice in [*have.voices, *want] for beat in voice)
            assert silent or one == other, f"bar {index} of a {staff['kind']}"


def test_the_invented_sheets_have_hardly_a_doubt():
    doubts = [
        d for path in STAVES for _, bars in read(path).values() for bar in bars if bar for d in bar.doubts
    ]
    assert not doubts


def test_reading_twice_gives_the_same():
    path = next(p for p in STAVES if p.stem == "piano-voices-and-clefs-staff")
    first, second = read(path), read(path)
    assert [bars for _, bars in first.values()] == [bars for _, bars in second.values()]


# --- pitches ----------------------------------------------------------------------------


def test_an_accidental_holds_to_the_end_of_its_bar():
    paper = Paper()
    lines = paper.staff(100)
    for x in (120, 200, 330, 430):
        paper.note(lines, 1, x, name="noteheadBlack")
    paper.sign("accidentalSharp", 111, paper.at(lines, 1), 0.8, 2.5)
    row = paper.row(lines, [(100, 280), (280, 540)], time=(2, 4))
    first, second = read_row(row, State())
    assert pitches(first) == [[[66], [66]]]
    assert pitches(second) == [[[65], [65]]]


def test_a_tie_takes_its_accidental_over_the_line_and_into_the_next_system():
    paper = Paper()
    upper, lower = paper.staff(100), paper.staff(300)
    paper.note(upper, 1, 120, name="noteheadHalf")
    paper.note(upper, 1, 400, name="noteheadHalf")
    paper.sign("accidentalSharp", 391, paper.at(upper, 1), 0.8, 2.5)
    paper.tie(404, 536, paper.at(upper, 1) + 4, over=False)
    paper.tie(100, 116, paper.at(lower, 1) + 4, over=False)
    paper.note(lower, 1, 120, name="noteheadHalf")
    paper.note(lower, 1, 400, name="noteheadHalf")
    state = State()
    read_row(paper.row(upper), state)
    (bar,) = read_row(paper.row(lower, first=1), state)
    assert pitches(bar) == [[[66], [65]]]
    assert [b["notes"][0]["tie"] for b in bar.voices[0]] == [True, False]


def test_a_clef_goes_on_where_the_next_system_prints_none():
    paper = Paper()
    upper, lower = paper.staff(100, "fClef"), paper.staff(300, "fClef")
    paper.page.symbols.pop()
    for lines in (upper, lower):
        for x in QUARTERS:
            paper.note(lines, 4, x, up=False)
    state = State()
    bars = [*read_row(paper.row(upper), state), *read_row(paper.row(lower, first=1), state)]
    assert [pitches(bar) for bar in bars] == [[[[50]] * 4]] * 2


# --- octave lines -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "over", "octaves"), [("8va", True, 1), ("8vb", False, -1), ("15ma", True, 2)]
)
def test_an_octave_line_moves_the_notes_under_it(text, over, octaves):
    paper = Paper()
    lines = paper.staff(200)
    for x in QUARTERS:
        paper.note(lines, 4, x, up=not over)
    y = lines[0] - 18 if over else lines[-1] + 24
    end = paper.write(text, 214, y)
    paper.dashes(end + 3, 326, y - 3, hook=1 if over else -1)
    (bar,) = read_row(paper.row(lines), State())
    assert pitches(bar) == [[[71], [71 + 12 * octaves], [71 + 12 * octaves], [71]]]
    assert not bar.doubts


def test_an_octave_line_goes_on_in_the_next_system():
    paper = Paper()
    upper, lower = paper.staff(200), paper.staff(400)
    for lines in (upper, lower):
        for x in QUARTERS:
            paper.note(lines, 4, x, up=False)
    end = paper.write("8va", 314, upper[0] - 18)
    paper.dashes(end + 3, 538, upper[0] - 21)
    paper.dashes(LEFT + 20, 226, lower[0] - 21, hook=1)
    state = State()
    (first,) = read_row(paper.row(upper), state)
    (second,) = read_row(paper.row(lower, first=1), state)
    assert pitches(first) == [[[71], [71], [83], [83]]]
    assert pitches(second) == [[[83], [83], [71], [71]]]
    assert state.pitches.line is None


def test_an_octave_sign_without_a_line_is_doubtful():
    paper = Paper()
    lines = paper.staff(200)
    for x in QUARTERS:
        paper.note(lines, 4, x, up=False)
    paper.sign("ottavaAlta", 320, lines[0] - 18, 2, 1.5)
    (bar,) = read_row(paper.row(lines), State())
    assert pitches(bar) == [[[71], [71], [83], [83]]]
    assert [d["reason"] for d in bar.doubts] == ["sign"]


# --- lengths and voices ---------------------------------------------------------------------


def test_a_bar_that_does_not_add_up_is_doubtful():
    paper = Paper()
    lines = paper.staff(100)
    for x in QUARTERS[:3]:
        paper.note(lines, 4, x)
    (bar,) = read_row(paper.row(lines), State())
    assert [d["reason"] for d in bar.doubts] == ["length"]
    assert "3 quarters instead of 4 quarters" in bar.doubts[0]["text"]


def test_a_rest_printed_once_counts_for_both_voices():
    paper = Paper()
    lines = paper.staff(100)
    for x in (120, 220, 420):
        paper.note(lines, 6, x)
        paper.note(lines, 1, x, up=False)
    paper.rest(lines, 320)
    (bar,) = read_row(paper.row(lines), State())
    assert lengths(bar) == [[(i, 4, 0) for i in range(4)]] * 2
    assert not bar.doubts


def test_voices_may_cross():
    paper = Paper()
    lines = paper.staff(100)
    for x in QUARTERS:
        paper.note(lines, 1, x)  # the first voice is the lower one here
        paper.note(lines, 5, x + 8, up=False)
    (bar,) = read_row(paper.row(lines), State())
    assert pitches(bar) == [[[65]] * 4, [[72]] * 4]


def test_a_voice_may_start_in_the_middle_of_the_bar():
    paper = Paper()
    lines = paper.staff(100)
    for x in QUARTERS:
        paper.note(lines, 6, x)
    paper.note(lines, 1, 320, up=False, name="noteheadHalf")
    (bar,) = read_row(paper.row(lines), State())
    assert lengths(bar) == [[(i, 4, 0) for i in range(4)], [(2, 2, 0)]]
    assert not bar.doubts  # a note of the other voice tells when it starts


def test_a_head_without_a_stem_is_doubtful():
    paper = Paper()
    lines = paper.staff(100)
    for x in QUARTERS[:3]:
        paper.note(lines, 4, x)
    paper.head(lines, 4, 420)
    (bar,) = read_row(paper.row(lines), State())
    assert lengths(bar) == [[(i, 4, 0) for i in range(4)]]
    assert [(d["reason"], d["start"]) for d in bar.doubts] == [("sign", 36)]


def test_the_signs_of_a_rest_of_many_bars_belong_to_no_other_bar():
    paper = Paper()
    lines = paper.staff(100)
    for x in (120, 170, 220, 270):
        paper.note(lines, 4, x)
    for x in (400, 410, 420):
        paper.rest(lines, x, value=1)
    (bar,) = read_row(paper.row(lines, [(100, 300)]), State())  # the bars that are only counted are left out
    assert lengths(bar) == [[(i, 4, 0) for i in range(4)]]
    assert not bar.doubts


# --- the two staves of a piano ----------------------------------------------------------------


def test_a_chord_for_both_hands_has_each_note_on_its_own_staff():
    paper = Paper()
    upper, lower = paper.staff(200), paper.staff(260, "fClef")
    for x in QUARTERS:
        high, low = paper.head(upper, 2, x), paper.head(lower, 6, x)
        paper.stem(x, low, high - 21)
    rows = paper.row(upper), paper.row(lower, name="s2")
    bars = [read_row(row, State())[0] for row in rows]
    assert [pitches(bar) for bar in bars] == [[[[67]] * 4], [[[53]] * 4]]
    assert [lengths(bar) for bar in bars] == [[[(i, 4, 0) for i in range(4)]]] * 2


def test_a_run_on_one_beam_goes_from_one_staff_to_the_other():
    paper = Paper()
    upper, lower = paper.staff(200), paper.staff(270, "fClef")
    beam = 247
    run = [120, 170, 220, 270]
    for x in run[:2]:
        paper.stem(x, paper.head(lower, 4, x), beam)
    for x in run[2:]:
        paper.stem(x, paper.head(upper, 4, x), beam)
    paper.beam(run[0] + 3, run[-1] - 3, beam)
    for lines in (upper, lower):
        paper.rest(lines, 380, value=2)
    rows = paper.row(upper), paper.row(lower, name="s2")
    high, low = (read_row(row, State())[0] for row in rows)
    assert lengths(low)[0][:2] == [(0, 8, 0), (0.5, 8, 0)]
    assert lengths(high)[0][:2] == [(1, 8, 0), (1.5, 8, 0)]
    assert pitches(low)[0][:2] == [[50], [50]]
    assert pitches(high)[0][:2] == [[71], [71]]


# --- numbers in ordinary letters -----------------------------------------------------------


def triplets(paper, lines, number, bracket=False, base=None):
    """Three eighths under one beam with a number at their middle, then three quarters."""
    for x in (120, 150, 180):
        paper.note(lines, 1, x)
    end = paper.at(lines, 1) - 3.5 * paper.space
    left, right = 120 + 0.55 * paper.space, 180 + 0.55 * paper.space
    if bracket:
        y = end - 1.2 * paper.space
        for x0, x1, hook in ((left, 146, left), (161, right, right)):
            paper.page.slanted.append(Slanted(x0, y, x1, y - 0.1, 0.6))
            paper.page.uprights.append(Upright(hook, y, y + 0.8 * paper.space, 0.6))
    else:
        paper.beam(left, right, end)
    base = base or end - 0.8 * paper.space
    paper.write(number, (left + right) / 2 - 0.35 * paper.space, base)
    for x in (240, 340, 440):
        paper.note(lines, 1, x)


def test_a_number_in_letters_over_a_beam_is_that_of_a_tuplet():
    paper = Paper()
    lines = paper.staff(100)
    triplets(paper, lines, "3")
    (bar,) = read_row(paper.row(lines), State())
    assert lengths(bar)[0] == [(0, 8, 3), (1 / 3, 8, 3), (2 / 3, 8, 3), (1, 4, 0), (2, 4, 0), (3, 4, 0)]
    assert not bar.doubts


def test_a_number_in_letters_in_a_bracket_is_that_of_a_tuplet():
    paper = Paper()
    lines = paper.staff(100)
    triplets(paper, lines, "3", bracket=True)
    (bar,) = read_row(paper.row(lines, time=(5, 4)), State())
    assert [b[2] for b in lengths(bar)[0]] == [3, 3, 3, 0, 0, 0]


def test_other_numbers_in_letters_are_not_those_of_tuplets():
    paper = Paper()
    lines = paper.staff(100)
    triplets(paper, lines, "3")
    for x, finger in ((240, "1"), (340, "2"), (440, "4")):  # the fingers, in the same style
        paper.write(finger, x, lines[0] - 2 * paper.space)
    (bar,) = read_row(paper.row(lines), State())
    assert not any(tuplet for _, _, tuplet in lengths(bar)[0])


def test_the_numbers_of_the_bars_are_not_those_of_tuplets():
    paper = Paper()
    for top, number in ((100, "5"), (300, "7"), (500, "9")):
        lines = paper.staff(top)
        for x in range(120, 120 + 30 * int(number), 30):  # as many notes as the number says
            paper.note(lines, 1, x)
        right = 120 + 30 * (int(number) - 1) + 0.55 * paper.space
        end = paper.at(lines, 1) - 3.5 * paper.space
        paper.beam(120 + 0.55 * paper.space, right, end)
        paper.write(number, (120 + right) / 2 - 0.2 * paper.space, end - 0.8 * paper.space)
    (bar,) = read_row(paper.row(lines), State())
    assert not any(tuplet for _, _, tuplet in lengths(bar)[0])


# --- bends --------------------------------------------------------------------------------


def angle(paper, start, end):
    """The line of a bend: from one point up and on to another."""
    (x0, y0), (x1, y1) = start, end
    x, y = (x0 + x1) / 2, min(y0, y1) - paper.space
    paper.page.slanted += [Slanted(x0, y0, x, y, 0.6), Slanted(x, y, x1, y1, 0.6)]


def test_a_small_head_at_the_end_of_a_bend_is_no_note():
    paper = Paper()
    lines = paper.staff(100)
    for x in QUARTERS:
        paper.note(lines, 4, x)
    # It touches the line of the bar, which is no stem of it.
    small = 540 - 0.45 * paper.space
    paper.sign("noteheadBlack", small, paper.at(lines, 5), size=0.7)
    angle(paper, (420, paper.at(lines, 4) - 3), (small, paper.at(lines, 5) - 3))
    (bar,) = read_row(paper.row(lines), State())
    assert pitches(bar) == [[[71]] * 4]
    assert not bar.doubts


def test_a_bend_that_is_held_tells_where_its_string_was():
    paper = Paper()
    lines = paper.staff(100)
    for x, place in zip(QUARTERS, (4, 5, 4, 4), strict=True):
        paper.note(lines, place, x)
    angle(paper, (120, paper.at(lines, 4) - 3), (220, paper.at(lines, 5) - 3))
    (bar,) = read_row(paper.row(lines), State())
    (_, bent, after, _) = [b["notes"][0] for b in bar.voices[0]]
    assert bent == {"tie": True, "pitch": 72, "bent_from": 71}
    assert after == {"tie": False, "pitch": 71}


def test_a_small_head_before_a_note_tells_where_its_string_was():
    paper = Paper()
    lines = paper.staff(100)
    for x in QUARTERS:
        paper.note(lines, 5, x)
    paper.sign("noteheadBlack", 200, paper.at(lines, 4), size=0.7)
    angle(paper, (200, paper.at(lines, 4) - 3), (220, paper.at(lines, 5) - 3))
    (bar,) = read_row(paper.row(lines), State())
    assert [b["notes"] for b in bar.voices[0]][:2] == [
        [{"tie": False, "pitch": 72}],
        [{"tie": False, "pitch": 72, "bent_from": 71}],
    ]


# --- ties --------------------------------------------------------------------------------


def test_a_tie_goes_on_after_another_clef():
    paper = Paper()
    lines = paper.staff(100)
    for x in (120, 280):
        paper.note(lines, 1, x, name="noteheadHalf")
    paper.sign("fClef", 320, paper.at(lines, 6), 2.5, 3)
    for x in (400, 480):
        paper.note(lines, 13, x, name="noteheadHalf")  # the same F, now over the staff
    start, end = paper.at(lines, 1) + 2, paper.at(lines, 13) + 2
    middle = (340, (start + end) / 2 + 12)
    paper.page.curves.append(Curve(((285, start), middle, (396, end)), True))
    row = paper.row(lines, [(100, 300), (300, 540)])
    first, second = read_row(row, State())
    assert pitches(first) == pitches(second) == [[[65], [65]]]
    assert [b["notes"][0]["tie"] for b in second.voices[0]] == [True, False]


def test_a_tie_may_begin_over_the_dot_of_its_note():
    paper = Paper()
    lines = paper.staff(100)
    paper.note(lines, 6, 120, up=False, name="noteheadHalf")
    paper.sign("augmentationDot", 120 + 1.1 * paper.space, paper.at(lines, 7), 0.4, 0.4)
    paper.note(lines, 6, 400, up=False)
    paper.tie(120 + 0.8 * paper.space, 395, paper.at(lines, 6) - 1.1 * paper.space)
    (bar,) = read_row(paper.row(lines), State())
    assert [b["notes"][0]["tie"] for b in bar.voices[0]] == [False, True]


def test_a_slur_over_equal_notes_begins_over_its_head_and_is_no_tie():
    paper = Paper()
    lines = paper.staff(100)
    paper.note(lines, 6, 120, up=False, name="noteheadHalf")
    paper.note(lines, 6, 400, up=False, name="noteheadHalf")
    paper.tie(120, 395, paper.at(lines, 6) - 1.1 * paper.space)
    (bar,) = read_row(paper.row(lines), State())
    assert not any(b["notes"][0]["tie"] for b in bar.voices[0])


def test_two_numbers_nearly_side_by_side_are_two():
    paper = Paper()
    lines = paper.staff(100)
    triplets(paper, lines, "")
    y = paper.at(lines, 1) - 5 * paper.space
    paper.sign("timeSig3", 150, y, 1.1, 1.6)
    paper.sign("timeSig3", 150 + 1.3 * paper.space, y + 0.33 * paper.space, 1.1, 1.6)
    (bar,) = read_row(paper.row(lines), State())
    assert [b[2] for b in lengths(bar)[0]] == [3, 3, 3, 0, 0, 0]


# --- a staff that writes what a bend sounds, joined with its tab ---------------------------


def joined(note, number, **signs):
    """The one beat of a bar in which a guitar plays on its third string, open G, an octave lower."""
    beat = {"value": 1, "dots": 0, "tuplet": 0, "start": 0, "ticks": 48, "x": 100}
    staff = {"voices": [[{**beat, "notes": [{"tie": False, **note}]}]]}
    tab = {"voices": [[{**beat, "notes": [{"string": 3, "tie": False, **number}], **signs}]]}
    voices, doubts = Joining([40, 45, 50, 55, 59, 64], -12).bar(staff, tab, 6)
    return voices[0][0]["notes"], doubts


def test_the_string_before_a_bend_is_the_one_of_the_tab():
    (note,), doubts = joined({"pitch": 76, "bent_from": 74}, {"fret": 7})
    assert (note["string"], note["fret"]) == (3, 7)
    assert "bent_from" not in note
    assert not doubts


def test_a_dive_is_no_difference_between_staff_and_tab():
    (note,), doubts = joined({"pitch": 72}, {"fret": 7}, bar=[[0, -4], [60, -4]])
    assert (note["string"], note["fret"]) == (3, 7)
    assert not doubts


def test_another_pitch_than_that_of_the_tab_is_doubtful():
    (note,), doubts = joined({"pitch": 76}, {"fret": 7})
    assert (note["string"], note["fret"]) == (3, 7)
    assert [d["reason"] for d in doubts] == ["disagree"]
