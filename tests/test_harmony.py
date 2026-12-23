import shutil
import struct
import zipfile

import pytest

from music_maker import harmony
from music_maker.harmony import Chord, GuitarProError
from music_maker.stages import export

needs_node = pytest.mark.skipif(
    not shutil.which("node") or not (export.EXPORTER / "node_modules").exists(), reason="run setup first"
)

# Chords as pitches, low to high.
CM, FM, G7, AB = (48, 55, 60, 63, 67), (53, 60, 65, 68, 72), (55, 59, 62, 65, 71), (56, 60, 63, 68, 72)
BASS = {"C": 36, "F": 41, "G": 43, "Ab": 44}


def track(index: int, name: str, pitches: str, kind: str) -> str:
    t = harmony.TEMPLATE.format(id=index).replace("Harmony", name).replace("40 45 50 55 59 64", pitches)
    return t.replace("electricGuitar", kind)


def make_gp(path, bars, sections=None):
    """A Guitar Pro file with a guitar and a bass, written like alphaTab writes them.

    ``bars`` holds, per 4/4 bar, the guitar's beats and the bass's beats, each a list of
    (quarters, pitches); an empty list is a bar of rest.
    """
    sections = sections or {}
    rhythm = {4: 0, 2: 1, 1: 2}
    notes, beats, voices, bar_xml, master = [], [], [], [], []
    ids = {"note": 0, "beat": 0, "voice": 0, "bar": 0}

    def bar_of(content):
        beat_ids = []
        for quarters, pitches in content or [(4, ())]:
            note_ids = []
            for p in pitches:
                notes.append(
                    f'<Note id="{ids["note"]}"><Properties><Property name="Midi"><Number>{p}</Number>'
                    "</Property></Properties></Note>"
                )
                note_ids.append(str(ids["note"]))
                ids["note"] += 1
            body = f"<Notes>{' '.join(note_ids)}</Notes>" if note_ids else ""
            beats.append(f'<Beat id="{ids["beat"]}"><Rhythm ref="{rhythm[quarters]}"/>{body}</Beat>')
            beat_ids.append(str(ids["beat"]))
            ids["beat"] += 1
        voices.append(f'<Voice id="{ids["voice"]}"><Beats>{" ".join(beat_ids)}</Beats></Voice>')
        bar_xml.append(
            f'<Bar id="{ids["bar"]}"><Clef>G2</Clef><Voices>{ids["voice"]} -1 -1 -1</Voices></Bar>'
        )
        ids["voice"] += 1
        ids["bar"] += 1
        return ids["bar"] - 1

    for number, (guitar, bass) in enumerate(bars, 1):
        a, b = bar_of(guitar), bar_of(bass)
        section = sections.get(number)
        text = (
            f"<Section><Letter><![CDATA[A]]></Letter><Text><![CDATA[{section}]]></Text></Section>"
            if section
            else ""
        )
        master.append(f"<MasterBar>{text}<Time>4/4</Time><Bars>{a} {b}</Bars></MasterBar>")
    gpif = (
        '<?xml version="1.0" encoding="utf-8"?><GPIF><GPVersion>8.1.3</GPVersion><Score><Title><![CDATA[Test]]>'
        "</Title></Score><MasterTrack><Tracks>0 1</Tracks></MasterTrack><Tracks>"
        + track(0, "Guitar", "40 45 50 55 59 64", "electricGuitar")
        + track(1, "Bass", "28 33 38 43", "electricBass")
        + "</Tracks><MasterBars>"
        + "".join(master)
        + "</MasterBars><Bars>"
        + "".join(bar_xml)
        + "</Bars><Voices>"
        + "".join(voices)
        + "</Voices><Beats>"
        + "".join(beats)
        + "</Beats><Notes>"
        + "".join(notes)
        + '</Notes><Rhythms><Rhythm id="0"><NoteValue>Whole</NoteValue></Rhythm><Rhythm id="1"><NoteValue>Half'
        '</NoteValue></Rhythm><Rhythm id="2"><NoteValue>Quarter</NoteValue></Rhythm></Rhythms></GPIF>'
    )
    parts = struct.pack(">i", 3) + bytes([0]) + struct.pack(">i", 2) + bytes([3, 1])
    parts += (bytes([0]) + struct.pack(">i", 1) + bytes([3])) + (
        bytes([0]) + struct.pack(">i", 1) + bytes([1])
    )
    parts += struct.pack(">i", 1)
    layout = bytes([0, 0, 0, 4, 0, 0]) + b"\xff" * 4
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("VERSION", "7.0")
        z.writestr("Content/PartConfiguration", parts)
        z.writestr("Content/LayoutConfiguration", layout)
        z.writestr("Content/score.gpif", gpif)
    return path


