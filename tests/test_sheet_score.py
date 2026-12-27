"""The score for the tracks as the user confirms them, and what it says to be in doubt."""

import json

import pytest

from fake_scores import SHEETS, beats, piece, places, reading, scored, shape, voices
from music_maker.edits import edit_tracks
from music_maker.sheet import score
from music_maker.sheet.bends import curve
from music_maker.sheet.lengths import bar_ticks, ticks_of
from music_maker.sheet.tidy import tidy
from music_maker.sheet.writable import NO_ENDING, NO_LENGTH, NO_PITCH, TOO_MANY, TURNS, VOICES
from music_maker.stages import export
from music_maker.storage import write_json
from music_maker.types import MAX_FRET
from test_export import needs_node

STANDARD = [40, 45, 50, 55, 59, 64]
# One of every kind: staff and tab, staves alone, a tab with and without lengths, several tracks.
WRITTEN = [
    "band-both",
    "band-staff-hidden",
    "bass-slap-both",
    "drums-two-voices-staff",
    "guitar-beat-signs-both",
    "guitar-grace-notes-both",
    "guitar-scales-tab",
    "guitar-signs-both",
    "guitar-signs-stems",
    "guitar-ties-and-repeats-both",
    "guitar-triplets-stems",
    "guitar-two-voices-staff-leland",
    "piano-voices-and-clefs-staff",
]


def arranged(name, change=lambda found, answer, read: None):
    """The score and the report of a sheet, after something in it or in the answer was changed."""
    found, answer, read = reading(name)
    change(found, answer, read)
    return score.arrange(found, read, answer, "A Title")


def pitches(tab):
    heard = [(bar, beat["start"], n.get("pitch")) for bar, beat in beats(tab) for n in beat["notes"]]
    return sorted(note for note in heard if note[2] is not None)


# --- the file ---------------------------------------------------------------------------


@needs_node
@pytest.mark.parametrize("name", WRITTEN)
def test_the_guitar_pro_file_holds_what_was_read(name, tmp_path):
    made, _ = scored(name)
    (tmp_path / "score.json").write_text(json.dumps(made))
    export.write_gp(tmp_path / "score.json", tmp_path / "song.gp", None)
    assert export.compare(made, export.read_gp(tmp_path / "song.gp"), with_audio=False) == []


# --- the parts of the score ---------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(p.stem for p in (SHEETS / "drawn").glob("*.pdf")))
def test_the_score_has_the_times_tempos_and_marks_of_the_sheet(name):
    made, report = scored(name)
    known = piece(name)
    assert made["times"] == known["times"]
    assert made["tempos"] == pytest.approx(known["tempos"])
    assert made["bar_times"] == pytest.approx(known["bar_times"], abs=1e-3)
    assert [t["kind"] for t in made["tracks"]] == [t["kind"] for t in known["tracks"]]
    assert report["bars"] == len(known["times"]) and report["tracks"] == len(known["tracks"])
    assert report["doubtful"] == len(report["doubts"])


@pytest.mark.parametrize(
    "name",
    [
        "guitar-keys-both",
        "guitar-keys-staff-petaluma",
        "piano-two-staves-staff",
        "piano-voices-and-clefs-staff",
        "piano-voices-and-clefs-staff-gootville",
        "viola-clefs-staff",
        "viola-clefs-staff-leipzig",
        "band-both",
    ],
)
def test_the_score_has_the_keys_and_clefs_of_the_sheet(name):
    made, known = scored(name)[0], piece(name)
    assert made["keys"] == known["keys"]
    for ours, theirs in zip(made["tracks"], known["tracks"], strict=True):
        usual = "F4" if ours["kind"] == "bass" else None if ours["percussion"] else "G2"
        for staff, content, clef in (
            (ours, theirs, usual),
            (ours.get("lower"), theirs.get("lower"), "F4"),
        ):
            if staff:
                clefs = content.get("clefs") or (clef and [clef] * len(content["bars"]))
                assert staff.get("clefs") == clefs


def test_an_instrument_in_another_key_does_not_give_the_key():
    found, answer, read = reading("band-both")
    count = len(found["bars"])
    piano = next(track for track in answer["tracks"] if track["kind"] == "piano")
    piano["kind"] = "sax"
    read["keys"] |= {staff: [3] * count for staff in piano["staves"]}
    assert score.arrange(found, read, answer, "")[0]["keys"] == [0] * count
    answer["tracks"] = [piano]
    assert score.arrange(found, read, answer, "")[0]["keys"] == [3] * count


