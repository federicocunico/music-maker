"""A song made from a sheet: import, steps, the question about its tracks, and the terminal.

The rules that read the page have their own tests: here stand-ins answer for them.
"""

import threading
import traceback
from concurrent.futures import ThreadPoolExecutor

import mido
import pytest

import fake_sheets
from fake_sheets import ASSUMED, PROPOSAL, STANDARD, TITLE, write_pdf
from music_maker import cli, doctor, project, settings, song, timing
from music_maker.checkpoints import change, load
from music_maker.edits import EditError
from music_maker.models import registry
from music_maker.pipeline import Decisions
from music_maker.project import ImportFailed, import_sheet, list_projects
from music_maker.sheet import importing, limits
from music_maker.stages import sheet as steps
from music_maker.storage import read_json, sha256_file
from music_maker.studio.worker import explain
from music_maker.timing import Times, Way
from test_cli import call
from test_export import needs_node
from test_sheet_page import STAFF, stream, write


@pytest.fixture
def rules(monkeypatch):
    """Stand-ins for the rules, and nothing that a sheet does not need."""
    fake_sheets.install(monkeypatch.setattr)

    def forbidden(*args, **kwargs):
        pytest.fail("a sheet asked for a model, ffmpeg or the graphics card")

    monkeypatch.setattr(registry, "muscriptor_access", forbidden)
    monkeypatch.setattr(registry, "device", forbidden)
    monkeypatch.setattr(doctor, "check_ffmpeg", forbidden)
    monkeypatch.setattr(project, "_program", forbidden)


@pytest.fixture
def sheet(tmp_path, monkeypatch, rules):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path / "workspace"))
    return import_sheet(write_pdf(tmp_path / "My sheet.pdf", 2), tmp_path / "workspace")


# --- import --------------------------------------------------------------------


def test_a_sheet_becomes_a_song_without_a_recording(sheet, tmp_path):
    source = tmp_path / "My sheet.pdf"
    assert sheet.name == "my-sheet" and not sheet.has_sound
    assert sha256_file(sheet.sheet) == sha256_file(source) == sheet.info["sha256"]
    assert sheet.info["pages"] == sheet.length == 2 and sheet.info["title"] == "My sheet"
    assert sheet.duration is None and list_projects(sheet.root.parent) == [sheet]


def test_the_same_sheet_twice_is_one_song_whatever_its_name(sheet, tmp_path):
    again = tmp_path / "My sheet (1).pdf"
    again.write_bytes(sheet.sheet.read_bytes())
    assert import_sheet(again, sheet.root.parent) == sheet
    other = import_sheet(
        write_pdf(tmp_path / "x.pdf", sharp="other").rename(tmp_path / "My sheet.pdf"), sheet.root.parent
    )
    assert other.name == "my-sheet-2"


def test_the_same_sheet_twice_at_once_under_two_names_is_one_song(tmp_path, monkeypatch):
    """A browser may send both copies of a folder at the same moment."""
    files = [write_pdf(tmp_path / name) for name in ("Song.pdf", "Song (1).pdf")]
    look, both = importing.look, threading.Barrier(2, timeout=30)

    def together(*asked):
        both.wait()  # neither has found the other by now
        return look(*asked)

    monkeypatch.setattr(importing, "look", together)
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(lambda file: import_sheet(file, tmp_path / "workspace"), files)
    assert first == second and [p.name for p in (tmp_path / "workspace").iterdir()] == [first.name]


def protected(path):
    """A PDF that says it is encrypted, with a key that no password was given for."""
    write_pdf(path)
    lock = b"<< /Filter /Standard /V 1 /R 2 /O <%s> /U <%s> /P -4 >>" % (b"41" * 32, b"42" * 32)
    path.write_bytes(
        path.read_bytes().replace(b"/Root 1 0 R", b"/Root 1 0 R /Encrypt %s /ID [<00> <00>]" % lock)
    )


def damaged(path):
    path.write_bytes(b"%PDF-1.4\nand then nothing that makes sense" * 20)


