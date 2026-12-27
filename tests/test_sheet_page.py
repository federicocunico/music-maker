"""Reading the pages of a PDF, on small files written here and on the invented sheets of ``tests/sheets``."""

import base64
import math
import struct
import zlib
from pathlib import Path

import pytest
from pdfminer.pdftypes import PDFStream
from pdfminer.psparser import LIT

from music_maker.sheet import vector
from music_maker.sheet.lines import staves_of
from music_maker.sheet.page import Page
from music_maker.sheet.vector import Damaged, NotAPdf, Protected, SheetError, TooMuch, check, read_pdf

HERE = Path(__file__).parent
DRAWN = sorted((HERE / "sheets/drawn").glob("*.pdf"))
BRAVURA = HERE.parent / "exporter/node_modules/@coderline/alphatab/dist/font/Bravura.otf"
needs_bravura = pytest.mark.skipif(not BRAVURA.exists(), reason="the font comes with the exporter")
WIDE, HIGH = 600, 400
# The places of the staff that most of these pages have, in points from the bottom: 10 between two lines.
TOP, BOTTOM, LEFT, RIGHT = 340, 300, 50, 550
STAFF = "\n".join(f"0.8 w {LEFT} {y} m {RIGHT} {y} l S" for y in range(BOTTOM, TOP + 1, 10))
PLAIN = "<< /Type /Font /Subtype /Type1 /BaseFont /%s >>"


def ball(x, y, wide=6.3, high=4.2, turn=25, back=False):
    """A filled head of a note, as four bends."""
    k, cos, sin = 0.5523, math.cos(math.radians(turn)), math.sin(math.radians(turn))
    round_ = [(1, 0), (1, k), (k, 1), (0, 1), (-k, 1), (-1, k), (-1, 0)]
    round_ += [(-1, -k), (-k, -1), (0, -1), (k, -1), (1, -k), (1, 0)]
    points = [(x + a * wide * cos - b * high * sin, y + a * wide * sin + b * high * cos) for a, b in round_]
    numbers = [f"{a:.3f} {b:.3f}" for a, b in (points[::-1] if back else points)]
    return f"{numbers[0]} m " + " ".join(" ".join(numbers[i : i + 3]) + " c" for i in (1, 4, 7, 10)) + " h"


def shape(*points, end="f"):
    first, *others = [f"{x} {y}" for x, y in points]
    return f"{first} m " + " ".join(f"{p} l" for p in others) + f" h {end}"


def write(path, *pages, fonts=None, objects=(), page="", catalog="", trailer=""):
    """A PDF with these drawings as its pages. ``fonts`` and ``objects`` are in the words of the format."""
    fonts = {"F1": PLAIN % "Helvetica", **(fonts or {})}
    named = " ".join(f"/{name} {i} 0 R" for i, name in enumerate(fonts, 3))
    first = 3 + len(fonts)
    count = len(pages)
    parts = [f"<< /Type /Catalog /Pages 2 0 R {catalog} >>"]
    kids = " ".join(f"{first + 2 * i} 0 R" for i in range(count))
    parts.append(f"<< /Type /Pages /Count {count} /Kids [{kids}] >>")
    parts += fonts.values()
    for i, content in enumerate(pages):
        extra = "" if "/MediaBox" in page else f"/MediaBox [0 0 {WIDE} {HIGH}]"
        drawings = "/XObject << /X1 100 0 R >> /ExtGState << /G1 << /LW 3 >> >>"
        parts.append(
            f"<< /Type /Page /Parent 2 0 R {extra} {page} /Contents {first + 2 * i + 1} 0 R"
            f" /Resources << /Font << {named} >> {drawings} >> >>"
        )
        parts.append(stream(content))
    numbered = [*enumerate(parts, 1), *enumerate(objects, 100)]
    data, places = b"%PDF-1.7\n", {}
    for number, text in numbered:
        places[number] = len(data)
        data += f"{number} 0 obj\n{text}\nendobj\n".encode("latin-1")
    table = "".join(f"{n} 1\n{at:010d} 00000 n \n" for n, at in places.items())
    end = f"xref\n0 1\n0000000000 65535 f \n{table}trailer\n<< /Size 200 /Root 1 0 R {trailer} >>\n"
    path.write_bytes(data + f"{end}startxref\n{len(data)}\n%%EOF\n".encode("latin-1"))
    return path