def test_the_key_goes_on_where_a_staff_is_hidden():
    found, answer, read = reading("piano-two-staves-staff")
    first, second = (read["keys"][staff] for staff in answer["tracks"][0]["staves"])
    first[:] = second[:] = [None, None, -2, None, 1, *[None] * (len(first) - 5)]
    assert score.arrange(found, read, answer, "")[0]["keys"][:6] == [-2, -2, -2, -2, 1, 1]


def test_a_tab_alone_says_no_key():
    made = scored("guitar-scales-tab")[0]
    assert "keys" not in made and "clefs" not in made["tracks"][0]


def test_every_note_has_an_id_of_its_own():
    made, report = scored("band-both")
    ids = [n["id"] for _, beat in beats(made) for n in beat["notes"]]
    assert len(set(ids)) == len(ids) == report["notes"]


def test_the_same_answer_gives_the_same_score():
    found, answer, read = reading("guitar-signs-both")
    first = score.arrange(found, read, answer, "A Title")
    assert score.arrange(found, read, answer, "A Title") == first
    assert (found, answer, read) == reading("guitar-signs-both"), "what was read is changed"


# --- the answer of the user ------------------------------------------------------------------


def test_a_track_that_was_left_out_is_not_there():
    made, report = arranged("band-both", lambda found, answer, read: answer["tracks"].pop(0))
    assert [t["kind"] for t in made["tracks"]] == ["bass", "piano", "drums"]
    assert {d["track"] for d in report["doubts"]} <= {t["id"] for t in made["tracks"]}


def test_another_tuning_moves_the_pitch_and_not_the_fret():
    def drop(found, answer, read):
        answer["tracks"][0]["strings"] = [38, *STANDARD[1:]]

    before, _ = scored("guitar-scales-tab")
    after, _ = arranged("guitar-scales-tab", drop)
    for (_, one), (_, two) in zip(beats(before), beats(after), strict=True):
        assert places(one["notes"]) == places(two["notes"])
        for a, b in zip(one["notes"], two["notes"], strict=True):
            assert a["pitch"] - b["pitch"] == (2 if a["string"] == 0 else 0)


def test_a_number_on_a_line_that_is_no_string_is_left_out_with_a_doubt():
    def lose(found, answer, read):
        answer["tracks"][0]["strings"] = STANDARD[:5]

    made, report = arranged("guitar-scales-tab", lose)
    before, _ = scored("guitar-scales-tab")
    highest = {bar for bar, beat in beats(before) if any(n["string"] == 5 for n in beat["notes"])}
    assert highest and {d["bar"] for d in report["doubts"] if d["reason"] == "string"} == highest
    assert all(n["string"] < 5 for _, beat in beats(made) for n in beat["notes"])


def test_a_capo_is_counted_in_the_pitch():
    made, _ = scored("guitar-capo-both")
    track = made["tracks"][0]
    assert track["capo"] == piece("guitar-capo-both")["tracks"][0]["capo"] > 0
    for _, beat in beats(made):
        for note in beat["notes"]:
            assert note["pitch"] == track["strings"][note["string"]] + track["capo"] + note["fret"]


def test_the_tempo_that_was_answered_holds_until_the_next_one_that_is_printed():
    bars = [{}, {"tempo": 100}, {}, {"tempo": 80}, {}]
    assert score.tempos_of(bars, 120) == [120, 120, 120, 80, 80]
    assert score.tempos_of([{}, {}], 90) == [90, 90]


def test_what_needs_a_string_is_left_out_of_a_piano():
    def slur(found, answer, read):
        first = next(b for b in read["staves"]["s1"][0]["voices"][0] if b["notes"])
        first["notes"][0] |= {"legato": True, "slide": "next"}

    made, report = arranged("piano-two-staves-staff", slur)
    assert not any("legato" in n or "slide" in n for _, beat in beats(made) for n in beat["notes"])
    assert [(d["bar"], d["reason"], d["text"]) for d in report["doubts"]] == [(0, "sign", score.NO_SLIDE)]


