"""Songs whose notes are published, imported as songs with a reference.

BabySlakh: 20 synthesized songs with their MIDI, CC BY 4.0, 883 MB.
    https://zenodo.org/records/4603870, unpacked in data/slakh.
    A minute of each, from 0:20. Four songs were used to choose the pipeline's
    values and are left out, so the measure is not flattered by them.
GuitarSet: real acoustic guitar with hexaphonic annotations, CC BY 4.0.
    https://zenodo.org/records/3371780. `--download` fetches 700 MB once and
    keeps one comping and one solo excerpt of each style.
"""

from __future__ import annotations

import json
import shutil
import urllib.request
import zipfile
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

import mido
import numpy as np
import soundfile as sf

from ..audio import read_audio
from ..config import REPO
from ..project import Project, import_song
from ..stages.consensus import DRUM_PITCHES as PIECES
from ..storage import read_json, write_json
from .metrics import class_of_program
from .notes import HIT, drum_pitch
from .reference import folder as reference_folder

DATA = REPO / "data"
SLAKH = DATA / "slakh" / "babyslakh_16k"
GUITARSET = DATA / "guitarset"
START, LENGTH = 20, 60
# Songs used to choose the values in consensus.py; measuring on them would flatter.
TUNED_ON = ("Track00006", "Track00010", "Track00011", "Track00016")
ZENODO = "https://zenodo.org/api/records/3371780/files/{}/content"
STYLES = ("BN", "Funk", "Jazz", "Rock", "SS")


class DatasetError(Exception):
    """The message is shown to the user."""


# --- BabySlakh -----------------------------------------------------------------


def slakh_songs(workspace: Path, limit: int | None = None) -> list[Project]:
    """Excerpts of the songs not used for tuning, imported once."""
    if not SLAKH.exists():
        raise DatasetError(
            f"BabySlakh is not in {SLAKH}. Download babyslakh_16k.tar.gz (883 MB) from "
            "https://zenodo.org/records/4603870 and unpack it in data/slakh."
        )
    names = sorted(p.name for p in SLAKH.iterdir() if (p / "all_src.mid").exists() and p.name not in TUNED_ON)
    clips = workspace / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    projects = []
    for name in names[:limit]:
        clip = clips / f"{name}.wav"
        if not clip.exists():
            info = sf.info(SLAKH / name / "mix.wav")
            audio, rate = sf.read(
                SLAKH / name / "mix.wav", start=START * info.samplerate, frames=LENGTH * info.samplerate
            )
            sf.write(clip, audio, rate)
        projects.append(import_song(clip, workspace))
    return projects


def slakh_truth(midi_file: Path) -> list[dict]:
    """Every note of the excerpt, with its instrument class."""
    midi = mido.MidiFile(midi_file)
    merged = mido.merge_tracks(midi.tracks)
    # In file order, so that a tempo at the very start replaces the default of 120.
    changes = [(0, 500000)] + [(t, m.tempo) for t, m in absolute(merged) if m.type == "set_tempo"]
    ticks, seconds, tempos = [0], [0.0], [changes[0][1]]
    for tick, tempo in changes:
        if tick == ticks[-1]:
            tempos[-1] = tempo
            continue
        seconds.append(seconds[-1] + (tick - ticks[-1]) * tempos[-1] / 1e6 / midi.ticks_per_beat)
        ticks.append(tick)
        tempos.append(tempo)

    def clock(tick: int) -> float:
        i = bisect_right(ticks, tick) - 1
        return seconds[i] + (tick - ticks[i]) * tempos[i] / 1e6 / midi.ticks_per_beat - START

    notes = []
    for track in midi.tracks:
        programs, sounding = defaultdict(int), defaultdict(list)
        for tick, m in absolute(track):
            if m.type == "program_change":
                programs[m.channel] = m.program
            elif m.type == "note_on" and m.velocity:
                sounding[m.channel, m.note].append(tick)
            elif m.type in ("note_on", "note_off") and sounding[m.channel, m.note]:
                start = sounding[m.channel, m.note].pop(0)
                drum = m.channel == 9
                notes.append({
                    "onset": clock(start), "offset": clock(start) + HIT if drum else clock(tick),
                    "pitch": m.note, "track": class_of_program(programs[m.channel], drum),
                })  # fmt: skip
    return sorted(notes, key=lambda n: n["onset"])


