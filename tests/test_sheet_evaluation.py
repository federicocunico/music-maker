"""Measuring how sheets are read, on folders of invented ones."""

import json
import shutil
import subprocess
from functools import partial
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fake_scores import SHEETS
from music_maker import cli
from music_maker.evaluation import sheet_figures, sheets
from music_maker.evaluation.sheet_bars import Shown, compare
from music_maker.evaluation.sheet_figures import markdown, tables, wrong_bars
from music_maker.evaluation.sheet_marks import compare_strings

RECORD, OF_PICTURES = (sheet_figures.RECORD.format(how) for how in ("", sheets.As(200)))
ROOT = Path(__file__).parents[1]
TIES = "guitar-ties-and-repeats-staff-bravura"


@pytest.fixture
def folder(tmp_path):
    """Makes a folder with some of the invented sheets, and more in their descriptions."""

    def make(*names, **more):
        for name in names:
            about = json.loads((SHEETS / "drawn" / f"{name}.json").read_text()) | more
            shutil.copy(SHEETS / "drawn" / f"{name}.pdf", tmp_path)
            shutil.copy(SHEETS / f"{about['piece']}.json", tmp_path)
            (tmp_path / f"{name}.content.json").write_text(json.dumps(about))
        return tmp_path

    return make


@pytest.fixture
def evaluate(monkeypatch):
    """Runs the command in this process, where a rule can be replaced."""
    monkeypatch.setattr(sheets, "measure", partial(sheets.measure, processes=1))
    monkeypatch.setenv("COLUMNS", "200")

    def run(folder, *options):
        return CliRunner().invoke(cli.app, ["evaluate", "--sheets", str(folder), *options])

    return run


def outcomes(folder):
    return list(sheets.measure(sheets.sheets_in(folder)[0], processes=1))


def rows(found, title):
    return {row[0]: row[1:] for name, _, rows in tables(found) if name == title for row in rows}


# --- the tables ------------------------------------------------------------------------


def test_the_figures_by_kind_of_track_and_of_sheet(folder):
    found = outcomes(folder("band-both", "guitar-scales-tab"))
    bars = rows(found, "Sheets, by bar")
    assert (
        bars["guitar, staff and tab"] == bars["bass, staff and tab"] == ["10", "10", "100.00%", "0", "0", "0"]
    )
    assert bars["guitar, tab alone"][:3] == ["16", "16", "100.00%"]
    assert bars["piano, staff"][:3] == ["20", "20", "100.00%"]  # it has two staves
    assert int(bars["all"][0]) == sum(int(row[0]) for name, row in bars.items() if name != "all")
    elements = rows(found, "Sheets, by element")
    notes, rests, tuplets, _, pitches, strings, *_ = elements["guitar, tab alone"]
    assert notes == strings == "90" and rests == tuplets == pitches == ""  # they are not on the page
    assert elements["drums, staff"][0] == elements["drums, staff"][6] != ""


def test_sheets_kept_apart_have_their_own_tables(folder):
    folder("guitar-capo-both", kept_apart=True)
    found = outcomes(folder("guitar-scales-tab"))
    assert list(rows(found, "Sheets, by bar")) == ["guitar, tab alone", "all"]
    apart = rows(found, "Kept apart from the writing of the rules, by bar")
    assert list(apart) == ["guitar, staff and tab", "all"]


def test_a_sheet_that_stops_the_rules_is_all_wrong(folder, monkeypatch):
    def stop(path, *more):
        if "capo" in path.name:
            raise ValueError("a new kind of page")
        return read(path, *more)

    read = sheets.read
    monkeypatch.setattr(sheets, "read", stop)
    found = outcomes(folder("guitar-capo-both", "guitar-scales-tab"))
    assert rows(found, "Sheets, by bar")["guitar, staff and tab"] == ["6", "0", "0.00%", "0", "6", "0"]
    assert rows(found, "Sheets, by bar")["guitar, tab alone"][:2] == ["16", "16"]
    [line] = wrong_bars(found, marked=False)
    assert line == "guitar-capo-both.pdf, every bar: not read, ValueError: a new kind of page"


