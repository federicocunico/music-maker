"""Write the score as Guitar Pro and MIDI files."""

from __future__ import annotations

import json
import shutil
import subprocess
import zipfile
import zlib
from pathlib import Path

import mido
import soundfile as sf

from ..config import EXPORTER
from ..pipeline import Context
from ..project import Project
from ..quantize import TICKS
from ..storage import read_json, sha256_file, write_json

TICKS_PER_BEAT = 480
UNPACKED = 300 * 10**6  # bytes a Guitar Pro file may take once unpacked, its recording included
# Each result and what its published name adds to the title.
FILES = {"song.gp": "", "song-no-audio.gp": " (no audio)", "song.mid": ""}


class ExportFailed(Exception):
    """The exporter stopped. The message is shown to the user."""


def run(ctx: Context) -> None:
    score_file = ctx.stage("arrange") / "score.json"
    score = read_json(score_file)
    ctx.report(0.1, "preparing audio")
    recording = embedded_audio(ctx.project, ctx.out)
    for done, (name, audio) in enumerate([("song.gp", recording), ("song-no-audio.gp", None)]):
        ctx.report(0.2 + 0.4 * done, "Guitar Pro file" + ("" if audio else " without audio"))
        write_gp(score_file, ctx.out / name, audio)
        problems = compare(score, read_gp(ctx.out / name), with_audio=audio is not None)
        if problems:
            raise ExportFailed("The Guitar Pro file does not match the score: " + "; ".join(problems[:5]))
    write_midi(score, ctx.out / "song.mid")
    (ctx.out / "audio.mp3").unlink(missing_ok=True)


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
        lines = [
            line for line in result.stderr.splitlines() if "Error" in line
        ] or result.stderr.splitlines()[-1:]
        raise ExportFailed("The exporter failed: " + (lines[0].strip() if lines else "no message"))
    return result.stdout


def write_gp(score_file: Path, out: Path, audio: Path | None) -> None:
    node("write", score_file, out, *([audio] if audio else []))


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
    if [t["name"] for t in found["tracks"]] != [t["name"] for t in score["tracks"]]:
        return [*problems, "different tracks"]
    for mine, theirs in zip(score["tracks"], found["tracks"], strict=True):
        if mine["strings"] != theirs["strings"]:
            problems.append(f"{mine['name']}: different tuning")
        for number, (a, b) in enumerate(zip(mine["bars"], theirs["bars"], strict=False), 1):
            if [shape(beat) for beat in a] != [shape(beat) for beat in b]:
                problems.append(f"{mine['name']}: bar {number} differs")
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


def shape(beat: dict) -> tuple:
    """What must survive the file format: note value and notes, with string and fret when there are any."""
    notes = sorted(
        (n.get("percussion", n.get("pitch")), n["tie"], n.get("string", -1), n.get("fret", -1))
        for n in beat["notes"]
    )
    return beat["value"], beat["dots"], beat["tuplet"], notes


def write_midi(score: dict, out: Path) -> None:
    """One track per part after a tempo track. Tied notes become one long note."""
    midi = mido.MidiFile(ticks_per_beat=TICKS_PER_BEAT)
    unit = TICKS_PER_BEAT // TICKS
    bar_length = score["beats_per_bar"] * TICKS_PER_BEAT
    conductor = mido.MidiTrack([mido.MetaMessage("track_name", name=latin(score["title"]))])
    conductor.append(mido.MetaMessage("time_signature", numerator=score["beats_per_bar"], denominator=4))
    waiting = 0
    for i, tempo in enumerate(score["tempos"]):
        if i == 0 or tempo != score["tempos"][i - 1]:
            conductor.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(tempo), time=waiting))
            waiting = 0
        waiting += bar_length
    midi.tracks.append(conductor)

    channels = [c for c in range(16) if c != 9]
    for index, track in enumerate(score["tracks"]):
        channel = 9 if track["percussion"] else channels[index % 15]
        notes: list[list[int]] = []  # [start, end, pitch, velocity]
        sounding: dict[int, list[int]] = {}
        for number, bar in enumerate(track["bars"]):
            for beat in bar:
                start = number * bar_length + round(beat["start"] * unit)
                end = start + round(beat["ticks"] * unit)
                for note in beat["notes"]:
                    pitch = note.get("percussion", note.get("pitch"))
                    if note["tie"] and pitch in sounding:
                        sounding[pitch][1] = end
                    else:
                        sounding[pitch] = [start, end, pitch, 90]
                        notes.append(sounding[pitch])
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


def latin(text: str) -> str:
    """MIDI text has no Unicode."""
    return text.encode("latin-1", "replace").decode("latin-1")


def publish(project: Project, results: Path | None = None, label: str = "") -> list[Path]:
    """Copy the results to ``exports/`` without touching files the user edited.

    Without ``results``, those of the song: its tabs come from the harmony stage when it has one.
    """
    from . import harmony

    sources = {name: (results or project.stage_dir("export")) / name for name in FILES}
    if results is None:
        sources |= harmony.published(project)
    record_file = project.exports / ".exported.json"
    record = read_json(record_file) if record_file.exists() else {}
    title = "".join(c for c in project.info["title"] if c not in '<>:"/\\|?*').strip(" .") or project.name
    project.exports.mkdir(exist_ok=True)
    written = []
    for name, extra in FILES.items():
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