def stream(content, words=""):
    return f"<< /Length {len(content)} {words} >>\nstream\n{content}\nendstream"


@pytest.fixture
def read(tmp_path):
    """Writes a page and reads it."""

    def one(content, **how):
        (result,) = read_pdf(write(tmp_path / "sheet.pdf", content, **how))
        return result

    return one


def names(page):
    return [s.name for s in page.symbols]


# Strokes and shapes


def test_the_pen_is_as_wide_as_it_is_drawn(read):
    # The page is drawn at half size, and the last width comes from a named state.
    lines = "2 w 400 600 m 400 680 l S 1.5 w 500 600 m 500 680 l S /G1 gs 600 600 m 600 680 l S"
    page = read(f"{STAFF}\nq 0.5 0 0 0.5 0 0 cm {lines} Q")
    assert [(u.x, round(u.thick, 3)) for u in page.uprights] == [(200, 1), (250, 0.75), (300, 1.5)]


def test_every_kind_of_line_has_its_own_list(read):
    page = read(
        "\n".join(
            [
                STAFF,
                "1 w 200 300 m 200 340 l S",  # a bar line
                "1 w 100 310 m 130 325 l S",  # a slide
                shape((300, 360), (340, 370), (340, 365), (300, 355)),  # a beam
                "0.8 w 400 350 m 410 358 430 358 440 350 c S",  # a tie
            ]
        )
    )
    assert sorted(round(f.y) for f in page.flats) == [60, 70, 80, 90, 100]
    assert {(f.x0, f.x1) for f in page.flats} == {(LEFT, RIGHT)}
    assert [(u.x, round(u.y0), round(u.y1), u.thick) for u in page.uprights] == [(200, 60, 100, 1)]
    (slide,) = page.slanted
    assert (slide.x0, round(slide.y0), slide.x1, round(slide.y1)) == (100, 90, 130, 75)
    (beam,) = page.blocks
    assert sorted((round(x), round(y)) for x, y in beam.points) == [
        (300, 40),
        (300, 45),
        (340, 30),
        (340, 35),
    ]
    (tie,) = page.curves
    assert not tie.filled and min(y for _, y in tie.points) == pytest.approx(44, abs=0.2)
    assert not page.symbols and not page.unknown


def test_a_line_can_be_a_thin_filled_rectangle(read):
    filled = "\n".join(f"{LEFT} {y - 0.4} 500 0.8 re f" for y in range(BOTTOM, TOP + 1, 10))
    drawn, page = read(STAFF), read(filled)
    assert [(round(f.y, 2), round(f.thick, 2)) for f in page.flats] == [
        (round(f.y, 2), round(f.thick, 2)) for f in drawn.flats
    ]


def test_a_thick_bar_line_is_an_upright(read):
    (thick,) = read(STAFF + "\n540 300 5 40 re f").uprights
    assert (thick.x, thick.thick) == (542.5, 5)


@pytest.mark.parametrize("steep", [0, 60, 90])
def test_a_filled_bow_is_a_curve(read, steep):
    cos, sin = math.cos(math.radians(steep)), math.sin(math.radians(steep))
    bow = [(0, 0), (6, 8), (14, 8), (20, 0), (14, 6), (6, 6), (0, 0)]
    numbers = [f"{300 + x * cos - y * sin:.2f} {350 + x * sin + y * cos:.2f}" for x, y in bow]
    page = read(f"{STAFF}\n{numbers[0]} m {' '.join(numbers[1:4])} c {' '.join(numbers[4:])} c h f")
    assert [c.filled for c in page.curves] == [True] and not page.unknown