def not_a_pdf(path):
    path.write_bytes(b"a letter that was only named as one")


def without_staves(path):
    write_pdf(path, staves=False)


def scanned(path):
    write_pdf(path, 2, pictures=(1, 2))


@pytest.mark.parametrize(
    "make, said",
    [
        (protected, "password"),
        (damaged, "damaged"),
        (not_a_pdf, "not a PDF"),
        (without_staves, "No staff"),
        (scanned, "no staff"),
    ],
)
def test_what_cannot_be_read_creates_nothing_and_says_why(tmp_path, make, said):
    make(tmp_path / "song.pdf")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with pytest.raises(ImportFailed, match=said) as refused:
        import_sheet(tmp_path / "song.pdf", workspace)
    assert "song.pdf" in str(refused.value) and str(tmp_path) not in str(refused.value)
    assert list(workspace.iterdir()) == []


def test_only_so_many_pages_are_accepted(tmp_path):
    source = write_pdf(tmp_path / "long.pdf", 4)
    with pytest.raises(ImportFailed, match="4 pages.*up to 3"):
        import_sheet(source, tmp_path / "workspace", most_pages=3)
    assert not [*(tmp_path / "workspace").glob("*")]
    assert import_sheet(source, tmp_path / "workspace", most_pages=4).info["pages"] == 4


@pytest.mark.parametrize(
    "code, said", [(limits.NO_TIME, "song.pdf takes too long"), (limits.NO_MEMORY, "memory"), (-6, "damaged")]
)
def test_a_file_that_never_ends_or_brings_the_reader_down_is_refused(tmp_path, monkeypatch, code, said):
    details = limits.Said("the last words of the reader")
    monkeypatch.setattr(limits, "run", lambda *asked, **more: limits.Ended(code, b"", details))
    with pytest.raises(importing.Unreadable, match=said) as refused:
        importing.look([tmp_path / "song.pdf"], tmp_path / "original.pdf")
    # Kept for the log when nobody knows why.
    assert (refused.value.__cause__ is details) == (code == -6)


# --- steps ---------------------------------------------------------------------


@needs_node
def test_a_sheet_is_read_without_models_ffmpeg_or_graphics_card(sheet):
    outcome = song.to_run(sheet).run()
    assert outcome.waiting_for == "tracks" and fake_sheets.ran == ["staves"]
    assert sheet.info["title"] == TITLE and sheet.duration is None
    outcome = song.to_run(sheet).run(auto=True)
    assert outcome.waiting_for is None and fake_sheets.ran == ["staves", "notes", "arrange"]
    assert sheet.duration == pytest.approx(3.0)
    files = {f.name for f in sheet.stage_dir("export").iterdir()}
    assert files == {"song.gp", "song.mid", "manifest.json"}


@needs_node
def test_what_was_assumed_is_told_until_the_user_chooses(rules, tmp_path):
    source = write_pdf(tmp_path / "song.pdf", 2, pictures=(2,))
    sheet = import_sheet(source, tmp_path / "workspace")

    def assumed():
        return [item["what"] for item in read_json(sheet.stage_dir("arrange") / "report.json")["assumed"]]

    song.to_run(sheet).run(auto=True)
    assert assumed() == ["tempo", "page"]  # page 2 is a picture, and nobody can choose otherwise
    report = read_json(sheet.stage_dir("arrange") / "report.json")
    assert [d["reason"] for d in report["doubts"]].count("page") == 1
    assert report["doubtful"] == len(report["doubts"])
    Decisions(sheet).set("tracks", {**PROPOSAL["value"], "tempo": 90})
    song.to_run(sheet).run()
    assert assumed() == ["page"]


def test_a_page_that_was_not_read_is_a_place_to_check():
    systems = [{"page": 2}, {"page": 4}]
    bars = [{"system": 0}, {"system": 0}, {"system": 1}]
    staves = {"systems": systems, "bars": bars, "unread": [1, 3, 5]}
    doubts = steps.missing_pages(staves, {"tracks": [{"id": "t2"}]})
    assert [(d["id"], d["track"], d["bar"], d["reason"]) for d in doubts] == [
        ("p1", "t2", 0, "page"),
        ("p3", "t2", 1, "page"),
        ("p5", "t2", 2, "page"),
    ]
    assert "Page 3 could not be read" in doubts[1]["text"] and "after this bar" in doubts[1]["text"]


