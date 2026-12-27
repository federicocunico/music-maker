"""Naming signs of music by their shape: what the known signs are, and what a new font would give."""

import json
import math

import numpy as np
import pytest

from music_maker.sheet import symbols as module
from music_maker.sheet.symbols import FILE, SAME_SHAPE, Symbols, has_hole, pack, picture, symbols, unpack

DATA = json.loads(FILE.read_text(encoding="utf-8"))
FONTS = [f["name"] for f in DATA["fonts"]]
# On nearly every sheet: without one of these a bar is lost.
COMMON = [
    *("noteheadBlack", "noteheadHalf", "noteheadWhole", "noteheadXBlack", "augmentationDot"),
    *("gClef", "fClef", "unpitchedPercussionClef1", "6stringTabClef"),
    *("restWhole", "restQuarter", "rest8th", "rest16th", "rest32nd"),
    *("flag8thUp", "flag8thDown", "flag16thUp", "flag16thDown"),
    *("accidentalFlat", "accidentalNatural", "accidentalSharp"),
    *(f"timeSig{i}" for i in range(10)),
]


def ring(x, y, wide, high, turn=0.0, count=48):
    """An oval. As on a page, y goes down, so a head that leans to the right has a turn below zero."""
    angles = np.linspace(0, 2 * math.pi, count, endpoint=False)
    points = np.stack([wide * np.cos(angles), high * np.sin(angles)], 1)
    cos, sin = math.cos(turn), math.sin(turn)
    return points @ np.array([[cos, sin], [-sin, cos]]) + (x, y)


def same(name):
    return SAME_SHAPE.get(name, name)


def again(known, sign):
    """What a sign of the file is most like."""
    x0, y0, x1, y1 = sign["box"]
    return known.compare(unpack(sign["picture"]), x1 - x0, y1 - y0)


def test_the_file_holds_only_single_signs_of_open_fonts():
    assert set(DATA) == {"about", "fonts", "symbols"}
    for font in DATA["fonts"]:
        assert "SIL Open Font License" in font["licence"] and font["copyright"] and font["source"]
    for sign in DATA["symbols"]:
        assert set(sign) == {"name", "font", "read", "box", "picture"} and sign["font"] in FONTS
        assert unpack(sign["picture"]).shape == (module.SIDE, module.SIDE)


def test_each_common_sign_is_known_from_more_than_one_font():
    for name in COMMON:
        assert len({s["font"] for s in DATA["symbols"] if same(s["name"]) == same(name)}) > 1, name


def test_every_sign_that_is_read_gets_its_own_name_back():
    for sign in DATA["symbols"]:
        if sign["read"]:
            found = again(symbols(), sign)
            twins = found.cross and {found.name, sign["name"]} & set(module.CROSSES)
            assert same(found.name) == same(sign["name"]) or twins, sign["name"]
            assert found.likeness > 0.99


@pytest.mark.parametrize("font", ["Bravura", "Gootville", "Leipzig", "Leland"])
def test_the_common_signs_are_named_in_a_font_that_is_not_known(font):
    """What a sheet in a new font would give. Petaluma looks written by hand and is not that near."""
    known = symbols(font)
    for sign in (s for s in DATA["symbols"] if s["font"] == font and s["name"] in COMMON):
        found = again(known, sign)
        assert same(found.name) == same(sign["name"]) and found.sure, sign["name"]


def test_a_name_does_not_depend_on_place_or_size():
    head = ring(0, 0, 0.62, 0.42, turn=-0.4)
    for scale, x, y in ((1, 0, 0), (6.7, 301.3, 88.1), (12, -4, 1000)):
        found = Symbols().guess([head * scale + (x, y)], scale)
        assert found.name == "noteheadBlack" and found.sure and found.size == pytest.approx(0.9, abs=0.05)


def test_a_small_head_is_smaller_than_its_staff_asks():
    assert symbols().guess([ring(0, 0, 0.4, 0.28, turn=-0.4)], 1).size == pytest.approx(0.66, abs=0.06)


def test_a_head_with_a_hole_is_another_sign():
    outside, inside = ring(0, 0, 0.8, 0.5), ring(0, 0, 0.3, 0.42, turn=-0.5)
    known = symbols()
    assert known.guess([outside, inside[::-1]], 1).name == "noteheadWhole"
    assert known.guess([outside, inside], 1, even_odd=True).name == "noteheadWhole"
    assert has_hole(picture([outside, inside[::-1]])) and not has_hole(picture([outside, inside]))


@pytest.mark.parametrize("turn", [-0.1, 0, 0.1])
def test_a_head_that_lies_level_is_never_taken_for_a_rest(turn):
    for wide in (0.55, 0.6, 0.65, 0.7):
        found = symbols().guess([ring(0, 0, wide, 0.4, turn)], 1)
        assert found.name == "noteheadBlack" or not found.sure


def test_a_drawing_that_is_no_sign_has_no_name():
    angles = np.linspace(0, 2 * math.pi, 10, endpoint=False)
    far = np.where(np.arange(10) % 2, 0.35, 1.0)
    star = np.stack([far * np.cos(angles), far * np.sin(angles)], 1)
    assert not symbols().guess([star], 1).sure


@pytest.mark.parametrize("size", [0.05, 20])
def test_what_is_far_too_small_or_large_is_not_compared(size):
    assert symbols().guess([ring(0, 0, size, size)], 1) is None


def test_nothing_has_no_name():
    assert symbols().guess([], 1) is None


def test_a_picture_is_the_same_after_it_was_stored():
    image = picture([ring(0, 0, 0.8, 0.5)])
    assert (unpack(pack(image)) == image).all()


def test_a_picture_is_of_whole_numbers_known_in_advance():
    """The same on every computer: a square that fills its picture is all ink."""
    square = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
    assert (picture([square]) == module.FULL).all()
    half = picture([np.array([(0, 0), (1, 0), (0, 1)], float)])
    assert (half == half.T).all() and half[0, 0] == module.FULL and half[-1, -1] == 0
