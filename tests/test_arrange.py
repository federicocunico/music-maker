import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from music_maker import fingering
from music_maker.grid import build_grid
from music_maker.quantize import TICKS, choose_divisions, make_events, write_bars
from music_maker.stages.arrange import build, played_hits
from music_maker.stages.lineup import entry
from music_maker.stages.parts import (
    apply_operations,
    assign,
    check,
    group_questions,
    open_strings,
    propose_tuning,
)
from music_maker.types import TUNINGS

GUITAR = TUNINGS["guitar-standard"][1]


def grid_of(bars=4, per_bar=4, bpm=120.0):
    rhythm = {"tempo": "constant", "bpm": bpm, "beats_per_bar": per_bar, "first_downbeat": 0}
    return build_grid(rhythm, bars * per_bar * 60 / bpm)


def note(i, onset, pitch, label="clean_electric_guitar", length=0.25, confidence=0.8, family="tonal"):
    return {
        "id": i,
        "onset": onset,
        "offset": onset + length,
        "pitch": pitch,
        "confidence": confidence,
        "accepted": True,
        "family": family,
        "passes": ["lineup"],
        "labels": {"lineup": [label]},
    }


def divide(notes, grid):
    beats = grid.bar_count * grid.beats_per_bar
    return choose_divisions(np.clip(grid.position(np.array([n["onset"] for n in notes])), 0, beats), beats)


def test_an_uncertain_drum_hit_is_kept_when_the_next_bar_repeats_it():
    def hit(onset, accepted):
        return {"onset": onset, "piece": "hihat", "accepted": accepted}

    sure, repeated, stray = hit(2.5, True), hit(0.5, False), hit(1.0, False)
    assert played_hits([repeated, stray, sure], grid_of()) == [repeated, sure]


# --- rhythm -----------------------------------------------------------------