def test_what_was_assumed_of_a_track_goes_with_it():
    item = {"what": "tuning", "track": "t1", "text": ""}
    before = PROPOSAL["value"]
    assert steps.still_assumed(item, edited("capo t1 2"), before)
    assert not steps.still_assumed(item, edited("tuning t1 guitar-drop-d"), before)
    assert not steps.still_assumed(item, edited("remove t1"), before)


@needs_node
def test_another_answer_does_not_read_the_pages_again(sheet):
    song.to_run(sheet).run(auto=True)
    question = load(sheet, "tracks")
    value = change(sheet, "tracks", question.value, "tuning t1 guitar-drop-d", question.proposal)
    Decisions(sheet).set("tracks", value)
    outcome = song.to_run(sheet).run()
    assert outcome.ran == ["arrange", "export"] and outcome.reused == ["pages", "staves", "notes"]
    guitar = read_json(sheet.stage_dir("arrange") / "score.json")["tracks"][0]
    note = guitar["bars"][0][0]["notes"][0]
    assert (note["pitch"], note["string"], note["fret"]) == (38, 0, 0)


def test_what_is_heard_cannot_be_chosen_for_a_sheet(sheet):
    assert settings.configure(sheet, auto=True).auto is True
    for choice in ({"mode": "fast"}, {"harmony": True}, {"lighter": True}):
        with pytest.raises(settings.SettingsError, match="not heard"):
            settings.configure(sheet, **choice)
    assert song.checkpoints_of(sheet) == ("tracks",) and "tracks" not in song.CHECKPOINTS


def test_a_page_that_cannot_be_read_is_told_with_the_name_of_the_file(rules, tmp_path):
    packed = stream("0 0 m 9 9 l S", "/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Filter /NobodyKnows")
    file = write(tmp_path / "My sheet.pdf", STAFF, "/X1 Do", objects=[packed])
    sheet = import_sheet(file, tmp_path / "workspace")
    with pytest.raises(steps.SheetProblem) as told:
        song.to_run(sheet).run()
    assert explain(told.value) == "Page 2 of My sheet.pdf is damaged."
    assert "NobodyKnows" in "".join(traceback.format_exception(told.value))  # which goes to the log


def test_a_tempo_that_no_file_can_hold_is_brought_to_the_nearest_that_one_can():
    def held(*tempos):
        bars = [{"number": n, **({} if t is None else {"tempo": t})} for n, t in enumerate(tempos, 1)]
        proposal = {"value": {"tempo": next((t for t in tempos if t), 120)}, "assumed": []}
        steps.hold_tempos({"bars": bars}, proposal)
        told = [(a["what"], a["text"]) for a in proposal["assumed"]]
        return proposal["value"]["tempo"], [bar.get("tempo") for bar in bars], told

    assert held(None, None) == (120, [None, None], [])
    # As printed on real sheets: a fast one, and a half note at 208.
    assert held(450, None, 416) == (450, [450, None, 416], [])
    text = "Bar %d has a tempo of %d, which a tab cannot hold, so %d was taken."
    assert held(None, 3000, 90, 1) == (
        1000,
        [None, 1000, 90, 5],
        [("tempo", text % (2, 3000, 1000)), ("tempo of bar 4", text % (4, 1, 5))],
    )


@needs_node
@pytest.mark.parametrize("tempo", [steps.SLOWEST, steps.FASTEST])
def test_the_files_hold_every_tempo_that_can_be_answered(sheet, tempo):
    Decisions(sheet).set("tracks", {**PROPOSAL["value"], "tempo": tempo})
    song.to_run(sheet).run()  # the step that writes them compares them with the tab
    midi = mido.MidiFile(sheet.stage_dir("export") / "song.mid")
    [written] = [m for track in midi.tracks for m in track if m.type == "set_tempo"]
    assert mido.tempo2bpm(written.tempo) == pytest.approx(tempo)


