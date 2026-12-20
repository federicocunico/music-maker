"""Combine the passes into notes with a confidence, keeping rejected ones."""

from __future__ import annotations

from collections import Counter

import numpy as np

from ..audio import read_audio
from ..pipeline import Context
from ..storage import read_json, write_json
from ..types import KINDS

TOLERANCE = 0.05
DRUM_TOLERANCE = 0.04
PASSES = ("mix", "lineup", "stems")
SUPPORTED = 0.5

DRUM_PITCHES = {
    35: "kick", 36: "kick", 37: "snare", 38: "snare", 39: "snare", 40: "snare",
    41: "toms", 43: "toms", 45: "toms", 47: "toms", 48: "toms", 50: "toms",
    42: "hihat", 44: "hihat", 46: "hihat_open",
    49: "crash", 52: "crash", 55: "crash", 57: "crash", 51: "ride", 53: "ride", 59: "ride",
}  # fmt: skip


def run(ctx: Context) -> None:
    raw = {name: read_json(ctx.stage(f"notes_{name}") / "notes.json") for name in PASSES}
    used = [name for name in PASSES if not raw[name].get("skipped")]
    ctx.report(0.1, "combining passes")
    voiced = any("voice" in KINDS[p["kind"]].labels for p in ctx.decisions["lineup"]["parts"])
    merged = merge({name: [n for n in raw[name]["notes"] if n["label"] != "drums"] for name in used}, voiced)
    ctx.report(0.4, "checking against the audio")
    folder = ctx.stage("separate")
    tonal = sum(read_audio(folder / f"{s}.wav")[0] for s in ("bass", "guitar", "piano", "other"))
    vocals, rate = read_audio(folder / "vocals.wav")
    for family, audio in (("tonal", tonal), ("voice", vocals)):
        group = [n for n in merged if n["family"] == family]
        for note, value in zip(group, audio_support(audio, rate, group), strict=True):
            note["support"] = value
    for i, note in enumerate(merged):
        note["id"] = i
        note["confidence"] = confidence(len(note["passes"]), len(used), note["support"])
        note["accepted"] = accept(len(note["passes"]), note["support"])

    ctx.report(0.9, "drums")
    evidence = read_json(ctx.stage("drum_hits") / "hits.json")
    sources = {
        f"muscriptor_{name}": muscriptor_hits(raw[name]["notes"])
        for name in ("mix", "lineup")
        if name in used
    }
    sources = {name: hits for name, hits in sources.items() if hits}
    sources |= {"adtof": evidence["adtof"], "pieces": evidence["pieces"]}
    hits = merge_drums(sources) if evidence["adtof"] or evidence["pieces"] else []
    write_json(
        ctx.out / "notes.json",
        {
            "notes": merged,
            "drums": hits,
            "passes": used,
            "cross_checked": len(used) > 1,
            "missing": raw["lineup"].get("missing", []),
        },
    )


def merge(passes: dict[str, list[dict]], voiced: bool = True) -> list[dict]:
    """One note per pitch and onset. Labels and passes are kept as evidence.

    Voice is kept apart from instruments: a sung note and a chord tone at the
    same pitch are two notes. Other labels are too unstable to separate on. In a
    song without singers (``voiced`` false) a voice label is just a wrong label.
    """
    events = [
        {**note, "pass": name, "family": "voice" if voiced and note["label"] == "voice" else "tonal"}
        for name, notes in passes.items() for note in notes
    ]  # fmt: skip
    clusters: list[list[dict]] = []
    latest: dict[tuple[str, int], list[dict]] = {}
    for event in sorted(events, key=lambda e: (e["onset"], e["pitch"], e["pass"])):
        key = (event["family"], event["pitch"])
        cluster = latest.get(key)
        if cluster is None or event["onset"] - cluster[0]["onset"] > TOLERANCE:
            cluster = latest[key] = []
            clusters.append(cluster)
        cluster.append(event)
    merged = []
    for cluster in clusters:
        # Passes over the whole mix have tighter timing than passes over stems.
        timed = [e for e in cluster if e["pass"] != "stems"] or cluster
        onset = float(np.median([e["onset"] for e in timed]))
        offset = max(float(np.median([e["offset"] for e in timed])), onset + 0.03)
        labels = {name: sorted({e["label"] for e in cluster if e["pass"] == name}) for name in passes}
        merged.append({
            "onset": round(onset, 4), "offset": round(offset, 4), "pitch": cluster[0]["pitch"], "family": cluster[0]["family"],
            "passes": [name for name in passes if labels[name]], "labels": {k: v for k, v in labels.items() if v},
        })  # fmt: skip
    return sorted(merged, key=lambda n: (n["onset"], n["pitch"]))


