"""Assign notes to the confirmed instruments and ask about the unclear ones."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ..audio import read_audio
from ..grid import Grid, grid_from_json
from ..pipeline import PROPOSAL, Context
from ..stems import StemId, heard_on, recording
from ..storage import read_json, write_json
from ..types import KINDS, MAX_FRET, TUNINGS
from .lead_rhythm import LEAD, RHYTHM

TONAL = ("bass", "guitar", "piano", "other")
VOCAL = ("lead_vocals", "backing_vocals")
PASS_WEIGHT = {"lineup": 1.0, "stems": 0.8, "mix": 0.6}
# Notes whose two best instruments score closer than this are asked about.
CLOSE = 0.12
MAX_QUESTIONS = 12
MIN_QUESTION = 4
RELIABLE = 0.6


# What an answer can do to the notes, and the parts each names.
OPERATIONS = {
    "reassign": ("part", "to"),
    "swap": ("part", "to"),
    "copy": ("part", "to"),
    "merge": ("part", "to"),
    "remove": ("part",),
}


def run(ctx: Context) -> None:
    data = read_json(ctx.stage("consensus") / "notes.json")
    grid = grid_from_json(read_json(ctx.stage("grid") / "grid.json"))
    parts = ctx.decisions["lineup"]["parts"]
    notes = data["notes"]
    ctx.report(0.1, "listening to each stem")
    shares = stem_shares(ctx, notes)
    ctx.report(0.8, "assigning notes")
    assignment, margins, seconds = assign(notes, shares, parts, grid)
    passages = []
    guitars = [p["id"] for p in parts if p["kind"] == "guitar"]
    if ctx.settings.get("lead_rhythm") and sorted(guitars) == [LEAD, RHYTHM]:
        ctx.report(0.9, "dividing lead and rhythm")
        divide_lead_rhythm(ctx, notes, assignment, margins, seconds)
    elif len(guitars) > 1:
        ctx.report(0.9, "dividing the guitars")
        audio, rate = mix_stems(ctx, ["guitar", "other"])
        passages = divide_guitars(notes, assignment, margins, seconds, guitars, audio, rate)
    doubtful = [second if margin < CLOSE else None for second, margin in zip(seconds, margins, strict=True)]
    write_json(ctx.out / "assignment.json", {"owner": assignment, "doubtful": doubtful})
    hits = sum(h["accepted"] for h in data["drums"])
    proposal = propose(notes, assignment, margins, seconds, parts, grid, data["missing"], hits)
    proposal["uncertain"] = guitar_questions(passages, guitars, grid) + proposal["uncertain"]
    write_json(ctx.out / PROPOSAL, proposal)


def divide_lead_rhythm(ctx: Context, notes, assignment, margins, seconds) -> None:
    """Give each guitar note to the track that plays it louder, in place."""
    mine = [i for i, owner in enumerate(assignment) if owner in (LEAD, RHYTHM)]
    files = {name: ctx.stage("lead_rhythm") / f"{name}.wav" for name in (LEAD, RHYTHM)}
    energy = note_energy(files, [notes[i] for i in mine])
    for i, lead, rhythm in zip(mine, energy[LEAD], energy[RHYTHM], strict=True):
        share = lead / (lead + rhythm + 1e-12)
        assignment[i] = LEAD if share > 0.5 else RHYTHM
        seconds[i] = RHYTHM if share > 0.5 else LEAD
        margins[i] = abs(2 * share - 1)


def mix_stems(ctx: Context, names: list[str]) -> tuple[np.ndarray, int]:
    audio, rate = read_audio(ctx.stage("separate") / f"{names[0]}.wav")
    for name in names[1:]:
        audio = audio + read_audio(ctx.stage("separate") / f"{name}.wav")[0]
    return audio, rate


def divide_guitars(notes, assignment, margins, seconds, guitars, audio, rate) -> list[dict]:
    """Share the notes given to any guitar among the guitars, in place.

    Notes in a passage that cannot be divided stay with the first guitar; those
    in an unclear one become doubtful, those in a doubled one are left for a
    question of their own. Returns the passages.
    """
    from ..refine.guitars import divide, features

    mine = [i for i, owner in enumerate(assignment) if owner in guitars]
    if len(mine) < 2 * len(guitars):
        return []
    chosen = [notes[i] for i in mine]
    division = divide(chosen, features(chosen, audio, rate), len(guitars))
    for i, label, sure in zip(mine, division.labels, division.sure, strict=True):
        inside = [
            p
            for p in division.passages
            if p["start"] <= notes[i]["onset"] <= p["end"] and p["kind"] == "doubled"
        ]
        if inside:
            assignment[i], margins[i], seconds[i] = guitars[0], 9.0, None
        elif label < 0:
            assignment[i], margins[i], seconds[i] = guitars[0], 0.0, guitars[1]
        else:
            assignment[i] = guitars[label]
            margins[i] = sure
            seconds[i] = guitars[1] if label == 0 else guitars[0]
    return division.passages


def guitar_questions(passages: list[dict], guitars: list[str], grid: Grid) -> list[dict]:
    """A question for each doubled passage: both guitars, or one."""
    questions = []
    for p in passages:
        if p["kind"] != "doubled":
            continue
        first, last = grid.bar_of(p["start"]), grid.bar_of(p["end"] - 1e-3)
        a, b = grid.bar_range(first, last)
        questions.append(
            {
                "about": "doubled",
                "bars": [first, last],
                "from": round(a, 4),
                "to": round(b, 4),
                "reason": "Both guitars seem to play the same notes here, one on each side.",
                "options": [guitars[0], "both"],
                "parts": guitars[:2],
                "listen": [recording(StemId.GUITAR)],
            }
        )
    return questions


def note_energy(files: dict[str, Path], notes: list[dict]) -> dict[str, list[float]]:
    """For each track, the energy of each note at its first harmonics, just after it starts."""
    import librosa

    sr, hop, low, bins = 22050, 512, 22, 96
    harmonics = (0, 12, 19, 24)
    energy = {}
    for stem, file in files.items():
        audio, rate = read_audio(file)
        mono = librosa.resample(audio.mean(1), orig_sr=rate, target_sr=sr)
        spectrum = (
            np.abs(librosa.cqt(mono, sr=sr, hop_length=hop, fmin=librosa.midi_to_hz(low), n_bins=bins)) ** 2
        )
        values = []
        for note in notes:
            t = int(note["onset"] * sr / hop)
            rows = [note["pitch"] - low + h for h in harmonics if 0 <= note["pitch"] - low + h < bins]
            values.append(float(spectrum[rows, t + 1 : t + 6].sum()))
        energy[stem] = values
    return energy


def stem_shares(ctx: Context, notes: list[dict]) -> list[dict[str, float]]:
    """For each note, how its energy at the first harmonics divides among stems."""
    energy = note_energy({s: ctx.stage("separate") / f"{s}.wav" for s in TONAL + VOCAL}, notes)
    result = []
    for i, note in enumerate(notes):
        stems = VOCAL if note["family"] == "voice" else TONAL
        total = sum(energy[s][i] for s in stems) + 1e-12
        result.append({s: energy[s][i] / total for s in stems})
    return result


def score(note: dict, share: dict[str, float], kind_name: str) -> float:
    kind = KINDS[kind_name]
    if ("voice" in kind.labels) != (note["family"] == "voice"):
        return -10.0
    weights = {p: PASS_WEIGHT.get(p, 1.0) for p in note["passes"]}
    agree = sum(w for p, w in weights.items() if set(note["labels"][p]) & set(kind.labels))
    label = agree / sum(weights.values())
    energy = sum(share.get(stem, 0) * fit for stem, fit in kind.stems.items())
    outside = 1.5 if not kind.low <= note["pitch"] <= kind.high else 0.0
    return label + energy - outside


def assign(
    notes: list[dict], shares: list[dict], parts: list[dict], grid: Grid
) -> tuple[list[str | None], np.ndarray, list[str | None]]:
    """Best part per note, its lead over the runner-up, and the runner-up."""
    pitched = [p for p in parts if p["kind"] != "drums"]
    if not notes or not pitched:
        return [None] * len(notes), np.zeros(len(notes)), [None] * len(notes)
    own = np.array([[score(n, s, p["kind"]) for p in pitched] for n, s in zip(notes, shares, strict=True)])
    smooth = smooth_scores(own, notes, grid)
    order = np.argsort(-smooth, axis=1, kind="stable")
    best = order[:, 0]
    rows = np.arange(len(notes))
    valid = smooth[rows, best] > -2
    if len(pitched) > 1:
        runner = order[:, 1]
        margin = smooth[rows, best] - smooth[rows, runner]
        seconds = [pitched[r]["id"] if smooth[i, r] > -2 else None for i, r in enumerate(runner)]
    else:
        margin, seconds = np.full(len(notes), 9.0), [None] * len(notes)
    return [pitched[b]["id"] if ok else None for b, ok in zip(best, valid, strict=True)], margin, seconds


def smooth_scores(own: np.ndarray, notes: list[dict], grid: Grid) -> np.ndarray:
    """Blend each note with neighbours close in time and pitch, so phrases stay whole."""
    position = grid.position(np.array([n["onset"] for n in notes]))
    pitch = np.array([n["pitch"] for n in notes], dtype=float)
    voice = np.array([n["family"] == "voice" for n in notes])
    weight = np.array([n["confidence"] for n in notes])
    reach = grid.beats_per_bar
    result = np.empty_like(own)
    for i in range(len(notes)):
        a, b = np.searchsorted(position, [position[i] - reach, position[i] + reach + 1e-9])
        w = np.exp(
            -(((position[a:b] - position[i]) / (reach / 2)) ** 2) / 2 - ((pitch[a:b] - pitch[i]) / 5) ** 2 / 2
        )
        w = w * weight[a:b] * (voice[a:b] == voice[i])
        result[i] = 0.4 * own[i] + 0.6 * (w @ own[a:b]) / max(w.sum(), 1e-9)
    return result


def propose(notes, assignment, margins, seconds, parts, grid: Grid, missing: list[str], hits: int) -> dict:
    accepted = [i for i, n in enumerate(notes) if n["accepted"]]
    uncertain = []
    value_parts = []
    for part in parts:
        entry = {"id": part["id"], "kind": part["kind"], "name": part["name"]}
        mine = [notes[i] for i in accepted if assignment[i] == part["id"]]
        if KINDS[part["kind"]].fretted:
            entry["tuning"], reason = propose_tuning(part["kind"], mine)
            if reason:
                options = [f"tuning {part['id']} {t}" for t, (k, _) in TUNINGS.items() if k == part["kind"]]
                uncertain.append(
                    {"about": "tuning", "part": part["id"], "reason": reason, "options": options}
                )
        if part["kind"] in missing:
            uncertain.append(
                {
                    "about": "missing notes",
                    "part": part["id"],
                    "reason": "The fallback models cannot transcribe this instrument.",
                }
            )
        elif not mine and part["kind"] != "drums":
            uncertain.append(
                {
                    "about": "empty part",
                    "part": part["id"],
                    "reason": "No reliable notes were found for this instrument.",
                }
            )
        value_parts.append(entry)
    close = [i for i in accepted if seconds[i] and margins[i] < CLOSE]
    questions = group_questions(close, notes, assignment, seconds, parts, grid)
    counts = {p["id"]: sum(assignment[i] == p["id"] for i in accepted) for p in parts if p["kind"] != "drums"}
    counts |= {p["id"]: hits for p in parts if p["kind"] == "drums"}
    return {
        "value": {"parts": value_parts, "operations": []},
        "uncertain": uncertain + questions,
        "counts": counts,
    }


def propose_tuning(kind: str, notes: list[dict]) -> tuple[str, str | None]:
    """The first common tuning that reaches the lowest reliable notes."""
    names = [t for t, (k, _) in TUNINGS.items() if k == kind]
    pitches = np.sort([n["pitch"] for n in notes if n["confidence"] >= RELIABLE])
    if not len(pitches):
        return names[0], None
    # A pitch heard once may be a mistake; two reliable notes are taken seriously.
    lowest = int(pitches[min(1, len(pitches) - 1)])
    for name in names:
        if TUNINGS[name][1][0] <= lowest:
            if name == names[0]:
                return name, None
            low = int((pitches < TUNINGS[names[0]][1][0]).sum())
            return name, f"{low} reliable notes are below the standard tuning."
    return min(names, key=lambda t: TUNINGS[t][1][0]), "Some notes are below every known tuning."


def group_questions(doubtful: list[int], notes, assignment, seconds, parts, grid: Grid) -> list[dict]:
    """Join doubtful notes of the same two instruments into ranges of bars."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for i in sorted(doubtful, key=lambda i: notes[i]["onset"]):
        bar = grid.bar_of(notes[i]["onset"])
        runs = groups.setdefault(tuple(sorted((assignment[i], seconds[i]))), [])
        if not runs or bar - runs[-1]["last"] > 2:
            runs.append({"first": bar, "owners": []})
        runs[-1]["last"] = bar
        runs[-1]["owners"].append(assignment[i])
    stems = heard_on(parts)
    questions = []
    for pair, runs in groups.items():
        for run in runs:
            count = len(run["owners"])
            if count < MIN_QUESTION:
                continue
            a, b = grid.bar_range(run["first"], run["last"])
            split = ", ".join(f"{run['owners'].count(p)} now in {p}" for p in pair)
            questions.append(
                {
                    "about": "instrument",
                    "bars": [run["first"], run["last"]],
                    "from": round(a, 4),
                    "to": round(b, 4),
                    "notes": count,
                    "reason": f"{count} notes could belong to either part ({split}).",
                    "options": list(pair),
                    "listen": sorted({recording(stems[p]) for p in pair}),
                }
            )
    questions.sort(key=lambda q: -q["notes"])
    return questions[:MAX_QUESTIONS]