def absolute(track):
    now = 0
    for m in track:
        now += m.time
        yield now, m


def slakh_delay(notes: list[dict], hits: list[dict], found: list[dict]) -> float | None:
    """The constant delay between MIDI and audio, from the pitched notes and the drums.

    None when no delay makes them agree: then the two are not the same performance.
    """
    delays = np.array(sorted(np.arange(-300, 301) / 100, key=abs))
    tonal = defaultdict(list)
    for n in notes:
        if n["track"] != "drums":
            tonal[n["pitch"]].append(n["onset"])
    agree, close = np.zeros(len(delays)), np.zeros(len(delays))
    for n in found:
        if real := tonal.get(n["pitch"]):
            distance = np.abs(np.array(real)[:, None] + delays - n["onset"]).min(0)
            agree += distance < 0.05
            close += np.clip(1 - distance / 0.05, 0, None)
    # Many delays give the same count; the one with the smallest errors is right.
    if len(found) >= 50 and agree[close.argmax()] / len(found) >= 0.4:
        return round(float(delays[close.argmax()]), 2)

    drums = np.zeros(len(delays))
    count = 0
    for piece, pitches in (("kick", (35, 36)), ("snare", (37, 38, 39, 40))):
        real = np.array([n["onset"] for n in notes if n["track"] == "drums" and n["pitch"] in pitches])
        mine = [h["onset"] for h in hits if h["piece"] == piece]
        if len(real) and mine:
            count += len(mine)
            for x in mine:
                drums += np.abs(real[:, None] + delays - x).min(0) < 0.025
    if count and drums.max() / count >= 0.6:
        return float(delays[drums.argmax()])
    return None


def slakh_reference(project: Project) -> bool:
    """Write the reference of a transcribed excerpt. False when audio and MIDI do not match."""
    name = project.info["title"]
    notes = slakh_truth(SLAKH / name / "all_src.mid")
    found = read_json(project.stage_dir("consensus") / "notes.json")["notes"]
    delay = slakh_delay(
        notes,
        read_json(project.stage_dir("drum_hits") / "hits.json")["adtof"],
        [n for n in found if n["accepted"]],
    )
    if delay is None:
        return False
    kept = []
    for n in notes:
        onset, drum = n["onset"] + delay, n["track"] == "drums"
        # Percussion the tab cannot write, such as tambourine, is left out.
        if 0 <= onset < LENGTH and (not drum or n["pitch"] in PIECES):
            pitch = drum_pitch(PIECES[n["pitch"]]) if drum else n["pitch"]
            kept.append(
                {**n, "onset": round(onset, 4), "offset": round(n["offset"] + delay, 4), "pitch": pitch}
            )
    audio, rate = read_audio(project.stage_dir("separate") / "bass.wav")
    write_dataset_reference(project, f"BabySlakh {name}, 0:20 to 1:20", sounding_bass(kept, audio, rate))
    return True


def sounding_bass(notes: list[dict], audio: np.ndarray, rate: int) -> list[dict]:
    """Bass notes at the octave where they sound.

    Most basses of BabySlakh play the notes up to B flat 1 an octave above the
    MIDI. A note that sounds an octave higher lacks the odd harmonics of the
    written one. This is decided for each pitch of a song, from the recording and
    never from the transcription, which is what the reference judges.
    """
    mono, size = audio.mean(1), round(0.5 * rate)
    ratios = defaultdict(list)
    for n in notes:
        start = round((n["onset"] + 0.03) * rate)
        window = mono[start : start + size]
        if n["track"] != "bass" or len(window) < size:
            continue
        power = np.abs(np.fft.rfft(window * np.hanning(size), 4 * size)) ** 2
        base = 440 * 2 ** ((n["pitch"] - 69) / 12) * 4 * size / rate

        def at(harmonic: int, base=base, power=power) -> float:
            return power[int(base * harmonic * 0.985) : int(base * harmonic * 1.015) + 2].max()

        ratios[n["pitch"]].append((at(1) + at(3) + at(5)) / (at(2) + at(4) + at(6) + 1e-12))
    higher = {p for p, r in ratios.items() if np.median(r) < 0.05}
    return [
        {**n, "pitch": n["pitch"] + 12} if n["track"] == "bass" and n["pitch"] in higher else n for n in notes
    ]


