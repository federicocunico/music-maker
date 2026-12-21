"""Combine the passes into notes with a confidence, keeping rejected ones."""

from __future__ import annotations

from collections import Counter

import numpy as np

from ..audio import read_audio
from ..pipeline import Context
from ..storage import read_json, write_json
from ..types import KINDS

TOLERANCE = 0.05
# The model hears isolated stems well but places notes up to 100 ms away.
STEM_TOLERANCE = 0.15
DRUM_TOLERANCE = 0.04
PASSES = ("mix", "lineup", "shifted", "stems")
ENOUGH = 2
SUPPORTED = 0.5

DRUM_PITCHES = {
    35: "kick", 36: "kick", 37: "snare", 38: "snare", 39: "snare", 40: "snare",
    41: "toms", 43: "toms", 45: "toms", 47: "toms", 48: "toms", 50: "toms",
    42: "hihat", 44: "hihat", 46: "hihat_open",
    49: "crash", 52: "crash", 55: "crash", 57: "crash", 51: "ride", 53: "ride", 59: "ride",
}  # fmt: skip


def tuning_of(settings: dict) -> dict | None:
    """Values that `music-maker evaluate` may change; None keeps the defaults."""
    return settings.get("tuning") or None


def run(ctx: Context) -> None:
    tuning = tuning_of(ctx.settings) or {}
    raw = {name: read_json(ctx.stage(f"notes_{name}") / "notes.json") for name in PASSES}
    chosen = tuning.get("passes", PASSES)
    used = [name for name in PASSES if not raw[name].get("skipped") and name in chosen]
    names = {"enough": "enough", "weight": "weight", "support": "supported"}
    rule = {names[k]: v for k, v in tuning.items() if k in names}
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
        note["accepted"] = accept(len(note["passes"]), len(used), note["support"], **rule)

    ctx.report(0.9, "drums")
    evidence = read_json(ctx.stage("drum_hits") / "hits.json")
    sources = {
        f"muscriptor_{name}": muscriptor_hits(raw[name]["notes"])
        for name in ("mix", "lineup", "shifted")
        if name in used
    }
    sources = {name: hits for name, hits in sources.items() if hits}
    sources |= {"adtof": evidence["adtof"], "pieces": evidence["pieces"]}
    enough = tuning.get("drum_votes", ENOUGH)
    hits = merge_drums(sources, enough) if evidence["adtof"] or evidence["pieces"] else []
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

    The stems pass votes for the nearest note of the same pitch and never moves
    it: written at its own time, the same note would appear twice.

    Voice is kept apart from instruments: a sung note and a chord tone at the
    same pitch are two notes. Other labels are too unstable to separate on. In a
    song without singers (``voiced`` false) a voice label is just a wrong label.
    """
    events = [
        {**note, "pass": name, "family": "voice" if voiced and note["label"] == "voice" else "tonal"}
        for name, notes in passes.items() for note in notes if name != "stems" or len(passes) == 1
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
    if len(passes) > 1:
        add_votes(clusters, passes.get("stems", []), voiced)
    merged = []
    for cluster in clusters:
        timed = [e for e in cluster if e["pass"] != "stems"] or cluster
        onset = float(np.median([e["onset"] for e in timed]))
        offset = max(float(np.median([e["offset"] for e in timed])), onset + 0.03)
        labels = {name: sorted({e["label"] for e in cluster if e["pass"] == name}) for name in passes}
        merged.append({
            "onset": round(onset, 4), "offset": round(offset, 4), "pitch": cluster[0]["pitch"], "family": cluster[0]["family"],
            "passes": [name for name in passes if labels[name]], "labels": {k: v for k, v in labels.items() if v},
        })  # fmt: skip
    return sorted(merged, key=lambda n: (n["onset"], n["pitch"]))


def add_votes(clusters: list[list[dict]], notes: list[dict], voiced: bool) -> None:
    """Add each stem note to the nearest cluster, or as a candidate of its own."""
    near: dict[tuple[str, int], list[list[dict]]] = {}
    for cluster in clusters:
        near.setdefault((cluster[0]["family"], cluster[0]["pitch"]), []).append(cluster)
    for note in notes:
        family = "voice" if voiced and note["label"] == "voice" else "tonal"
        event = {**note, "pass": "stems", "family": family}
        group = near.setdefault((family, note["pitch"]), [])
        distance = [abs(c[0]["onset"] - note["onset"]) for c in group]
        best = int(np.argmin(distance)) if group else 0
        # Several winds in unison are several labels of one vote.
        if group and distance[best] <= STEM_TOLERANCE:
            group[best].append(event)
        else:
            group.append([event])
            clusters.append(group[-1])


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


def accept(
    votes: int,
    passes: int,
    support: float,
    enough: float = ENOUGH,
    weight: float = 0.0,
    supported: float = SUPPORTED,
) -> bool:
    """Two passes must agree. On songs with known notes, a note heard once is
    wrong more often than right however strong its pitch is in the audio.

    ``weight`` lets audio support count as part of a vote; it is 0 by default.
    """
    return votes + weight * support >= enough if passes > 1 else support >= supported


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


def merge_drums(sources: dict[str, list[dict]], enough: int = ENOUGH) -> list[dict]:
    """Hits found by at least two sources are accepted.

    Each MuScriptor pass counts: the other two detectors miss most hi-hats, so
    asking them to confirm would remove two thirds of the real ones.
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
    merged = []
    for cluster in clusters:
        votes = {e["source"] for e in cluster}
        merged.append({
            "onset": round(float(np.median([e["onset"] for e in cluster])), 4), "piece": choose_piece(cluster),
            "sources": sorted({e["source"] for e in cluster}), "confidence": round(len(votes) / len(sources), 3),
            "accepted": len(votes) >= enough or len(sources) == 1,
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
