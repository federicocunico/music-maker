"""Reading a tab: numbers, what is held over, and lengths that are printed or estimated."""

import pytest

from fake_scores import SHEETS, beats, piece, places, reading, scored, shape, voices
from music_maker.sheet.estimate import guess

WITH_TAB = sorted(p.stem for p in (SHEETS / "drawn").glob("*.pdf") if "staff" not in p.stem.split("-"))
# Without the staff nothing tells a half from a quarter in this order. It is marked.
NOT_CERTAIN = {
    "guitar-signs-stems": {12},
    "guitar-ties-and-repeats-stems": {0, 9, 10},
}


def fretted(tab):
    return {**tab, "tracks": [t for t in tab["tracks"] if t["strings"]]}


def numbers(tab):
    """Every number with its bar. Whole notes of two voices look like one chord, so beats are not compared."""
    return sorted((bar, *place) for bar, beat in beats(tab) for place in places(beat["notes"]))


def shapes(tab, but):
    return {(bar, shape(beat)) for bar, beat in beats(tab) if bar not in but}


@pytest.mark.parametrize("name", WITH_TAB)
def test_every_number_has_its_string_and_its_fret(name):
    made, report = scored(name)
    unsure = NOT_CERTAIN.get(name, set())
    estimated = {d["bar"] for d in report["doubts"] if d["reason"] == "estimated"}
    have, want = fretted(made), fretted(piece(name))
    assert numbers(have) == numbers(want)
    assert shapes(have, estimated | unsure) == shapes(want, estimated | unsure)
    assert unsure <= {d["bar"] for d in report["doubts"]}


@pytest.mark.parametrize("name", ["guitar-scales-tab", "bass-five-strings-tab"])
def test_the_lengths_of_a_tab_alone_fill_its_bars_and_are_marked(name):
    made, report = scored(name)
    for track in made["tracks"]:
        for bar, time in zip(track["bars"], made["times"], strict=True):
            assert sum(beat["ticks"] for beat in bar) == 48 * time[0] / time[1]
    played = {bar for bar, _ in beats(made)}
    assert {d["bar"] for d in report["doubts"] if d["reason"] == "estimated"} == played


def test_an_estimate_fills_the_bar_and_goes_by_the_distances():
    even = guess([10, 20, 30, 40], 50, 48)
    assert list(even) == [(4, 0, 0)] * 4
    uneven = guess([10, 26, 37], 49, 48)
    assert list(uneven) == [(2, 0, 0), (4, 0, 0), (4, 0, 0)]


def test_a_note_that_is_held_over_is_no_new_one():
    made, _ = scored("guitar-ties-and-repeats-both")
    held = [n for _, beat in beats(made) for n in beat["notes"] if n["tie"]]
    known = [n for _, beat in beats(piece("guitar-ties-and-repeats-both")) for n in beat["notes"] if n["tie"]]
    assert len(held) == len(known) > 0
    assert any(n.get("dead") for n in held)


def test_grace_notes_stand_before_their_beat_and_take_no_time():
    made, _ = scored("guitar-grace-notes-both")
    small = [beat for _, beat in beats(made) if beat.get("grace")]
    assert len(small) == 10
    assert all(beat["ticks"] == 0 for beat in small)


def test_reading_a_sheet_twice_gives_the_same():
    first = reading("guitar-signs-stems")
    assert first == reading("guitar-signs-stems")
    assert voices(scored("guitar-signs-stems")[0]) == voices(scored("guitar-signs-stems")[0])