def write_dataset_reference(project: Project, label: str, notes: list[dict]) -> None:
    folder = reference_folder(project)
    folder.mkdir(exist_ok=True)
    write_json(
        folder / "1.json",
        {
            "id": "1",
            "source": "dataset",
            "label": label,
            "start": 0.0,
            "end": project.info["duration"],
            "tracks": None,
            "notes": notes,
        },
    )


# --- GuitarSet -----------------------------------------------------------------


def guitarset_download(say: Callable[[str], None]) -> None:
    """Fetch the annotations and the microphone recordings, keep a few excerpts."""
    GUITARSET.mkdir(parents=True, exist_ok=True)
    for name in ("annotation.zip", "audio_mono-mic.zip"):
        target = GUITARSET / name
        if not target.exists():
            say(f"Downloading {name} from zenodo.org…")
            part = target.with_suffix(".part")
            with urllib.request.urlopen(ZENODO.format(name)) as answer, part.open("wb") as out:  # noqa: S310
                shutil.copyfileobj(answer, out, 1 << 20)
            part.rename(target)
    with (
        zipfile.ZipFile(GUITARSET / "annotation.zip") as notes,
        zipfile.ZipFile(GUITARSET / "audio_mono-mic.zip") as audio,
    ):
        sounds = {Path(n).name: n for n in audio.namelist() if n.endswith(".wav")}
        chosen = guitarset_choice(sorted(Path(n).name for n in notes.namelist() if n.endswith(".jams")))
        for jams in chosen:
            stem = jams.removesuffix(".jams")
            member = next(n for n in notes.namelist() if n.endswith(jams))
            (GUITARSET / jams).write_bytes(notes.read(member))
            (GUITARSET / f"{stem}.wav").write_bytes(audio.read(sounds[f"{stem}_mic.wav"]))
    for name in ("annotation.zip", "audio_mono-mic.zip"):
        (GUITARSET / name).unlink()
    say(f"Kept {len(chosen)} excerpts in {GUITARSET}.")


def guitarset_choice(names: list[str]) -> list[str]:
    """One comping and one solo excerpt of each style, each by another player when possible."""
    chosen, players = [], set()
    for style in STYLES:
        for part in ("comp", "solo"):
            found = [n for n in names if n.split("_")[1].startswith(style) and n.endswith(f"_{part}.jams")]
            fresh = [n for n in found if n[:2] not in players] or found
            if fresh:
                chosen.append(fresh[0])
                players.add(fresh[0][:2])
    return chosen


def guitarset_songs(workspace: Path, limit: int | None = None) -> list[Project]:
    excerpts = sorted(GUITARSET.glob("*.jams")) if GUITARSET.exists() else []
    if not excerpts:
        raise DatasetError(
            "GuitarSet is not downloaded. Run `music-maker evaluate --dataset guitarset --download` (700 MB once)."
        )
    projects = []
    for jams in excerpts[:limit]:
        project = import_song(jams.with_suffix(".wav"), workspace)
        if not (reference_folder(project) / "1.json").exists():
            write_dataset_reference(project, f"GuitarSet {jams.stem}", guitarset_truth(jams))
        projects.append(project)
    return projects


def guitarset_truth(jams: Path) -> list[dict]:
    """The notes of all six strings."""
    data = json.loads(jams.read_text(encoding="utf-8"))
    notes = [
        {
            "onset": round(float(n["time"]), 4),
            "offset": round(float(n["time"] + n["duration"]), 4),
            "pitch": int(round(n["value"])),
            "track": "guitar",
        }
        for a in data["annotations"]
        if a["namespace"] == "note_midi"
        for n in a["data"]
    ]
    return sorted(notes, key=lambda n: (n["onset"], n["pitch"]))