def test_the_time_of_a_sheet_grows_with_its_pages_and_leaves_recordings_alone(tmp_path):
    times, sheets, recording = Times(tmp_path / timing.FILE), Way(sheet=True), Way()
    before = {s.name: times.expected(s.name, recording, 100) for s in song.STAGES}
    assert all(times.expected(s.name, sheets, 1) > 0 for s in song.SHEET_STAGES)
    for pages, seconds in ((2, 4), (4, 8)):
        times.learn("arrange", sheets, pages, seconds)
    assert times.expected("arrange", sheets, 10) == pytest.approx(20)
    assert {s.name: times.expected(s.name, recording, 100) for s in song.STAGES} == before


# --- the question --------------------------------------------------------------


def edited(*commands, value=PROPOSAL["value"]):
    """The answer after these commands, each checked as the terminal and the studio do."""
    from music_maker.edits import edit

    for command in commands:
        value = edit("tracks", value, command, PROPOSAL)
        if problem := steps.check(value, PROPOSAL):
            raise EditError(problem)
    return value


def tracks(*commands):
    return [(t["id"], t["name"], t["kind"], t["staves"], t["strings"]) for t in edited(*commands)["tracks"]]


def test_the_proposal_can_be_accepted_as_it_is():
    assert steps.check(PROPOSAL["value"], PROPOSAL) is None


def test_each_part_of_a_track_can_be_changed():
    value = edited("tempo 92,5", "rename t1 Lead guitar", "capo t1 2", "tuning t1 38,45,50,55,59,64")
    assert value["tempo"] == 92.5
    guitar = value["tracks"][0]
    assert (guitar["name"], guitar["capo"], guitar["strings"][0]) == ("Lead guitar", 2, 38)
    assert edited("kind t2 organ")["tracks"][1]["kind"] == "organ"
    # The tab still says which strings its frets are on.
    assert edited("kind t1 piano")["tracks"][0]["strings"] == STANDARD
    # What becomes a guitar gets strings, and what stops being one loses them.
    assert edited("kind t2 guitar")["tracks"][1]["strings"] == STANDARD
    assert edited("kind t2 guitar", "kind t2 piano")["tracks"][1]["strings"] is None
    assert PROPOSAL["value"]["tracks"][0]["name"] == "Guitar"  # the proposal stays as it was


def test_tracks_can_be_split_joined_and_left_out():
    assert tracks("split t2")[1:3] == [
        ("t2", "Piano", "piano", ["s3"], None),
        ("t4", "Piano 2", "piano", ["s4"], None),
    ]
    assert tracks("split t2", "join t4 t2")[1] == ("t4", "Piano 2", "piano", ["s3", "s4"], None)
    assert tracks("split t1")[:2] == [
        ("t1", "Guitar", "guitar", ["s1"], STANDARD),
        ("t4", "Guitar 2", "guitar", ["s2"], STANDARD),
    ]
    assert tracks("split t1", "tuning t4 guitar-drop-d", "join t1 t4")[0][4][0] == 38  # that of the tab
    assert [t[0] for t in tracks("remove t2")] == ["t1", "t3"]


@pytest.mark.parametrize(
    "commands, said",
    [
        (["tempo fast"], "not a number"),
        (["tempo 0"], "between 5 and 1000"),
        (["tempo nan"], "not a number"),
        (["tempo 1e999"], "not a number"),
        (["tuning t1 1e999"], "not a number"),
        (["capo t1 " + "9" * 5000], "not a fret"),
        (["kind t1 kazoo"], "Unknown instrument"),
        (["kind t1 drums"], "written on one staff, and have no tab"),
        (["kind t3 guitar"], "drums cannot stand for one of notes"),
        (["tuning t1 bass-standard"], "6 strings, and this tuning 4"),
        (["tuning t1 open-g"], "Unknown tuning"),
        (["tuning t3 guitar-standard"], "drums have no strings"),
        (["capo t1 99"], "from 0 to 24"),
        (["capo t1 nan"], "not a fret"),
        (["join t1 t2"], "at most two staves"),
        (["join t1 t1"], "Use:"),
        (["split t3"], "one staff only"),
        (["remove t9"], "There is no track 't9'"),
        (["remove t1", "remove t2", "remove t3"], "at least one track"),
        (["sing"], "Use:"),
    ],
)
def test_what_does_not_fit_the_sheet_is_refused(commands, said):
    with pytest.raises(EditError, match=said):
        edited(*commands)


