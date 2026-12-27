"""The time of a sheet that prints none at its start, on invented sheets whose time signature is taken away."""

import pytest

from fake_scores import SHEETS, piece
from music_maker.sheet import notes, staves
from music_maker.sheet.unprinted import written
from music_maker.sheet.vector import read_pdf


def without_time(name):
    """The pages of a sheet without the time signatures of its first bar."""
    pages = list(read_pdf(SHEETS / "drawn" / f"{name}.pdf"))
    found, _ = staves.find(pages)
    system, right = found["systems"][0], found["bars"][0]["x1"]
    signs = pages[system["page"] - 1].symbols
    signs[:] = [
        sign
        for sign in signs
        if not sign.name.startswith("timeSig") or sign.x0 > right or sign.y0 > system["bottom"]
    ]
    return pages


def time_and_text(pages):
    found, proposal = staves.find(pages)
    texts = [item["text"] for item in proposal["assumed"] if item["what"] == "time"]
    return [tuple(bar["time"]) for bar in found["bars"]], *texts


@pytest.mark.parametrize(
    ("name", "time"),
    [
        ("piano-two-staves-staff", "3/4"),
        ("piano-two-staves-staff-leland", "3/4"),
        ("guitar-capo-both", "6/8"),
        ("guitar-short-notes-stems", "4/4"),
        ("drums-groove-staff", "4/4"),
    ],
)
def test_the_time_is_what_the_bars_add_up_to(name, time):
    pages = without_time(name)
    times, text = time_and_text(pages)
    assert times == [tuple(t) for t in piece(name)["times"]]
    assert text == f"No time signature is printed at the start. The bars add up to {time}, so that was taken."
    found, _ = staves.find(pages)
    assert "length" not in {doubt["reason"] for doubt in notes.read(pages, found)["doubts"]}


@pytest.mark.parametrize("name", ["guitar-scales-tab", "guitar-times-both"])
def test_four_quarters_are_taken_where_the_bars_do_not_tell(name):
    """A tab without stems shows no lengths, and of the bars before another time only one plays."""
    times, text = time_and_text(without_time(name))
    assert times[:2] == [(4, 4), (4, 4)]
    assert times[2:] == [tuple(t) for t in piece(name)["times"][2 : len(times)]]
    assert text == "No time signature is printed at the start, so 4/4 was taken."


def test_a_printed_time_is_not_assumed():
    pages = list(read_pdf(SHEETS / "drawn" / "guitar-scales-staff.pdf"))
    assert len(time_and_text(pages)) == 1


@pytest.mark.parametrize(
    ("ticks", "time"), [(24, (2, 4)), (42, (7, 8)), (60, (5, 4)), (72, (12, 8)), (45, None), (96, None)]
)
def test_the_length_of_a_bar_as_a_time(ticks, time):
    assert written(ticks) == time