def whole(chord, bass):
    return [(4, chord)], [(4, (BASS[bass],))]


def chords_of(analysis):
    return [
        [
            (s.chord.name(analysis.names) if s.chord else None, s.length)
            for s in analysis.segments
            if s.bar == b
        ]
        for b in range(len(analysis.bars))
    ]


def test_a_clear_progression_is_named(tmp_path):
    gp = make_gp(tmp_path / "a.gp", [whole(CM, "C"), whole(FM, "F"), whole(G7, "G"), whole(CM, "C")])
    analysis = harmony.analyse(harmony.read_gp(gp))
    assert analysis.key.text() == "C minor"
    assert [bar[0][0] for bar in chords_of(analysis)] == ["Cm", "Fm", "G7", "Cm"]


def test_the_track_is_added_and_the_rest_is_kept(tmp_path):
    gp = make_gp(tmp_path / "a.gp", [whole(CM, "C"), whole(FM, "F"), whole(G7, "G"), whole(CM, "C")])
    out = tmp_path / "b.gp"
    analysis, text = harmony.add_harmony(gp, out)
    before, after = harmony.read_gp(gp), harmony.read_gp(out)
    assert [t.name for t in after.tracks] == ["Guitar", "Bass", "Harmony"]
    assert [n for n in after.notes if n.track < 2] == before.notes
    played = {}
    for n in after.notes:
        if n.track == 2:
            played.setdefault(n.bar, set()).add(n.pitch % 12)
    for bar, segment in zip(range(4), analysis.segments, strict=True):
        assert played[bar] <= segment.chord.tones()
    with zipfile.ZipFile(gp) as a, zipfile.ZipFile(out) as b:
        assert a.namelist() == b.namelist()
        assert a.read("VERSION") == b.read("VERSION")
        assert len(b.read("Content/LayoutConfiguration")) == len(a.read("Content/LayoutConfiguration")) + 2
        assert struct.unpack(">i", b.read("Content/PartConfiguration")[:4])[0] == 4
    assert "Key: C minor" in text and "Cm" in text


def test_running_again_replaces_the_track(tmp_path):
    gp = make_gp(tmp_path / "a.gp", [whole(CM, "C"), whole(G7, "G")])
    harmony.add_harmony(gp, tmp_path / "b.gp")
    harmony.add_harmony(tmp_path / "b.gp", tmp_path / "c.gp", voicing="standard")
    again = harmony.read_gp(tmp_path / "c.gp")
    assert [t.name for t in again.tracks] == ["Guitar", "Bass", "Harmony"]
    with zipfile.ZipFile(gp) as a, zipfile.ZipFile(tmp_path / "c.gp") as c:
        assert len(c.read("Content/LayoutConfiguration")) == len(a.read("Content/LayoutConfiguration")) + 2


def test_a_silent_bar_is_a_rest(tmp_path):
    gp = make_gp(tmp_path / "a.gp", [whole(CM, "C"), ([], []), whole(G7, "G"), whole(CM, "C")])
    bars = chords_of(harmony.analyse(harmony.read_gp(gp)))
    assert bars[1] == [(None, 4)]


def test_a_dominant_in_minor_takes_the_flat_thirteenth(tmp_path):
    g_b13 = (55, 59, 62, 63, 67)  # G B D Eb G
    gp = make_gp(tmp_path / "a.gp", [whole(CM, "C"), whole(FM, "F"), whole(g_b13, "G"), whole(CM, "C")])
    assert chords_of(harmony.analyse(harmony.read_gp(gp)))[2][0][0] == "G7b13"


def test_two_chords_in_a_bar(tmp_path):
    guitar = [(2, CM), (2, FM)]
    bass = [(2, (BASS["C"],)), (2, (BASS["F"],))]
    gp = make_gp(tmp_path / "a.gp", [(guitar, bass), whole(G7, "G"), whole(CM, "C")])
    assert chords_of(harmony.analyse(harmony.read_gp(gp)))[0] == [("Cm", 2), ("Fm", 2)]


def test_line_cliche(tmp_path):
    triad = (55, 63, 67)  # G Eb G, the line on top
    line = [(1, (*triad, p)) for p in (72, 71, 70, 69)]  # C B Bb A
    gp = make_gp(tmp_path / "a.gp", [whole(CM, "C"), (line, [(4, (36,))]), whole(G7, "G"), whole(CM, "C")])
    analysis = harmony.analyse(harmony.read_gp(gp))
    names = [name for name, _ in chords_of(analysis)[1]]
    assert names[1:] == ["CmMaj7", "Cm7", "Cm6"]
    assert any(s.note == "line cliché" for s in analysis.segments if s.bar == 1)


