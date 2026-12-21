"""Suggestions from repeated bars."""

import json
from pathlib import Path

import numpy as np
import pytest

from music_maker.refine.repetition import Note, bars_of, groups, similarity, suggest

RIFF = [(0, 36), (2, 24), (4, 27), (6, 28), (8, 29), (13, 33), (14, 34), (15, 36)]
OTHER = [(0, 40), (4, 43), (8, 45), (12, 47)]


def bar(notes):
    return [Note(float(s), p) for s, p in notes]


def song():
    """Seven bars of a riff with errors, among bars of another pattern."""
    bars = [bar(RIFF) for _ in range(7)]
    bars[1] = bar([(s + (1 if i % 2 else 0), p) for i, (s, p) in enumerate(RIFF)])  # played loosely
    bars[3] = bar([(s, 31 if s == 8 else p) for s, p in RIFF])  # a wrong pitch
    bars[5] = bar([(s, p) for s, p in RIFF if s != 6])  # a missing note
    return [bar(OTHER), *bars, bar(OTHER), bar([(0, 50)])]


def test_repetitions_are_found_despite_timing_and_pitch_errors():
    assert similarity(bar(RIFF), bar([(s + 1, p) for s, p in RIFF])) == 1.0
    assert groups(song()) == [[1, 2, 3, 4, 5, 6, 7]]


def test_a_bar_that_differs_gets_the_note_of_its_repetitions():
    found = suggest(song())
    assert [(s.bar, s.kind, s.slot, s.was, s.pitch, s.support, s.of) for s in found] == [
        (4, "change", 8.0, 31, 29, 6, 7),
        (6, "add", 6, None, 28, 6, 7),
    ]
    assert found[0].bars == (1, 2, 3, 5, 6, 7)


def test_bars_that_repeat_too_rarely_say_nothing():
    assert suggest(song()[:3]) == []


SAMPLE = Path(__file__).parents[1] / "workspace" / "6-pacco" / "stages" / "arrange" / "score.json"


@pytest.mark.skipif(not SAMPLE.exists(), reason="the sample song has not been transcribed here")
def test_the_bass_riff_of_the_sample_song():
    score = json.loads(SAMPLE.read_text(encoding="utf-8"))
    bass = bars_of(next(t for t in score["tracks"] if t["kind"] == "bass"))
    riff = next(g for g in groups(bass) if 9 in g)
    assert {8, 9, 10, 12} <= set(riff)
    hints = [s for s in suggest(bass) if 8 <= s.bar <= 14]
    assert hints and all(s.support >= 3 for s in hints)


def score_of(bars):
    """A score.json with one bass track."""
    track = {
        "id": "bass",
        "kind": "bass",
        "percussion": False,
        "bars": [
            [{"start": int(n.slot * 3), "ticks": 3, "notes": [{"pitch": n.pitch, "tie": False}]} for n in bar]
            for bar in bars
        ],
    }
    return {"tracks": [track]}


def test_a_rejected_suggestion_is_not_offered_again(tmp_path):
    from music_maker.project import Project
    from music_maker.refine.repetition import for_score
    from music_maker.studio.review import rejected, remember_rejected

    score = score_of(song())
    found = for_score(score)
    assert [(s["bar"], s["was"], s["pitch"]) for s in found] == [(4, 31, 29), (6, None, 28)]
    project = Project(tmp_path)
    remember_rejected(project, [found[0]["id"]])
    remember_rejected(project, [])
    assert [s["bar"] for s in for_score(score, rejected(project))] == [6]


def test_techniques_are_found_on_synthetic_strings():
    from music_maker.evaluation.techniques import examples, measure

    scores = measure(examples(each=6))
    for name, s in scores.items():
        assert s.precision >= 0.75 and s.recall >= 0.6, (name, s)


def test_notes_played_together_are_not_looked_at():
    from music_maker.refine.techniques import alone, phrases

    notes = [
        {"id": 0, "onset": 0.0, "offset": 0.5, "pitch": 50},
        {"id": 1, "onset": 0.0, "offset": 0.5, "pitch": 54},
        {"id": 2, "onset": 0.5, "offset": 0.9, "pitch": 57},
        {"id": 3, "onset": 0.92, "offset": 1.2, "pitch": 59},
        {"id": 4, "onset": 2.0, "offset": 2.4, "pitch": 60},
    ]
    assert [[n["id"] for n in p] for p in phrases(alone(notes))] == [[2, 3], [4]]