def test_a_track_sounds_as_its_kind():
    made, _ = scored("band-both")
    want = {t["name"]: (t["kind"], t["program"]) for t in piece("band-both")["tracks"]}
    assert {t["name"]: (t["kind"], t["program"]) for t in made["tracks"]} == want
    assert len({program for _, program in want.values()}) > 2


def test_lengths_that_only_the_tab_doubts_do_not_count_beside_a_staff():
    said = {"bar": 1, "reason": "length", "text": "The lengths here are unsure."}

    def doubt(found, answer, read):
        read["doubts"] = [{"id": f"n{i}", "staff": staff, **said} for i, staff in enumerate(("s1", "s2"))]

    def doubt_the_tab(found, answer, read):
        read["doubts"] = [{"id": "n1", "staff": "s2", **said}]

    kinds = {staff["id"]: staff["kind"] for staff in reading("guitar-signs-both")[0]["staves"]}
    assert kinds == {"s1": "staff", "s2": "tab"}
    for change, count in ((doubt, 1), (doubt_the_tab, 0)):
        _, report = arranged("guitar-signs-both", change)
        assert [d["text"] for d in report["doubts"]].count(said["text"]) == count


def test_two_staves_of_one_guitar_are_two_voices():
    def join(found, answer, read):
        first = answer["tracks"][0]
        first |= {"kind": "guitar", "strings": STANDARD}

    made, _ = arranged("piano-two-staves-staff", join)
    track = made["tracks"][0]
    assert "lower" not in track and track["voices"]


def changed(name, *commands):
    """The score and the report after the user gave these commands on the tracks."""
    found, answer, read = reading(name)
    proposal = {"staves": [{**staff, "strings": None} for staff in found["staves"]]}
    for command in commands:
        answer = edit_tracks(answer, command.split(), proposal)
    return score.arrange(found, read, answer, "A Title")


def assert_can_be_written(made):
    """Every beat begins where the one before it ends, and lasts what its shape says."""
    for voice in voices(made):
        for bar, time in zip(voice, made["times"], strict=True):
            at = 0
            for beat in bar:
                shape_lasts = float(ticks_of(beat["value"], beat["dots"], beat["tuplet"]))
                whole = beat["value"] == 1 and not beat["notes"] and beat["ticks"] == bar_ticks(time)
                assert beat["start"] == pytest.approx(at, abs=1e-3)
                assert beat["ticks"] == pytest.approx(0 if beat.get("grace") else shape_lasts) or whole
                at += beat["ticks"]


@pytest.mark.parametrize("name", sorted(p.stem for p in (SHEETS / "drawn").glob("*-both*.pdf")))
def test_a_tab_apart_from_its_staff_can_be_written(name):
    for track in reading(name)[1]["tracks"]:
        if len(track["staves"]) > 1:
            assert_can_be_written(changed(name, f"split {track['id']}")[0])


def test_a_held_note_with_a_sign_gets_a_length_when_the_tab_is_alone():
    made, report = changed("guitar-signs-both", "split t1")
    bar = made["tracks"][1]["bars"][12]
    assert [(n["fret"], n["tie"]) for beat in bar for n in beat["notes"]] == [
        (7, False),
        (7, True),
        (5, False),
    ]
    assert all(beat["ticks"] for beat in bar)
    assert (12, "estimated") in {(d["bar"], d["reason"]) for d in report["doubts"] if d["track"] == "t2"}


@needs_node
def test_the_file_of_a_track_that_was_split_holds_what_was_read(tmp_path):
    made, _ = changed("guitar-signs-both", "split t1")
    (tmp_path / "score.json").write_text(json.dumps(made))
    export.write_gp(tmp_path / "score.json", tmp_path / "song.gp", None)
    assert export.compare(made, export.read_gp(tmp_path / "song.gp"), with_audio=False) == []


# --- strings that no tab gives -------------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["guitar-scales-staff", "guitar-two-voices-staff-leland", "band-staff-hidden"]
)
def test_a_staff_alone_gets_strings_that_a_hand_can_play(name):
    made, report = scored(name)
    known = piece(name)
    assert pitches(made) == pitches(known)
    for track in (t for t in made["tracks"] if t["strings"]):
        for _, beat in beats({"tracks": [track]}):
            strings = [n["string"] for n in beat["notes"]]
            assert len(set(strings)) == len(strings)
            for note in beat["notes"]:
                assert 0 <= note["fret"] <= MAX_FRET
                assert note["pitch"] == track["strings"][note["string"]] + track["capo"] + note["fret"]
    assert not [d for d in report["doubts"] if d["reason"] == "string"]