def check(value: dict, proposal: dict) -> str | None:
    if not isinstance(value, dict) or not isinstance(value.get("parts"), list):
        return "The parts decision needs a list of parts."
    known = {p["id"]: p["kind"] for p in proposal["value"]["parts"]}
    if {p.get("id"): p.get("kind") for p in value["parts"]} != known:
        return "The lineup changed since these parts were confirmed."
    for part in value["parts"]:
        if KINDS[part["kind"]].fretted and (error := tuning_error(part["kind"], part.get("tuning"))):
            return error
    for op in value.get("operations", []):
        names = OPERATIONS.get(op.get("op"))
        if names is None or any(op.get(n) not in known for n in names):
            return f"This change cannot be applied: {op}."
        if "to" in names and "drums" in (known[op["part"]], known[op["to"]]):
            return "Notes cannot be moved to or from drums."
        if op["op"] in ("reassign", "swap", "copy") and not op.get("start", 0) < op.get("end", 0):
            return "A change of some bars needs a start before its end, in seconds."
    return None


def open_strings(tuning: str | list[int]) -> tuple[int, ...]:
    return TUNINGS[tuning][1] if isinstance(tuning, str) else tuple(tuning)


def tuning_error(kind: str, tuning) -> str | None:
    if isinstance(tuning, str):
        return (
            None if tuning in TUNINGS and TUNINGS[tuning][0] == kind else f"Unknown {kind} tuning {tuning!r}."
        )
    if (
        isinstance(tuning, list)
        and 3 <= len(tuning) <= 10
        and all(isinstance(p, int) and 12 <= p <= 90 for p in tuning)
        and tuning == sorted(tuning)
    ):
        return None
    return "A custom tuning lists 3 to 10 open strings from low to high, as MIDI pitches."