@pytest.mark.parametrize("white", ["1 1 1 rg", "1 g", "0 0 0 0 k", "0.98 0.98 0.98 rg"])
def test_what_is_white_is_not_there(read, white):
    page = read(f"{STAFF}\n{white} 300 280 20 80 re f\nBT /F1 12 Tf 100 200 Td (hidden) Tj ET")
    assert page == read(STAFF)


def test_a_shape_that_is_filled_and_then_given_an_edge_is_one_shape(read):
    head = ball(200, 320)
    assert read(f"{STAFF}\n{head} f\n0.1 w {head} S") == read(f"{STAFF}\n{head} f")


def test_signs_drawn_as_shapes_have_names(read):
    whole = f"{ball(300, 320, 8, 5, 0)} {ball(300, 320, 3, 4.2, 30, back=True)} f"
    side = [(0, 1), (4, 5), (5, 4), (1, 0)]  # a quarter of a cross
    turns = [[(a, b) for a, b in side], [(b, -a) for a, b in side], [(-a, -b) for a, b in side]]
    cross = shape(*[(400 + a, 320 + b) for turn in [*turns, [(-b, a) for a, b in side]] for a, b in turn])
    page = read(f"{STAFF}\n{ball(200, 320)} f\n{whole}\n{cross}")
    assert names(page) == ["noteheadBlack", "noteheadWhole", "noteheadXBlack"]
    black = page.symbols[0]
    assert black.y == pytest.approx(80, abs=0.5) and black.size == pytest.approx(1, abs=0.15)


def test_a_shape_that_is_no_sign_is_reported_when_it_is_near_a_staff(read):
    corners = [(i * math.pi / 5, 9 if i % 2 else 3) for i in range(10)]
    star = [(round(200 + r * math.cos(a), 2), round(r * math.sin(a), 2)) for a, r in corners]
    page = read("\n".join([STAFF, *(shape(*[(x, y + high) for x, y in star]) for high in (320, 100))]))
    (unknown,) = page.unknown
    assert not page.symbols and unknown.y0 < 80 < unknown.y1


# Letters


def test_letters_have_their_line_size_and_font(read):
    text = "BT /F1 12 Tf 100 200 Td (Ab) Tj /F2 9 Tf 0 -20 Td (x) Tj ET"
    page = read(f"{STAFF}\n{text}", fonts={"F2": PLAIN % "Times-BoldItalic"})
    assert [(a.text, a.base, a.size, a.font, a.bold, a.italic) for a in page.letters] == [
        ("A", 200, 12, "Helvetica", False, False),
        ("b", 200, 12, "Helvetica", False, False),
        ("x", 220, 9, "Times-BoldItalic", True, True),
    ]
    assert page.letters[0].x0 == 100 and page.letters[1].x0 == pytest.approx(108, abs=0.1)


def test_a_letter_written_upwards_is_not_upright(read):
    assert [a.upright for a in read(f"{STAFF}\nBT /F1 12 Tf 0 1 -1 0 30 200 Tm (A) Tj ET").letters] == [False]


def test_letters_that_are_not_shown_still_move_the_others(read):
    shown = read("BT /F1 12 Tf 100 200 Td (AA) Tj ET").letters[1]
    assert read("BT /F1 12 Tf 100 200 Td 3 Tr (A) Tj 0 Tr (A) Tj ET").letters == [shown]


def test_a_page_without_staves_has_only_its_letters(read):
    page = read(f"{ball(200, 320)} f 1 w 200 200 m 300 200 l S BT /F1 12 Tf 100 200 Td (A) Tj ET")
    assert [a.text for a in page.letters] == ["A"]
    assert page == Page(1, WIDE, HIGH, letters=page.letters)


# Signs in fonts


