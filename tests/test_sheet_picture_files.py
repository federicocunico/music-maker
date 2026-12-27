"""Pictures as the pages of a sheet: PDFs that hold them, and PNG and JPEG files."""

import io
import struct
import zlib

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
import pytest
import typer
from fastapi.testclient import TestClient
from PIL import Image

from fake_sheets import write_pdf, write_picture
from music_maker import cli, song, timing
from music_maker.project import ImportFailed, common_name, import_sheet, in_order
from music_maker.sheet import pictures, vector
from music_maker.sheet.lines import staves_of
from music_maker.sheet.picture import Refused
from music_maker.storage import read_json
from music_maker.studio.app import create_app
from music_maker.timing import Times, Way
from test_export import needs_node
from test_sheet_picture import DRAWN, signs

SHEET = "guitar-short-notes-stems"


def drawn(name=SHEET, dpi=200):
    """The first page of an invented sheet as a picture."""
    with pdfium.PdfDocument(DRAWN / f"{name}.pdf") as document:
        return document[0].render(scale=dpi / 72, grayscale=True).to_pil().copy()


def lines(width=1600, height=700, gap=14):
    """Two staves and nothing else, which is quick to look at."""
    file = io.BytesIO()
    file.name = "lines.png"
    return Image.open(write_picture(file, width, height, gap)).copy()


def saved(picture, path, **how):
    picture.save(path, **how)
    return path


def played(beats):
    """What a bar holds, without the numbers of its notes, which are counted from the first of the song."""
    return [(b["start"], b["value"], [(n["string"], n["fret"]) for n in b["notes"]]) for b in beats]


def score_of(sheet):
    song.to_run(sheet).run(auto=True)
    return read_json(sheet.stage_dir("arrange") / "score.json"), read_json(
        sheet.stage_dir("arrange") / "report.json"
    )


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path / "workspace"))
    return tmp_path / "workspace"


# --- a song from pictures ---------------------------------------------------------------


@needs_node
def test_a_picture_gives_the_song_that_the_pdf_gives(tmp_path, workspace):
    first, _ = score_of(import_sheet(DRAWN / f"{SHEET}.pdf", workspace))
    sheet = import_sheet(saved(drawn(), tmp_path / "tab.png"), workspace)
    assert sheet.info["pages"] == 1 and sheet.info["pictures"] == [1] and sheet.pictures == 1
    assert sheet.info["file"] == "tab.png"
    second, report = score_of(sheet)
    assert second == first and not report["doubts"]


@needs_node
def test_the_pages_that_can_be_read_are_and_the_others_are_places_to_check(tmp_path, workspace):
    """Strokes, a picture of notes, and a picture of nothing."""
    blank = Image.new("L", (1650, 2300), 255)
    pictures.as_pdf(
        [(saved(p, tmp_path / f"{i}.png"), "") for i, p in enumerate((drawn(), blank))], tmp_path / "b"
    )
    with pdfium.PdfDocument.new() as mixed:
        for file in (DRAWN / f"{SHEET}.pdf", tmp_path / "b"):
            with pdfium.PdfDocument(file) as part:
                mixed.import_pages(part)
        mixed.save(tmp_path / "mixed.pdf")
    sheet = import_sheet(tmp_path / "mixed.pdf", workspace)
    assert sheet.info["pages"] == 3 and sheet.info["pictures"] == [2, 3]
    score, report = score_of(sheet)
    bars = [played(bar) for bar in score["tracks"][0]["bars"]]
    half = len(bars) // 2
    assert bars[:half] == bars[half:]
    [missing] = [d for d in report["doubts"] if d["reason"] == "page"]
    assert missing["bar"] == len(bars) - 1 and "Page 3 could not be read" in missing["text"]
    assert [item["text"] for item in report["assumed"] if item["what"] == "page"] == [
        "Nothing was read from page 3. There is no staff on this page."
    ]


def test_a_page_that_brings_the_reader_down_costs_only_itself(capsys, tmp_path, monkeypatch):
    def stumble(*page):
        raise IndexError("nobody thought of this")

    monkeypatch.setattr(pictures, "only_lines", stumble)
    pictures.as_pdf([(saved(lines(), tmp_path / "a.png"), "a.png")], tmp_path / "a.pdf")
    page = next(vector.read_pdf(tmp_path / "a.pdf", picture=pictures.Pictures("a.png").look))
    assert page.unread == "The picture of this page could not be read." and not page.flats
    assert "nobody thought of this" in capsys.readouterr().err


