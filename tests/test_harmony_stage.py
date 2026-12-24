"""The harmony track as a step of processing: only for songs that ask for it."""

import pytest

from fakes import RATE, FakeTranscriber, install, plain_song
from music_maker import harmony, settings, song
from music_maker.audio import write_audio
from music_maker.pipeline import MANIFEST
from music_maker.project import import_song
from music_maker.stages import export
from music_maker.storage import read_json, sha256_file, write_json
from music_maker.studio import review
from test_export import needs_node


@pytest.fixture
def project(tmp_path, monkeypatch):
    install(monkeypatch.setattr, plain_song())
    monkeypatch.setattr(FakeTranscriber, "passes", 0)
    write_audio(tmp_path / "Tune.wav", plain_song().mix, RATE)
    return import_song(tmp_path / "Tune.wav", tmp_path / "workspace")


def tracks(path):
    return [t["name"] for t in export.read_gp(path)["tracks"]]


def chords(path):
    """The notes of the harmony track, which is the last one."""
    score = harmony.read_gp(path)
    last = len(score.tracks) - 1
    return [(n.bar, n.start, n.pitch) for n in score.notes if n.track == last]


def prints(project):
    return {
        stage.name: read_json(project.stage_dir(stage.name) / MANIFEST)["fingerprint"]
        for stage in song.STAGES
    }


def test_without_the_track_the_stages_are_those_songs_were_made_with(project):
    assert song.stages_of(False) is song.STAGES and song.stages_of(False, False) is song.STAGES
    names = [s.name for s in song.stages_of(False, True)]
    assert names == [*[s.name for s in song.STAGES][:-1], "harmony", "techniques"]
    assert song.stages_of(True, True)[-2].name == "harmony"
    pipeline = song.make_pipeline(project)
    assert pipeline.stages is song.STAGES and "voicing" not in pipeline.settings
    assert not (project.root / "settings.json").exists()  # nothing was chosen, nothing saved


@needs_node
def test_turned_on_later_only_the_harmony_runs_and_the_tabs_get_the_track(project):
    first = song.make_pipeline(project).run(auto=True)
    before = prints(project)
    plain = {name: sha256_file(project.stage_dir("export") / name) for name in export.FILES}
    saved = project.root / "edits" / "1.gp"  # where the studio keeps saved versions
    saved.parent.mkdir()
    saved.write_bytes(b"PK")

    again = song.make_pipeline(project, harmony=True).run(auto=True)
    assert again.ran == ["harmony"] and again.reused == first.ran
    assert prints(project) == before
    with_audio, without_audio, midi = export.publish(project)
    assert tracks(with_audio) == [*tracks(project.stage_dir("export") / "song.gp"), "Harmony"]
    assert tracks(without_audio)[-1] == "Harmony"
    assert export.read_gp(with_audio)["audio_bytes"] and not export.read_gp(without_audio)["audio_bytes"]
    assert sha256_file(midi) == plain["song.mid"]
    # The export and the file the editor opens are those of before, without the track.
    assert {name: sha256_file(project.stage_dir("export") / name) for name in export.FILES} == plain
    assert "Harmony" not in tracks(review.version_file(project, review.GENERATED))
    assert saved.read_bytes() == b"PK"
    assert (project.stage_dir("harmony") / "chords.txt").read_text(encoding="utf-8").startswith("Key: ")


@needs_node
def test_the_shapes_rerun_only_the_harmony_and_a_later_run_keeps_the_choice(project):
    song.make_pipeline(project, harmony=True).run(auto=True)
    jazz = chords(project.stage_dir("harmony") / "song.gp")
    changed = song.make_pipeline(project, voicing="standard").run(auto=True)
    assert changed.ran == ["harmony"]
    assert chords(project.stage_dir("harmony") / "song.gp") != jazz
    chart = (project.stage_dir("harmony") / "chords.txt").read_text(encoding="utf-8")
    assert "Shapes: standard" in chart.splitlines()[0]

    later = song.make_pipeline(project, mode="quality")
    assert later.settings["voicing"] == "standard" and later.run(auto=True).ran == []
    assert read_json(project.root / "settings.json")["harmony"] is True

    off = song.make_pipeline(project, harmony=False)
    assert "harmony" not in [s.name for s in off.stages] and off.run(auto=True).ran == []
    with_audio, without_audio, _ = export.publish(project)
    assert "Harmony" not in tracks(with_audio) and "Harmony" not in tracks(without_audio)


def test_unknown_shapes_are_refused(project):
    with pytest.raises(ValueError, match="jazz or standard"):
        settings.configure(project, harmony=True, voicing="folk")
    assert not (project.root / "settings.json").exists()


@needs_node
def test_an_edited_version_gets_chords_from_its_own_notes(project, tmp_path):
    song.make_pipeline(project, harmony=True).run(auto=True)
    score = read_json(project.stage_dir("arrange") / "score.json")
    guitar = next(t for t in score["tracks"] if t["id"] == "guitar")
    for bar in guitar["bars"]:
        for beat in bar:
            for note in beat["notes"]:  # the guitar plays everything a fourth higher
                note["pitch"] += 5
                note["fret"] += 5
    write_json(tmp_path / "edited.json", score)
    edits = project.root / "edits"
    edits.mkdir()
    export.write_gp(tmp_path / "edited.json", edits / "1.gp", None)
    sync = [{"barIndex": 0, "barPosition": 0, "barOccurence": 0, "millisecondOffset": 0}]
    write_json(edits / "1.json", {"created": "", "score": "", "sync": sync, "review": {"marks": []}})

    with_audio, without_audio, midi = review.export_version(project, "1")
    assert tracks(with_audio)[-1] == "Harmony" and tracks(without_audio)[-1] == "Harmony"
    assert export.read_gp(with_audio)["audio_bytes"]
    assert "Harmony" not in [t.name for t in harmony.read_gp(edits / "1.gp").tracks]  # the version itself
    assert chords(without_audio) != chords(project.stage_dir("harmony") / "song-no-audio.gp")
    assert midi.suffix == ".mid"