@pytest.mark.parametrize(
    "answer",
    [
        None,
        [],
        {"tempo": 120},
        {"tempo": True, "tracks": PROPOSAL["value"]["tracks"]},
        {"tempo": 120, "tracks": ["t1"]},
        *(
            {"tempo": 120, "tracks": [{**PROPOSAL["value"]["tracks"][0], **wrong}]}
            for wrong in (
                {"id": None},
                {"name": " "},
                {"name": "x" * 500},
                {"staves": []},
                {"staves": ["s1", "s1"]},
                {"staves": ["s9"]},
                {"staves": [{}]},
                {"kind": ["guitar"]},
                {"strings": None},
                {"strings": ["E"] * 6},
                {"strings": 6},
                {"capo": "2"},
            )
        ),
        {"tempo": 120, "tracks": [{k: v for k, v in PROPOSAL["value"]["tracks"][1].items() if k != "capo"}]},
    ],
)
def test_an_answer_of_another_shape_is_refused_and_not_an_error(answer):
    assert steps.check(answer, PROPOSAL)


# --- terminal ------------------------------------------------------------------


@needs_node
def test_the_terminal_makes_the_tab_of_a_pdf(tmp_path, monkeypatch, rules):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path / "workspace"))
    said = call("run", str(write_pdf(tmp_path / "My sheet.pdf")), "--auto")
    assert "3 tracks, 2 bars, 18 notes" in said
    assert (
        "1 place to check" in said and "Guitar, bar 2: An unknown sign." in said and ASSUMED["text"] in said
    )
    exports = tmp_path / "workspace" / "my-sheet" / "exports"
    assert {f.name for f in exports.iterdir()} == {f"{TITLE}.gp", f"{TITLE}.mid", ".exported.json"}
    assert "every step was reused" in call("run", "my-sheet", "--auto")


@needs_node
def test_the_terminal_asks_about_the_tracks(sheet, monkeypatch):
    said = call("run", "my-sheet")
    assert "confirm the tracks" in said and "s1 (staff), s2 (tab)" in said and "guitar-standard" in said
    assert ASSUMED["text"] in said and "rows of staves 1" in said
    assert "pending" in call("status", "my-sheet")
    said = call("decide", "my-sheet", "tracks", "tempo 90", "remove t3")
    assert "Tempo: 90" in said and "Drums" not in said and ASSUMED["text"] not in said
    assert "2 tracks, 2 bars" in call("run", "my-sheet")
    assert "Finding staves and tracks" in call("status", "my-sheet") and "5/5" in call("status")
    assert "removed" in call("decide", "my-sheet", "tracks", "--reset")


@needs_node
def test_a_person_changes_the_tracks_while_the_sheet_is_read(sheet, monkeypatch):
    answers = iter(["kind t2 kazoo", "kind t2 organ", ""])
    monkeypatch.setattr(cli, "interactive", lambda: True)
    monkeypatch.setattr(cli.console, "input", lambda prompt: next(answers))
    assert "Unknown instrument 'kazoo'" in call("run", "my-sheet")
    assert Decisions(sheet).all()["tracks"]["tracks"][1]["kind"] == "organ"


def test_the_terminal_says_what_is_not_for_a_sheet(sheet):
    assert "only --auto" in call("run", "my-sheet", "--mode", "fast", code=1)
    assert "does not ask about the lineup" in call("decide", "my-sheet", "lineup", code=1)
    assert "no recording to measure" in call("reference", "my-sheet", code=1)
