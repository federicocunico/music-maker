"""What a sheet can say must reach the Guitar Pro file: the pieces of ``tests/sheets`` go there and back."""

import copy
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import mido
import pytest

from music_maker.project import Project
from music_maker.stages import export
from music_maker.storage import read_json, write_json
from test_export import needs_node

SHEETS = Path(__file__).with_name("sheets")
sys.path.append(str(SHEETS))  # where the scripts that make the pieces are

from notation import DROP_D, score_of, track  # noqa: E402
from pieces import PIECES, bass, drums, guitar, piano  # noqa: E402

RECORDING = Path(__file__).with_name("recording_score.json")
CONTENT = "Content/score.gpif"
# A piece, what is taken out of its file or changed there, and what must be said about it.
LOSSES = [
    ("guitar-signs", r'<Property name="PalmMuted">.*?</Property>', "", "bar 2: the palm mute is missing"),
    ("guitar-signs", r"<LetRing\s*/>", "", "bar 3: the let ring is missing"),
    ("guitar-signs", r"<AntiAccent>.*?</AntiAccent>", "", "bar 1: the ghost note is missing"),
    ("guitar-signs", r"<Accent>1</Accent>", "", "bar 1: the staccato is missing"),
    ("guitar-signs", r"<Accent>8</Accent>", "", "bar 1: the accent is missing"),
    ("guitar-signs", r"<Accent>8</Accent>", "<Accent>4</Accent>", "bar 1: the accent is different"),
    ("guitar-signs", r"<Vibrato>.*?</Vibrato>", "", "bar 2: the vibrato is missing"),
    (
        "guitar-signs",
        r'<Property name="HopoOrigin">.*?</Property>',
        "",
        "the hammer-on or pull-off is missing",
    ),
    ("guitar-signs", r'<Property name="Slide">.*?</Property>', "", "bar 5: the slide is missing"),
    ("guitar-signs", r"<Flags>16</Flags>", "<Flags>32</Flags>", "the slide into the note is different"),
    ("guitar-signs", r'<Property name="Bend.*?</Property>', "", "bar 7: the bend is missing"),
    ("guitar-signs", r"<HType>Pinch</HType>", "<HType>Artificial</HType>", "the harmonic is different"),
    ("guitar-signs", r'<Property name="Tapped">.*?</Property>', "", "the tapping is missing"),
    ("guitar-riff-drop-d", r'<Property name="Muted">.*?</Property>', "", "the dead note is missing"),
    ("guitar-riff-drop-d", r"<Section>.*?</Section>", "", "the section name is missing"),
    ("guitar-riff-drop-d", r"<DoubleBar\s*/>", "", "the double bar line is missing"),
    ("guitar-beat-signs", r'<Property name="PickStroke">.*?</Property>', "", "the pick stroke is missing"),
    ("guitar-beat-signs", r'<Property name="Brush">.*?</Property>', "", "the brush is missing"),
    ("guitar-beat-signs", r"<Tremolo>.*?</Tremolo>", "", "the tremolo is missing"),
    ("guitar-beat-signs", r"<Fadding>.*?</Fadding>", "", "the fade is missing"),
    ("guitar-beat-signs", r"<Whammy [^>]*/>", "", "the whammy bar is missing"),
    ("bass-slap", r'<Property name="Slapped">.*?</Property>', "", "the slap is missing"),
    ("bass-slap", r'<Property name="Popped">.*?</Property>', "", "the pop is missing"),
    ("guitar-grace-notes", r"<GraceNotes>.*?</GraceNotes>", "", "Guitar: bar 1 differs"),
    ("guitar-short-notes", r'<AugmentationDot count="2"\s*/>', "", "Guitar: bar 3 differs"),
    ("guitar-tuplets", r'<PrimaryTuplet num="7" den="4"\s*/>', "", "Guitar: bar 3 differs"),
    ("guitar-capo", r'(<Property name="CapoFret">\s*<Fret>)3', r"\g<1>0", "Guitar: different capo"),
    ("guitar-ties-and-repeats", r'<Tie origin="false" [^>]*/>', "", "Guitar: bar 2 differs"),
    ("guitar-ties-and-repeats", r'<Repeat start="true"[^>]*/>', "", "bar 1: the repeat start is missing"),
    ("guitar-ties-and-repeats", r'<Repeat start="false"[^>]*/>', "", "bar 4: the repeat end is missing"),
    ("guitar-ties-and-repeats", r'count="5"', 'count="4"', "bar 7: the repeat end is different"),
    (
        "guitar-ties-and-repeats",
        r"<AlternateEndings>.*?</AlternateEndings>",
        "",
        "bar 4: the ending is missing",
    ),
    ("guitar-times", r"<Time>7/8</Time>", "<Time>4/4</Time>", "bar 7: the time signature is different"),
    ("guitar-times", r"<Value>72 2</Value>", "<Value>73 2</Value>", "bar 4: the tempo is different"),
    ("guitar-keys", r"<AccidentalCount>-4<", "<AccidentalCount>-3<", "bar 5: the key is different"),
    ("viola-clefs", r"<Clef>C4</Clef>", "<Clef>G2</Clef>", "Viola: bar 3: the clef is different"),
    ("piano-two-staves", r"<Title>.*?</Title>", "<Title>Other</Title>", "different title"),
    ("piano-two-staves", r"<Program>0</Program>", "<Program>40</Program>", "Piano: different instrument"),
    ("guitar-signs", r"<HFret>3.2</HFret>", "<HFret>4</HFret>", "fret of the harmonic is different"),
]