def test_techniques_are_kept_playable():
    from music_maker.refine.techniques import Found
    from music_maker.stages.techniques import playable

    guitar = [40, 45, 50, 55, 59, 64]
    notes = {
        1: {"id": 1, "pitch": 45, "string": 1, "fret": 0},  # open A
        2: {"id": 2, "pitch": 47, "string": 0, "fret": 7},  # B on the low E string
        3: {"id": 3, "pitch": 40, "string": 0, "fret": 0},  # open low E
        4: {"id": 4, "pitch": 64, "string": 5, "fret": 0},  # open high E
        5: {"id": 5, "pitch": 76, "string": 5, "fret": 12},
    }
    # Both notes go to one string: the A string has A open and B on fret 2.
    slide = playable(Found("slide", (1, 2), 0.9, 2.0), notes, guitar)
    assert slide["positions"] == {"1": [1, 0], "2": [1, 2]}
    # A hammer-on cannot start from an open string it does not share, nor reach 12 frets.
    assert playable(Found("hammer", (4, 5), 0.9), notes, guitar) is None
    # An open string cannot be bent: the same pitch is fretted on a lower string.
    bend = playable(Found("bend", (1, 2), 0.9, 2.0), notes, guitar)
    assert bend["positions"] == {"1": [0, 5]}
    # The lowest open string has nowhere else to go.
    assert playable(Found("vibrato", (3,), 0.9), notes, guitar) is None
    assert playable(Found("palm_mute", (3,), 0.9), notes, guitar)["positions"] == {}


def test_two_guitars_are_divided_or_left_to_the_user():
    from music_maker.evaluation.guitars import cases, outcome

    found = {c.name: outcome(c) for c in cases()}
    assert found["panned"].right >= 0.95 and not found["panned"].unclear
    # In the middle there is no reliable evidence: the user decides.
    assert found["centred"].unclear
    assert found["doubled"].right >= 0.95 and found["doubled"].doubled_found >= 0.9
    assert found["alike"].unclear


def test_one_guitar_stays_whole():
    from music_maker.refine.guitars import divide

    notes = [{"onset": i * 0.5, "offset": i * 0.5 + 0.4, "pitch": 60} for i in range(8)]
    assert divide(notes, np.zeros((8, 3)), 1).labels == [0] * 8


def test_doubled_guitars_become_a_question_and_the_rest_is_divided():
    from music_maker.evaluation.guitars import RATE, case
    from music_maker.stages.parts import divide_guitars, guitar_questions
    from test_arrange import grid_of

    c = case("doubled", -0.8, 0.8, 1.2, 1.2, doubled_from=10.0)
    n = len(c.notes)
    owner, margins, seconds = ["guitar"] * n, np.zeros(n), [None] * n
    passages = divide_guitars(c.notes, owner, margins, seconds, ["guitar", "guitar-2"], c.audio, RATE)
    alone = [i for i, t in enumerate(c.truth) if t < 2]
    assert {(c.truth[i], owner[i]) for i in alone} == {(0, "guitar"), (1, "guitar-2")}
    assert all(owner[i] == "guitar" for i, t in enumerate(c.truth) if t == 2)
    (question,) = guitar_questions(passages, ["guitar", "guitar-2"], grid_of(bars=8))
    assert question["about"] == "doubled" and question["parts"] == ["guitar", "guitar-2"]
    assert question["bars"][0] == 6 and question["from"] <= 10.0


def test_a_missing_note_written_in_another_part_says_where():
    from music_maker.refine.repetition import elsewhere, for_score

    riff = [Note(0, 40, 1), Note(4, 43, 1), Note(8, 45, 1), Note(12, 47, 1)]
    bars = [list(riff) for _ in range(6)]
    bars[3] = [riff[0], riff[1], riff[3]]
    score = score_of(bars)
    score["tracks"].append({**score_of([[] for _ in range(6)])["tracks"][0], "id": "winds"})
    (missing,) = for_score(score)
    assert missing["was"] is None and missing["elsewhere"] is None
    score["tracks"][1]["bars"] = score_of([[], [], [], [riff[2]], [], []])["tracks"][0]["bars"]
    (moved,) = for_score(score)
    assert moved["elsewhere"] == {"track": "winds", "slot": 8}
    assert elsewhere({}, "bass", suggest(bars_of(score["tracks"][0]))[0]) is None
