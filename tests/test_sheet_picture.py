"""Pages that are pictures: they give what the same page gives when it is read from its strokes.

The pictures are drawn from the invented sheets of ``tests/sheets``. Each takes seconds to read, so a few
sheets stand for all: a staff, a tab with stems, a tab of five lines, drums, and grey lines.
"""

import importlib.util
import io
import json
from collections import Counter
from functools import cache
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageFilter
from scipy import ndimage

from music_maker.sheet import notes, picture, score, staves
from music_maker.sheet.lines import staves_of
from music_maker.sheet.picture import PictureReader, Refused, read_picture
from music_maker.sheet.picture.compose import is_guess
from music_maker.sheet.picture.letters import Line, Print
from music_maker.sheet.picture.model import read as heard
from music_maker.sheet.picture.words import figure
from music_maker.sheet.vector import SheetError, read_pdf

DRAWN = Path(__file__).parent / "sheets/drawn"
OUTLINES = json.loads((Path(picture.__file__).parent / "outlines.json").read_text(encoding="utf-8"))
SAME = [
    "guitar-short-notes-stems",
    "guitar-scales-staff",
    "guitar-times-both",
    "piano-two-staves-staff",
    "viola-clefs-staff-leipzig",
    "drums-kit-staff",
]
FIVE_LINES = "bass-five-strings-tab"


def pixels_of(name, dpi, quality=0):
    """The pages of an invented sheet as grey pixels, with their sizes in points."""
    document = pdfium.PdfDocument(DRAWN / f"{name}.pdf")
    for page in document:
        pixels = page.render(scale=dpi / 72, grayscale=True).to_numpy().squeeze().copy()
        if quality:
            file = io.BytesIO()
            Image.fromarray(pixels).save(file, "JPEG", quality=quality)
            pixels = np.asarray(Image.open(file))
        yield pixels, page.get_size()
    document.close()


@cache
def from_strokes(name):
    return list(read_pdf(DRAWN / f"{name}.pdf"))


@cache
def from_picture(name, dpi=200, quality=0):
    reader = PictureReader()
    return [reader.read(*page, points) for page, points in numbered(name, dpi, quality)]


def numbered(name, dpi, quality):
    for number, (pixels, points) in enumerate(pixels_of(name, dpi, quality), 1):
        yield (pixels, number), points


def tab_of(pages):
    """The tab that these pages give, without the places on the page."""
    found, proposal = staves.find(pages)
    return score.arrange(found, notes.read(pages, found), proposal["value"], "Any")[0]


def signs(pages):
    return Counter(
        q.name for page in pages for q in page.symbols if not q.name.startswith(("bracket", "dynamic"))
    )


def words(pages):
    """What stands over the first staff."""
    page = pages[0]
    top = min(staff.lines[0] for staff in staves_of(page))
    return Counter(q.text for q in page.letters if q.upright and q.y1 < top)


# What the pixels are compared with


def test_the_file_of_outlines_holds_only_single_signs_of_open_fonts():
    assert set(OUTLINES) == {"about", "fonts", "signs", "letters"}
    fonts = {font["name"] for font in OUTLINES["fonts"]}
    for font in OUTLINES["fonts"]:
        assert font["copyright"] and font["licence"] and font["source"]
    for sign in OUTLINES["signs"] + OUTLINES["letters"]:
        assert set(sign) == {"font", "name", "outline"} and sign["font"] in fonts
    assert all(len(letter["name"]) == 1 for letter in OUTLINES["letters"])


def test_the_reader_of_words_comes_without_the_rest_of_its_package():
    assert importlib.util.find_spec("onnxruntime")
    assert not importlib.util.find_spec("cv2")


# What is refused


def spoiled(how):
    pixels, points = next(pixels_of("guitar-scales-staff", 72 if how == "small" else 150))
    grey = pixels.astype(np.float32)
    if how == "blank":
        grey[:] = 255
    elif how == "tilted":
        grey = ndimage.rotate(grey, 0.7, reshape=False, order=1, cval=255)
    elif how == "shaded":
        grey *= np.linspace(0.75, 1, grey.shape[1])
    elif how == "spotted":
        grey = np.clip(0.95 * grey + np.random.default_rng(1).normal(0, 8, grey.shape), 0, 255)
    return grey, points


@pytest.mark.parametrize(
    ("how", "reason"),
    [
        ("blank", "no staff"),
        ("small", "too small"),
        ("tilted", "tilted"),
        ("shaded", "shaded"),
        ("spotted", "spots"),
    ],
)
def test_a_picture_that_cannot_be_read_says_why(how, reason):
    pixels, points = spoiled(how)
    with pytest.raises(Refused, match=reason) as error:
        read_picture(pixels, 1, points)
    assert isinstance(error.value, SheetError)


# The same page both ways


@pytest.mark.parametrize("name", SAME)
def test_a_picture_gives_the_tab_that_the_strokes_give(name):
    pages = from_picture(name)
    assert signs(pages) == signs(from_strokes(name))
    assert tab_of(pages) == tab_of(from_strokes(name))


