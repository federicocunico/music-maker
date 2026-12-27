"""The playing signs of the invented sheets, each on its own notes and beats."""

from types import SimpleNamespace

import pytest

from fake_scores import BEAT_SIGNS, NOTE_SIGNS, SHEETS, beats, piece, reading, scored
from music_maker.sheet import leftover, notes, score, staves
from music_maker.sheet.bends import Size
from music_maker.sheet.labels import LABELS, PATTERN, apart
from music_maker.sheet.page import Flat, Letter, Slanted, Symbol, Unknown
from music_maker.sheet.slides import Slide, give, level_slides
from music_maker.sheet.vector import read_pdf
from music_maker.sheet.whammy import Bar

# Every sheet with a tab that shows lengths, and those with drums, whose signs are at the heads.
SIGNED = [
    p.stem
    for p in sorted((SHEETS / "drawn").glob("*.pdf"))
    if not {"tab", "stems"} & set(p.stem.split("-")) and "leland" not in p.stem
]
# What a staff alone never shows, by sheet.
NOT_PRINTED = {
    "band-staff-hidden": {"palm", "bend"},
    "band-staff-gootville": {"palm", "bend", "vibrato"},
    "piano-voices-and-clefs-staff": {"staccato"},
}
# These are printed once for all the notes of a beat.
OF_A_BEAT = {"palm", "ring", "vibrato", "staccato", "accent"}


def heights(value):
    """How far a bend goes. How long it takes is not printed."""
    return [height for _, height in value]


def signs_of(tab, left_out=()):
    found = set()
    for bar, beat in beats(tab):
        at = (bar, beat["start"], bool(beat.get("grace")))
        for name in BEAT_SIGNS:
            if name in beat:
                value = heights(beat[name]) if name == "bar" else beat[name]
                found.add((*at, None, name, str(value)))
        for note in beat["notes"]:
            where = note.get("string", note.get("drum", note.get("pitch")))
            for name in (n for n in NOTE_SIGNS if n in note and n not in left_out):
                value = heights(note[name]) if name == "bend" else note[name]
                found.add((*at, None if name in OF_A_BEAT else where, name, str(value)))
    return found


@pytest.mark.parametrize("name", SIGNED)
def test_every_sign_is_on_the_note_it_was_written_for(name):
    made, _ = scored(name)
    left_out = NOT_PRINTED.get(name, ())
    assert signs_of(made, left_out) == signs_of(piece(name), left_out)


def test_the_sheets_hold_every_sign_that_a_score_can():
    known = {sign for name in SIGNED for *_, sign, _ in signs_of(piece(name))}
    assert known == {*NOTE_SIGNS, *BEAT_SIGNS}


def test_a_tab_alone_shows_the_same_signs():
    made, report = scored("guitar-signs-stems")
    left_out = {"staccato", "accent"}  # these are printed at the heads of a staff only
    unsure = {d["bar"] for d in report["doubts"]}
    have, want = signs_of(made, left_out), signs_of(piece("guitar-signs-stems"), left_out)
    assert {s for s in have if s[0] not in unsure} == {s for s in want if s[0] not in unsure}


@pytest.mark.parametrize("name", ["guitar-signs-both", "guitar-beat-signs-both"])
def test_an_arrow_can_end_in_a_sign_of_a_font(name):
    # As Guitar Pro prints it: the line goes on into the arrowhead.
    pages = list(read_pdf(SHEETS / "drawn" / f"{name}.pdf"))
    for page in pages:
        for block in [b for b in page.blocks if len(b.points) == 3]:
            xs, ys = zip(*block.points, strict=True)
            up = sorted(ys)[1] - min(ys) > (max(ys) - min(ys)) / 2
            page.blocks.remove(block)
            sign = "arrowheadBlackUp" if up else "arrowheadBlackDown"
            page.symbols.append(Symbol(sign, min(xs), min(ys), max(xs), max(ys), max(ys), 1, 1))
    found, proposal = staves.find(pages)
    made, _ = score.arrange(found, notes.read(pages, found), proposal["value"], "")
    assert signs_of(made) == signs_of(piece(name))


def bar_over(places, lines, sizes):
    """What the whammy bar does on beats at these places, with these lines and sizes over a tab."""
    beats = [SimpleNamespace(x=x, signs={}) for x in places]
    for beat in beats:
        beat.sign = beat.signs.__setitem__
    bar = Bar.__new__(Bar)
    bar.group = SimpleNamespace(
        page=SimpleNamespace(slanted=[Slanted(*line, 1) for line in lines], symbols=[], flats=[]),
        beats=beats,
        unit=6,
        zones=[(20, 90)],
        row=SimpleNamespace(x0=50, x1=300, lines=(100, 110)),
        taken=set(),
        doubts=[],
        nearest=lambda x: min(beats, key=lambda b: abs(b.x - x)),
    )
    bar.spans, bar.unit, bar.top, bar.bottom, bar.whole = [], 6, 20, 90, 0
    bar.sizes = [Size(value, x, y, ()) for value, x, y in sizes]
    bar.read()
    return [beat.signs.get("bar") for beat in beats]