def tune(*tracks: dict, times: dict | None = None, tempos: dict | None = None) -> dict:
    """A score made up on the spot, in 4/4 at 120 unless it says more."""
    return json.loads(json.dumps(score_of("Tune", list(tracks), times or {0: (4, 4)}, tempos or {0: 120})))


def written(score: dict, folder: Path) -> Path:
    write_json(folder / "score.json", score)
    export.write_gp(folder / "score.json", folder / "song.gp", None)
    return folder / "song.gp"


@pytest.mark.parametrize("name", PIECES)
def test_the_pieces_in_the_folder_are_those_of_the_script(name):
    assert read_json(SHEETS / f"{name}.json") == json.loads(json.dumps(PIECES[name]()))


@needs_node
@pytest.mark.parametrize("name", PIECES)
def test_every_piece_comes_back_as_it_was(name, tmp_path):
    score = read_json(SHEETS / f"{name}.json")
    tab = written(score, tmp_path)
    assert export.compare(score, export.read_gp(tab), with_audio=False) == []
    assert unpacked(tab) == unpacked(SHEETS / f"{name}.gp"), "Run tests/sheets/pieces.py again"


def unpacked(tab: Path) -> dict[str, str]:
    with zipfile.ZipFile(tab) as z:
        return {entry: hashlib.sha256(z.read(entry)).hexdigest() for entry in z.namelist()}


@needs_node
def test_the_last_step_can_be_done_twice(tmp_path):
    # A version that is saved without a change was already written once.
    for name in ("drums-groove", "guitar-signs", "guitar-ties-and-repeats"):
        tab = tmp_path / f"{name}.gp"
        tab.write_bytes((SHEETS / f"{name}.gp").read_bytes())
        before = export.read_gp(tab)
        for _ in range(2):
            export.write_as_guitar_pro(tab)
        assert export.read_gp(tab) == before


@needs_node
@pytest.mark.parametrize("name, sign, instead, said", LOSSES, ids=[loss[3] for loss in LOSSES])
def test_a_sign_lost_in_the_file_is_named(name, sign, instead, said, tmp_path):
    with zipfile.ZipFile(SHEETS / f"{name}.gp") as z:
        entries = {entry: z.read(entry) for entry in z.namelist()}
    text, changed = re.subn(sign, instead, entries[CONTENT].decode(), flags=re.S)
    assert changed
    with zipfile.ZipFile(tmp_path / "a.gp", "w") as z:
        for entry, content in {**entries, CONTENT: text}.items():
            z.writestr(entry, content)
    problems = export.compare(
        read_json(SHEETS / f"{name}.json"), export.read_gp(tmp_path / "a.gp"), with_audio=False
    )
    assert any(said in problem for problem in problems), problems