@settings(max_examples=300, deadline=None)
@given(
    st.lists(st.tuples(st.floats(0, 7.99), st.floats(0.01, 3), st.integers(40, 80)), max_size=40),
    st.sampled_from([3, 4, 5]),
)
def test_every_bar_is_exactly_full(raw, per_bar):
    grid = grid_of(4, per_bar)
    notes = [note(i, a, p, length=d) for i, (a, d, p) in enumerate(sorted(raw))]
    divisions = divide(notes, grid)
    bars = write_bars(make_events(notes, grid, divisions, 0.0), divisions, grid.bar_count, per_bar)
    assert len(bars) == grid.bar_count
    for b, bar in enumerate(bars):
        assert sum(x["ticks"] for x in bar) == per_bar * TICKS
        for x in bar:
            if x["tuplet"]:  # a triplet value stays inside one triplet beat
                assert divisions[b * per_bar + x["start"] // TICKS] == 3
                assert x["start"] // TICKS == (x["start"] + x["ticks"] - 1) // TICKS


def test_sixteenths_and_triplets_are_recovered_from_jitter():
    rng = np.random.default_rng(3)
    grid = grid_of(8)
    true = [(b * 12 + (3 if b % 8 < 4 else 4) * k) for b in range(32) for k in range(4 if b % 8 < 4 else 3)]
    notes = [note(i, t / 12 * 0.5 + rng.normal(0, 0.008), 60) for i, t in enumerate(true)]
    assert [e.start for e in make_events(notes, grid, divide(notes, grid), 0.0)] == true


def test_long_note_is_tied_across_the_bar_line():
    grid, divisions = grid_of(2), np.full(8, 4)
    bars = write_bars(make_events([note(0, 1.5, 60, length=1.5)], grid, divisions, 0.0), divisions, 2, 4)
    sounding = [
        (b, x["ticks"], x["notes"][0]["tie"]) for b, bar in enumerate(bars) for x in bar if x["notes"]
    ]
    assert sounding == [(0, 12, False), (1, 24, True)]


# --- fingering ---------------------------------------------------------------


def test_a_wider_reach_is_used_only_up_the_neck_and_only_when_needed():
    close = fingering.shapes([58, 62, 63, 67], GUITAR)  # B flat, D, E flat and G need five frets
    assert close and all(
        min(f for _, f in s if f) >= fingering.WIDE_FROM for s in close if 0 not in dict(s).values()
    )
    spans = [
        max(f for _, f in s) - min(f for _, f in s)
        for s in fingering.shapes([57, 60, 64], GUITAR)
        if all(f for _, f in s)
    ]
    assert max(spans) <= fingering.MAX_SPAN


def test_no_open_strings_inside_a_chord_far_up_the_neck():
    high = [
        [note(i, i, p) for i, p in enumerate(c)]
        for c in ([60, 63, 67, 72], [55, 59, 62, 65], [60, 63, 67, 72])
    ]
    result, _ = fingering.assign(high, [0.25] * 3, GUITAR)
    assert all(n["fret"] for n in result[1])


def test_an_octave_is_left_out_before_another_note_of_the_chord():
    chord = [
        {**note(i, 0, p), "confidence": c}
        for i, (p, c) in enumerate([(55, 0.9), (59, 0.5), (62, 0.8), (65, 0.8), (67, 0.9)])
    ]
    [kept], problems = fingering.assign([chord], [0], GUITAR)
    assert {n["pitch"] % 12 for n in kept} == {7, 11, 2, 5} and [p["pitch"] % 12 for p in problems] == [7]


def test_repeated_chords_leave_out_the_same_note():
    pitches = [55, 59, 62, 65, 67, 74]  # too many to play at once
    chords = [
        [{**note(10 * i + k, i, p), "confidence": 0.8 - 0.1 * ((i + k) % 3)} for k, p in enumerate(pitches)]
        for i in range(8)
    ]
    result, problems = fingering.assign(chords, [0.25] * 8, GUITAR)
    assert problems and len({tuple(n["pitch"] for n in chord) for chord in result}) == 1


@settings(max_examples=60, deadline=None)
@given(st.lists(st.lists(st.integers(36, 90), min_size=1, max_size=7, unique=True), min_size=1, max_size=12))
def test_positions_reproduce_pitches(chords):
    notes = [[note(i * 10 + k, i, p) for k, p in enumerate(c)] for i, c in enumerate(chords)]
    result, problems = fingering.assign(notes, [1.0] * len(notes), GUITAR)
    for chord in result:
        assert all(GUITAR[n["string"]] + n["fret"] == n["pitch"] for n in chord)
        assert len({n["string"] for n in chord}) == len(chord)
        frets = [n["fret"] for n in chord if n["fret"]]
        wider = 1 if frets and min(frets) >= fingering.WIDE_FROM else 0
        assert not frets or max(frets) - min(frets) <= fingering.MAX_SPAN + wider
    assert sum(map(len, result)) + len(problems) == sum(map(len, chords))  # nothing vanishes silently


def test_three_note_chord_uses_three_strings():
    [chord], problems = fingering.assign([[note(0, 0, 45), note(1, 0, 52), note(2, 0, 57)]], [0], GUITAR)
    assert len({n["string"] for n in chord}) == 3 and not problems


def test_scale_stays_in_position():
    pitches = [45, 47, 48, 50, 52, 53, 55, 57]
    chords, _ = fingering.assign([[note(i, i, p)] for i, p in enumerate(pitches)], [0.5] * 8, GUITAR)
    assert max(c[0]["fret"] for c in chords) <= 5


def test_out_of_range_is_reported_not_transposed():
    [chord], [problem] = fingering.assign([[note(7, 0, 24)]], [0], TUNINGS["bass-standard"][1])
    assert chord == [] and problem["problem"] == "out of range" and problem["id"] == 7


def test_bass_down_to_c1_gets_a_five_string():
    low = [note(i, i, p, "electric_bass") for i, p in enumerate([24, 24, 29, 36, 41])]
    tuning, reason = propose_tuning("bass", low)
    assert tuning == "bass-5-string" and open_strings(tuning)[0] <= 24 and reason
    assert propose_tuning("bass", [note(0, 0, 33), note(1, 1, 40)]) == ("bass-standard", None)


# --- parts -------------------------------------------------------------------

BAND = [entry(k) for k in ("guitar", "bass", "drums", "voice", "winds")]


def share(**kw):
    return {s: kw.get(s, 0.0) for s in ("bass", "guitar", "piano", "other")}


def test_assignment_uses_labels_stems_and_neighbours():
    items = [(note(i, i * 0.25, 60), share(guitar=0.8, other=0.2)) for i in range(8)]
    items[4][0]["labels"] = {"lineup": ["trumpet"]}  # one stray label inside a guitar phrase
    items += [(note(8 + i, i * 0.25, 33, "electric_bass"), share(bass=1.0)) for i in range(4)]
    items += [(note(12, 1.0, 60, "voice", family="voice"), {"lead_vocals": 1.0, "backing_vocals": 0.0})]
    items.sort(key=lambda item: item[0]["onset"])
    notes, shares = [n for n, _ in items], [s for _, s in items]
    assignment, _, _ = assign(notes, shares, BAND, grid_of())
    by_id = {n["id"]: a for n, a in zip(notes, assignment, strict=True)}
    assert [by_id[i] for i in range(13)] == ["guitar"] * 8 + ["bass"] * 4 + ["voice"]


def test_close_calls_become_questions():
    notes = [note(i, i * 0.25, 60) for i in range(8)]
    [question] = group_questions(
        list(range(8)), notes, ["guitar"] * 6 + ["winds"] * 2, ["winds"] * 6 + ["guitar"] * 2, BAND, grid_of()
    )
    assert question["bars"] == [1, 1] and question["options"] == ["guitar", "winds"]
    assert question["listen"] == ["stages/separate/guitar.wav", "stages/separate/other.wav"]


def decision(**kw):
    parts = [dict(p) for p in BAND]
    parts[0]["tuning"], parts[1]["tuning"] = "guitar-standard", "bass-5-string"
    return {"parts": parts, "operations": [], **kw}


def owned(*owners):
    return {"owner": list(owners), "doubtful": [None] * len(owners)}


def data_of(notes, drums=()):
    return {"notes": notes, "drums": list(drums), "cross_checked": True, "missing": []}


def pitches(score, track):
    found = next(t for t in score["tracks"] if t["id"] == track)
    return [
        (b, x["start"], n["pitch"])
        for b, bar in enumerate(found["bars"])
        for x in bar
        for n in x["notes"]
        if not n["tie"]
    ]


def test_band_with_winds_gives_five_tracks_and_loses_nothing():
    notes = [note(i, i * 0.5, 60 + i % 5) for i in range(16)]
    owners = owned(*[["guitar", "winds", "voice"][i % 3] for i in range(16)])
    drums = [{"id": 0, "onset": 0.0, "piece": "kick", "confidence": 1, "accepted": True}]
    score, report = build(data_of(notes, drums), owners, decision(), grid_of(), "t")
    assert [t["id"] for t in score["tracks"]] == ["guitar", "bass", "drums", "voice", "winds"]
    assert report["notes"] == 17 and not report["problems"] and not report["unassigned"]
    owners["owner"][0] = None
    assert build(data_of(notes, drums), owners, decision(), grid_of(), "t")[1]["unassigned"] == 1


def test_operations_keep_pitch_and_timing():
    notes = [note(i, i * 0.5, 60 + i % 5) for i in range(16)]
    owners = owned(*["guitar"] * 16)

    def run(*operations):
        chosen = decision(operations=list(operations))
        assert check(chosen, {"value": decision()}) is None
        return build(data_of(notes), owners, chosen, grid_of(), "t")[0]

    before = pitches(run(), "guitar")
    start, end = grid_of().bar_range(2, 3)
    moved = run({"op": "reassign", "part": "guitar", "to": "winds", "start": start, "end": end})
    assert sorted(pitches(moved, "guitar") + pitches(moved, "winds")) == before
    assert {b for b, _, _ in pitches(moved, "winds")} == {1, 2}

    swapped = run(
        {"op": "reassign", "part": "guitar", "to": "winds", "start": start, "end": end},
        {"op": "swap", "part": "guitar", "to": "winds", "start": 0, "end": end},
    )
    assert sorted(pitches(swapped, "guitar") + pitches(swapped, "winds")) == before
    assert {b for b, _, _ in pitches(swapped, "guitar")} == {1, 2, 3}
    assert {b for b, _, _ in pitches(swapped, "winds")} == {0}

    copied = run({"op": "copy", "part": "guitar", "to": "winds", "start": start, "end": end})
    assert pitches(copied, "guitar") == before
    assert pitches(copied, "winds") == [p for p in before if p[0] in (1, 2)]

    merged = run({"op": "merge", "part": "guitar", "to": "winds"})
    assert pitches(merged, "winds") == before and "guitar" not in [t["id"] for t in merged["tracks"]]
    assert apply_operations(notes, owners, [{"op": "remove", "part": "guitar"}]) == [None] * 16


def test_answering_a_question_moves_only_the_doubtful_notes():
    notes = [note(i, i * 0.5, 60) for i in range(4)]
    assignment = {"owner": ["guitar"] * 4, "doubtful": [None, "winds", "bass", "winds"]}
    answer = {"op": "reassign", "part": "guitar", "to": "winds", "start": 0, "end": 1.4, "doubtful": True}
    assert apply_operations(notes, assignment, [answer]) == ["guitar", "winds", "guitar", "guitar"]


def test_rename():
    renamed = decision()
    renamed["parts"][4]["name"] = "Brass"
    assert build(data_of([]), owned(), renamed, grid_of(), "t")[0]["tracks"][4]["name"] == "Brass"


@pytest.mark.parametrize(
    "change",
    [
        {"parts": []},
        {"operations": [{"op": "reassign", "part": "guitar", "to": "kazoo", "start": 0, "end": 1}]},
        {"operations": [{"op": "merge", "part": "drums", "to": "bass"}]},
        {"operations": [{"op": "reassign", "part": "guitar", "to": "winds", "start": 2, "end": 1}]},
    ],
)
def test_invalid_parts(change):
    assert check({**decision(), **change}, {"value": decision()})


def test_stem_shares_follow_the_sounding_stem(tmp_path):
    from music_maker.audio import write_audio
    from music_maker.pipeline import Context
    from music_maker.project import Project
    from music_maker.stages.parts import TONAL, VOCAL, stem_shares

    project, rate = Project(tmp_path), 44100
    t = np.arange(rate * 2) / rate
    for stem in TONAL + VOCAL:
        level = {"guitar": 0.3, "other": 0.03}.get(stem, 0.0)
        tone = (level * np.sin(2 * np.pi * 220 * t))[:, None].repeat(2, 1)
        write_audio(project.stage_dir("separate") / f"{stem}.wav", tone, rate)
    [found] = stem_shares(Context(project, {}, {}, tmp_path), [note(0, 0.5, 57)])
    assert found["guitar"] > 0.95 and found["bass"] < 0.01


def test_winds_and_voice_are_written_as_a_standard_guitar():
    notes = [note(0, 0.0, 64), note(1, 0.5, 72), note(2, 1.0, 96), note(3, 1.5, 67)]
    score, report = build(
        data_of(notes), owned("winds", "winds", "winds", "voice"), decision(), grid_of(), "t"
    )
    for track in ("winds", "voice"):
        found = next(t for t in score["tracks"] if t["id"] == track)
        assert found["strings"] == list(GUITAR)
        written = [n for bar in found["bars"] for beat in bar for n in beat["notes"]]
        assert all(GUITAR[n["string"]] + n["fret"] == n["pitch"] for n in written)
    # Too high for a guitar: offered in the studio instead of being moved an octave.
    assert [p["id"] for p in report["problems"]] == [2] and report["problems"][0]["problem"] == "out of range"
    assert [p for _, _, p in pitches(score, "winds")] == [64, 72]