# --- files ------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["grey", "colours", "clear", "deep", "palette", "turned", "jpeg"])
def test_a_picture_comes_out_of_the_pdf_as_it_went_in(tmp_path, how):
    picture, path, more = lines(), tmp_path / "a.png", {}
    grey = np.asarray(picture)
    if how == "colours":
        picture = picture.convert("RGB")
    elif how == "clear":  # the paper is transparent, and black where nobody sees it
        picture = Image.merge("LA", (Image.new("L", picture.size, 0), Image.fromarray(255 - grey)))
    elif how == "deep":
        picture = Image.fromarray(grey.astype(np.uint16) * 257)
    elif how == "palette":
        picture = picture.convert("P")
    elif how == "turned":  # as a telephone writes it: on its side, with a note
        path, more = tmp_path / "a.jpg", {"exif": Image.Exif(), "quality": 95}
        more["exif"][0x0112] = 6
        picture = picture.transpose(Image.Transpose.ROTATE_90)
    elif how == "jpeg":
        path, more = tmp_path / "a.jpg", {"quality": 95}
    pictures.as_pdf([(saved(picture, path, **more), path.name)], tmp_path / "a.pdf")
    with pdfium.PdfDocument(tmp_path / "a.pdf") as document:
        found = pictures.pixels_of(document[0])
    assert found.shape == grey.shape
    assert np.abs(found.astype(int) - grey).max() <= (12 if path.suffix == ".jpg" else 0)


def test_the_staves_of_a_file_get_the_size_of_print_whatever_the_file_says(tmp_path):
    for gap, height in ((9, 500), (14, 700), (22, 1100)):
        file = saved(lines(1600, height, gap), tmp_path / "a.png", dpi=(72, 72))
        pictures.as_pdf([(file, "a.png")], tmp_path / "a.pdf")
        page = next(vector.read_pdf(tmp_path / "a.pdf", picture=pictures.Pictures("a.png").look))
        assert page.flats[1].y - page.flats[0].y == pytest.approx(pictures.STAFF, rel=0.03)


def test_pages_come_in_the_order_people_count(tmp_path):
    names = ["page 10.png", "page 2.png", "Page 1.png", "page 2b.png"]
    assert [f.name for f in in_order([tmp_path / n for n in names])] == [
        "Page 1.png",
        "page 2.png",
        "page 2b.png",
        "page 10.png",
    ]


@pytest.mark.parametrize(
    "names, title",
    [
        (["Any song"], "Any song"),
        (["Any song - page 1", "Any song - page 2"], "Any song"),
        (["Any song_1", "Any song_12"], "Any song"),
        (["Loop 1", "Loop 2"], "Loop"),
        (["1", "2"], "1"),
        (["intro", "verse"], "intro"),
        (["Intro part", "Interlude"], "Intro part"),
        (["My song intro", "My song interlude"], "My song"),
    ],
)
def test_the_song_is_called_what_its_pages_have_in_common(names, title):
    assert common_name(names) == title


def test_pictures_of_different_sizes_are_the_pages_of_one_song(tmp_path, workspace):
    files = [
        saved(lines(1600, 700), tmp_path / "Tune 2.png"),
        saved(lines(900, 500, 9), tmp_path / "Tune 1.jpg"),
    ]
    sheet = import_sheet(files, workspace)
    assert sheet.info["pages"] == 2 and sheet.info["pictures"] == [1, 2] and sheet.info["title"] == "Tune"
    with pdfium.PdfDocument(sheet.sheet) as document:
        assert [pictures.pixels_of(page).shape for page in document] == [(500, 900), (700, 1600)]
    # The same files are the same song, in whatever order they are given.
    assert import_sheet(files[::-1], workspace) == sheet
    assert import_sheet(files[0], workspace) != sheet


# --- pictures of other sizes and shapes ---------------------------------------------------