def test_a_note_that_is_held_over_stays_on_its_string():
    made, _ = scored("guitar-ties-and-repeats-staff-bravura")
    last = {}
    for _, beat in beats(made):
        for note in beat["notes"]:
            if note["tie"] and not note.get("dead"):
                assert last[note["pitch"]] == (note["string"], note["fret"])
            last[note["pitch"]] = (note["string"], note["fret"])


def test_a_note_held_on_after_a_bend_stays_where_the_finger_is():
    def bend(found, answer, read):
        first = next(b for b in read["staves"]["s1"][0]["voices"][0] if b["notes"])
        note = first["notes"][0]
        note["pitch"], note["bent_from"] = note["pitch"] + 2, note["pitch"]

    made, _ = arranged("guitar-scales-staff", bend)
    assert pitches(made) == pitches(scored("guitar-scales-staff")[0])


def test_what_no_string_reaches_is_left_out_with_a_doubt():
    def lower(found, answer, read):
        first = next(b for b in read["staves"]["s1"][0]["voices"][0] if b["notes"])
        first["notes"][0]["pitch"] = 30

    made, report = arranged("guitar-scales-staff", lower)
    assert [(d["bar"], d["reason"]) for d in report["doubts"]] == [(0, "string")]
    assert len(beats(made)) == len(beats(scored("guitar-scales-staff")[0])) - 1


@pytest.mark.parametrize("pitch", [30, 55])
def test_what_is_held_but_was_not_there_before_is_never_lost_without_a_doubt(pitch):
    def hold(found, answer, read):
        beat = [b for b in read["staves"]["s1"][1]["voices"][0] if b["notes"]][-1]
        beat["notes"] = [{"pitch": pitch, "tie": True}]
        for bar in read["staves"]["s1"][:1]:
            bar["voices"][0] = [b for b in bar["voices"][0] if all(n["pitch"] != pitch for n in b["notes"])]

    made, report = arranged("guitar-scales-staff", hold)
    last = [b for b in made["tracks"][0]["bars"][1]][-1]
    assert len(last["notes"]) == (0 if pitch == 30 else 1) and not any(n["tie"] for n in last["notes"])
    assert (1, "string", last["start"]) in {(d["bar"], d["reason"], d.get("start")) for d in report["doubts"]}


# --- what no file can hold ------------------------------------------------------------------


def test_a_held_note_without_a_length_is_left_out_with_a_doubt():
    def hold(found, answer, read):
        voice = read["staves"]["s1"][0]["voices"][0]
        voice.insert(
            1, {**voice[0], "start": 0, "ticks": 0, "notes": [{**voice[0]["notes"][0], "tie": True}]}
        )

    made, report = arranged("guitar-triplets-stems", hold)
    assert_can_be_written(made)
    assert (0, "sign", NO_LENGTH) in {(d["bar"], d["reason"], d["text"]) for d in report["doubts"]}


def test_a_note_that_no_file_can_hold_is_left_out_with_a_doubt():
    def raise_it(found, answer, read):
        first = next(b for b in read["staves"]["s1"][0]["voices"][0] if b["notes"])
        first["notes"][0]["fret"] = 99

    made, report = arranged("guitar-scales-tab", raise_it)
    assert_can_be_written(made)
    assert all(pitch < 128 for *_, pitch in pitches(made))
    assert (0, "sign", NO_PITCH) in {(d["bar"], d["reason"], d["text"]) for d in report["doubts"]}


def test_a_staff_has_no_more_voices_than_a_file():
    def repeat(found, answer, read):
        read["staves"]["s1"][0]["voices"] *= 5

    made, report = arranged("piano-two-staves-staff", repeat)
    assert len(made["tracks"][0]["voices"]) == VOICES - 1
    assert (0, "sign", TOO_MANY) in {(d["bar"], d["reason"], d["text"]) for d in report["doubts"]}