def test_an_instrument_written_in_its_own_key_is_compared_as_it_sounds(folder):
    here = folder("viola-clefs-staff")
    content = json.loads((here / "viola-clefs.json").read_text())
    for note_ in (n for bar in content["tracks"][0]["bars"] for beat_ in bar for n in beat_["notes"]):
        note_["pitch"] -= 2
    (here / "viola-clefs.json").write_text(json.dumps(content))
    [found] = outcomes(here)
    assert found.in_own_key == 1 and found.wrong == []


def test_marked_bars_are_counted_apart_from_the_others(folder):
    """Two numbers on one string, on a tab with stems only: known to be wrong, and marked."""
    found = outcomes(folder("guitar-ties-and-repeats-stems"))
    right, _, marked, not_marked, _ = rows(found, "Sheets, by bar")["all"][1:]
    assert int(marked) == len(wrong_bars(found, marked=True)) > 0
    assert not_marked == "0" and wrong_bars(found, marked=False) == []
    assert int(right) + int(marked) == 15


def test_what_stands_around_the_notes_is_compared(folder):
    here = folder(TIES)
    content = json.loads((here / "guitar-ties-and-repeats.json").read_text())
    bars = len(content["times"])
    first, *others = content["marks"]  # a repeat begins there
    content["times"][2] = [3, 4]
    content["tempos"][:2] = [None, 90]  # it is not known where the first one is null
    content["marks"] = [{"bar": 1, "section": "Lost"}, *others]
    del content["keys"]
    (here / "guitar-ties-and-repeats.json").write_text(json.dumps(content))
    [row] = rows(outcomes(here), "Around the notes").values()
    times, keys, tempo, repeats, _, sections = row
    assert (times, keys, tempo) == (f"{bars - 1} -1", "", f"{bars - 2} -1")
    assert first == {"bar": 0, "repeat_start": True} and repeats.endswith(" +1") and "-1" in sections


def test_the_tunings_that_nobody_corrected_are_counted_apart(folder):
    """The bars are read with the known strings, so they do not show it."""
    here = folder("guitar-scales-tab", "guitar-capo-both")
    content = json.loads((here / "guitar-scales.json").read_text())
    content["tracks"][0]["strings"] = [38, 45, 50, 55, 59, 64]  # the sheet prints another tuning
    (here / "guitar-scales.json").write_text(json.dumps(content))
    found = outcomes(here)
    right, assumed, wrong = rows(found, "Strings and capo, before anyone corrects them")["used for the rules"]
    assert (right, assumed, wrong) == ("1", "0", "1")
    assert compare_strings([{"strings": [1], "capo": 2}], answer_with([1], 0), True) == [0, 0, 1]
    assert compare_strings([{"strings": [1], "capo": 2}], answer_with([1], 0), False) == [1, 0, 0]
    assert compare_strings([{"strings": [2], "capo": 0}], answer_with([1], 0, "tuning"), True) == [0, 1, 0]


def answer_with(strings, capo, *assumed):
    said = [{"what": what, "track": "t1"} for what in assumed]
    return {"assumed": said, "value": {"tracks": [{"id": "t1", "strings": strings, "capo": capo}]}}


def test_a_folder_that_is_not_as_it_should_be(folder, evaluate):
    result = evaluate(folder())
    assert result.exit_code == 1 and "docs/evaluation.md" in result.output
    result = evaluate(folder("guitar-scales-tab", layout="numbers"))
    assert result.exit_code == 1 and "It must be one of: both, staff, stems, tab" in result.output


def test_a_sample_comes_from_all_over_the_folder():
    found, others = sheets.sheets_in(SHEETS)
    assert len(found) == len(list((SHEETS / "drawn").glob("*.pdf"))) and others == 0
    some = sheets.spread(found, 5)
    assert len(some) == 5 and some[0] is found[0] and some[-1] in found[-10:]
    assert sheets.spread(found, 1000) == found


# --- the record ------------------------------------------------------------------------


