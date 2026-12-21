"""Playing techniques heard in a stem: bends, slides, hammer-ons, pull-offs, vibrato, palm mutes.

The pitch of each note is followed in the stem (pYIN), with the loudness:

- a new pick is a jump in loudness; legato notes have none;
- a bend rises gradually, by at most a tone and a half, then holds;
- a slide glides, up or down, without a new pick;
- a hammer-on or pull-off changes pitch at once, without a new pick;
- vibrato is a regular wobble of 4 to 9 per second;
- a palm mute dies away fast and sounds dark.

Contours are unreliable when several notes sound together, so only notes
played alone are looked at. Everything found is a suggestion with a confidence.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

TECHNIQUES = ("bend", "slide", "hammer", "pull", "vibrato", "palm_mute")
RATE = 22050
HOP = 128
# A new pick makes the sound this much louder at the next note.
PICKED = 1.15
# Contour points this close to a pitch count as being on it, in semitones.
ON_PITCH = 0.35
# Pitch changes faster than this are hammer-ons or pull-offs; slower ones glide. The
# tracker smears a jump of a semitone or two over up to 0.041 s, and wider jumps
# over 0.023 s; synthetic bends take 0.046 s and more, fast slides 0.035 s.
INSTANT = 0.045
INSTANT_WIDE = 0.03
# Notes overlapping less than this are still played one at a time.
OVERLAP = 0.03
# Notes closer than this are joined in one phrase.
JOINED = 0.08


@dataclass(frozen=True)
class Found:
    technique: str
    notes: tuple[int, ...]  # one note, or the two notes a legato joins
    confidence: float
    amount: float = 0.0  # semitones of a bend or slide

    def as_json(self) -> dict:
        return {
            "technique": self.technique,
            "notes": list(self.notes),
            "confidence": round(self.confidence, 2),
            "amount": round(self.amount, 2),
        }


@dataclass
class Contour:
    times: np.ndarray
    pitch: np.ndarray  # semitones, nan where no pitch is heard
    level: np.ndarray  # dB
    brightness: np.ndarray  # spectral centroid over the fundamental

    def at(self, t: float) -> int:
        return int(np.clip(np.searchsorted(self.times, t), 0, len(self.times) - 1))

    def span(self, start: float, end: float) -> slice:
        return slice(self.at(start), max(self.at(end), self.at(start) + 1))


def alone(notes: list[dict]) -> list[dict]:
    """Notes that no other note of the part overlaps."""
    ordered = sorted(notes, key=lambda n: n["onset"])
    kept = []
    for i, note in enumerate(ordered):
        others = ordered[max(0, i - 8) : i] + ordered[i + 1 : i + 9]
        if all(min(note["offset"], o["offset"]) - max(note["onset"], o["onset"]) < OVERLAP for o in others):
            kept.append(note)
    return kept


def phrases(notes: list[dict]) -> list[list[dict]]:
    found: list[list[dict]] = []
    for note in notes:
        if found and note["onset"] - found[-1][-1]["offset"] < JOINED:
            found[-1].append(note)
        else:
            found.append([note])
    return found


def contour(audio: np.ndarray, rate: int, start: float, end: float, low: int, high: int) -> Contour:
    """Pitch, level and brightness of a stretch of a stem."""
    import librosa

    begin = max(0, round(start * rate))
    piece = audio[begin : round(end * rate)]
    mono = piece.mean(1) if piece.ndim == 2 else piece
    mono = librosa.resample(mono.astype(np.float32), orig_sr=rate, target_sr=RATE)
    frame = 4096 if low < 40 else 2048
    mono = np.pad(mono, (0, max(0, frame - len(mono))))
    f0, voiced, _ = librosa.pyin(
        mono,
        fmin=float(librosa.midi_to_hz(low - 4)),
        fmax=float(librosa.midi_to_hz(high + 4)),
        sr=RATE,
        frame_length=frame,
        hop_length=HOP,
        center=True,
    )
    pitch = np.where(voiced, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan)
    # Short frames for loudness, so that a pick is not smeared over the note before.
    rms = librosa.feature.rms(y=mono, frame_length=512, hop_length=HOP, center=True)[0]
    centroid = librosa.feature.spectral_centroid(y=mono, sr=RATE, n_fft=1024, hop_length=HOP, center=True)[0]
    size = min(len(pitch), len(rms), len(centroid))
    times = begin / rate + librosa.frames_to_time(np.arange(size), sr=RATE, hop_length=HOP)
    fundamental = librosa.midi_to_hz(np.where(np.isnan(pitch[:size]), (low + high) / 2, pitch[:size]))
    return Contour(
        times,
        pitch[:size],
        20 * np.log10(np.maximum(rms[:size], 1e-6)),
        centroid[:size] / fundamental,
    )


def picked(c: Contour, at: float) -> float:
    """How much louder the string gets at a note start: about 1 for legato, more for a pick.

    Spectral flux would also show the pick's noise, but every change of pitch
    makes flux too, legato or not.
    """
    before = c.level[c.span(at - 0.03, at - 0.005)]
    after = c.level[c.span(at - 0.005, at + 0.03)]
    if not len(before) or not len(after):
        return 10.0
    return float(10 ** ((after.max() - np.median(before)) / 20))


def legato(c: Contour, a: dict, b: dict, fretted: bool) -> Found | None:
    """A bend, slide, hammer-on or pull-off joining two notes, or None."""
    interval = b["pitch"] - a["pitch"]
    if interval == 0 or b["onset"] - a["offset"] > JOINED:
        return None
    jump = picked(c, b["onset"])
    # A muted note is darker, so quieter, even when picked; and a legato note rings on.
    if jump >= PICKED or decay(c, b) is not None:
        return None
    around = c.pitch[c.span(b["onset"] - 0.08, b["onset"] + 0.08)]
    heard = np.mean(~np.isnan(around)) if len(around) else 0.0
    if heard < 0.7:
        return None
    window = c.span(a["onset"] + 0.02, b["onset"] + 0.15)
    times, pitch = c.times[window], c.pitch[window]
    # The time from a fifth to four fifths of the way, which the pitch tracker smears least.
    way = (pitch - a["pitch"]) / interval
    left = np.nonzero(way <= 0.2)[0]
    reached = np.nonzero(way >= 0.8)[0]
    if not len(left) or not len(reached):
        return None
    leave = left[left < reached[0]]
    if not len(leave):
        return None
    glide = float(times[reached[0]] - times[leave[-1]])
    sure = float(np.clip((PICKED - jump) / (PICKED - 1.0), 0, 1) * heard)
    if stepped(times, pitch, a["pitch"], b["pitch"]):
        return Found("slide", (a["id"], b["id"]), sure, float(interval))
    if glide < (INSTANT if abs(interval) <= 2 else INSTANT_WIDE):
        if abs(interval) > 5:
            return None
        return Found("hammer" if interval > 0 else "pull", (a["id"], b["id"]), sure)
    # A bend rises and holds; a slide may go either way. Bass players rarely bend.
    after = c.pitch[c.span(b["onset"], min(b["offset"], b["onset"] + 0.15))]
    holds = np.nanmean(np.abs(after - b["pitch"]) <= ON_PITCH) if np.any(~np.isnan(after)) else 0.0
    if fretted and 0 < interval <= 3 and holds >= 0.6:
        return Found("bend", (a["id"], b["id"]), sure * holds, float(interval))
    return Found("slide", (a["id"], b["id"]), sure, float(interval))


def stepped(times: np.ndarray, pitch: np.ndarray, start: int, end: int) -> bool:
    """A slide passes the frets in between and rests a moment on some of them."""
    if abs(end - start) < 2:
        return False
    rests = 0
    for fret in range(min(start, end) + 1, max(start, end)):
        on = np.abs(pitch - fret) <= 0.2
        rests += int(np.sum(on) * HOP / RATE >= 0.012)
    return rests >= max(1, (abs(end - start) - 1) // 2)


def vibrato(c: Contour, note: dict) -> Found | None:
    """A regular wobble of the pitch while the note holds."""
    span = c.span(note["onset"] + 0.06, note["offset"])
    pitch, times = c.pitch[span], c.times[span]
    held = ~np.isnan(pitch)
    if len(pitch) < 2 or times[-1] - times[0] < 0.25 or held.mean() < 0.8:
        return None
    t, p = times[held], pitch[held]
    wobble = p - np.polyval(np.polyfit(t, p, 1), t)
    depth = float(np.percentile(wobble, 95) - np.percentile(wobble, 5))
    if depth < 0.15:
        return None
    step = HOP / RATE
    even = np.interp(np.arange(t[0], t[-1], step), t, wobble)
    power = np.abs(np.fft.rfft(even * np.hanning(len(even)), 4096)) ** 2
    rates = np.fft.rfftfreq(4096, step)
    band = (rates >= 3.5) & (rates <= 9.5)
    others = (rates >= 1) & (rates <= 20)
    share = float(power[band].sum() / max(power[others].sum(), 1e-12))
    if share < 0.5:
        return None
    return Found(
        "vibrato", (note["id"],), float(np.clip((share - 0.4) * 2, 0, 1) * np.clip(depth / 0.4, 0, 1))
    )


def decay(c: Contour, note: dict) -> tuple[float, int] | None:
    """Seconds a note takes to fall by 15 dB, and where its peak is, when that is fast."""
    span = c.span(note["onset"], note["offset"])
    level = c.level[span]
    if len(level) < 2 or note["offset"] - note["onset"] < 0.15:
        return None
    peak = int(np.argmax(level[: max(1, len(level) // 3)]))
    below = np.nonzero(level[peak:] < level[peak] - 15)[0]
    if not len(below) or below[0] * HOP / RATE > 0.12:
        return None
    return float(below[0] * HOP / RATE), peak


def palm_mute(c: Contour, note: dict, usual_brightness: float) -> Found | None:
    """A note that dies away quickly and sounds darker than the part usually does."""
    fast = decay(c, note)
    if fast is None:
        return None
    seconds, peak = fast
    # Just after the peak: later the noise of the room is brighter than a damped string.
    attack = c.brightness[c.span(note["onset"], note["offset"])][peak + 3 : peak + 7]
    dark = float(np.median(attack)) / usual_brightness if usual_brightness else 1.0
    if dark > 0.85:
        return None
    sure = np.clip((0.12 - seconds) / 0.08, 0, 1) * np.clip((0.85 - dark) / 0.3, 0, 1)
    return Found("palm_mute", (note["id"],), float(sure))


def analyse(audio: np.ndarray, rate: int, notes: list[dict], fretted: bool = True) -> list[Found]:
    """Techniques of one part, from its stem. ``notes`` are ``{id, onset, offset, pitch}``."""
    found: list[Found] = []
    lines = phrases(alone(notes))
    contours = []
    for line in lines:
        start, end = line[0]["onset"] - 0.1, line[-1]["offset"] + 0.1
        low, high = min(n["pitch"] for n in line), max(n["pitch"] for n in line)
        contours.append(contour(audio, rate, start, end, low, high))
    brightness = [
        float(np.median(c.brightness[c.span(n["onset"] + 0.017, n["onset"] + 0.04)]))
        for line, c in zip(lines, contours, strict=True)
        for n in line
    ]
    # Muted notes are the darker ones, so the usual sound is that of the brighter half.
    usual = float(np.percentile(brightness, 75)) if brightness else 0.0
    for line, c in zip(lines, contours, strict=True):
        joined: set[int] = set()
        for a, b in zip(line, line[1:], strict=False):
            pair = legato(c, a, b, fretted)
            if pair:
                found.append(pair)
                joined.add(b["id"])
        for note in line:
            for check in (vibrato(c, note), palm_mute(c, note, usual) if note["id"] not in joined else None):
                if check:
                    found.append(check)
    return found
