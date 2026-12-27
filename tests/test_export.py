import copy
import shutil
import subprocess

import mido
import pytest
import soundfile as sf

from music_maker.project import Project, import_song
from music_maker.stages import export
from music_maker.stages.arrange import build
from music_maker.storage import write_json
from test_arrange import GUITAR, data_of, decision, grid_of, note, owned

needs_node = pytest.mark.skipif(
    not shutil.which("node") or not (export.EXPORTER / "node_modules").exists(), reason="run setup first"
)


@pytest.fixture
def score():
    notes = [note(i, i * 0.5, 45 + i) for i in range(12)]
    notes += [note(12 + i, 4 + i * 0.5 / 3, 60 + i) for i in range(6)]  # triplets
    notes += [note(18, 6.0, 64, length=1.9), note(19, 1.75, 67, length=1.0)]  # long and tied notes
    owners = owned(*["guitar"] * 6, *["bass"] * 6, *["winds"] * 6, "voice", "winds")
    pieces = ["kick", "snare", "hihat", "hihat_open", "crash", "ride", "toms"]
    drums = [
        {"id": i, "onset": i * 0.5, "piece": p, "confidence": 1, "accepted": True}
        for i, p in enumerate(pieces)
    ]
    return build(data_of(notes, drums), owners, decision(), grid_of(), "Prova è ♪")[0]


@needs_node
def test_guitar_pro_file_reads_back_equal(tmp_path, score):
    write_json(tmp_path / "score.json", score)
    export.write_gp(tmp_path / "score.json", tmp_path / "a.gp", None)
    found = export.read_gp(tmp_path / "a.gp")
    assert export.compare(score, found, with_audio=False) == []
    assert found["title"] == score["title"] and found["tracks"][0]["strings"] == list(GUITAR)


@needs_node
def test_audio_and_sync_points_survive_with_a_pickup(tmp_path, score):
    score["bar_times"] = [t - 0.4 for t in score["bar_times"]]  # the first bar starts before the recording
    write_json(tmp_path / "score.json", score)
    (tmp_path / "a.mp3").write_bytes(b"ID3" + bytes(5000))
    export.write_gp(tmp_path / "score.json", tmp_path / "a.gp", tmp_path / "a.mp3")
    found = export.read_gp(tmp_path / "a.gp")
    assert export.compare(score, found, with_audio=True) == []
    assert found["audio_bytes"] == 5003


def test_compare_notices_a_changed_note(score):
    found = {
        "title": score["title"],
        "bars": len(score["tempos"]),
        "beats_per_bar": 4,
        "audio_bytes": 0,
        "sync_ms": [],
        "tracks": score["tracks"],
    }
    assert export.compare(score, found, with_audio=False) == []
    broken = [dict(t) for t in score["tracks"]]
    broken[0]["bars"] = [[], *broken[0]["bars"][1:]]
    assert export.compare(score, {**found, "tracks": broken}, with_audio=False) == ["Guitar: bar 1 differs"]


def test_compare_notices_a_note_on_another_string(score):
    moved = copy.deepcopy(score["tracks"])
    first = next(n for bar in moved[0]["bars"] for beat in bar for n in beat["notes"])
    first["string"], first["fret"] = first["string"] + 1, first["fret"] + 5
    found = {
        "title": score["title"],
        "bars": len(score["tempos"]),
        "beats_per_bar": 4,
        "audio_bytes": 0,
        "sync_ms": [],
        "tracks": moved,
    }
    assert export.compare(score, found, with_audio=False) == ["Guitar: bar 1 differs"]


def test_midi_has_the_same_notes(tmp_path, score):
    export.write_midi(score, tmp_path / "a.mid")
    midi = mido.MidiFile(tmp_path / "a.mid")
    assert len(midi.tracks) == 1 + len(score["tracks"])
    for track, mine in zip(midi.tracks[1:], score["tracks"], strict=True):
        written = sorted(
            n.get("percussion", n.get("pitch"))
            for bar in mine["bars"]
            for b in bar
            for n in b["notes"]
            if not n["tie"]
        )
        assert sorted(m.note for m in track if m.type == "note_on") == written
        assert sum(m.type == "note_off" for m in track) == len(written)


def test_tempo_changes_stay_on_their_bar(tmp_path, score):
    score["tempos"] = [120.0, 120.0, 100.0, 100.0]
    export.write_midi(score, tmp_path / "a.mid")
    now, changes = 0, []
    for message in mido.MidiFile(tmp_path / "a.mid").tracks[0]:
        now += message.time
        if message.type == "set_tempo":
            changes.append((now, round(mido.tempo2bpm(message.tempo))))
    assert changes == [(0, 120), (2 * 4 * 480, 100)]


@pytest.mark.parametrize("rate, kept", [(44100, True), (48000, False)])
def test_embedded_audio_is_always_mp3_at_44100(tmp_path, rate, kept):
    song = tmp_path / "a.mp3"
    tone = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=r={rate}:d=2", str(song)]
    subprocess.run(tone, check=True)
    project = import_song(song, tmp_path / "workspace")
    audio = export.embedded_audio(project, tmp_path)
    assert (audio == project.original) is kept and sf.info(str(audio)).samplerate == 44100


@pytest.mark.parametrize("title", ["春" * 90, "ж" * 130, "a" * 150, "🎸" * 70])
def test_a_long_title_fits_the_name_of_a_file_whatever_its_letters(tmp_path, title):
    project = Project(tmp_path / "song")
    write_json(project.root / "project.json", {"title": title})
    results = project.stage_dir("export")
    results.mkdir(parents=True)
    for name in export.FILES:
        (results / name).write_text("the first tab")
    names = [p.name for p in export.publish(project, label=" (edit 12)")]
    # Linux allows 255 bytes, and a second file of the same name gets a number.
    assert all(
        len(name.encode()) <= 250 and title.startswith(name.split(" (")[0].split(".")[0]) for name in names
    )


def test_edited_export_is_kept(tmp_path):
    project = Project(tmp_path / "song")
    write_json(project.root / "project.json", {"title": "My: song"})
    results = project.stage_dir("export")
    results.mkdir(parents=True)

    def produce(text):
        for name in export.FILES:
            (results / name).write_text(text)
        return [p.name for p in export.publish(project)]

    assert produce("one") == ["My song.gp", "My song (no audio).gp", "My song.mid"]
    assert produce("two") == produce("one")  # untouched files are replaced
    (project.exports / "My song.gp").write_text("edited by hand")
    assert produce("three") == ["My song 2.gp", "My song (no audio).gp", "My song.mid"]
    assert (project.exports / "My song.gp").read_text() == "edited by hand"