def test_a_rule_that_harms_is_named(folder, evaluate, monkeypatch):
    here = folder(TIES, "guitar-scales-tab")
    result = evaluate(here)
    assert result.exit_code == 0 and "--record" in result.output and not (here / RECORD).exists()
    assert evaluate(here, "--record").exit_code == 0
    result = evaluate(here)
    assert result.exit_code == 0 and "Nothing is worse than recorded." in result.output

    monkeypatch.setattr("music_maker.sheet.ties.join", lambda *_: None)
    result = evaluate(here)
    assert result.exit_code == 1
    after = result.output.split("Worse than recorded:")[1]
    assert "guitar, staff: bars entirely right 15 of 15 before" in after
    assert "guitar, staff: ties" in after and "pitches" not in after and "tab alone" not in after
    # The page shows nothing that would raise a doubt.
    assert "Wrong, and not marked:" in result.output
    assert f"{TIES}.pdf, bar 2, Guitar: ties" in result.output


def test_a_rule_that_harms_the_times_is_named_too(folder, evaluate, monkeypatch):
    here = folder(TIES)
    evaluate(here, "--record")
    monkeypatch.setattr("music_maker.sheet.marks.read_endings", lambda *_: [])
    result = evaluate(here)
    assert result.exit_code == 1 and "around the notes: endings 4 of 4 before, 0 of 4 now" in result.output


def test_a_sample_is_compared_with_the_same_sheets_only(folder, evaluate, monkeypatch):
    here = folder(TIES, "guitar-scales-tab")
    evaluate(here, "--record")
    before = json.loads((here / RECORD).read_text())
    monkeypatch.setattr("music_maker.sheet.ties.join", lambda *_: None)
    result = evaluate(here, "--number", "1")  # the first by its name, which has no ties
    assert result.exit_code == 0 and "Nothing is worse than recorded." in result.output
    evaluate(here, "--number", "1", "--record")
    assert json.loads((here / RECORD).read_text()) == before
    assert evaluate(here).exit_code == 1


def test_the_same_sheets_as_pictures_have_figures_of_their_own(folder, evaluate, monkeypatch):
    here, seen = folder("guitar-scales-tab"), []
    evaluate(here, "--record")
    before = (here / RECORD).read_text()
    read = sheets.read_pdf
    monkeypatch.setattr(
        sheets, "read_pdf", lambda path, **more: seen.append((path, more)) or read(path, **more)
    )
    result = evaluate(here, "--pictures", "200", "--jpeg", "90")
    assert result.exit_code == 0 and "No figures are recorded" in result.output
    # It was a picture that was read, and as well as what it is a picture of.
    [(path, more)] = seen
    assert path.parent != here and more["picture"]
    line = next(line for line in result.output.splitlines() if "guitar, tab alone" in line)
    assert line.replace("│", " ").split()[3:6] == ["16", "16", "100.00%"]
    assert evaluate(here, "--pictures", "200", "--record").exit_code == 0
    assert (here / OF_PICTURES).exists() and (here / RECORD).read_text() == before


def test_the_tables_name_no_sheet(folder, evaluate, tmp_path_factory):
    here, report = folder("guitar-scales-tab"), tmp_path_factory.mktemp("report") / "tables.md"
    evaluate(here, "--report", str(report))
    text = report.read_text()
    assert "| guitar, tab alone | 16 | 16 | 100.00% | 0 | 0 | 0 |" in text and "scales" not in text
    assert text == markdown(outcomes(here))


def test_private_sheets_and_their_figures_are_not_listed_by_git():
    def git(*words):
        return subprocess.run(["git", "-C", str(ROOT), *words], capture_output=True, text=True, timeout=60)

    if shutil.which("git") is None or git("rev-parse", "--is-inside-work-tree").returncode:
        pytest.skip("not a working copy")
    listed = git("ls-files", "--cached", "--others", "--exclude-standard", "data").stdout.split()
    assert listed == ["data/.gitkeep"]
    hidden = [
        "data/sheets/songs/a.pdf",
        "data/sheets/a.content.json",
        f"data/sheets/{RECORD}",
        f"tests/sheets/{RECORD}",
        f"data/sheets/{OF_PICTURES}",
    ]
    assert git("check-ignore", *hidden).stdout.split() == hidden