def drawn_font(code, text=""):
    """A font whose letters are drawings in the file: ``code`` is the head of a note."""
    head = stream(f"1200 0 -700 -700 700 700 d1 {ball(0, 0, 630, 420)} f")
    spec = (
        "<< /Type /Font /Subtype /Type3 /FontBBox [-700 -700 700 700] /FontMatrix [0.001 0 0 0.001 0 0]"
        f" /CharProcs << /head 100 0 R >> /Encoding << /Type /Encoding /Differences [{code} /head] >>"
        f" /FirstChar {code} /LastChar {code} /Widths [1200] /Resources << >> {text} >>"
    )
    return {"fonts": {"F2": spec}, "objects": [head]}


def test_a_sign_in_a_font_of_drawings_has_a_name(read):
    page = read(f"{STAFF}\nBT /F2 10 Tf 200 320 Td (\x01) Tj ET", **drawn_font(1))
    (head,) = page.symbols
    assert head.name == "noteheadBlack" and head.y == pytest.approx(80, abs=0.5)
    assert (head.x0 + head.x1) / 2 == pytest.approx(200, abs=0.5)
    assert not page.letters and not page.unknown


def outline_font(kind, data, letters):
    """Bravura as programs store it: with codes of two bytes, or of one with a name for each."""
    file = zlib.compress(data).decode("latin-1")
    about = "<< /Type /FontDescriptor /FontName /ABCDEF+Bravura /Flags 4 /FontBBox [-500 -2000 2300 2000]"
    about += " /ItalicAngle 0 /Ascent 2000 /Descent -2000 /CapHeight 700 /StemV 80 /FontFile3 101 0 R >>"
    objects = [about, stream(file, f"/Subtype /{kind} /Filter /FlateDecode")]
    if kind == "Type1C":
        named = " ".join(f"/uni{x}" for x in letters)
        encoding = f"/Encoding << /Type /Encoding /Differences [1 {named}] >>"
        widths = "/FirstChar 1 /LastChar 4 /Widths [900 900 900 900]"
        spec = "<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEF+Bravura /FontDescriptor 100 0 R %s %s >>"
        return {"fonts": {"F2": spec % (encoding, widths)}, "objects": objects}
    inner = "<< /Type /Font /Subtype /CIDFontType0 /BaseFont /ABCDEF+Bravura /DW 900 /FontDescriptor 100 0 R"
    inner += " /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> >>"
    spec = "<< /Type /Font /Subtype /Type0 /BaseFont /ABCDEF+Bravura /Encoding /Identity-H"
    return {"fonts": {"F2": f"{spec} /DescendantFonts [{inner}] >>"}, "objects": objects}


def tables(data):
    """The tables of an OpenType font by their names."""
    count = struct.unpack(">H", data[4:6])[0]
    found = {}
    for i in range(12, 12 + 16 * count, 16):
        place, size = struct.unpack(">II", data[i + 8 : i + 16])
        found[data[i : i + 4].decode()] = data[place : place + size]
    return found


@needs_bravura
@pytest.mark.parametrize("kind", ["OpenType", "CIDFontType0C", "Type1C"])
def test_a_sign_in_a_font_of_outlines_has_a_name(read, kind):
    """The codes say nothing: they are numbers of the letters in the font, or only 1, 2, 3, 4."""
    data = BRAVURA.read_bytes()
    codes = ["01", "02", "03", "04"] if kind == "Type1C" else ["004A", "009E", "03E4", "0219"]
    places = [(60, 310), (200, 320), (300, 320), (400, 330)]
    signs = "\n".join(f"BT /F2 40 Tf {x} {y} Td <{c}> Tj ET" for (x, y), c in zip(places, codes, strict=True))
    font = outline_font(
        kind, data if kind == "OpenType" else tables(data)["CFF "], ["E050", "E0A4", "E4E5", "E262"]
    )
    page = read(f"{STAFF}\n{signs}", **font)
    assert names(page) == ["gClef", "noteheadBlack", "restQuarter", "accidentalSharp"]
    assert [round(s.y) for s in page.symbols] == [90, 80, 80, 70]
    assert all(s.size == pytest.approx(1, abs=0.02) for s in page.symbols) and not page.unknown