def test_every_sign_is_in_a_piece():
    """And so goes to the file and back in the tests above."""
    scores = [read_json(SHEETS / f"{name}.json") for name in PIECES]
    beats = [
        beat
        for score in scores
        for track in score["tracks"]
        for _, bars in export.voices_of(track)
        for bar in bars
        for beat in bar
    ]
    found = {name for beat in beats for name in beat} | {
        name for beat in beats for note in beat["notes"] for name in note
    }
    assert set(export.NOTE_SIGNS) | set(export.BEAT_SIGNS) | {"grace"} <= found
    assert set(export.MARKS) <= {name for score in scores for mark in score["marks"] for name in mark}
    assert {beat["tuplet"] for beat in beats} == {0, 3, 5, 6, 7, 9}
    assert {beat["value"] for beat in beats} == {1, 2, 4, 8, 16, 32, 64}


@needs_node
def test_a_recording_gives_the_file_it_gave_before_there_were_sheets(tmp_path):
    """The digests were taken with the exporter as it was before; a new alphaTab may change them."""
    before = read_json(RECORDING)
    tab = written(before["score"], tmp_path)
    export.write_midi(before["score"], tmp_path / "song.mid")
    midi = hashlib.sha256((tmp_path / "song.mid").read_bytes()).hexdigest()
    assert {**unpacked(tab), "song.mid": midi} == before["files"]


@needs_node
def test_an_unknown_drum_stops_the_export(tmp_path):
    score = tune(drums("4:kick kick kick kick"))
    score["tracks"][0]["bars"][0][0]["notes"][0]["drum"] = 1000
    with pytest.raises(export.ExportFailed, match="Error: Guitar Pro has no drum sound number 1000"):
        written(score, tmp_path)


@needs_node
def test_a_rest_for_the_whole_bar_lasts_the_bar_in_any_time(tmp_path):
    times = {0: (3, 4), 1: (7, 8), 2: (9, 8), 3: (2, 4), 4: (4, 4)}
    score = tune(guitar("4:0/6 0/6 0/6 | R | R | R | R"), times=times)
    bars = export.read_gp(written(score, tmp_path))["tracks"][0]["bars"]
    assert [sum(beat["ticks"] for beat in bar) for bar in bars] == [36, 42, 54, 24, 48]


def test_a_change_is_named_with_its_track_voice_and_bar():
    score = json.loads(json.dumps(PIECES["piano-voices-and-clefs"]()))
    found = {**score, "bars": len(score["tempos"]), "audio_bytes": 0, "sync_ms": []}
    assert export.compare(score, found, with_audio=False) == []
    broken = copy.deepcopy(found)
    broken["tracks"][0]["lower"]["bars"][1][0]["notes"][0]["pitch"] += 1
    broken["tracks"][0]["voices"][0][2] = []
    assert export.compare(score, broken, with_audio=False) == [
        "Piano, voice 2: bar 3 differs",
        "Piano, lower staff: bar 2 differs",
    ]


def test_what_only_a_careful_look_tells_is_noticed():
    score = json.loads(json.dumps(PIECES["piano-voices-and-clefs"]()))
    score["tracks"][0]["lower"].setdefault("clefs", ["F4"] * len(score["tempos"]))
    found = {**score, "bars": len(score["tempos"]), "audio_bytes": 0, "sync_ms": []}
    clef, late = copy.deepcopy(found), copy.deepcopy(found)
    clef["tracks"][0]["lower"]["clefs"][1] = "C4"
    late["tracks"][0]["bars"][0][-1]["start"] += 2
    assert export.compare(score, clef, with_audio=False) == [
        "Piano, lower staff: bar 2: the clef is different"
    ]
    assert export.compare(score, late, with_audio=False) == ["Piano: bar 1: a note starts at another time"]
    score = tune(drums("8:hat hat hat hat hat hat hat kick"))
    found = {**copy.deepcopy(score), "bars": 1, "audio_bytes": 0, "sync_ms": []}
    beats = found["tracks"][0]["bars"][0]
    beats[6]["notes"][0]["drum"] = 1000
    assert export.compare(score, found, with_audio=False) == ["Drums: bar 1: the drum sound is different"]
    beats[7]["notes"] = []
    assert export.compare(score, found, with_audio=False) == ["Drums: bar 1 differs"]