# --- one bar ---------------------------------------------------------------------------


def beat(start, *notes, value=4, **more):
    return {"value": value, "dots": 0, "tuplet": 0, "start": start, "notes": list(notes), **more}


def note(fret, string=1, **more):
    return {"string": string, "fret": fret, "pitch": 45 + fret, "tie": False, **more}


BOTH, TAB = Shown(staff=True, tab=True), Shown(staff=False, tab=True)


def test_a_wrong_fret_is_one_missed_and_one_invented():
    found = compare([[beat(0, note(3)), beat(12, note(5))]], [[beat(0, note(3)), beat(12, note(7))]], BOTH)
    assert found.reason == "pitches, strings"
    assert found.counts["notes"] == [2, 0, 0] and found.counts["strings"] == [1, 1, 1]


def test_a_note_that_was_lost_leaves_a_rest():
    found = compare([[beat(0, note(3)), beat(12, note(5))]], [[beat(0, note(3)), beat(12)]], TAB)
    assert found.reason == "notes, strings"
    assert found.counts["notes"] == [1, 1, 0] and found.counts["rests"] == [0, 0, 1]


def test_lengths_that_are_not_on_the_page_are_not_asked_for():
    known = [[beat(0, note(3), value=2), beat(24, note(5), value=2)]]
    read = [[beat(0, note(3)), beat(12, note(5)), beat(24, value=2)]]
    assert compare(known, read, TAB).reason == "notes, strings"
    unsure = Shown(staff=False, tab=True, lengths=False)
    assert compare(known, read, unsure).reason is None
    assert compare(known, [[beat(0, note(5)), beat(12, note(3))]], unsure).reason == "strings"


def test_a_note_in_the_other_voice_is_wrong():
    high, low = [beat(0, note(3, 4)), beat(12, note(5, 4))], [beat(0, note(0, 0)), beat(12, note(2, 0))]
    swapped = [[high[0], low[1]], [low[0], high[1]]]
    assert compare([high, low], [high, low], TAB).reason is None
    assert compare([high, low], swapped, TAB).reason == "voices"


def test_rests_that_are_not_printed_are_not_counted():
    known = [[beat(0, note(3), value=1)], [beat(0, value=2, hidden=True), beat(24, note(0, 0), value=2)]]
    read = [known[0], [beat(0), beat(12), known[1][1]]]
    assert compare(known, read, TAB).counts["rests"] == [0, 0, 0]


def test_signs_count_where_the_page_shows_them():
    known = [[beat(0, note(3, palm=True, staccato=True), slap=True)]]
    read = [[beat(0, note(3, palm=True, vibrato=1))]]
    assert compare(known, read, TAB).counts["signs"] == [1, 1, 1]  # slap missed, vibrato invented
    assert compare(known, read, BOTH).counts["signs"] == [1, 2, 1]  # and staccato, printed on a staff only
    without = Shown(staff=True, tab=True, left_out=frozenset(("staccato", "slap")))
    assert compare(known, read, without).counts["signs"] == [1, 0, 1]


def test_a_sheet_with_one_cross_can_only_mean_a_crash():
    crash, splash, hat = ({"drum": drum, "tie": False} for drum in (49, 55, 42))
    drums = Shown(staff=True, tab=False, drums=True)
    assert compare([[beat(0, crash)]], [[beat(0, splash)]], drums).reason == "drums"
    plain = Shown(staff=True, tab=False, drums=True, plain_crosses=True)
    # A cross on the first ledger line is a crash, whatever the tab had there, and nothing else.
    assert compare([[beat(0, crash)]], [[beat(0, crash)]], plain).reason is None
    assert compare([[beat(0, splash)]], [[beat(0, crash)]], plain).reason is None
    assert compare([[beat(0, crash)]], [[beat(0, splash)]], plain).reason == "drums"
    assert compare([[beat(0, crash)]], [[beat(0, hat)]], plain).reason == "drums"
