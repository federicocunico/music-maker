"""A PDF that would take all the memory or all the time is refused, wherever it is opened."""

import os
import subprocess
import sys
import time
import zlib

import pytest

from music_maker import song
from music_maker.config import PAGE_SECONDS, SHEET_MEMORY, SHEET_SECONDS
from music_maker.project import ImportFailed, import_sheet
from music_maker.sheet import limits
from music_maker.stages.sheet import SheetProblem
from music_maker.storage import read_json
from music_maker.studio import strip
from test_sheet_page import STAFF, stream, write

FORM = "/Type /XObject /Subtype /Form /BBox [0 0 9 9]"
# A font that gives 2,000,000,000 letters a width.
FONT = "<< /Type /Font /Subtype /Type0 /BaseFont /F /Encoding /Identity-H /DescendantFonts [101 0 R] >>"
WIDTHS = (
    "<< /Type /Font /Subtype /CIDFontType2 /BaseFont /F /FontDescriptor 102 0 R /W [0 2000000000 500]"
    " /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> >>"
)
DESCRIPTOR = (
    "<< /Type /FontDescriptor /FontName /F /Flags 4 /FontBBox [0 0 1 1] /ItalicAngle 0"
    " /Ascent 1 /Descent 0 /CapHeight 1 /StemV 1 >>"
)


def wide_font(path, *before):
    """After the pages ``before``, one with a letter of that font."""
    letter = stream("BT /F2 1 Tf <0041> Tj ET", f"{FORM} /Resources << /Font << /F2 {FONT} >> >>")
    return write(path, *before, f"{STAFF}\n/X1 Do", objects=[letter, WIDTHS, DESCRIPTOR])


def packed_twice(path):
    """1.5 GB of blanks."""
    pack = zlib.compressobj(9)
    data = b"".join(pack.compress(b" " * (1 << 20)) for _ in range(1500)) + pack.flush()
    words = f"{FORM} /Filter [/FlateDecode /FlateDecode]"
    drawing = stream(zlib.compress(data, 9).decode("latin-1"), words)
    return write(path, f"{STAFF}\n/X1 Do", objects=[drawing])


@pytest.fixture(autouse=True)
def little(monkeypatch):
    """A quarter of the usual limit, so that the tests take less themselves."""
    monkeypatch.setenv(SHEET_MEMORY, str(256 << 20))


@pytest.fixture
def module(tmp_path, monkeypatch):
    """Makes a module that ``limits.run`` can start."""
    monkeypatch.setenv("PYTHONPATH", str(tmp_path), prepend=os.pathsep)

    def make(does):
        (tmp_path / "opens_a_pdf.py").write_text(f"from music_maker.sheet import limits\n{does}\n")
        return "opens_a_pdf"

    return make


# --- the process ---------------------------------------------------------------


@pytest.mark.parametrize(
    "does",
    [
        "limits.begin(); kept = [str(n) for n in range(10**9)]",
        # In one step, during which no other thread of Python goes on.
        "limits.begin(); kept = list(bytes(2 * 10**9))",
    ],
)
def test_a_process_ends_when_it_takes_too_much_memory(module, does):
    ended = limits.run(module(does), seconds=60)
    assert (ended.code, ended.out) == (limits.NO_MEMORY, b"")


def test_a_process_ends_when_its_time_is_over(module, monkeypatch):
    slow = module("limits.begin(0.2)\nprint('begun', flush=True)\nwhile True: pass")
    heard = []
    ended = limits.run(slow, seconds=60, heard=heard.append)
    assert ended.code == limits.NO_TIME and [line.strip() for line in heard] == [b"begun"]
    monkeypatch.setattr(limits, "LATE", 0)
    # This one never looks at the clock.
    assert limits.run(module("import time; time.sleep(60)"), seconds=0.5).code == limits.NO_TIME


def test_what_a_process_says_when_it_breaks_is_kept_for_the_log(module):
    ended = limits.run(module("limits.begin(); print('half'); raise KeyError(45)"))
    assert ended.code == 1 and ended.out.strip() == b"half" and "KeyError: 45" in str(ended.said)
    assert limits.run(module("import os; os.abort()")).code not in (0, limits.NO_MEMORY, limits.NO_TIME)