@needs_node
def test_a_bend_with_many_turns_is_written_simpler_with_a_doubt(tmp_path):
    ways = [[4, 0, 4], [0, 4, 0, 4], [0, 2, 4, 0], [4, 6, 0], [0, 4, 0, 4, 0], [0, 1, 4]]
    fine = [[4], [0, 4], [0, 4, 0], [0, 2, 4], [4, 0], [0, 4, 4]]

    def bend(found, answer, read):
        starting = [b for bar in read["staves"]["s1"] for b in bar["voices"][0] if b["notes"]]
        for beat, heights in zip(starting, ways + fine, strict=False):
            beat["notes"][0]["bend"] = curve(heights)
            beat["bar"] = curve([-h for h in heights])

    made, report = arranged("guitar-scales-tab", bend)
    said = [doubt["text"] for doubt in report["doubts"]]
    assert said.count(TURNS["bend"]) == len(ways) and TURNS["bar"] in said
    assert came_back(made, tmp_path)


@needs_node
def test_a_third_dot_is_a_short_note_tied_on(tmp_path):
    def dots(found, answer, read):
        first = read["staves"]["s1"][0]["voices"][0]
        first[0] |= {"value": 2, "dots": 3, "ticks": 45}
        first[1:] = [first[1] | {"value": 16, "dots": 0, "start": 45, "ticks": 3}]

    made, _ = arranged("guitar-scales-staff", dots)
    bar = [(b["value"], b["dots"], b["start"], b["notes"][0]["tie"]) for b in made["tracks"][0]["bars"][0]]
    assert bar == [(2, 2, 0, False), (16, 0, 42, True), (16, 0, 45, False)]
    assert came_back(made, tmp_path)


@needs_node
def test_an_ending_for_the_ninth_time_is_left_out_with_a_doubt(tmp_path):
    def endings(found, answer, read):
        found["bars"][1]["endings"] = [7, 8, 9]

    made, report = arranged("guitar-scales-tab", endings)
    assert {"bar": 1, "endings": [7, 8]} in made["marks"] and came_back(made, tmp_path)
    assert (1, NO_ENDING) in {(d["bar"], d["text"]) for d in report["doubts"]}


@pytest.mark.parametrize("sign", [{"slide": "next"}, {"legato": True}])
def test_a_slide_reaches_no_farther_than_the_next_bar_begins(sign):
    # alphaTab drops one whose second note comes later, and the file would not be what the score says.
    voice = [[beat(0, 5, **sign), beat(12, None), beat(24, 7)], [beat(0, None), beat(12, 7)]]
    voice[0][2]["notes"][0] |= sign
    doubts = tidy(voice, [(3, 4), (2, 4)], main=True)
    assert [(d["bar"], d["start"]) for d in doubts] == [(0, 24)]
    assert (
        sign.items() <= voice[0][0]["notes"][0].items() and not sign.keys() & voice[0][2]["notes"][0].keys()
    )


def beat(start, fret, **signs):
    notes = [] if fret is None else [{"string": 3, "fret": fret, "tie": False, **signs}]
    return {"value": 4, "dots": 0, "tuplet": 0, "start": start, "ticks": 12, "notes": notes}


def came_back(made, folder):
    write_json(folder / "score.json", made)
    export.write_gp(folder / "score.json", folder / "song.gp", None)
    return export.compare(made, export.read_gp(folder / "song.gp"), with_audio=False) == []


# --- a first bar that is short ------------------------------------------------------------


@pytest.mark.parametrize("name", ["guitar-scales-staff", "guitar-signs-both", "piano-two-staves-staff"])
def test_a_pickup_has_its_rests_before_it(name):
    def shorten(found, answer, read):
        for bar in (staff[0] for staff in read["staves"].values()):
            voice = next(v for v in bar["voices"] if any(b["notes"] for b in v))
            bar["voices"] = [[{**voice[0], "value": 4, "dots": 0, "start": 0, "ticks": 12}]]

    made, report = arranged(name, shorten)
    full = 12 * made["beats_per_bar"]
    for bars in voices(made):
        assert [b["start"] for b in bars[0] if b["notes"]] == [full - 12] and not bars[0][0]["notes"]
    first = [d["text"] for d in report["doubts"] if d["bar"] == 0]
    assert len(first) == 1 and first[0].endswith("with rests before them.")


