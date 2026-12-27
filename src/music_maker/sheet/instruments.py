"""Which instrument a track is, from its name, its clef and the lines of its tab."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence

from ..types import KINDS
from .tracks import Track

# Parts of names as programs and people write them, full or short, in several languages. The first
# that fits counts, so a bass drum is a drum, and a bass clarinet a wind instrument.
NAMES = [
    ("synth", r"steel ?(drum|pan)"),  # it plays a melody
    ("drums", r"\bdr(u?ms?|m\.?|s\.?)?\b|drum|perc|batter|schlagz|kit\b|cajon|conga|bongo|cymbal|snare"),
    (
        "piano",
        r"pian|\bpno|\be-?pno|klavier|keyb|\bkeys?\b|\bkbd|tastier|clavier|rhodes|wurli|harpsi|clavinet",
    ),
    ("bass", r"\bbs\b|fretless"),  # before the winds, because fl. is a flute or fretless
    ("organ", r"organ|\bacc\b|\borg\b|orgel|orgue|hammond|accord|fisarm"),
    ("trumpet", r"trump|\btpt|\btrp|tromba\b|trombe|cornet|flug"),
    ("trombone", r"tromb|\btbn|posaun"),
    ("sax", r"\bsax|sax\b|saxo"),
    ("winds", r"wind|brass|horn|clarin|\bclar?\b|flut|flaut|\bfl\b|oboe|fagot|bassoon|tuba|ottoni|fiat|bläs"),
    ("synth", r"synt|\bsyn\b|\bpad\b|\bled?\.?\s?syn|sequenc|\bfx\b"),
    ("bass", r"\bbass|bass\b|\bbasso|\bb\.?-?gt|\be-?bs?\b|\bbajo|kontrab|\bcb\b"),
    ("strings", r"string|\bstr\b|archi|viol|\bvla?\b|\bvln|\bvlc|cell|\bcel\b|streich|fiddle"),
    ("backing_voice", r"back(ing|\.)? ?(vo|v\b)|\bbv\b|\bbgv|choir|coro\b|cori\b|chor|\bchr\b|harmony vo"),
    ("voice", r"vo(ice|cal|x|c)\b|vocals|voce|\bvoc|\bsng|sing|canto|gesang|chant|lyric|melod|sopran|tenor"),
    ("guitar", r"g(ui)?t|chit|gitar|ukul|banjo|mandol"),
]
# Short for accordion and for acoustic, so nobody can be sure.
UNCLEAR = re.compile(r"\bacc\b", re.I)
SHOWN = {kind: kind.replace("_", " ").capitalize() for kind in KINDS}
# Open strings for up to ten of them: a guitar gets more at the low end, a bass at both.
GUITAR = (20, 25, 30, 35, 40, 45, 50, 55, 59, 64)
BASS = (23, 28, 33, 38, 43, 48, 53, 58, 63, 68)


def kind_by_name(name: str) -> str | None:
    text = name.lower().replace("_", " ")
    return next((kind for kind, parts in NAMES if re.search(parts, text)), None)


def kind_of_track(track: Track) -> tuple[str, bool]:
    """The kind of instrument, and whether something on the sheet says so."""
    seen = {clef for clefs in track.clefs for clef in clefs}
    if "drums" in seen:
        return "drums", True
    named = next((kind for name in track.names if (kind := kind_by_name(name))), None)
    # Some programs write drums with the clef of a guitar. Then every head is on the line of its drum.
    alone = [kind for kind, _ in track.kinds] == ["staff"] and seen <= {"G", None}
    if named == "drums" and alone:
        return named, True
    if named and named != "drums":
        return named, not any(UNCLEAR.search(name) for name in track.names)
    strings = strings_of(track)
    if strings:
        return ("bass" if strings < 6 else "guitar"), True
    if len(track.kinds) > 1:
        return "piano", True
    if "C" in seen:
        return "strings", False
    return ("bass", False) if seen == {"F"} else ("guitar", False)


def strings_of(track: Track) -> int | None:
    return next((strings for _, strings in track.kinds if strings), None)


def usual_strings(kind: str, count: int | None) -> list[int]:
    """The open strings an instrument has when nothing says otherwise, from low to high."""
    if kind == "bass" or count in (4, 5):
        count = count or 4
        return list(BASS[:count] if count > 4 else BASS[5 - count : 5])
    return list(GUITAR[-(count or 6) :])


def low_enough(kind: str, usual: list[int], lowest: int | None) -> list[int]:
    """The usual tuning, or that of a bass with one string more when a note is too low for it.

    Not for a guitar: some programs write it as it sounds, and then every low note seems too low.
    """
    more = usual_strings("bass", len(usual) + 1)
    return more if kind == "bass" and lowest is not None and more[0] <= lowest < usual[0] else usual


def display_names(tracks: Sequence[Track], kinds: Sequence[str], header: Sequence[str]) -> list[str]:
    """A name for each track: the printed one, in full if the head of the sheet has it."""
    names = []
    for track in tracks:
        name = track.names[0] if track.names else ""
        full = [text for text in header if name and text.lower().startswith(name.lower())]
        names.append(min(full, key=len, default=name))
    unnamed = Counter(kind for kind, name in zip(kinds, names, strict=True) if not name)
    counted: Counter[str] = Counter()
    for i, kind in enumerate(kinds):
        if not names[i]:
            counted[kind] += 1
            names[i] = SHOWN[kind] + (f" {counted[kind]}" if unnamed[kind] > 1 else "")
    return names
