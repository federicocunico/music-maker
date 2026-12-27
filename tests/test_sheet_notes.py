"""The content of notes.json: every bar of every staff, and what is doubtful in them."""

import json

import pytest

from fake_scores import SHEETS, reading
from music_maker.sheet import notes, staves
from music_maker.sheet.vector import read_pdf

SHEET = "guitar-scales-both-leland"
BEAT = {"value", "dots", "tuplet", "start", "ticks", "x", "notes"}


def pages_of(name):
    pages = list(read_pdf(SHEETS / "drawn" / f"{name}.pdf"))
    return pages, staves.find(pages)[0]


@pytest.mark.parametrize("name", ["band-both", "piano-voices-and-clefs-staff", "guitar-scales-tab"])
def test_every_staff_has_an_entry_for_every_bar(name):
    found, _, read = reading(name)
    assert list(read["staves"]) == [staff["id"] for staff in found["staves"]]
    for bars in read["staves"].values():
        assert len(bars) == len(found["bars"])
        for bar in bars:
            for beat in (beat for voice in bar["voices"] for beat in voice):
                assert BEAT <= beat.keys()
                assert all(type(beat[k]) is int for k in ("value", "dots", "tuplet"))
    json.dumps(read)  # it must fit in a file


def test_a_tab_says_strings_and_frets_and_a_staff_what_is_written():
    _, _, read = reading("guitar-scales-both-leland")
    staff, tab = (
        [n for bar in read["staves"][s] for v in bar["voices"] for beat in v for n in beat["notes"]]
        for s in ("s1", "s2")
    )
    assert staff and all("pitch" in n and "string" not in n for n in staff)
    assert tab and all("string" in n and "pitch" not in n for n in tab)


def test_the_clef_says_whether_its_pitches_are_an_octave_lower():
    assert reading(SHEET)[2]["octaves"] == {"s1": -1}
    assert reading("guitar-scales-both-leland")[2]["octaves"] != reading("guitar-scales-staff")[2]["octaves"]


def test_the_bars_of_a_long_rest_are_silent():
    pages, found = pages_of("guitar-scales-staff")
    for bar in found["bars"][1:3]:
        bar["empty"] = 2
    bars = notes.read(pages, found)["staves"]["s1"]
    assert [bool(any(beat["notes"] for beat in bar["voices"][0])) for bar in bars[:4]] == [
        True,
        False,
        False,
        True,
    ]
    assert [beat["ticks"] for beat in bars[1]["voices"][0]] == [48]


def test_a_staff_that_a_system_does_not_show_has_nothing_there():
    pages, found = pages_of("piano-two-staves-staff")
    hidden = found["systems"][0]
    del hidden["staves"]["s2"]
    bars = notes.read(pages, found)["staves"]["s2"]
    assert bars[: hidden["bars"]] == [None] * hidden["bars"]
    assert all(bars[hidden["bars"] :])


def test_without_a_clef_no_pitch_is_invented():
    pages, found = pages_of("guitar-scales-staff")
    for page in pages:
        page.symbols = [q for q in page.symbols if "Clef" not in q.name]
    read = notes.read(pages, found)
    assert not any(beat["notes"] for bar in read["staves"]["s1"] for beat in bar["voices"][0])
    assert "No clef was found, so the notes here are not known." in {d["text"] for d in read["doubts"]}


def test_doubts_say_where_they_are():
    _, _, read = reading("guitar-signs-stems")
    assert [d["id"] for d in read["doubts"]] == [f"n{i}" for i in range(1, len(read["doubts"]) + 1)]
    for doubt in read["doubts"]:
        assert doubt["staff"] == "s1" and doubt["reason"] in ("length", "sign") and doubt["text"]
        assert "start" not in doubt or doubt["start"] >= 0


def test_the_progress_is_told():
    pages, found = pages_of("guitar-scales-staff")
    told = []
    notes.read(pages, found, lambda fraction, message: told.append((fraction, message)))
    assert [fraction for fraction, _ in told] == sorted(fraction for fraction, _ in told)
    assert told[0] == (0, f"system 1 of {len(found['systems'])}") and told[-1][0] <= 1