@pytest.mark.parametrize("voicing", ["jazz", "standard"])
def test_every_known_shape_plays_its_chord(voicing):
    for quality in harmony.QUALITIES:
        for root in range(12):
            chord = Chord(root, quality)
            for frets, fingers, _ in harmony.candidates(chord, voicing):
                assert harmony.plays(chord, frets), (chord.name(harmony.SHARPS), frets)
                assert all((f is None) == (g is None) or f == 0 for f, g in zip(frets, fingers, strict=True))


@pytest.mark.parametrize("voicing", ["jazz", "standard"])
def test_every_chord_has_a_shape(voicing):
    for quality in harmony.QUALITIES:
        for root in range(12):
            shape = harmony.shape_for(Chord(root, quality), voicing, None)
            assert harmony.plays(shape.chord, shape.frets)
            if voicing == "jazz":
                assert shape.chord.quality == quality and 0 not in shape.frets


def test_standard_shapes_keep_the_function():
    shape = harmony.shape_for(Chord(0, "m9"), "standard", None)
    assert shape.chord == Chord(0, "m7")
    assert harmony.shape_for(Chord(7, "7b13"), "standard", None).chord.quality == "7"
    assert harmony.shape_for(Chord(4, "maj"), "standard", None).frets == (0, 2, 2, 1, 0, 0)


def test_slash_chord_has_its_bass_lowest():
    for voicing in ("jazz", "standard"):
        shape = harmony.shape_for(Chord(3, "maj", 7), voicing, None)  # Eb/G
        assert min(shape.pitches()) % 12 == 7 and {p % 12 for p in shape.pitches()} <= {3, 7, 10}


def test_a_leading_tone_chord_is_spelt_with_sharps(tmp_path):
    fsharp_dim7 = (54, 57, 60, 63)
    gp = make_gp(
        tmp_path / "a.gp",
        [whole(CM, "C"), (([(4, fsharp_dim7)]), [(4, (42,))]), whole(G7, "G"), whole(CM, "C")],
    )
    analysis = harmony.analyse(harmony.read_gp(gp))
    dim = next(s.chord for s in analysis.segments if s.bar == 1)
    assert analysis.label(dim) == "F#dim7"


def test_track_kinds():
    assert harmony.track_kind("Bass Transcript", "electricGuitar", None, False) == "bass"
    assert harmony.track_kind("Voice", "", None, False) == "melodic"
    assert harmony.track_kind("Rhythm guitar", "electricGuitar", None, False) == "harmonic"
    assert harmony.track_kind("Lead guitar", "electricGuitar", None, False) == "melodic"
    assert harmony.track_kind("Track 4", "drumKit", None, True) == "drums"
    assert harmony.track_kind("Track 2", "", [28, 33, 38, 43], False) == "bass"


def test_cli_writes_beside_the_original(tmp_path, capsys):
    gp = make_gp(tmp_path / "song.gp", [whole(CM, "C"), whole(G7, "G")])
    original = gp.read_bytes()
    assert harmony.main([str(gp), "--chart", str(tmp_path / "chart.txt")]) == 0
    assert (tmp_path / "song (harmony).gp").exists() and gp.read_bytes() == original
    assert "Cm" in (tmp_path / "chart.txt").read_text(encoding="utf-8")
    assert "Cm" in capsys.readouterr().out


def test_not_a_guitar_pro_7_file(tmp_path, capsys):
    old = tmp_path / "old.gp5"
    old.write_bytes(b"\x18FICHIER GUITAR PRO v5.00" + bytes(100))
    with pytest.raises(GuitarProError):
        harmony.read_gp(old)
    empty = tmp_path / "empty.gp"
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("VERSION", "7.0")
    assert harmony.main([str(empty)]) == 2
    assert "not a Guitar Pro 7 or 8 file" in capsys.readouterr().err
    assert not (tmp_path / "empty (harmony).gp").exists()


@needs_node
def test_alphatab_reads_the_track(tmp_path):
    gp = make_gp(tmp_path / "a.gp", [whole(CM, "C"), whole(FM, "F"), whole(G7, "G"), whole(CM, "C")])
    harmony.add_harmony(gp, tmp_path / "b.gp")
    found = export.read_gp(tmp_path / "b.gp")
    assert [t["name"] for t in found["tracks"]] == ["Guitar", "Bass", "Harmony"]
    assert found["bars"] == 4
    chords = found["tracks"][2]["bars"]
    assert all(beat["notes"] for bar in chords for beat in bar)