@pytest.mark.parametrize("dpi", [150, 300])
def test_every_page_is_read_in_its_own_size(tmp_path, workspace, dpi):
    pages = [saved(drawn(dpi=d), tmp_path / f"{i}.png") for i, d in enumerate((200, dpi))]
    sheet = import_sheet(pages, workspace)
    one, other = vector.read_pdf(sheet.sheet, picture=pictures.Pictures().read)
    assert signs([one]) == signs([other]) and not other.unknown


def on_paper(where, *sheets, share=1.0, outlines=0):
    """A PDF of pictures, each over this share of the height of its page, under a title in outlines."""
    document = pdfium.PdfDocument.new()
    for picture in sheets:
        image = pdfium.PdfImage.new(document)
        image.set_bitmap(pdfium.PdfBitmap.from_pil(picture))
        high = 842 * share
        image.set_matrix(pdfium.PdfMatrix().scale(high * picture.width / picture.height, high))
        page = document.new_page(595, 842)
        page.insert_obj(image)
        for i in range(outlines):
            path = raw.FPDFPageObj_CreateNewRect(50 + 12 * i, 820, 8, 10)
            raw.FPDFPath_SetDrawMode(path, raw.FPDF_FILLMODE_ALTERNATE, False)
            raw.FPDFPage_InsertObject(page, path)
        page.gen_content()
    document.save(where)
    return where


def staves_on(path):
    return [len(staves_of(page)) for page in vector.read_pdf(path, picture=pictures.Pictures().look)]


def test_a_picture_on_a_part_of_a_page_is_read_too(tmp_path):
    last = lines(1600, 700)  # the last lines of a sheet, on a fifth of the paper
    path = on_paper(tmp_path / "a.pdf", last, share=0.2)
    assert staves_on(path) == [2] and vector.check(path).pictures == (1,)


def test_a_title_in_outlines_over_a_picture_of_the_music(tmp_path):
    assert staves_on(on_paper(tmp_path / "a.pdf", lines(), share=0.3, outlines=15)) == [2]


def test_a_page_of_words_with_a_picture_is_no_page_that_could_not_be_read(tmp_path):
    cover = Image.new("L", (600, 300), 255)
    cover.paste(0, (100, 100, 300, 200))
    [page] = vector.read_pdf(
        on_paper(tmp_path / "a.pdf", cover, share=0.2, outlines=15), picture=pictures.Pictures().read
    )
    assert not page.unread