@needs_node
def test_every_note_is_written_with_the_sharp_or_flat_it_has(tmp_path):
    # In B flat major alphaTab writes B flat as A, and says that the key makes it one.
    for piece in ("piano-two-staves", "guitar-keys", "bass-five-strings"):
        with zipfile.ZipFile(written(read_json(SHEETS / f"{piece}.json"), tmp_path)) as z:
            notes = export.WRITTEN_NOTE.findall(z.read(CONTENT))
        assert notes
        for note in notes:
            pitches = re.findall(rb"<Step>(.)</Step><Accidental>(.*?)</Accidental><Octave>(-?\d+)", note)
            number = int(export.MIDI_NUMBER.search(note)[1])
            away = {accidental: by for by, accidental in export.ACCIDENTALS.items()}
            sounding, printed = (
                12 * int(octave) + export.STEPS[step] + away[sign] for step, sign, octave in pitches
            )
            assert sounding == number and printed - number in (0, 12), (piece, pitches)


@needs_node
@pytest.mark.parametrize("text", ["Rock ]]> roll", "Bell \x07 song", "<b> & 'c' \U0001f3b8"])
def test_any_title_and_name_gives_a_file_that_can_be_opened(text, tmp_path):
    score = tune(guitar("1:0/6", name="123456789\U0001f3b8" + text))
    score["title"], score["marks"] = text, [{"bar": 0, "section": text}]
    tab = written(score, tmp_path)
    with zipfile.ZipFile(tab) as z:
        ElementTree.fromstring(z.read(CONTENT))
    assert export.compare(score, export.read_gp(tab), with_audio=False) == []


@needs_node
def test_a_tenth_track_does_not_play_on_the_channel_of_the_drums(tmp_path):
    trombone = track("trombone", "Trombone", 57, "1:C3")
    score = tune(*(guitar("1:0/6", name=f"Guitar {n}") for n in range(9)), trombone, drums("1:kick"))
    tab = written(score, tmp_path)
    with zipfile.ZipFile(tab) as z:
        channels = re.findall(rb"<PrimaryChannel>(\d+)</PrimaryChannel>", z.read(CONTENT))
    assert channels.count(b"9") == 1 and channels[-1] == b"9"
    assert export.read_gp(tab)["tracks"][9]["clefs"] == ["F4"]
    midi = midi_of(score, tmp_path)
    assert [{m.channel for m in t if m.type == "note_on"} for t in midi.tracks[-2:]] == [{10}, {9}]


# --- the step --------------------------------------------------------------------


@needs_node
def test_a_sheet_gives_one_tab_and_no_audio(tmp_path, monkeypatch):
    def forbidden(*args):
        pytest.fail("a sheet has no recording")

    monkeypatch.setattr(export, "embedded_audio", forbidden)
    project = Project(tmp_path / "song")
    write_json(project.root / "project.json", {"title": "My sheet", "source": "sheet"})
    write_json(project.stage_dir("arrange") / "score.json", PIECES["band"]())
    out = project.stage_dir("export")
    out.mkdir(parents=True)

    class Context:
        stage = staticmethod(project.stage_dir)

        def report(self, fraction, message):
            assert "audio" not in message

    context = Context()
    context.project, context.out = project, out
    export.run(context)
    assert sorted(p.name for p in out.iterdir()) == ["song.gp", "song.mid"]
    assert list(export.files_of(project)) == ["song.gp", "song.mid"]
    assert [p.name for p in export.publish(project)] == ["My sheet.gp", "My sheet.mid"]


# --- MIDI ------------------------------------------------------------------------