def audio_support(audio: np.ndarray, rate: int, notes: list[dict]) -> list[float]:
    """How clearly the spectrum peaks at each note's pitch just after its onset, 0..1.

    Harmonics count as peaks too, so this does not detect octave errors.
    """
    if not notes:
        return []
    import librosa

    low, bins, hop, sr = 22, 88, 256, 22050
    mono = librosa.resample(audio.mean(1), orig_sr=rate, target_sr=sr)
    spectrum = np.abs(librosa.cqt(mono, sr=sr, hop_length=hop, fmin=librosa.midi_to_hz(low), n_bins=bins))
    reference = np.percentile(spectrum, 99) + 1e-9
    result = []
    for note in notes:
        i, start = note["pitch"] - low, int(note["onset"] * sr / hop)
        window = spectrum[:, start + 2 : start + 10]
        if not 1 <= i < bins - 1 or window.shape[1] == 0:
            result.append(0.0)
            continue
        level = window.mean(1)
        is_peak = level[i] >= level[i - 1] and level[i] >= level[i + 1]
        strength = np.clip((20 * np.log10(level[i] / reference + 1e-9) + 45) / 30, 0, 1)
        result.append(round(float(strength if is_peak else 0.3 * strength), 3))
    return result


def accept(votes: int, support: float) -> bool:
    return votes >= 2 or support >= SUPPORTED


def confidence(votes: int, passes: int, support: float) -> float:
    """Agreement between passes plus audio support. It is not a probability."""
    return round((votes + support) / (passes + 1), 3)


def muscriptor_hits(notes: list[dict]) -> list[dict]:
    return [
        {"onset": n["onset"], "piece": DRUM_PITCHES[n["pitch"]]}
        for n in notes
        if n["label"] == "drums" and n["pitch"] in DRUM_PITCHES
    ]


def family_of(piece: str) -> str:
    return {"hihat_open": "hihat", "crash": "cymbal", "ride": "cymbal"}.get(piece, piece)


def merge_drums(sources: dict[str, list[dict]]) -> list[dict]:
    """Hits confirmed by at least two independent detectors are accepted.

    The two MuScriptor passes are one detector: they share their mistakes.
    """
    events = sorted(
        ({**hit, "source": name} for name, hits in sources.items() for hit in hits), key=lambda e: e["onset"]
    )
    clusters: list[list[dict]] = []
    latest: dict[str, list[dict]] = {}
    for event in events:
        family = family_of(event["piece"])
        cluster = latest.get(family)
        if cluster is None or event["onset"] - cluster[0]["onset"] > DRUM_TOLERANCE:
            cluster = latest[family] = []
            clusters.append(cluster)
        cluster.append(event)
    detectors = {name.split("_")[0] for name in sources}
    merged = []
    for cluster in clusters:
        votes = {e["source"].split("_")[0] for e in cluster}
        merged.append({
            "onset": round(float(np.median([e["onset"] for e in cluster])), 4), "piece": choose_piece(cluster),
            "sources": sorted({e["source"] for e in cluster}), "confidence": round(len(votes) / len(detectors), 3),
            "accepted": len(votes) >= 2 or len(detectors) == 1,
        })  # fmt: skip
    for i, hit in enumerate(merged):
        hit["id"] = i
    return merged


def choose_piece(cluster: list[dict]) -> str:
    family = family_of(cluster[0]["piece"])
    if family == "hihat":
        named = Counter(e["piece"] for e in cluster if e["source"].startswith("muscriptor"))
        return named.most_common(1)[0][0] if named else "hihat"
    if family == "cymbal":
        # The separated pieces tell crash from ride best; the louder one wins.
        pieces = [e for e in cluster if e["source"] == "pieces"]
        if pieces:
            return max(pieces, key=lambda e: e["level"])["piece"]
        named = Counter(e["piece"] for e in cluster if e["piece"] != "cymbal")
        return named.most_common(1)[0][0] if named else "crash"
    return family