@needs_bravura
def test_a_sign_whose_font_is_damaged_is_unknown(read):
    page = read(f"{STAFF}\nBT /F2 40 Tf 200 320 Td <009E> Tj ET", **outline_font("OpenType", b"OTTO", []))
    assert len(page.unknown) == 1 and not page.symbols


def test_the_height_of_a_letter_is_that_of_its_drawing():
    """A letter of the wrong code would have another one."""
    page = next(read_pdf(HERE / "sheets/drawn/guitar-riff-drop-d-both.pdf"))
    heights = {a.text: (a.y1 - a.y0) / a.size for a in page.letters if a.upright}
    small = [high for text, high in heights.items() if text in "acemnorsuvwxz"]
    tall = [high for text, high in heights.items() if text in "bdfhkl0123456789"]
    assert len(small) > 3 and len(tall) > 3 and max(small) < min(tall)


def test_a_sign_whose_font_is_not_in_the_file_is_unknown(read):
    """No font of the computer takes its place, which would differ from one to another."""
    code = "1 begincodespacerange <00> <FF> endcodespacerange 1 beginbfchar <41> <E0A4> endbfchar"
    words = f"/CIDInit /ProcSet findresource begin begincmap {code} endcmap end"
    font = (PLAIN % "Bravura").replace(">>", "/ToUnicode 100 0 R >>")
    page = read(f"{STAFF}\nBT /F2 40 Tf 200 320 Td (A) Tj ET", fonts={"F2": font}, objects=[stream(words)])
    assert len(page.unknown) == 1 and page.unknown[0].nearest is None
    assert not page.symbols and not page.letters


# How the page lies


def test_a_page_that_is_shown_turned_or_cut_reads_as_it_is_seen(read):
    seen = read(f"{STAFF}\n{ball(200, 320)} f\nBT /F1 12 Tf 100 200 Td (A) Tj ET")
    drawing = f"{STAFF}\n{ball(200, 320)} f\nBT /F1 12 Tf 100 200 Td (A) Tj ET"
    cut = "/MediaBox [-50 -30 700 500] /CropBox [0 0 600 400]"
    turned = f"q 0 1 -1 0 {HIGH} 0 cm {drawing} Q"
    for page in (
        read(drawing, page=cut),
        read(turned, page=f"/MediaBox [0 0 {HIGH} {WIDE}] /Rotate 90"),
        read(f"q -1 0 0 -1 {WIDE} {HIGH} cm {drawing} Q", page="/Rotate 180"),
        read(f"q 0 -1 1 0 0 {WIDE} cm {drawing} Q", page=f"/MediaBox [0 0 {HIGH} {WIDE}] /Rotate 270"),
    ):
        assert (page.width, page.height) == (WIDE, HIGH)
        assert names(page) == names(seen) and page.symbols[0].y == pytest.approx(seen.symbols[0].y)
        assert [round(f.y, 3) for f in page.flats] == [round(f.y, 3) for f in seen.flats]
        assert [(a.text, round(a.base, 3), a.upright) for a in page.letters] == [("A", 200, True)]


@pytest.mark.parametrize(
    "paper", ["/MediaBox [0 0 90000 400]", "/MediaBox [0 0 600 400] /CropBox [700 0 900 400]"]
)
def test_a_page_that_no_paper_can_have_is_refused(read, paper):
    with pytest.raises(SheetError, match="^Page 1 (is larger than|shows nothing)"):
        read(STAFF, page=paper)


def test_the_size_of_the_page_changes_no_name(read):
    drawing = f"{STAFF}\n{ball(200, 320)} f"
    for scale in (0.4, 0.7, 1.6):
        page = read(f"q {scale} 0 0 {scale} 0 0 cm {drawing} Q")
        assert names(page) == ["noteheadBlack"]
        assert page.symbols[0].size == pytest.approx(read(drawing).symbols[0].size, abs=0.02)