def midi_of(score: dict, folder: Path) -> mido.MidiFile:
    export.write_midi(score, folder / "a.mid")
    return mido.MidiFile(folder / "a.mid")


def notes_of(track: mido.MidiTrack) -> list[tuple[int, int, int]]:
    """Start, end and pitch of each note, in ticks."""
    now, down, notes = 0, {}, []
    for message in track:
        now += message.time
        if message.type == "note_on":
            assert message.note not in down, "struck again before it was let go"
            down[message.note] = now
        elif message.type == "note_off":
            notes.append((down.pop(message.note), now, message.note))
    assert not down
    return sorted(notes)


def test_midi_follows_the_times_and_the_tempos(tmp_path):
    score = tune(
        guitar("8:0/6 0/6 0/6 0/6 0/6 0/6 0/6 | 4:0/6 0/6 | 8:0/6 0/6 0/6 0/6 0/6 0/6"),
        times={0: (7, 8), 1: (2, 4), 2: (6, 8)},
        tempos={0: 120, 2: 90},
    )
    midi = midi_of(score, tmp_path)
    now, said = 0, []
    for message in midi.tracks[0]:
        now += message.time
        if message.type == "time_signature":
            said.append((now, message.numerator, message.denominator))
        elif message.type == "set_tempo":
            said.append((now, round(mido.tempo2bpm(message.tempo))))
    assert said == [(0, 7, 8), (0, 120), (1680, 2, 4), (2640, 6, 8), (2640, 90)]
    starts = [start for start, _, _ in notes_of(midi.tracks[1])]
    assert starts == [*range(0, 1680, 240), 1680, 2160, *range(2640, 4080, 240)]


def test_midi_plays_every_voice_and_the_lower_staff(tmp_path):
    score = tune(piano("2:C5 D5", {"bars": "1:C3"}, voices=["4:E4 r C5 r"]))
    # Voice 2 strikes the C again after voice 1 has let it go.
    assert notes_of(midi_of(score, tmp_path).tracks[1]) == [
        (0, 480, 64),
        (0, 960, 72),
        (0, 1920, 48),
        (960, 1440, 72),
        (960, 1920, 74),
    ]


def test_midi_grace_notes_come_before_the_beat_and_dead_notes_are_short(tmp_path):
    line = guitar("4:0/6 8g:2/4 4:4/4 x/5 0/6[staccato] | 4:~0/6 r 2:r", DROP_D)
    notes = notes_of(midi_of(tune(line), tmp_path).tracks[1])
    assert notes == [(0, 480, 38), (420, 480, 52), (480, 960, 54), (960, 1020, 45), (1440, 2400, 38)]


def test_midi_a_ghost_note_is_soft_an_accent_loud_and_staccato_short(tmp_path):
    line = guitar("4:0/6 0/6[ghost] 0/6[accent=1] 0/6[accent=2] | 4:0/6[staccato] r 2:r")
    track = midi_of(tune(line), tmp_path).tracks[1]
    loud = [m.velocity for m in track if m.type == "note_on"]
    assert loud[1] < loud[0] == loud[4] < loud[2] < loud[3]
    assert notes_of(track)[-1][:2] == (1920, 1920 + 240)


def test_midi_a_song_can_begin_with_a_grace_note(tmp_path):
    notes = notes_of(midi_of(tune(bass("8g:3/4 4:5/4 r 2:r")), tmp_path).tracks[1])
    assert [note[:2] for note in notes] == [(0, 60), (60, 480)]


# --- the drawn sheets ------------------------------------------------------------


def test_every_piece_is_drawn_with_the_place_of_its_bars():
    drawn = sorted((SHEETS / "drawn").glob("*.pdf"))
    about = {path: read_json(path.with_suffix(".json")) for path in drawn}
    assert {sheet["piece"] for sheet in about.values()} == set(PIECES)
    for path, sheet in about.items():
        bars = len(read_json(SHEETS / f"{sheet['piece']}.json")["tempos"])
        assert [bar["bar"] for bar in sheet["bars"]] == list(range(bars)), path.name
    assert sum(path.stat().st_size for path in drawn) < 3_000_000
