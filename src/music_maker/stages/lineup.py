"""Propose which instruments play, for the user to confirm."""

from __future__ import annotations

from ..pipeline import PROPOSAL, Context
from ..storage import read_json, write_json
from ..types import KINDS, REPEATABLE
from .lead_rhythm import LEAD, RHYTHM

NAMES = {
    "guitar": "Guitar",
    "bass": "Bass",
    "drums": "Drums",
    "voice": "Voice",
    "backing_voice": "Backing vocals",
    "winds": "Winds",
    "trumpet": "Trumpet",
    "trombone": "Trombone",
    "sax": "Saxophone",
    "piano": "Piano",
    "organ": "Organ",
    "synth": "Synth",
    "strings": "Strings",
}
# Below this, a vocal residue is more likely leakage than a second singer.
MIN_BACKING_SECONDS = 10.0
MIN_PIANO_SECONDS = 15.0


def run(ctx: Context) -> None:
    stems = read_json(ctx.stage("separate") / "stems.json")
    split = None
    if ctx.settings.get("lead_rhythm"):
        split = read_json(ctx.stage("lead_rhythm") / "stems.json")
    write_json(ctx.out / PROPOSAL, propose(stems["stems"], stems["wind_share"], split))


def entry(kind: str) -> dict:
    return {"id": kind, "kind": kind, "name": NAMES[kind]}


def propose(stems: dict[str, dict], wind_share: float, split: dict | None = None) -> dict:
    parts, uncertain = [], []

    def add(kind: str) -> None:
        parts.append(entry(kind))

    def doubt(about: str, reason: str, options: list[str], listen: list[str]) -> None:
        uncertain.append(
            {
                "about": about,
                "reason": reason,
                "options": options,
                "listen": [f"stages/separate/{s}.wav" for s in listen],
            }
        )

    for stem, kind in (("guitar", "guitar"), ("bass", "bass"), ("drums", "drums"), ("lead_vocals", "voice")):
        if not stems[stem]["active"]:
            continue
        if kind == "guitar" and split and split["two_parts"]:
            parts.append({"id": LEAD, "kind": "guitar", "name": "Lead guitar"})
            parts.append({"id": RHYTHM, "kind": "guitar", "name": "Rhythm guitar"})
            doubt(
                LEAD,
                f"A lead guitar is heard apart from the rhythm for {split['heard'][LEAD]:.0f} s (experimental).",
                [f"-{LEAD}"],
                [],
            )
            uncertain[-1]["listen"] = [f"stages/lead_rhythm/{LEAD}.wav", f"stages/lead_rhythm/{RHYTHM}.wav"]
        else:
            add(kind)
    if stems["other"]["active"]:
        kind = "winds" if wind_share >= 0.25 else "synth"
        add(kind)
        doubt(kind, f"The 'other' stem mixes everything that is not a band instrument; a wind detector recognises {wind_share:.0%} of it.",
              [*(f"{kind}={k}" for k in ("winds", "trumpet", "trombone", "sax", "synth", "organ", "strings") if k != kind), f"-{kind}"], ["other"])  # fmt: skip
    if stems["piano"]["active"]:
        seconds = stems["piano"]["seconds"]
        if seconds >= MIN_PIANO_SECONDS and not stems["guitar"]["active"]:
            add("piano")
        doubt(
            "piano",
            f"The piano stem is audible for {seconds:.0f} s. It is often leakage from guitar or other instruments.",
            ["-piano" if any(p["id"] == "piano" for p in parts) else "+piano"],
            ["piano"],
        )
    if stems["backing_vocals"]["active"]:
        seconds = stems["backing_vocals"]["seconds"]
        if seconds >= MIN_BACKING_SECONDS:
            add("backing_voice")
        doubt(
            "backing_voice",
            f"Backing vocals are audible for {seconds:.0f} s and may be reverb or leakage.",
            ["-backing_voice" if any(p["id"] == "backing_voice" for p in parts) else "+backing_voice"],
            ["backing_vocals"],
        )
    return {
        "value": {"parts": parts},
        "uncertain": uncertain,
        "inactive": [s for s, d in stems.items() if not d["active"]],
    }


def check(value: dict, proposal: dict) -> str | None:
    parts = value.get("parts") if isinstance(value, dict) else None
    if not parts:
        return "The lineup needs at least one instrument."
    for part in parts:
        if part.get("kind") not in KINDS:
            return f"Unknown instrument {part.get('kind')!r}. Use one of: {', '.join(KINDS)}."
    ids = [p.get("id") for p in parts]
    if len(set(ids)) != len(ids) or not all(ids):
        return "Every instrument needs its own id."
    kinds = [p["kind"] for p in parts if p["kind"] not in REPEATABLE]
    if len(set(kinds)) != len(kinds):
        return "Only guitars can appear more than once."
    return None