def test_staves_of_finds_each_staff_and_its_kind(read):
    tab = "\n".join(f"0.8 w {LEFT} {y} m {RIGHT} {y} l S" for y in range(180, 256, 15))
    staff, below = staves_of(read(f"{STAFF}\n{tab}"))
    assert (staff.kind, len(staff.lines), staff.space) == ("staff", 5, pytest.approx(10))
    assert (below.kind, len(below.lines), below.space) == ("tab", 6, pytest.approx(15))
    assert (staff.x0, staff.x1) == (LEFT, RIGHT)


# Files


def test_the_pages_are_counted_and_numbered(tmp_path):
    path = write(tmp_path / "sheet.pdf", STAFF, "", STAFF)
    assert check(path).pages == 3 and check(path).pictures == ()
    assert [(p.number, len(p.flats)) for p in read_pdf(path)] == [(1, 5), (2, 0), (3, 5)]


def test_a_page_that_is_only_a_picture_is_told(tmp_path):
    picture = stream(
        "\x80",
        "/Type /XObject /Subtype /Image /Width 1 /Height 1 /BitsPerComponent 8 /ColorSpace /DeviceGray",
    )
    scan = f"q {WIDE} 0 0 {HIGH} 0 0 cm /X1 Do Q\nBT 3 Tr /F1 12 Tf 100 200 Td (A) Tj ET"
    logo = f"q 50 0 0 50 0 0 cm /X1 Do Q\n{STAFF}"
    path = write(tmp_path / "sheet.pdf", logo, scan, objects=[picture])
    assert check(path).pictures == (2,)
    assert not list(read_pdf(path))[1].letters


def broken(path, **how):
    write(path, STAFF, **how)
    path.write_bytes(path.read_bytes()[:60])


@pytest.mark.parametrize(
    ("spoil", "error"),
    [
        (lambda p: p.write_bytes(b"This is a letter to a friend."), NotAPdf),
        (lambda p: p.write_bytes(b""), NotAPdf),
        (broken, Damaged),
        (
            lambda p: write(
                p,
                STAFF,
                trailer=f"/ID [<00> <00>] /Encrypt << /Filter /Standard /V 1 /R 2 /P -4 /O <{'11' * 32}> /U <{'22' * 32}> >>",
            ),
            Protected,
        ),
    ],
)
def test_a_file_that_cannot_be_read_says_why(tmp_path, spoil, error):
    path = tmp_path / "sheet.pdf"
    spoil(path)
    with pytest.raises(error, match=r"^sheet\.pdf is ") as told:
        check(path)
    with pytest.raises(error):
        list(read_pdf(path))
    assert isinstance(told.value, SheetError)


@pytest.mark.parametrize("what", ["MAX_SHAPES", "MAX_POINTS", "MAX_LETTERS", "MAX_BYTES"])
def test_a_page_that_holds_too_much_is_refused(read, monkeypatch, what):
    monkeypatch.setattr(vector, what, 3)
    with pytest.raises(TooMuch, match="^Page 1 has too many "):
        read(f"{STAFF}\nBT /F1 12 Tf 100 200 Td (letters) Tj ET")


@pytest.mark.parametrize("what", ["shapes", "letters", "points"])
def test_a_sheet_whose_pages_hold_too_much_together_is_refused(tmp_path, monkeypatch, what):
    """The steps that follow hold all its pages at once."""
    drawing = f"{STAFF}\n{ball(200, 320)} S\nBT /F1 12 Tf 100 200 Td (letters) Tj ET"
    path = write(tmp_path / "sheet.pdf", *[drawing] * 4)
    assert len(list(read_pdf(path))) == 4
    monkeypatch.setitem(vector.MAX_IN_ALL, what, {"shapes": 15, "letters": 15, "points": 70}[what])
    pages = read_pdf(path)
    next(pages), next(pages)
    with pytest.raises(TooMuch, match=f"^The first 3 pages have more {what} than"):
        next(pages)