def test_the_strokes_of_a_picture_are_where_they_are_drawn():
    (page,), (strokes,) = from_picture(SAME[0]), from_strokes(SAME[0])
    for one, other in zip(staves_of(page), staves_of(strokes), strict=True):
        assert np.allclose(one.lines, other.lines, atol=0.2) and one.kind == other.kind
        assert abs(one.x0 - other.x0) < 0.5 and abs(one.x1 - other.x1) < 0.5
    assert len(page.blocks) == pytest.approx(len(strokes.blocks), abs=2)


def test_a_tab_of_five_lines_is_no_staff():
    assert {(s.kind, len(s.lines)) for s in staves_of(from_picture(FIVE_LINES)[0])} == {("tab", 5)}


def test_grey_lines_with_black_notes_on_them_are_found():
    name = "viola-clefs-staff-leipzig"
    pixels, points = next(pixels_of(name, 200))
    grey = pixels.copy()
    for y in (y for staff in staves_of(from_strokes(name)[0]) for y in staff.lines):
        first = round(y * 200 / 72) - 3
        around = pixels[first : first + 7]
        bare = np.minimum(around[0], around[-1]) > 200
        grey[first : first + 7][:, bare] = 255 - (255 - around[:, bare].astype(int)) * 0.4
    assert signs([read_picture(grey, 1, points)]) == signs(from_strokes(name))


@pytest.mark.parametrize("ends", [True, False])
def test_a_rest_of_many_bars_is_found_with_and_without_its_ends(ends):
    pixels, points = next(pixels_of(SAME[0], 200))
    grey, dots = pixels.copy(), 200 / 72
    staff = staves_of(from_strokes(SAME[0])[0])[0]
    high, low = staff.lines[0], staff.lines[-1]
    middle, space = (high + low) / 2 * dots, 14
    # In a clean stretch of the staff: its lines and nothing else.
    first, last = int((staff.x0 + 60) * dots), int((staff.x0 + 160) * dots)
    top, bottom = int((high - 5) * dots), int((low + 5) * dots)
    grey[top:bottom, first:last] = 255
    for y in staff.lines:
        grey[round(y * dots) - 1 : round(y * dots) + 1, first:last] = 0
    x0, x1 = first + 60, last - 60
    grey[int(middle - 0.35 * space) : int(middle + 0.35 * space), x0:x1] = 0
    for x in (x0, x1 - 2) if ends else ():
        grey[int(middle - space) : int(middle + space), x : x + 2] = 0
    page = read_picture(grey, 1, points)
    left, right = (q for q in page.symbols if q.name.startswith("restHBar"))
    assert (left.name, right.name) == ("restHBarLeft", "restHBarRight")
    assert (left.x0 * dots, right.x1 * dots) == (pytest.approx(x0, abs=2), pytest.approx(x1, abs=2))
    assert (left.y0 + left.y1) / 2 == pytest.approx((high + low) / 2, abs=0.5)


def test_a_compressed_picture_gives_the_same_signs():
    assert signs(from_picture(SAME[0], 150, 75)) == signs(from_strokes(SAME[0]))


def test_a_picture_may_be_in_colours():
    pixels, points = next(pixels_of(SAME[0], 150))
    colours = np.repeat(pixels[..., None], 3, 2)
    assert signs([read_picture(colours, 1, points)]) == signs(from_strokes(SAME[0]))


# Words


@pytest.mark.parametrize("name", SAME)
def test_the_words_over_the_first_staff_are_read(name):
    assert words(from_picture(name)) == words(from_strokes(name))


def test_a_picture_of_nothing_holds_no_words():
    assert not "".join(h.text for h in heard(np.zeros((20, 60), np.float32))).strip()


def test_a_spot_is_no_figure():
    assert figure(np.ones((1, 3), np.float32)) is None


@pytest.mark.parametrize(
    ("text", "sure", "guess"),
    [("=136", 0.99, False), ("=136", 0.6, True), ("DropDTuning", 0.6, True), ("Verse", 0.6, False)],
)
def test_a_word_that_changes_the_music_must_be_certain(text, sure, guess):
    letters = tuple(Print(letter, i, 0, i + 1, 1) for i, letter in enumerate(text))
    assert is_guess(Line(letters, 1, 1, False, False, sure, ())) == guess


@pytest.mark.parametrize(("softer", "said"), [(0, False), (0.6, False), (1.0, True)])
def test_a_blurred_picture_keeps_its_bars_and_says_that_signs_may_be_lost(softer, said):
    pixels, points = next(pixels_of("drums-groove-staff", 200))
    if softer:
        pixels = np.asarray(Image.fromarray(pixels).filter(ImageFilter.GaussianBlur(softer)))
    page = read_picture(pixels, 1, points)
    assert len(staves.find([page])[0]["bars"]) == 9
    assert any("blurred" in text for text in page.unsure) == said


def test_a_picture_that_was_made_larger_says_that_signs_may_be_lost():
    pixels, points = next(pixels_of("drums-groove-staff", 100))
    large = Image.fromarray(pixels).resize(
        (2 * pixels.shape[1], 2 * pixels.shape[0]), Image.Resampling.BICUBIC
    )
    assert any("blurred" in text for text in read_picture(np.asarray(large), 1, points).unsure)