def test_what_it_was_given_and_what_it_wrote_go_through_unchanged(module):
    does = (
        "import sys; limits.begin(); sys.stdout.buffer.write(('|'.join(sys.argv[1:]) + '\\n\\r\\n').encode())"
    )
    assert limits.run(module(does), "Più ♪.pdf", 3) == limits.Ended(0, "Più ♪.pdf|3\n\r\n".encode(), None)


@pytest.mark.skipif(sys.platform == "win32", reason="looks for a process as Linux and a Mac do")
def test_a_reader_ends_with_the_studio_that_started_it(module):
    reader = module("import os, time; limits.begin(60); print(os.getpid(), flush=True); time.sleep(60)")
    studio = (
        "import os; from music_maker.sheet import limits\n"
        f"limits.run({reader!r}, heard=lambda line: (os.write(1, line), os._exit(0)))"
    )
    said = subprocess.run([sys.executable, "-c", studio], capture_output=True, text=True, timeout=30)
    pid, end = int(said.stdout), time.monotonic() + 10
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    pytest.fail("the reader goes on alone")


# --- where a PDF is opened -----------------------------------------------------


@pytest.mark.parametrize("bomb", [packed_twice, wide_font])
def test_a_small_file_that_takes_all_the_memory_makes_no_song(tmp_path, bomb):
    file = bomb(tmp_path / "Song.pdf")
    assert file.stat().st_size < 20_000
    with pytest.raises(ImportFailed, match=f"^{limits.TOO_MUCH_MEMORY}$"):
        import_sheet(file, tmp_path / "workspace")
    assert not [*(tmp_path / "workspace").glob("*")]


def test_a_later_page_that_takes_all_the_memory_stops_the_run(tmp_path):
    sheet = import_sheet(wide_font(tmp_path / "Song.pdf", STAFF), tmp_path / "workspace")
    told = []
    with pytest.raises(SheetProblem, match=f"^{limits.TOO_MUCH_MEMORY}$"):
        song.to_run(sheet, lambda event: told.append(event.message)).run()
    assert "page 2 of 2" in told and not sheet.stage_dir("pages").exists()


def test_a_picture_of_a_page_that_takes_all_the_memory_is_not_drawn(tmp_path):
    with pytest.raises(strip.NotDrawn, match=f"^{limits.TOO_MUCH_MEMORY}$"):
        strip.draw(packed_twice(tmp_path / "Song.pdf"), 1, 0, None, 1400)


def test_a_page_that_takes_too_long_stops_the_run(tmp_path, monkeypatch):
    # The second page takes a minute.
    long = write(tmp_path / "Song.pdf", STAFF, "q Q " * 6_000_000)
    sheet = import_sheet(long, tmp_path / "workspace")
    monkeypatch.setenv(PAGE_SECONDS, "3")
    with pytest.raises(SheetProblem, match="^Page 2 takes more than 3 seconds to read.$"):
        song.to_run(sheet).run()


def test_a_whole_run_has_a_limit_too_and_says_so_with_its_code(tmp_path):
    sheet = import_sheet(write(tmp_path / "Song.pdf", STAFF), tmp_path / "workspace")
    command = [sys.executable, "-m", "music_maker.studio.worker", str(sheet.root)]
    for limit, code in (
        ({SHEET_SECONDS: "0.01"}, limits.NO_TIME),
        ({SHEET_MEMORY: str(1 << 20)}, limits.NO_MEMORY),
    ):
        with subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, env={**os.environ, **limit}
        ) as run:
            assert run.wait(60) == code


def test_an_honest_sheet_is_far_from_every_limit(tmp_path):
    """The one of these tests is a quarter of the usual."""
    file = write(tmp_path / "Song.pdf", *[f"{STAFF}\nBT /F1 12 Tf 100 200 Td (letters) Tj ET"] * 40)
    sheet = import_sheet(file, tmp_path / "workspace")
    song.to_run(sheet).run(until="pages")
    pages = read_json(sheet.stage_dir("pages") / "pages.json")
    assert [page["number"] for page in pages] == list(range(1, 41))