def test_a_line_of_the_whammy_bar_is_divided_over_its_beats():
    down = [(100, 40, 160, 52), (160, 52, 180, 40), (180, 40, 240, 40.1)]
    # The number of a tuplet stands in the gap of its bracket, and its lines are none of the bar.
    tuplet = [(100, 60, 125, 64), (135, 65.6, 160, 69.6)]
    found = bar_over((100, 160, 200), down + tuplet, [(-4, 160, 60), (5, 130, 66)])
    assert found == [[[0, 0], [30, -4]], [[0, -4], [30, 0]], None]


def test_a_line_of_the_whammy_bar_that_ends_before_its_beat_belongs_to_it():
    assert bar_over((108,), [(101, 40, 107, 52)], [(-4, 107, 60)]) == [[[0, 0], [30, -4]]]


def test_a_sign_that_resembles_none_is_a_doubt():
    pages = list(read_pdf(SHEETS / "drawn" / "guitar-signs-both.pdf"))
    found, _ = staves.find(pages)
    system, bar = found["systems"][0], found["bars"][1]
    middle, over = (bar["x0"] + bar["x1"]) / 2, system["staves"]["s2"]["lines"][0] - 8
    pages[0].unknown.append(Unknown(middle, over, middle + 5, over + 5, "noteheadBlack", 0.4))
    doubts = notes.read(pages, found)["doubts"]
    assert [d["bar"] for d in doubts if d["text"] == "There is a sign here that is not known."] == [1]


def test_figures_side_by_side_that_are_no_fret_are_a_doubt_and_a_time_signature_is_none():
    def figure(text, x, y):
        return Letter(text, x, y - 6, x + 6, y + 6, y + 6, 12, "Sans")

    beside = [figure("1", 100, 70), figure("2", 106, 70)]
    over = [figure("3", 200, 69), figure("4", 200, 81)]
    group = SimpleNamespace(
        tab=SimpleNamespace(x0=50, x1=300, lines=[50 + 10 * i for i in range(6)], space=10),
        unit=6,
        page=SimpleNamespace(letters=beside + over),
        numbers=[],
    )
    assert list(leftover.no_numbers(group)) == [103, 109]


@pytest.mark.parametrize(("thin", "found"), [(0.7, 1), (1.0, 0)])
def test_a_slide_too_flat_to_slope_is_a_second_and_thinner_line_on_its_string(thin, found):
    frets = [SimpleNamespace(x=x, x0=x - 2, right=x + 2, fret=fret) for x, fret in ((100, 4), (300, 1))]
    flats = [Flat(50, 104, 296, 1.0), Flat(50, 104.2, 295.8, thin)]
    group = SimpleNamespace(
        row=SimpleNamespace(lines=(40, 50, 60), space=10),
        unit=6,
        page=SimpleNamespace(flats=flats),
        on_string=lambda string: frets if string == 1 else [],
    )
    assert [(s.string, s.rises) for s in level_slides(group)] == [(1, False)] * found


@pytest.mark.parametrize(
    ("string", "until", "said"),
    [(1, 122, "next"), (0, 122, "out_down"), (None, 122, "next"), (0, 111, "out_down")],
    ids=["to the same string", "before another string", "into the next system", "short"],
)
def test_a_long_line_leads_on_only_to_a_note_on_its_string(string, until, said):
    def number(x, fret, on):
        return SimpleNamespace(x=x, x0=x - 2, right=x + 2, fret=fret, string=on, note={})

    first, second = number(100, 5, 1), number(150, 3, string)
    beats = [SimpleNamespace(x=n.x, numbers=[n]) for n in (first, second) if n.string is not None]
    group = SimpleNamespace(unit=6, beats=beats, doubts=[])
    after = second if string == 1 else None
    short = (second.x0 - until) / 6 if after else float("inf")
    give(group, Slide(Slanted(103, 48, until, 52, 1), 1, False, first, after, 1 / 6, short))
    assert first.note["slide"] == said and not group.doubts


def test_two_texts_over_each_other_are_told_apart():
    words = [("P", 0, 100.0), ("D", 4, 100.4), (".", 5, 100.0), ("M", 7, 100.0), ("5", 9, 100.4)]
    line = [Letter(text, x, 92, x + 5, 102, base, 9, "Serif") for text, x, base in words]
    assert ["".join(q.text for q in part) for part in apart(line)] == ["P.M", "D5"]


def test_only_bends_are_left_in_doubt():
    for name in SIGNED:
        doubts = [d["text"] for d in reading(name)[2]["doubts"] if d["reason"] == "sign"]
        # The small head at the end of a bend looks like a grace note.
        assert {text.split()[1] for text in doubts} <= {"bend", "grace"}, name


@pytest.mark.parametrize(
    ("text", "said"),
    [
        *(("P.M.", ("palm", True)), ("PM", ("palm", True)), ("let ring", ("ring", True))),
        *(("LetRing", ("ring", True)), ("LetRng", ("ring", True)), ("w/bar", ("bar", True))),
        *(("N.H.", ("harmonic", "natural")), ("letting", None), ("Pm7", None)),
    ],
)
def test_what_a_label_says_also_where_a_picture_lost_a_thin_letter(text, said):
    match = PATTERN.fullmatch(text)
    assert (list(LABELS.values())[match.lastindex - 1] if match else None) == said
