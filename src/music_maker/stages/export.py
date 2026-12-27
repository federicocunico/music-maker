"""Write the score as Guitar Pro and MIDI files."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
import zlib
from collections.abc import Iterator
from itertools import accumulate, zip_longest
from pathlib import Path

import mido
import numpy as np
import soundfile as sf

from ..config import EXPORTER
from ..pipeline import Context
from ..project import Project, shortened
from ..quantize import TICKS
from ..storage import read_json, sha256_file, write_json

TICKS_PER_BEAT = 480
UNPACKED = 300 * 10**6  # bytes a Guitar Pro file may take once unpacked, its recording included
# Each result and what its published name adds to the title.
NO_AUDIO = "song-no-audio.gp"
FILES = {"song.gp": "", NO_AUDIO: " (no audio)", "song.mid": ""}
# The signs of a sheet, as sheet/FORMATS.md has them, and what a message calls them.
NOTE_SIGNS = {
    "dead": "dead note",
    "ghost": "ghost note",
    "palm": "palm mute",
    "ring": "let ring",
    "staccato": "staccato",
    "accent": "accent",
    "vibrato": "vibrato",
    "harmonic": "harmonic",
    "harmonic_at": "fret of the harmonic",
    "slide": "slide",
    "slide_in": "slide into the note",
    "legato": "hammer-on or pull-off",
    "bend": "bend",
    "drum": "drum sound",
}
BEAT_SIGNS = {
    "tap": "tapping",
    "slap": "slap",
    "pop": "pop",
    "stroke": "pick stroke",
    "brush": "brush",
    "tremolo": "tremolo",
    "fade": "fade",
    "bar": "whammy bar",
}
MARKS = {
    "repeat_start": "repeat start",
    "repeat_end": "repeat end",
    "endings": "ending",
    "double": "double bar line",
    "section": "section name",
}
# What alphaTab writes in another way than Guitar Pro does. alphaTab reads both, so only this could tell.
# Each looks only for alphaTab's form, because a file may come here twice: a version of the tab that was
# saved without a change is one that the export step wrote.
HARMONIC = b'<Property name="Harmonic"><Enable /></Property>'
AS_GUITAR_PRO = {
    rb"<AntiAccent>normal</AntiAccent>": b"<AntiAccent>Normal</AntiAccent>",
    rb"(?<!" + re.escape(HARMONIC) + rb')(<Property name="HarmonicType">)': HARMONIC + rb"\1",
    rb'(<Repeat start="true" end="false")(?! count)': rb'\1 count="0"',
}
# alphaTab leaves out the sharp or flat of a note when the key has it already, and Guitar Pro never does.
WRITTEN_NOTE = re.compile(rb"<Note id=.*?</Note>", re.DOTALL)
WRITTEN_PITCH = re.compile(
    rb"(<Pitch>\s*<Step>([A-G])</Step>\s*<Accidental>)[#bx]*(</Accidental>\s*<Octave>(-?\d+)</Octave>)"
)
MIDI_NUMBER = re.compile(rb'<Property name="Midi">\s*<Number>(\d+)</Number>')
STEPS = {b"C": 0, b"D": 2, b"E": 4, b"F": 5, b"G": 7, b"A": 9, b"B": 11}
ACCIDENTALS = {-2: b"bb", -1: b"b", 0: b"", 1: b"#", 2: b"x"}
# What XML has no way to say, and the exporter leaves out of titles and names.
UNSAID = re.compile(r"]]>|[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
# How a MIDI file plays what has no length or loudness of its own on paper.
GRACE = TICKS_PER_BEAT // 8
DEAD = TICKS_PER_BEAT // 8
LOUDNESS, GHOST, ACCENT = 90, 55, 12


class ExportFailed(Exception):
    """The exporter stopped. The message is shown to the user."""


def run(ctx: Context) -> None:
    score_file = ctx.stage("arrange") / "score.json"
    score = read_json(score_file)
    tabs: list[tuple[str, Path | None]] = [("song.gp", None)]
    if score.get("source") != "sheet":
        ctx.report(0.1, "preparing audio")
        tabs = [("song.gp", embedded_audio(ctx.project, ctx.out)), (NO_AUDIO, None)]
    for done, (name, audio) in enumerate(tabs):
        ctx.report(0.2 + 0.4 * done, "Guitar Pro file" + (" without audio" if name == NO_AUDIO else ""))
        write_gp(score_file, ctx.out / name, audio)
        problems = compare(score, read_gp(ctx.out / name), with_audio=audio is not None)
        if problems:
            raise ExportFailed("The Guitar Pro file does not match the score: " + "; ".join(problems[:5]))
    write_midi(score, ctx.out / "song.mid")
    (ctx.out / "audio.mp3").unlink(missing_ok=True)


def files_of(project: Project) -> dict[str, str]:
    """``FILES`` for this song: one made from a sheet has no recording, so it has one tab."""
    sheet = project.info.get("source") == "sheet"
    return {name: extra for name, extra in FILES.items() if not (sheet and name == NO_AUDIO)}


def embedded_audio(project: Project, folder: Path) -> Path:
    """The original when it is an MP3 at 44.1 kHz, else an MP3 made from it.

    Sync points in the file are counted in samples at 44.1 kHz.
    """
    if project.original.suffix == ".mp3" and sf.info(str(project.original)).samplerate == 44100:
        return project.original
    target = folder / "audio.mp3"
    cmd = ["ffmpeg", "-v", "error", "-i", str(project.mix), "-c:a", "libmp3lame", "-b:a", "256k", str(target)]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ExportFailed(f"Cannot prepare the audio: {result.stderr.strip()}")
    return target


def node(*args: object) -> str:
    cmd = ["node", "--max-old-space-size=1024", str(EXPORTER / "export.mjs"), *map(str, args)]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300
        )
    except subprocess.TimeoutExpired:
        raise ExportFailed("The exporter did not finish.") from None
    if result.returncode:
        printed = result.stderr.splitlines()
        # Node prints the line of code that failed before the error itself.
        lines = [line for line in printed if re.match(r"\w*Error\b.*:", line)] or printed[-1:]
        raise ExportFailed("The exporter failed: " + (lines[0].strip() if lines else "no message"))
    return result.stdout


def write_gp(score_file: Path, out: Path, audio: Path | None) -> None:
    node("write", score_file, out, *([audio] if audio else []))
    if read_json(score_file).get("source") == "sheet":
        write_as_guitar_pro(out)


def write_as_guitar_pro(tab: Path) -> None:
    """Change what alphaTab wrote to the form found in files of Guitar Pro itself."""
    with zipfile.ZipFile(tab) as z:
        entries = [(entry, z.read(entry)) for entry in z.infolist()]
    with zipfile.ZipFile(tab, "w", zipfile.ZIP_DEFLATED) as z:
        for entry, content in entries:
            if entry.filename.endswith(".gpif"):
                for ours, theirs in AS_GUITAR_PRO.items():
                    content = re.sub(ours, theirs, content)
                content = WRITTEN_NOTE.sub(with_its_name, content)
            z.writestr(entry, content)


def with_its_name(found: re.Match[bytes]) -> bytes:
    """A note of the file with the sharp or flat that its number asks for.

    The first pitch is the one that sounds. A guitar has another, an octave up, with the same name.
    """
    note = found[0]
    number, sounding = MIDI_NUMBER.search(note), WRITTEN_PITCH.search(note)
    if not (number and sounding):
        return note
    step = sounding[2]
    sign = ACCIDENTALS.get(int(number[1]) - 12 * int(sounding[4]) - STEPS[step])
    if sign is None:
        return note
    return WRITTEN_PITCH.sub(lambda p: p[1] + sign + p[3] if p[2] == step else p[0], note)


def read_gp(path: Path) -> dict:
    check_unpacked(path)
    return json.loads(node("read", path))


def check_unpacked(path: Path) -> None:
    """Refuse a Guitar Pro file that is small only because it is packed: it would take all the memory."""
    with path.open("rb") as f:
        head = f.read(8)
    if head.startswith(b"BCFZ"):  # Guitar Pro 6: the size it unpacks to comes first
        if int.from_bytes(head[4:8], "little") > UNPACKED:
            raise ExportFailed("This Guitar Pro file is too large.")
    elif head.startswith(b"PK"):
        left = UNPACKED
        try:
            with zipfile.ZipFile(path) as z:
                for entry in z.infolist():
                    with z.open(entry) as packed:  # counted, because a file can lie about its size
                        while chunk := packed.read(1 << 20):
                            left -= len(chunk)
                            if left < 0:
                                raise ExportFailed("This Guitar Pro file is too large.")
        except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError):
            raise ExportFailed("This Guitar Pro file is damaged.") from None


def compare(score: dict, found: dict, with_audio: bool) -> list[str]:
    """Differences between the score and the file read back."""
    problems = []
    if found["bars"] != len(score["tempos"]):
        problems.append(f"{found['bars']} bars instead of {len(score['tempos'])}")
    if found["beats_per_bar"] != score["beats_per_bar"]:
        problems.append("different time signature")
    if score.get("source") == "sheet":
        problems += compare_bars(score, found)
    if said(found["title"]) != said(score["title"]):
        problems.append("different title")
    if [said(t["name"]) for t in found["tracks"]] != [said(t["name"]) for t in score["tracks"]]:
        return [*problems, "different tracks"]
    for mine, theirs in zip(score["tracks"], found["tracks"], strict=True):
        if mine["strings"] != theirs["strings"]:
            problems.append(f"{mine['name']}: different tuning")
        if mine.get("capo", 0) != theirs.get("capo", 0):
            problems.append(f"{mine['name']}: different capo")
        if not mine["percussion"] and mine["program"] != theirs["program"]:
            problems.append(f"{mine['name']}: different instrument")
        problems += compare_clefs(mine, theirs) + compare_notes(mine, theirs)
    if with_audio:
        expected = [1000 * t for t in score["bar_times"][:-1]]
        if not found["audio_bytes"]:
            problems.append("no audio")
        if len(found["sync_ms"]) != len(expected) or any(
            abs(a - b) > 50 for a, b in zip(expected, found["sync_ms"], strict=False)
        ):
            problems.append("bar lines are more than 50 ms from the recording")
    elif found["audio_bytes"]:
        problems.append("unexpected audio")
    return problems


def said(text: str) -> str:
    """A title or a name as far as a file can hold it."""
    return UNSAID.sub("", text)


def compare_bars(score: dict, found: dict) -> list[str]:
    """Times, tempos, keys and marks, bar by bar. Only a sheet says them for each bar."""
    problems = []
    lines = {"times": "time signature", "tempos": "tempo", "keys": "key"}
    for field, name in lines.items():
        pairs = enumerate(zip(score.get(field) or [], found[field], strict=False), 1)
        problems += [f"bar {number}: the {name} is different" for number, (a, b) in pairs if not alike(a, b)]
    mine, theirs = marks_of(score), marks_of(found)
    for bar in sorted(mine | theirs):
        problems += lost(f"bar {bar + 1}", MARKS, mine.get(bar, {}), theirs.get(bar, {}))
    return problems


def marks_of(score: dict) -> dict[int, dict]:
    """The marks by bar, without a double line after the last bar: every score ends with one."""
    last = len(score["tempos"]) - 1
    return {
        m["bar"]: {
            **m,
            "double": m.get("double") and m["bar"] < last,
            "section": said(m.get("section") or ""),
        }
        for m in score.get("marks", [])
    }


def voices_of(track: dict) -> Iterator[tuple[str, list]]:
    """The bars of every voice, also of the lower staff of a piano, each with a name."""
    for where, staff in (("", track), (", lower staff", track.get("lower"))):
        for n, bars in enumerate([staff["bars"], *staff.get("voices", [])] if staff else [], 1):
            yield where + (f", voice {n}" if n > 1 else ""), bars


def compare_clefs(mine: dict, theirs: dict) -> list[str]:
    """Where the score says no clefs, the exporter takes the usual one of the instrument."""
    problems = []
    for where, a, b in (("", mine, theirs), (", lower staff", mine.get("lower"), theirs.get("lower"))):
        pairs = enumerate(zip((a or {}).get("clefs") or [], (b or {}).get("clefs") or [], strict=False), 1)
        problems += [
            f"{mine['name']}{where}: bar {n}: the clef is different" for n, (x, y) in pairs if x != y
        ]
    return problems


def compare_notes(mine: dict, theirs: dict) -> list[str]:
    problems = []
    ours, read = dict(voices_of(mine)), dict(voices_of(theirs))
    for voice in ours | read:
        pairs = zip_longest(ours.get(voice, []), read.get(voice, []), fillvalue=[])
        for number, (a, b) in enumerate(pairs, 1):
            if not any(beat["notes"] for beat in a + b):
                continue  # a whole bar of silence is written in more than one way
            place = f"{mine['name']}{voice}: bar {number}"
            if [shape(beat) for beat in a] != [shape(beat) for beat in b]:
                problems.append(f"{place} differs")
            else:
                problems += [p for x, y in zip(a, b, strict=True) for p in compare_signs(place, x, y)]
    return problems


def compare_signs(place: str, mine: dict, theirs: dict) -> list[str]:
    # A tapped note makes the beat a tapped one: the reader of the file does not say which note it was.
    a, b = ({**beat, "tap": any(n.get("tap") for n in beat["notes"])} for beat in (mine, theirs))
    problems = lost(place, BEAT_SIGNS, a, b)
    for x, y in zip(sorted(a["notes"], key=note_shape), sorted(b["notes"], key=note_shape), strict=True):
        # The exporter adds the fret of a harmonic, and the drum of a sound, when the score has none.
        known = {
            name: said
            for name, said in NOTE_SIGNS.items()
            if name in x or name not in ("harmonic_at", "drum")
        }
        problems += lost(place, known, x, y)
    if not mine.get("grace") and abs(mine["start"] - theirs["start"]) > 0.5:
        problems.append(f"{place}: a note starts at another time")
    return problems


def lost(place: str, signs: dict[str, str], mine: dict, theirs: dict) -> list[str]:
    """Name each of these signs that is not the same on both sides."""
    problems = []
    for name, said in signs.items():
        a, b = mine.get(name) or None, theirs.get(name) or None
        if not (alike(curve(a), curve(b)) if a and b and name in ("bend", "bar") else alike(a, b)):
            problems.append(f"{place}: the {said} is {'missing' if b is None else 'different'}")
    return problems


def alike(a, b) -> bool:
    """The same value, or numbers as near as the file keeps them."""
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(alike, a, b))
    numbers = isinstance(a, int | float) and isinstance(b, int | float)
    return abs(a - b) < 0.01 if numbers else a == b


def curve(points: list) -> list[float]:
    """The height of a bend along the note: the file has other points for the same bend."""
    places, heights = zip(*points, strict=True)
    return [float(h) for h in np.interp(range(0, 61, 5), places, heights)]


def shape(beat: dict) -> tuple:
    """What must survive the file format: note value and notes, with string and fret when there are any."""
    notes = sorted(map(note_shape, beat["notes"]))
    if beat.get("grace"):
        return "grace", 0, 0, notes  # Guitar Pro chooses the value of a grace note
    return beat["value"], beat["dots"], beat["tuplet"], notes


def note_shape(note: dict) -> tuple:
    # String and fret say where a harmonic is played, not which pitch is heard.
    pitch = -1 if "harmonic" in note and "string" in note else note.get("percussion", note.get("pitch"))
    return pitch, note["tie"], note.get("string", -1), note.get("fret", -1)


def write_midi(score: dict, out: Path) -> None:
    """One track per part after a tempo track. Repeats are played once, as the tab counts its bars."""
    midi = mido.MidiFile(ticks_per_beat=TICKS_PER_BEAT)
    times = score.get("times") or [[score["beats_per_bar"], 4]] * len(score["tempos"])
    starts = [0, *accumulate(TICKS_PER_BEAT * 4 * beats // unit for beats, unit in times)]
    midi.tracks.append(conductor(score, times, starts))
    channels = [c for c in range(16) if c != 9]
    for index, track in enumerate(score["tracks"]):
        channel = 9 if track["percussion"] else channels[index % 15]
        notes = one_key_each([n for _, bars in voices_of(track) for n in played(bars, starts)])
        events = [
            (s, 1, mido.Message("note_on", channel=channel, note=p, velocity=v)) for s, _, p, v in notes
        ]
        events += [(e, 0, mido.Message("note_off", channel=channel, note=p)) for _, e, p, _ in notes]
        out_track = mido.MidiTrack([mido.MetaMessage("track_name", name=latin(track["name"]))])
        if not track["percussion"]:
            out_track.append(mido.Message("program_change", channel=channel, program=track["program"]))
        now = 0
        for at, _, message in sorted(events, key=lambda e: e[:2]):
            out_track.append(message.copy(time=at - now))
            now = at
        midi.tracks.append(out_track)
    midi.save(out)


def conductor(score: dict, times: list, starts: list[int]) -> mido.MidiTrack:
    """The track with the title, the times and the tempos."""
    track = mido.MidiTrack([mido.MetaMessage("track_name", name=latin(score["title"]))])
    now = 0
    for i, (time, tempo) in enumerate(zip(times, score["tempos"], strict=True)):
        if i == 0 or time != times[i - 1]:
            beats, unit = time
            track.append(
                mido.MetaMessage("time_signature", numerator=beats, denominator=unit, time=starts[i] - now)
            )
            now = starts[i]
        if i == 0 or tempo != score["tempos"][i - 1]:
            track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(tempo), time=starts[i] - now))
            now = starts[i]
    return track


def played(bars: list[list[dict]], starts: list[int]) -> list[list[int]]:
    """The notes of a voice as [start, end, pitch, velocity]. Tied notes become one long note."""
    unit = TICKS_PER_BEAT // TICKS
    notes: list[list[int]] = []
    sounding: dict[int, list[int]] = {}
    graces: list[dict] = []
    for bar, bar_start in zip(bars, starts, strict=False):
        for beat in bar:
            start = max(0, bar_start + round(beat["start"] * unit))
            if beat.get("grace") and not beat["ticks"]:
                graces.append(beat)
                continue
            # Grace notes take their time from the note before, or push the first note of the song.
            first = max(0, start - GRACE * len(graces))
            for k, grace in enumerate(graces):
                strike(grace, first + GRACE * k, first + GRACE * (k + 1), notes, sounding)
            end = start + round(beat["ticks"] * unit)
            strike(beat, first + GRACE * len(graces), end, notes, sounding)
            graces = []
    return notes


def strike(beat: dict, start: int, end: int, notes: list[list[int]], sounding: dict[int, list[int]]) -> None:
    for note in beat["notes"]:
        pitch = note.get("percussion", note.get("pitch"))
        if note["tie"] and pitch in sounding:
            if not note.get("dead"):
                sounding[pitch][1] = end
            continue
        stop = min(end, start + DEAD) if note.get("dead") else end
        if note.get("staccato"):
            stop = (start + stop) // 2
        loudness = GHOST if note.get("ghost") or note.get("dead") else LOUDNESS
        sounding[pitch] = [start, stop, pitch, loudness + ACCENT * note.get("accent", 0)]
        notes.append(sounding[pitch])


def one_key_each(notes: list[list[int]]) -> list[list[int]]:
    """A pitch that two voices share is one key: struck once, and let go before it is struck again."""
    kept: list[list[int]] = []
    last: dict[int, list[int]] = {}
    for note in sorted(notes, key=lambda n: n[0]):
        before = last.get(note[2])
        if before and before[0] == note[0]:
            before[1], before[3] = max(before[1], note[1]), max(before[3], note[3])
            continue
        if before and before[1] > note[0]:
            before[1] = note[0]
        last[note[2]] = note
        kept.append(note)
    return kept


def latin(text: str) -> str:
    """MIDI text has no Unicode."""
    return text.encode("latin-1", "replace").decode("latin-1")


def publish(project: Project, results: Path | None = None, label: str = "") -> list[Path]:
    """Copy the results to ``exports/`` without touching files the user edited.

    Without ``results``, those of the song: its tabs come from the harmony stage when it has one.
    """
    from . import harmony

    files = files_of(project)
    sources = {name: (results or project.stage_dir("export")) / name for name in files}
    if results is None:
        sources |= harmony.published(project)
    record_file = project.exports / ".exported.json"
    record = read_json(record_file) if record_file.exists() else {}
    title = "".join(c for c in project.info["title"] if c not in '<>:"/\\|?*')
    title = shortened(title).strip(" .") or project.name
    project.exports.mkdir(exist_ok=True)
    written = []
    for name, extra in files.items():
        source = sources[name]
        extra = label + extra
        digest = sha256_file(source)
        n = 1
        while True:
            target = project.exports / (
                f"{title}{extra}{source.suffix}" if n == 1 else f"{title}{extra} {n}{source.suffix}"
            )
            current = sha256_file(target) if target.exists() else None
            if current in (None, digest) or current == record.get(target.name):
                try:
                    if current != digest:
                        shutil.copyfile(source, target)
                    break
                except PermissionError:
                    pass  # open in another program
            n += 1
        record[target.name] = digest
        written.append(target)
    write_json(record_file, record)
    return written