@pytest.mark.parametrize("around", [[], ["ASCIIHexDecode"], ["A85"], ["FlateDecode"], ["Fl", "AHx"]])
def test_what_is_packed_several_times_is_weighed_as_it_unpacks(monkeypatch, around):
    monkeypatch.setattr(vector, "MAX_BYTES", 5000)
    pack = {
        "Fl": zlib.compress,
        "FlateDecode": zlib.compress,
        "AHx": lambda data: data.hex().encode() + b">",
        "ASCIIHexDecode": lambda data: data.hex().encode() + b">",
        "A85": lambda data: base64.a85encode(data) + b"~>",
    }
    for size, weighed in ((4000, 4000), (10**6, 5001)):
        data = zlib.compress(b" " * size)
        for name in reversed(around):
            data = pack[name](data)
        words = {"Filter": [LIT(name) for name in (*around, "FlateDecode")]}
        assert vector.length(PDFStream(words, data)) == weighed


def test_what_is_wrong_with_a_file_is_told_without_the_words_of_a_program(tmp_path, monkeypatch):
    def stumble(*_):
        raise KeyError(45)

    monkeypatch.setattr(vector, "sort", stumble)
    path = write(tmp_path / "original.pdf", STAFF)
    with pytest.raises(Damaged) as told:
        next(read_pdf(path, name="My song.pdf"))
    assert str(told.value) == "Page 1 of My song.pdf is damaged."
    assert isinstance(told.value.__cause__, KeyError)  # for the log


def test_a_page_that_takes_too_long_is_refused(tmp_path):
    path = write(tmp_path / "sheet.pdf", STAFF)
    with pytest.raises(TooMuch, match="takes more than"):
        list(read_pdf(path, seconds=1e-9))


def test_drawings_that_hold_ever_more_drawings_are_refused(read):
    words = "/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources << /XObject << /X1 %d 0 R >> >>"
    forms = [stream("/X1 Do " * 20, words % (101 + i)) for i in range(5)] + [
        stream("0 0 m 9 9 l S", words % 0)
    ]
    with pytest.raises(TooMuch, match="drawings inside others"):
        read(f"{STAFF}\n/X1 Do", objects=forms)


def test_a_drawing_that_holds_itself_does_no_harm(read):
    words = "/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources << /XObject << /X1 100 0 R >> >>"
    assert read(f"{STAFF}\n/X1 Do", objects=[stream("/X1 Do", words)]) == read(STAFF)


def test_the_pages_before_a_bad_one_are_read(tmp_path, monkeypatch):
    monkeypatch.setattr(vector, "MAX_LETTERS", 3)
    path = write(tmp_path / "sheet.pdf", STAFF, "BT /F1 12 Tf 100 200 Td (letters) Tj ET")
    pages = read_pdf(path)
    assert len(next(pages).flats) == 5
    with pytest.raises(TooMuch, match="^Page 2"):
        next(pages)


def test_links_scripts_and_attachments_change_nothing(read):
    link = "/Type /Annot /Subtype /Link /Rect [0 0 600 400] /A << /S /URI /URI (http://localhost/) >>"
    page = read(
        STAFF,
        page=f"/Annots [<< {link} >>]",
        catalog="/OpenAction << /S /JavaScript /JS (app.alert\\(1\\)) >> /Names << /EmbeddedFiles 100 0 R >>",
        objects=[
            "<< /Names [(a.exe) << /Type /Filespec /F (a.exe) /EF << /F 101 0 R >> >>] >>",
            stream("MZ"),
        ],
    )
    assert page == read(STAFF)


# The invented sheets


@pytest.mark.parametrize("path", DRAWN, ids=lambda p: p.stem)
def test_everything_on_the_invented_sheets_has_a_name(path):
    pages = list(read_pdf(path))
    for page in pages:
        assert staves_of(page) and page.symbols
        assert page.unknown == []
        assert Page.from_json(page.as_json()) == page
    assert pages == list(read_pdf(path))