def test_a_picture_inside_a_drawing_with_units_of_its_own(tmp_path):
    plain = tmp_path / "plain.pdf"
    on_paper(plain, lines(1654, 2339))
    # The page as a form of a quarter of its size, which is drawn four times as large.
    small = pdfium.PdfDocument.new()
    with pdfium.PdfDocument(plain) as document:
        form = document.capture_page_as_xobject(0) if hasattr(document, "capture_page_as_xobject") else None
        form = form or document.page_as_xobject(0, small)
        thing = form.as_pageobject()
        thing.set_matrix(pdfium.PdfMatrix().scale(2, 2))
        page = small.new_page(1190, 1684)
        page.insert_obj(thing)
        page.gen_content()
        small.save(tmp_path / "form.pdf")
    with pdfium.PdfDocument(tmp_path / "form.pdf") as document:
        assert vector.covered(document[0]) == pytest.approx(1, abs=0.02)
        assert pictures.fineness(document[0])[0] == pytest.approx(1654 / 1190, rel=0.02)


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
@pytest.mark.parametrize(
    ("page", "place"),
    [
        ((841.92, 595.92), (0, 0, 841.92, 595.92)),  # not a whole number of pixels
        ((595.28, 841.89), (0, 0, 595.28, 841.89 / 2)),
        ((612, 792), (36.3, 100.7, 540.1, 382.4)),  # a cutting with a margin around it
    ],
)
def test_a_picture_is_read_on_its_own_pixels_wherever_it_stands(page, place, turned):
    """Half a pixel beside them it would be blurred."""
    left, foot, across, down = place
    wide = 1754
    high = round(wide * down / across)
    grey = np.random.default_rng(1).integers(0, 256, (high, wide), np.uint8)
    document = pdfium.PdfDocument.new()
    image = pdfium.PdfImage.new(document)
    image.set_bitmap(pdfium.PdfBitmap.from_pil(Image.fromarray(grey)))
    image.set_matrix(pdfium.PdfMatrix().scale(across, down).translate(left, foot))
    sheet = document.new_page(*page)
    sheet.insert_obj(image)
    sheet.gen_content()
    sheet.set_rotation(turned)
    seen = np.rot90(pictures.pixels_of(sheet), turned // 90)
    x, y = round(left * wide / across), round((page[1] - foot - down) * high / down)
    near = [
        seen[y + dy : y + dy + high, x + dx : x + dx + wide]
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
        if y + dy >= 0 and x + dx >= 0
    ]
    assert any(part.shape == grey.shape and (part == grey).all() for part in near)


def test_a_page_of_strips_is_as_fine_as_they_are(tmp_path):
    document = pdfium.PdfDocument.new()
    page, strips = document.new_page(595, 842), 20
    for i in range(strips):
        image = pdfium.PdfImage.new(document)
        image.set_bitmap(pdfium.PdfBitmap.from_pil(Image.new("L", (827, 59), 255)))
        image.set_matrix(pdfium.PdfMatrix().scale(595, 842 / strips).translate(0, i * 842 / strips))
        page.insert_obj(image)
    page.gen_content()
    assert pictures.fineness(page)[0] == pytest.approx(100 / 72, rel=0.02)


def test_a_long_strip_is_cut_between_two_lines_of_music(tmp_path, workspace):
    strip = Image.new("L", (1600, 14000), 255)
    for i in range(20):
        strip.paste(lines().crop((0, 100, 1600, 300)), (0, i * 700))
    sheet = import_sheet(saved(strip, tmp_path / "all of it.png"), workspace)
    found = staves_on(sheet.sheet)
    assert len(found) == 4 and sum(found) == 20
    # As fine as it was: 14 pixels from line to line.
    with pdfium.PdfDocument(sheet.sheet) as document:
        assert len({round(pictures.fineness(page)[0], 3) for page in document}) == 1
        assert pictures.pixels_of(document[0]).shape[1] == 1600


@pytest.mark.parametrize("mode", ["1", "L", "RGB", "RGBA", "P", "CMYK", "I;16"])
def test_a_page_of_600_dots_per_inch_is_taken_in_every_form(tmp_path, workspace, mode):
    page = lines(4960, 7016, 42)
    if mode == "I;16":
        page = Image.fromarray(np.asarray(page).astype(np.uint16) * 257)
    elif mode != "L":
        page = page.convert(mode)
    file = saved(page, tmp_path / ("a.jpg" if mode == "CMYK" else "a.png"))
    sheet = import_sheet(file, workspace)
    with pdfium.PdfDocument(sheet.sheet) as document:
        assert pictures.pixels_of(document[0]).size <= pictures.ENOUGH
    assert staves_on(sheet.sheet) == [2]


def test_many_pages_in_colours_take_the_memory_of_one(tmp_path, workspace):
    page = drawn(dpi=300).convert("RGB")
    page.paste((200, 30, 30), (100, 100, 300, 160))
    files = [saved(page, tmp_path / f"{i}.png") for i in range(20)]
    assert import_sheet(files, workspace).info["pages"] == 20


def test_colours_are_kept_where_there_are_any():
    assert pictures.on_white(lines().convert("RGB")).mode == "L"
    coloured = lines().convert("RGB")
    coloured.paste((200, 30, 30), (10, 10, 90, 60))
    assert pictures.on_white(coloured).mode == "RGB"


def packed_png(width, height):
    """A PNG of a few KB that says it is this large, as white as paper."""

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    row = b"\0" + b"\xff" * (width // 8)
    head = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    data = zlib.compress(row * height, 9)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", data) + part(b"IEND", b"")


def tilted():
    return lines().rotate(1.5, fillcolor=255)


def cut_short():
    file = io.BytesIO()
    lines().save(file, "PNG")
    return file.getvalue()[: file.tell() // 2]


@pytest.mark.parametrize(
    "make, said",
    [
        (lambda: b"a letter that was only named as one", "no PNG or JPEG"),
        (cut_short, "damaged"),
        (lambda: packed_png(19_992, 19_992), "too large. At most 20000 on a side"),
        (lambda: packed_png(8_000, 8_000), "8000 x 8000 pixels"),
        (lambda: packed_png(24_000, 100), "24000 x 100 pixels"),
        (lambda: Image.new("L", (1600, 700), 255), "no staff"),
        (lambda: lines(900, 400, 5), "too small.*at least 250% as large"),
        (tilted, "tilted"),
    ],
)
def test_a_picture_that_cannot_be_read_creates_nothing_and_says_why(tmp_path, workspace, make, said):
    made, path = make(), tmp_path / "tab.png"
    path.write_bytes(made) if isinstance(made, bytes) else made.save(path)
    with pytest.raises(ImportFailed, match=said) as refused:
        import_sheet(path, workspace)
    assert "tab.png" in str(refused.value) and str(tmp_path) not in str(refused.value)
    assert list(workspace.iterdir()) == []


def test_a_huge_picture_inside_a_pdf_is_not_unpacked(tmp_path, workspace):
    write_pdf(tmp_path / "a.pdf", pictures=(1,))
    file = (tmp_path / "a.pdf").read_bytes().replace(b"/W 1 /H 1 ", b"/W 30000 /H 30000 ")
    (tmp_path / "a.pdf").write_bytes(file)
    with pytest.raises(ImportFailed):
        import_sheet(tmp_path / "a.pdf", workspace)
    with pytest.raises(vector.TooMuch, match="30000 x 30000"):
        pictures.refuse_huge(30_000, 30_000)


def test_only_pictures_go_together(tmp_path, workspace):
    files = [saved(lines(), tmp_path / "a.png"), write_pdf(tmp_path / "b.pdf")]
    with pytest.raises(ImportFailed, match="b.pdf is not a picture"):
        import_sheet(files, workspace)
    with pytest.raises(ImportFailed, match="2 pictures.*up to 1"):
        import_sheet([files[0], saved(lines(1500), tmp_path / "c.png")], workspace, most_pages=1)


# --- around it ---------------------------------------------------------------------------


@pytest.fixture
def studio(workspace):
    with TestClient(create_app(workspace, "test"), base_url="http://127.0.0.1") as client:
        yield client


def test_the_studio_takes_several_pictures_as_one_sheet(studio, tmp_path):
    one, two = (saved(lines(1500 + i), tmp_path / f"{i}.png").read_bytes() for i in range(2))
    asked = {"filename": ["same.png", "same.png"], "size": [len(one), len(two)]}
    added = studio.post("/api/songs", params=asked, content=one + two)
    assert added.status_code == 200 and added.json()["pages"] == 2
    for wrong, status in (
        ({**asked, "size": [len(one), len(two) + 1]}, 400),
        ({**asked, "size": [len(one)]}, 422),
        ({**asked, "size": [len(one), -1]}, 422),
        ({**asked, "filename": ["a.png", "b.mp3"]}, 422),
    ):
        assert studio.post("/api/songs", params=wrong, content=one + two).status_code == status
    assert len(studio.get("/api/songs").json()) == 1


def test_the_terminal_takes_several_pictures_and_nothing_else_together(tmp_path, workspace, monkeypatch):
    ran = []
    monkeypatch.setattr(cli, "advance", lambda project, auto: ran.append(project))
    files = [str(saved(lines(1500 + i), tmp_path / f"p{i}.png")) for i in range(2)]
    cli.run([*files], auto=True)
    assert ran[0].info["pages"] == 2
    with pytest.raises(typer.Exit):
        cli.run([files[0], "song.mp3"])


def test_pages_that_are_pictures_have_a_time_of_their_own(tmp_path):
    times, strokes, drawings = Times(tmp_path / timing.FILE), Way(sheet=True), Way(sheet=True, pictures=1)
    half = Way(sheet=True, pictures=0.5)
    before = times.expected("pages", drawings, 10)
    times.learn("pages", strokes, 10, 5)
    times.learn("pages", half, 10, 1000)  # nobody knows which of them took so long
    assert times.expected("pages", drawings, 10) == before > 10 * times.expected("pages", strokes, 10)
    times.learn("pages", drawings, 10, 60)
    assert times.expected("pages", drawings, 10) == 60 and times.expected("pages", strokes, 10) == 5
    assert times.expected("pages", half, 10) == pytest.approx(32.5)
    assert times.expected("notes", drawings, 10) == times.expected("notes", strokes, 10)


def test_refused_is_told_as_any_sheet_that_cannot_be_read():
    assert issubclass(Refused, vector.SheetError)
