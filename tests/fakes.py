"""Songs made of tones, and stand-ins for the neural models that know their notes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from music_maker.models import lead_rhythm, registry
from music_maker.stages import rhythm, separate, transcribe
from music_maker.studio.computer import Card

CARD = Card("Stand-in", 24 << 30, 2 << 30, 5)
RATE, BEAT = 44100, 0.5
BASS = [(i * BEAT, 33 + i % 5) for i in range(32)]
GUITAR = [(i * BEAT + BEAT / 2, 52 + p) for i in range(32) for p in (0, 4, 7)]


@dataclass
class Song:
    seconds: int
    stems: dict[str, np.ndarray]
    # (onset, pitch, label), and the passes that hear it: all of them when empty.
    notes: list[tuple[float, int, str, tuple[str, ...]]]

    @property
    def mix(self) -> np.ndarray:
        return sum(self.stems.values())


def tones(events, seconds, level=0.2):
    audio = np.zeros(RATE * seconds)
    t = np.arange(int(0.2 * RATE)) / RATE
    for onset, pitch in events:
        at = int(onset * RATE)
        audio[at : at + len(t)] += (
            level * np.sin(2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t) * np.exp(-t * 8)
        )
    return audio[:, None].repeat(2, 1).astype(np.float32)


def clicks(times, seconds):
    audio = np.zeros(RATE * seconds)
    for time in times:
        at = int(time * RATE)
        audio[at : at + 800] += np.random.default_rng(0).normal(0, 0.2, 800) * np.exp(-np.arange(800) / 150)
    return audio[:, None].repeat(2, 1).astype(np.float32)


def plain_song(seconds=16) -> Song:
    """Guitar, bass and drums that every pass hears the same way."""
    silence = np.zeros((RATE * seconds, 2), dtype=np.float32)
    stems = {
        "bass": tones(BASS, seconds),
        "guitar": tones(GUITAR, seconds),
        "drums": clicks(np.arange(0, 16, BEAT), seconds),
        "piano": silence,
        "other": silence,
    }
    notes = (
        [(t, p, "electric_bass", ()) for t, p in BASS]
        + [(t, p, "clean_electric_guitar", ()) for t, p in GUITAR]
        + [(i * BEAT, 36, "drums", ()) for i in range(32)]
    )
    return Song(seconds, stems, notes)


def doubtful_song() -> Song:
    """The same with a horn, a note that only two passes hear, and one that only one hears."""
    song = plain_song()
    horn = [(4 + i * BEAT, 70 + i % 3) for i in range(20)]
    song.stems["other"] = tones(horn, song.seconds, 0.3)
    # Half of them leak into the guitar stem, enough to leave their owner open.
    song.stems["guitar"] = song.stems["guitar"] + tones(horn[:10], song.seconds, 0.17)
    for t, p in horn:
        song.notes += [(t, p, "trumpet", ("mix",)), (t, p, "clean_electric_guitar", ("shifted", "lineup"))]
        song.notes += [(t, p, "trumpet", ("stems",))]
    # Every bar of the guitar has the same chords, but bar 6 has one wrong note.
    wrong = 5 * 4 * BEAT + BEAT + BEAT / 2
    song.notes = [(t, 60 if (t, p) == (wrong, 59) else p, *rest) for t, p, *rest in song.notes]
    song.notes += [
        (2.125, 64, "clean_electric_guitar", ("mix", "lineup")),
        (4.125, 66, "clean_electric_guitar", ("mix", "shifted")),
        (6.125, 62, "clean_electric_guitar", ("mix",)),
    ]
    return song


class FakeTranscriber:
    passes = 0
    engines: list[str] = []  # of each time the model was loaded
    song: Song

    def __init__(self, engine="muscriptor"):
        FakeTranscriber.engines.append(engine)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def notes(self, audio, rate, labels, report, lead=0.0):
        FakeTranscriber.passes += 1
        report(0.5)
        if len(audio) < len(self.song.mix) - RATE:
            return self.piece(audio, labels)
        whole = np.allclose(audio[:RATE], self.song.mix[:RATE], atol=1e-3)
        name = "mix" if labels is None else "shifted" if lead else "lineup" if whole else "stems"
        return [
            {"onset": t, "offset": t + 0.2, "pitch": p, "label": label}
            for t, p, label, heard in sorted(self.song.notes)
            if (labels is None or label in labels) and (not heard or name in heard)
        ]

    def piece(self, audio, labels):
        """A few bars cut from the mix or a stem: the notes every pass hears there."""
        mono = audio.mean(1)
        n = len(mono)

        def place(source):
            """Where the piece fits best in this recording, and how far off it is there."""
            whole = source.mean(1)
            size = 1 << (len(whole) + n).bit_length()
            fit = np.fft.irfft(np.fft.rfft(whole, size) * np.conj(np.fft.rfft(mono, size)), size)
            k = int(np.argmax(fit[: len(whole) - n + 1]))
            return float(np.abs(whole[k : k + n] - mono).mean()), k

        _, start = min(place(source) for source in [self.song.mix, *self.song.stems.values()])
        begin, end = start / RATE, (start + n) / RATE
        return [
            {"onset": t - begin, "offset": t - begin + 0.2, "pitch": p, "label": label}
            for t, p, label, heard in sorted(self.song.notes)
            if (labels is None or label in labels) and not heard and begin <= t < end
        ]


def install(patch: Callable, song: Song) -> None:
    """Replace every model. ``patch`` is ``setattr`` or pytest's version of it."""
    silence = np.zeros_like(song.mix)
    beats = np.arange(0, song.seconds, BEAT)
    splits = {
        registry.SIX_STEMS.filename: {**song.stems, "vocals": silence},
        registry.LEAD_BACKING.filename: {"vocals": silence, "instrumental": silence},
        registry.DRUM_PIECES.filename: {
            **dict.fromkeys(("snare", "toms", "hh", "ride", "crash"), silence),
            "kick": song.stems["drums"],
        },
        registry.WINDS.filename: {"woodwinds": song.stems["other"]},
    }
    patch(separate.separator, "separate", lambda audio, rate, weights: dict(splits[weights.filename]))
    patch(rhythm.beat_model, "detect", lambda path: (beats, beats[::4]))
    patch(transcribe, "Transcriber", FakeTranscriber)
    patch(transcribe.adtof, "hits", lambda path: [{"onset": float(t), "piece": "kick"} for t in beats])
    # The lead is the louder track everywhere, so it takes the guitar notes.
    patch(lead_rhythm, "split", lambda audio, rate, report=None: (audio * 0.7, audio * 0.6))
    patch(registry, "muscriptor_access", lambda: (True, "downloaded"))
    FakeTranscriber.song = song
