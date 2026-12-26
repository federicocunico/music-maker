"""Transcription passes. Each writes raw detections; consensus combines them."""

from __future__ import annotations

import numpy as np

from ..audio import active_ranges, in_ranges, read_audio
from ..models import adtof, crnn
from ..models.muscriptor import Transcriber
from ..pipeline import Context
from ..settings import SIMPLE, every_pass
from ..storage import read_json, write_json
from ..types import KINDS

# The separator moves guitar between these stems, so they are read together.
TONAL_STEMS = ("guitar", "other", "piano")
# Half of the five seconds the model hears at a time.
HALF_WINDOW = 2.5


def labels_for(kinds: list[str]) -> list[str]:
    """What to ask the model for when these instruments play."""
    return sorted({label for kind in kinds for label in KINDS[kind].prompt})


def lineup_kinds(ctx: Context) -> list[str]:
    return [p["kind"] for p in ctx.decisions["lineup"]["parts"]]


def save(ctx: Context, notes: list[dict], **extra) -> None:
    write_json(ctx.out / "notes.json", {"notes": notes, **extra})


def run_mix(ctx: Context) -> None:
    """The whole recording with no hint about what is playing."""
    if not every_pass(ctx.settings["mode"], ctx.settings["engine"]):
        return save(ctx, [], skipped=True)
    audio, rate = read_audio(ctx.project.mix)
    with Transcriber(ctx.settings["engine"]) as model:
        save(ctx, model.notes(audio, rate, None, lambda f: ctx.report(f, "whole mix")))


def run_lineup(ctx: Context) -> None:
    """The whole recording, limited to the confirmed instruments."""
    kinds = lineup_kinds(ctx)
    if ctx.settings["engine"] == SIMPLE:
        return run_fallback(ctx, kinds)
    audio, rate = read_audio(ctx.project.mix)
    with Transcriber(ctx.settings["engine"]) as model:
        save(
            ctx,
            model.notes(audio, rate, labels_for(kinds), lambda f: ctx.report(f, "mix, known instruments")),
        )


def run_shifted(ctx: Context) -> None:
    """The same question with the model's five-second windows cut elsewhere."""
    if not every_pass(ctx.settings["mode"], ctx.settings["engine"]):
        return save(ctx, [], skipped=True)
    audio, rate = read_audio(ctx.project.mix)
    labels = labels_for(lineup_kinds(ctx))
    with Transcriber(ctx.settings["engine"]) as model:
        save(
            ctx,
            model.notes(audio, rate, labels, lambda f: ctx.report(f, "mix, second look"), lead=HALF_WINDOW),
        )


def run_fallback(ctx: Context, kinds: list[str]) -> None:
    covered = [k for k in kinds if k in crnn.MODELS]
    shares_other = any(k for k in kinds if KINDS[k].stems.get("other", 0) >= 0.8)
    notes: list[dict] = []
    for i, kind in enumerate(covered):
        ctx.report(i / len(covered), f"{kind} (fallback model)")
        stems = (
            ["guitar"]
            if kind == "guitar" and shares_other
            else ["guitar", "other"]
            if kind == "guitar"
            else [kind]
        )
        audio, rate = mix_stems(ctx, stems)
        notes += gate(crnn.notes(kind, audio, rate), active_ranges(audio, rate))
    notes.sort(key=lambda n: (n["onset"], n["pitch"]))
    save(ctx, notes, missing=[k for k in kinds if k not in covered and k != "drums"])


def run_stems(ctx: Context) -> None:
    """Separated stems, as an extra vote on pitch."""
    if not every_pass(ctx.settings["mode"], ctx.settings["engine"]):
        return save(ctx, [], skipped=True)
    kinds = lineup_kinds(ctx)
    sung = [k for k in kinds if "voice" in KINDS[k].labels]
    tonal = [k for k in kinds if k not in ("bass", "drums") and k not in sung]
    jobs = [
        ("bass", ["bass"], ["bass"] if "bass" in kinds else []),
        ("guitar and others", list(TONAL_STEMS), tonal),
        ("vocals", ["vocals"], sung),
    ]
    jobs = [(name, stems, labels_for(ks)) for name, stems, ks in jobs if ks]
    notes: list[dict] = []
    rejected = 0
    with Transcriber(ctx.settings["engine"]) as model:
        for i, (name, stems, labels) in enumerate(jobs):
            audio, rate = mix_stems(ctx, stems)
            found = model.notes(
                audio,
                rate,
                labels,
                lambda f, i=i, name=name: ctx.report((i + f) / len(jobs), f"stems: {name}"),
            )
            kept = gate(found, active_ranges(audio, rate))
            rejected += len(found) - len(kept)
            notes += kept
    notes.sort(key=lambda n: (n["onset"], n["pitch"]))
    save(ctx, notes, rejected_in_silence=rejected)


def mix_stems(ctx: Context, names: list[str]) -> tuple[np.ndarray, int]:
    audio, rate = read_audio(ctx.stage("separate") / f"{names[0]}.wav")
    for name in names[1:]:
        audio = audio + read_audio(ctx.stage("separate") / f"{name}.wav")[0]
    return audio, rate


def gate(notes: list[dict], ranges: list[list[float]]) -> list[dict]:
    """Drop notes that start while the stem is silent; models invent them there."""
    return [n for n in notes if in_ranges(n["onset"], ranges)]


def run_drums(ctx: Context) -> None:
    """Independent drum evidence: a drum model and the onsets of each separated piece."""
    if "drums" not in lineup_kinds(ctx):
        write_json(ctx.out / "hits.json", {"adtof": [], "pieces": []})
        return
    ctx.report(0.0, "drum model")
    folder = ctx.stage("separate")
    stems = read_json(folder / "stems.json")["stems"]
    model_hits = [
        h for h in adtof.hits(folder / "drums.wav") if in_ranges(h["onset"], stems["drums"]["ranges"])
    ]
    ctx.report(0.5, "drum pieces")
    pieces = []
    for piece in ("kick", "snare", "toms", "hihat", "crash", "ride"):
        if stems[f"drum_{piece}"]["ranges"]:
            audio, rate = read_audio(folder / f"drum_{piece}.wav")
            pieces += [{"onset": t, "piece": piece, "level": level} for t, level in piece_onsets(audio, rate)]
    pieces.sort(key=lambda h: h["onset"])
    write_json(ctx.out / "hits.json", {"adtof": model_hits, "pieces": pieces})


def piece_onsets(audio: np.ndarray, rate: int) -> list[tuple[float, float]]:
    """Onsets of one drum piece with their level in dB, without faint leakage."""
    import librosa

    hop = 256
    mono = audio.mean(1)
    envelope = librosa.onset.onset_strength(y=mono, sr=rate, hop_length=hop)
    frames = librosa.onset.onset_detect(onset_envelope=envelope, sr=rate, hop_length=hop, delta=0.1)
    rms = librosa.feature.rms(y=mono, hop_length=hop, frame_length=2048)[0]
    peaks = np.array([rms[f : f + 12].max() for f in frames])
    if not len(peaks):
        return []
    floor = max(0.12 * np.percentile(peaks, 95), 10 ** (-50 / 20))
    return [
        (round(float(f * hop / rate), 4), round(float(20 * np.log10(p + 1e-9)), 1))
        for f, p in zip(frames, peaks, strict=True)
        if p >= floor
    ]