def apply_operations(notes: list[dict], assignment: dict, operations: list[dict]) -> list[str | None]:
    """Reassign, merge and remove in order. Pitch and timing never change.

    A reassignment marked ``doubtful`` moves only the notes whose second choice
    was the target part.
    """
    result = list(assignment["owner"])
    for op in operations:
        if op["op"] == "copy":
            continue
        if op["op"] == "swap":
            pair = {op["part"]: op["to"], op["to"]: op["part"]}
            for i, note in enumerate(notes):
                if result[i] in pair and op["start"] <= note["onset"] < op["end"]:
                    result[i] = pair[result[i]]
            continue
        for i, note in enumerate(notes):
            if result[i] != op["part"]:
                continue
            if op["op"] == "remove":
                result[i] = None
            elif op["op"] == "merge":
                result[i] = op["to"]
            elif op["start"] <= note["onset"] < op["end"]:
                if not op.get("doubtful") or assignment["doubtful"][i] == op["to"]:
                    result[i] = op["to"]
    return result


def copies(notes: list[dict], assignment: dict, operations: list[dict]) -> list[tuple[int, str]]:
    """Notes written in a second part as well: doubled guitars play the same notes."""
    found = []
    for at, op in enumerate(operations):
        if op["op"] != "copy":
            continue
        owner = apply_operations(notes, assignment, operations[:at])
        found += [
            (i, op["to"])
            for i, note in enumerate(notes)
            if owner[i] == op["part"] and op["start"] <= note["onset"] < op["end"]
        ]
    return found


def removed_parts(operations: list[dict]) -> set[str]:
    return {op["part"] for op in operations if op["op"] in ("remove", "merge")}


def highest_pitch(tuning: str | list[int]) -> int:
    return open_strings(tuning)[-1] + MAX_FRET
