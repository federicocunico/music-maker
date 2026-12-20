import numpy as np

from music_maker.models.muscriptor import in_model_order
from music_maker.stages.consensus import (
    accept,
    audio_support,
    confidence,
    merge,
    merge_drums,
    muscriptor_hits,
)
from music_maker.stages.transcribe import gate, labels_for, piece_onsets
from music_maker.types import KINDS


def note(onset, pitch, label="electric_bass", length=0.3):
    return {"onset": onset, "offset": onset + length, "pitch": pitch, "label": label}


def test_same_note_from_two_passes_is_merged_with_mix_timing():
    [merged] = merge({"mix": [note(1.00, 40)], "lineup": [note(1.02, 40)], "stems": [note(1.04, 40)]})
    assert merged["passes"] == ["mix", "lineup", "stems"] and merged["onset"] == 1.01


def test_a_late_stem_note_votes_instead_of_becoming_a_second_note():
    [merged] = merge({"mix": [note(1.00, 40)], "stems": [note(1.10, 40)]})
    assert merged["passes"] == ["mix", "stems"] and merged["onset"] == 1.0
    assert len(merge({"mix": [note(1.00, 40)], "stems": [note(1.30, 40)]})) == 2


def test_different_pitch_or_time_stays_separate():
    assert len(merge({"mix": [note(1, 40), note(1, 41), note(1.2, 40)]})) == 3


def test_wrong_label_keeps_the_note():
    [merged] = merge(
        {"mix": [note(1, 60, "acoustic_piano")], "lineup": [note(1, 60, "clean_electric_guitar")]}
    )
    assert (
        merged["labels"] == {"mix": ["acoustic_piano"], "lineup": ["clean_electric_guitar"]}
        and len(merged["passes"]) == 2
    )


def test_duplicated_winds_count_as_one_vote():
    [merged] = merge({"mix": [note(1, 60, "trumpet"), note(1, 60, "tenor_sax"), note(1.01, 60, "trombone")]})
    assert merged["passes"] == ["mix"] and len(merged["labels"]["mix"]) == 3


def test_voice_is_not_merged_with_instruments():
    assert len(merge({"mix": [note(1, 60, "voice"), note(1, 60, "clean_electric_guitar")]})) == 2


def test_voice_label_in_an_instrumental_is_a_wrong_label():
    [merged] = merge({"mix": [note(1, 60, "voice"), note(1, 60, "clean_electric_guitar")]}, voiced=False)
    assert merged["family"] == "tonal"


def test_more_votes_give_more_confidence():
    values = [confidence(v, 3, 0.4) for v in (1, 2, 3)]
    assert values == sorted(values) and len(set(values)) == 3
    assert confidence(2, 3, 0.9) > confidence(2, 3, 0.1)


def test_acceptance_rule():
    assert accept(2, 4, 0) and not accept(1, 4, 1.0)
    assert accept(1, 1, 0.8) and not accept(1, 1, 0.2)  # a single pass has nobody to agree with


def test_support_prefers_sounding_pitch():
    rate = 22050
    t = np.arange(rate * 2) / rate
    tone = (0.3 * np.sin(2 * np.pi * 220 * t) * (t > 0.5))[:, None].repeat(2, 1).astype(np.float32)
    right, wrong, silent = audio_support(tone, rate, [note(0.5, 57), note(0.5, 61), note(0.1, 57)])
    assert right > 0.8 and wrong < 0.3 and silent < right


def test_notes_in_silence_are_rejected():
    assert gate([note(1, 40), note(5, 40)], [[0.5, 2]]) == [note(1, 40)]


def test_the_prompt_covers_the_lineup_and_stays_short():
    labels = labels_for(["guitar", "bass", "drums", "voice", "winds"])
    assert {"clean_electric_guitar", "electric_bass", "drums", "voice", "trumpet", "tenor_sax"} <= set(labels)
    assert len(labels) <= 12
    assert all(set(kind.prompt) <= set(kind.labels) for kind in KINDS.values())


def test_the_model_gets_labels_in_its_own_order():
    ordered = in_model_order(["voice", "drums", "trumpet", "electric_bass", "clean_electric_guitar", "voice"])
    assert ordered == ["clean_electric_guitar", "electric_bass", "voice", "trumpet", "drums"]


def hit(onset, piece, **kw):
    return {"onset": onset, "piece": piece, **kw}


def test_drums_need_two_sources():
    hits = merge_drums({
        "muscriptor_mix": [hit(1, "kick"), hit(2, "toms")], "muscriptor_lineup": [hit(1, "kick"), hit(3, "hihat")], "muscriptor_shifted": [hit(1, "kick"), hit(3, "hihat")],
        "adtof": [hit(1.01, "kick")], "pieces": [hit(1.02, "kick", level=-10)],
    })  # fmt: skip
    kick, tom, hihat = hits
    assert kick["accepted"] and kick["confidence"] == 1
    assert not tom["accepted"] and hihat["accepted"]


def test_cymbal_and_hihat_details():
    crash, opened = merge_drums({
        "muscriptor_mix": [hit(1, "ride"), hit(2, "hihat_open")], "adtof": [hit(1, "cymbal"), hit(2, "hihat")],
        "pieces": [hit(1, "crash", level=-10), hit(1, "ride", level=-30)],
    })  # fmt: skip
    assert crash["piece"] == "crash" and opened["piece"] == "hihat_open" and opened["accepted"]


def test_muscriptor_drum_pitches():
    assert muscriptor_hits([note(1, 36, "drums"), note(1, 36), note(2, 99, "drums")]) == [hit(1, "kick")]


def test_piece_onsets_on_a_synthetic_loop():
    rate, audio = 44100, np.zeros((44100 * 4, 2), dtype=np.float32)
    rng = np.random.default_rng(0)
    for k in range(8):
        size = int(0.05 * rate)
        at = int((0.25 + k * 0.45) * rate)
        audio[at : at + size] = (
            rng.normal(0, 0.3, (size, 1)) * np.exp(-np.arange(size) / 400)[:, None]
        ).astype(np.float32)
    found = [t for t, _ in piece_onsets(audio, rate)]
    assert len(found) == 8 and max(abs(t - 0.25 - k * 0.45) for k, t in enumerate(found)) < 0.03
