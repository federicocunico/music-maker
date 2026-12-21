"""Measuring accuracy: metrics, references and the comparison of configurations."""

import numpy as np
import pytest

from music_maker.evaluation.metrics import class_of_program, score


def riff(track="bass", shift=0.0, transpose=0):
    pitches = [40, 43, 45, 47, 45, 43, 40, 38]
    return [
        {"onset": i * 0.25 + shift, "offset": i * 0.25 + 0.2 + shift, "pitch": p + transpose, "track": track}
        for i, p in enumerate(pitches)
    ]


def test_right_notes_score_one():
    result = score(riff(), riff())
    assert result.with_tracks.f1 == result.without_tracks.f1 == 1.0
    assert result.octave_errors == 0


def test_wrong_track_counts_only_with_tracks():
    reference = riff("bass") + riff("guitar", transpose=24)
    found = riff("bass") + riff("keys", transpose=24)
    result = score(reference, found)
    assert result.without_tracks.f1 == 1.0
    assert result.with_tracks.f1 == pytest.approx(0.5)
    assert result.tracks["guitar"].recall == 0 and result.tracks["keys"].precision == 0


def test_an_octave_off_is_wrong_and_counted_apart():
    found = riff()
    found[2] = {**found[2], "pitch": found[2]["pitch"] + 12}
    found[5] = {**found[5], "pitch": found[5]["pitch"] - 12}
    result = score(riff(), found)
    assert result.without_tracks.right == 6
    assert result.octave_errors == 2
    assert result.octave_share == pytest.approx(2 / 8)


@pytest.mark.parametrize(("late", "right"), [(0.03, 8), (0.049, 8), (0.08, 0)])
def test_late_onsets_are_right_within_50_ms(late, right):
    assert score(riff(), riff(shift=late)).without_tracks.right == right


def test_drums_have_their_own_row_and_stay_out_of_the_totals():
    kick = [{"onset": i * 0.5, "offset": i * 0.5 + 0.05, "pitch": 36, "track": "drums"} for i in range(4)]
    result = score(riff() + kick, riff())
    assert result.tracks["drums"].recall == 0
    assert result.with_tracks.f1 == result.without_tracks.f1 == 1.0


def test_programs_map_to_classes():
    assert [class_of_program(p) for p in (0, 19, 29, 33, 48, 53, 61, 66, 81)] == [
        "keys", "keys", "guitar", "bass", "strings", "voice", "winds", "winds", "keys",
    ]  # fmt: skip
    assert class_of_program(0, percussion=True) == "drums"


def test_a_partial_reference_counts_other_tracks_only_when_they_match():
    reference = riff("bass")
    moved = riff("bass")[:5]
    elsewhere = riff("winds")[5:] + riff("voice", transpose=30)
    result = score(reference, moved, elsewhere)
    assert result.without_tracks.f1 == 1.0
    assert result.with_tracks.recall == pytest.approx(5 / 8) and result.with_tracks.precision == 1.0


def test_configurations_are_written_as_text():
    from music_maker.evaluation.runs import ConfigError, parse

    assert parse("quality").is_base and not parse("fast").is_base
    assert parse("stems+lineup").tuning == {"passes": ["lineup", "stems"]}
    assert parse("quality:enough=3,drum_votes=1").tuning == {"enough": 3.0, "drum_votes": 1}
    for wrong in ("slow", "lineup+ears", "quality:speed=2", "quality:enough=many"):
        with pytest.raises(ConfigError):
            parse(wrong)


def test_the_voting_rule_can_be_changed():
    from music_maker.stages.consensus import accept

    assert not accept(1, 4, 0.9) and accept(1, 4, 0.9, weight=1.2)
    assert accept(2, 4, 0) and not accept(2, 4, 0, enough=3)
    assert accept(1, 1, 0.4, supported=0.3) and not accept(1, 1, 0.4)


def test_a_copy_links_the_song_and_runs_only_what_changes(tmp_path):
    from music_maker.evaluation.runs import parse, prepare, seconds
    from music_maker.project import Project
    from music_maker.song import STAGES
    from music_maker.storage import write_json

    song = tmp_path / "song"
    for stage in STAGES:
        write_json(song / "stages" / stage.name / "manifest.json", {"fingerprint": "x", "seconds": 10})
    write_json(song / "project.json", {"title": "Song", "duration": 60})
    (song / "stages" / ".consensus.tmp").mkdir()
    copy = prepare(Project(song), parse("lineup"), tmp_path / "runs")
    assert copy.root == tmp_path / "runs" / "lineup" / "song"
    assert not (copy.root / "stages" / ".consensus.tmp").exists()
    assert (copy.root / "stages" / "notes_mix" / "manifest.json").stat().st_nlink >= 1
    # Three passes left out of twelve timed steps before the tab.
    assert seconds(copy, parse("lineup")) == 90
    assert prepare(Project(song), parse("quality"), tmp_path / "runs").root == song


def test_midi_notes_are_placed_with_the_files_own_tempo(tmp_path):
    import mido

    from music_maker.evaluation.datasets import START, slakh_delay, slakh_truth

    midi = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    midi.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=400000, time=0))  # 150 bpm, faster than the default
    for _ in range(100):
        track.append(mido.Message("note_on", note=60, velocity=90, time=240))
        track.append(mido.Message("note_off", note=60, velocity=0, time=240))
    midi.save(tmp_path / "song.mid")
    truth = slakh_truth(tmp_path / "song.mid")
    assert [round(n["onset"] + START, 3) for n in truth[:3]] == [0.2, 0.6, 1.0]
    late = [{"onset": n["onset"] + 0.5, "pitch": n["pitch"]} for n in truth]
    assert slakh_delay(truth, [], late) == pytest.approx(0.5, abs=0.03)
    assert slakh_delay(truth, [], [{**n, "pitch": 72} for n in late]) is None


def test_a_bass_that_sounds_an_octave_higher_is_judged_where_it_sounds():
    from music_maker.evaluation.datasets import sounding_bass

    rate, notes, audio = 16000, [], np.zeros((16000 * 8, 1))
    for i, (pitch, sounds) in enumerate([(33, 45), (38, 38), (33, 45), (38, 38)]):
        t = np.arange(rate) / rate
        hz = 440 * 2 ** ((sounds - 69) / 12)
        tone = sum(np.sin(2 * np.pi * k * hz * t) / k for k in range(1, 7))
        audio[i * 2 * rate : i * 2 * rate + rate, 0] = tone
        notes.append({"onset": i * 2.0, "offset": i * 2.0 + 1, "pitch": pitch, "track": "bass"})
    assert [n["pitch"] for n in sounding_bass(notes, audio, rate)] == [45, 38, 45, 38]


def test_a_unison_counts_once_without_tracks_and_for_each_part_with_them():
    both = riff() + [{**n, "track": "keys"} for n in riff()]
    result = score(both, riff())
    assert result.without_tracks.f1 == 1
    assert result.with_tracks.recall == pytest.approx(0.5)