def test_a_pickup_can_end_between_two_ticks():
    def shorten(found, answer, read):
        for bar in (staff[0] for staff in read["staves"].values()):
            voice = next(v for v in bar["voices"] if any(b["notes"] for b in v))
            bar["voices"] = [[{**voice[0], "value": 16, "dots": 0, "start": 0, "ticks": 2.4}]]

    made, _ = arranged("guitar-scales-both-leland", shorten)
    full = 12 * made["beats_per_bar"]
    assert {b["start"] for bars in voices(made) for b in bars[0] if b["notes"]} == {round(full - 2.4, 3)}


# --- staff and tab together ---------------------------------------------------------------


def test_a_number_that_differs_from_the_staff_is_a_doubt_on_its_beat_only():
    def change(found, answer, read):
        beat = [b for b in read["staves"]["s2"][1]["voices"][0] if b["notes"]][2]
        beat["notes"][0]["fret"] += 1

    before, _ = scored("guitar-scales-both-leland")
    made, report = arranged("guitar-scales-both-leland", change)
    assert [(d["bar"], d["reason"]) for d in report["doubts"]] == [(1, "disagree")]
    differ = [
        (bar, one["start"])
        for (bar, one), (_, two) in zip(beats(before), beats(made), strict=True)
        if places(one["notes"]) != places(two["notes"])
    ]
    assert differ == [(1, report["doubts"][0]["start"])]
    assert [shape(b) for _, b in beats(before)] == [shape(b) for _, b in beats(made)]


def test_a_number_that_is_missing_gets_its_string_from_the_staff():
    def erase(found, answer, read):
        beat = [b for b in read["staves"]["s2"][1]["voices"][0] if b["notes"]][2]
        beat["notes"].clear()

    made, report = arranged("guitar-scales-both-leland", erase)
    assert [(d["bar"], d["reason"]) for d in report["doubts"]] == [(1, "disagree")]
    assert pitches(made) == pitches(scored("guitar-scales-both-leland")[0])


def test_a_dead_note_that_is_held_over_is_taken_from_the_staff():
    made, report = scored("guitar-ties-and-repeats-both")
    held = [n for _, beat in beats(made) for n in beat["notes"] if n.get("dead") and n["tie"]]
    assert held and not report["doubts"]


# --- bars that do not add up ---------------------------------------------------------------


def test_a_bar_that_is_too_short_is_filled_with_rests():
    def shorten(found, answer, read):
        read["staves"]["s1"][1]["voices"][0].pop()

    made, report = arranged("guitar-scales-staff", shorten)
    bar = made["tracks"][0]["bars"][1]
    assert sum(beat["ticks"] for beat in bar) == 48 and not bar[-1]["notes"]
    assert [(d["bar"], d["reason"]) for d in report["doubts"]] == [(1, "length")]


def test_a_bar_that_is_too_long_is_kept():
    def lengthen(found, answer, read):
        voice = read["staves"]["s1"][1]["voices"][0]
        voice.append({**voice[-1], "start": 48})

    made, report = arranged("guitar-scales-staff", lengthen)
    assert sum(beat["ticks"] for beat in made["tracks"][0]["bars"][1]) > 48
    assert [(d["bar"], d["reason"]) for d in report["doubts"]] == [(1, "length")]


def test_a_drum_that_is_not_known_is_left_out_with_a_doubt():
    def unknown(found, answer, read):
        beat = next(b for b in read["staves"]["s1"][0]["voices"][0] if b["notes"])
        beat["notes"][0] = {"place": 14, "shape": "triangle", "tie": False}

    _, report = arranged("drums-kit-staff", unknown)
    assert [(d["bar"], d["reason"]) for d in report["doubts"]] == [(0, "drum")]


def test_what_leads_to_no_note_is_taken_out():
    def cut(found, answer, read):
        bars = read["staves"]["s1"]
        for bar in bars[1:]:
            bar["voices"] = [[]]
        last = [b for b in bars[0]["voices"][0] if b["notes"]][-1]
        last["notes"][0] |= {"slide": "next"}

    made, report = arranged("guitar-scales-staff", cut)
    assert not any("slide" in n for _, beat in beats(made) for n in beat["notes"])
    assert "sign" in {d["reason"] for d in report["doubts"]}
