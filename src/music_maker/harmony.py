#!/usr/bin/env python3
"""Add a harmony track to a Guitar Pro 7 or 8 file: chord names, diagrams and fingering.

The chords are worked out by rules from the notes of the file's pitched tracks and, when they are
given, from the separated stems of the song. Every weight a rule uses is in ``Rules``, so a wrong
chord can be traced to the rule that chose it. The file's other tracks are left byte for byte.

Self-contained: the standard library and NumPy; librosa only when stems are given.

    python harmony.py song.gp                          writes "song (harmony).gp"
    python harmony.py song.gp --voicing standard       open and barre chords instead of jazz grips
    python harmony.py song.gp --song workspace/my-song stems and bars of a music-maker song
    python harmony.py song.gp --stems DIR --grid grid.json --output out.gp
"""

from __future__ import annotations

import os
import sys

if (
    __name__ == "__main__"
    and sys.path
    and os.path.abspath(sys.path[0]) == os.path.dirname(os.path.abspath(__file__))
):
    del sys.path[0]  # run as a file inside music-maker: its "types" module would hide Python's own

import argparse
import itertools
import json
import re
import struct
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

import numpy as np

# --------------------------------------------------------------------------------------------------
# Rules. Scores are on the scale of one slot (a beat in 4/4) of clear evidence, about 0 to 1.
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rules:
    # Evidence from notes: how much each kind of track says about the harmony.
    weight_harmonic: float = 1.0  # guitars, keys, pads
    weight_bass: float = 0.5  # the bass also plays chord tones, mostly the root
    weight_melodic: float = 0.25  # voice and winds: many passing notes
    sustain: float = 0.6  # a note still sounding counts less than one struck in the slot
    bass_lowest: float = 0.5  # extra weight of the lowest bass note in a slot
    # Notes and stems count the same when both exist.
    weight_notes: float = 1.0
    weight_audio: float = 1.0
    audio_full: float = 0.25  # stem level, against the song's loud parts, that counts as fully present
    # A chord's fit: template weight of each interval from the root.
    template: dict = field(
        default_factory=lambda: {
            0: 1.0,
            1: 0.8,
            2: 1.0,
            3: 1.0,
            4: 1.0,
            5: 1.0,
            6: 0.9,
            7: 0.6,
            8: 0.9,
            9: 0.8,
            10: 0.85,
            11: 0.85,
        }
    )
    extra: float = 0.5  # penalty for sound outside the chord, as a share of all sound
    bass_root: float = 0.35  # bonus when the bass plays the root
    bass_tone: float = 0.1  # bonus when it plays another chord tone
    bass_outside: float = 0.25  # penalty when it plays a note outside the chord
    third_heard: float = 0.4  # penalty of a chord without a third (power, sus) when a third sounds
    # The key: functional chords get a bonus.
    prior_primary: float = 0.06
    prior_secondary: float = 0.03
    prior_rare: float = -0.03  # augmented and diminished chords outside the key
    key_ends: float = 0.1  # the bass of the first and last bars points to the tonic
    mode_margin: float = 0.2  # how much worse the other mode may fit for the tonic's third to choose it
    # Changing chord costs most off the beat.
    change_down: float = 0.06
    change_half: float = 0.18
    change_weak: float = 0.35
    change_silence: float = 0.08
    silence: float = 0.6  # score of "no chord" in a silent slot; falls to -silence when all play
    # Common moves get a small bonus.
    fifth_down: float = 0.02
    dominant_resolves: float = 0.03
    cadence: float = 0.03
    flat_six_to_five: float = 0.03
    four_to_five: float = 0.02
    sus_resolves: float = 0.02
    # Colour: how strong a tone must be, against the chord's loudest, to be named.
    seventh: float = 0.45
    no_seventh: float = 0.25  # a seventh weaker than this is dropped
    colour: float = 0.5  # ninths and sixths
    alteration: float = 0.4  # flat and sharp ninths, flat thirteenths
    minor_dominant: float = 0.3  # the same in a minor key's dominant, where they belong
    suspended: float = 0.6  # a fourth this strong over a weak third makes a sus chord
    slash: float = 0.5  # share of the bass on one note to write it under the chord
    later: float = 0.5  # weight of a chord's later slots against its first, when they are pooled
    cliche: float = 0.4  # a moving line tone must be this strong
    max_changes: int = 3  # chords per bar beyond the first


RULES = Rules()

# --------------------------------------------------------------------------------------------------
# Pitch, chords and shapes
# --------------------------------------------------------------------------------------------------

SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
MIXED = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
TUNING = (40, 45, 50, 55, 59, 64)  # E A D G B e; Guitar Pro's string 0 is the low E


@dataclass(frozen=True)
class Quality:
    suffix: str
    intervals: tuple[int, ...]
    degrees: tuple[tuple[str, str], ...]  # Guitar Pro's interval names and alterations
    required: tuple[int, ...]  # what a shape must play to keep the name


def _q(suffix, intervals, degrees, required):
    return Quality(suffix, intervals, tuple(tuple(d.split()) for d in degrees), required)


QUALITIES = {
    "maj": _q("", (0, 4, 7), ["Third Major", "Fifth Perfect"], (4,)),
    "m": _q("m", (0, 3, 7), ["Third Minor", "Fifth Perfect"], (3,)),
    "5": _q("5", (0, 7), ["Fifth Perfect"], (7,)),
    "sus2": _q("sus2", (0, 2, 7), ["Ninth Major", "Fifth Perfect"], (2,)),
    "sus4": _q("sus4", (0, 5, 7), ["Fourth Perfect", "Fifth Perfect"], (5,)),
    "dim": _q("dim", (0, 3, 6), ["Third Minor", "Fifth Diminished"], (3, 6)),
    "aug": _q("+", (0, 4, 8), ["Third Major", "Fifth Augmented"], (4, 8)),
    "6": _q("6", (0, 4, 7, 9), ["Third Major", "Fifth Perfect", "Sixth Major"], (4, 9)),
    "m6": _q("m6", (0, 3, 7, 9), ["Third Minor", "Fifth Perfect", "Sixth Major"], (3, 9)),
    "7": _q("7", (0, 4, 7, 10), ["Third Major", "Fifth Perfect", "Seventh Minor"], (4, 10)),
    "maj7": _q("maj7", (0, 4, 7, 11), ["Third Major", "Fifth Perfect", "Seventh Major"], (4, 11)),
    "m7": _q("m7", (0, 3, 7, 10), ["Third Minor", "Fifth Perfect", "Seventh Minor"], (3, 10)),
    "mMaj7": _q("mMaj7", (0, 3, 7, 11), ["Third Minor", "Fifth Perfect", "Seventh Major"], (3, 11)),
    "m7b5": _q("m7b5", (0, 3, 6, 10), ["Third Minor", "Fifth Diminished", "Seventh Minor"], (3, 6, 10)),
    "dim7": _q("dim7", (0, 3, 6, 9), ["Third Minor", "Fifth Diminished", "Seventh Diminished"], (3, 6, 9)),
    "7sus4": _q("7sus4", (0, 5, 7, 10), ["Fourth Perfect", "Fifth Perfect", "Seventh Minor"], (5, 10)),
    "add9": _q("add9", (0, 4, 7, 2), ["Third Major", "Fifth Perfect", "Ninth Major"], (4, 2)),
    "madd9": _q("madd9", (0, 3, 7, 2), ["Third Minor", "Fifth Perfect", "Ninth Major"], (3, 2)),
    "6/9": _q(
        "6/9", (0, 4, 7, 9, 2), ["Third Major", "Fifth Perfect", "Sixth Major", "Ninth Major"], (4, 9, 2)
    ),
    "m6/9": _q(
        "m6/9", (0, 3, 7, 9, 2), ["Third Minor", "Fifth Perfect", "Sixth Major", "Ninth Major"], (3, 9, 2)
    ),
    "9": _q(
        "9", (0, 4, 7, 10, 2), ["Third Major", "Fifth Perfect", "Seventh Minor", "Ninth Major"], (4, 10, 2)
    ),
    "m9": _q(
        "m9", (0, 3, 7, 10, 2), ["Third Minor", "Fifth Perfect", "Seventh Minor", "Ninth Major"], (3, 10, 2)
    ),
    "maj9": _q(
        "maj9", (0, 4, 7, 11, 2), ["Third Major", "Fifth Perfect", "Seventh Major", "Ninth Major"], (4, 11, 2)
    ),
    "9sus4": _q(
        "9sus4",
        (0, 5, 7, 10, 2),
        ["Fourth Perfect", "Fifth Perfect", "Seventh Minor", "Ninth Major"],
        (5, 10, 2),
    ),
    "m11": _q(
        "m11",
        (0, 3, 7, 10, 5),
        ["Third Minor", "Fifth Perfect", "Seventh Minor", "Eleventh Perfect"],
        (3, 10, 5),
    ),
    "7b9": _q(
        "7b9", (0, 4, 7, 10, 1), ["Third Major", "Fifth Perfect", "Seventh Minor", "Ninth Minor"], (4, 10, 1)
    ),
    "7#9": _q(
        "7#9",
        (0, 4, 7, 10, 3),
        ["Third Major", "Fifth Perfect", "Seventh Minor", "Ninth Augmented"],
        (4, 10, 3),
    ),
    "7b13": _q(
        "7b13",
        (0, 4, 7, 10, 8),
        ["Third Major", "Fifth Perfect", "Seventh Minor", "Thirteenth Minor"],
        (4, 10, 8),
    ),
    "13": _q(
        "13",
        (0, 4, 7, 10, 2, 9),
        ["Third Major", "Fifth Perfect", "Seventh Minor", "Ninth Major", "Thirteenth Major"],
        (4, 10, 9),
    ),
}

# The chords the first pass chooses between; colours are added afterwards, on whole segments.
BASIC = (
    "maj",
    "m",
    "5",
    "sus4",
    "dim",
    "aug",
    "6",
    "m6",
    "7",
    "maj7",
    "m7",
    "mMaj7",
    "m7b5",
    "dim7",
    "7sus4",
)
MINOR_LIKE = {"m", "m6", "m7", "mMaj7", "m9", "madd9", "m6/9", "m11"}
DOMINANT = {"7", "7sus4", "9", "13", "7b9", "7#9", "7b13", "9sus4"}

# Open and barre chords keep a chord's function with fewer tones.
STANDARD_REDUCES = {
    "add9": "maj",
    "madd9": "m",
    "6/9": "6",
    "m6/9": "m6",
    "9": "7",
    "13": "7",
    "7b9": "7",
    "7#9": "7",
    "7b13": "7",
    "maj9": "maj7",
    "m9": "m7",
    "m11": "m7",
    "9sus4": "7sus4",
    "dim": "dim7",
}

X = None  # a muted string
# Movable grips: (string of the root, frets from the root's fret, fingers). Strings from the low E.
JAZZ = {
    "maj": [(0, (0, X, 2, 1, 0, X), (2, X, 4, 3, 1, X)), (1, (X, 0, 2, 2, 2, X), (X, 1, 3, 3, 3, X))],
    "m": [(0, (0, X, 2, 0, 0, X), (1, X, 3, 1, 1, X)), (1, (X, 0, 2, 2, 1, X), (X, 1, 3, 4, 2, X))],
    "5": [(0, (0, 2, 2, X, X, X), (1, 3, 4, X, X, X)), (1, (X, 0, 2, 2, X, X), (X, 1, 3, 4, X, X))],
    "sus2": [(1, (X, 0, 2, 2, 0, X), (X, 1, 3, 4, 1, X))],
    "sus4": [(0, (0, X, 2, 2, 0, X), (1, X, 3, 4, 1, X)), (1, (X, 0, 2, 2, 3, X), (X, 1, 2, 3, 4, X))],
    "dim": [(0, (0, X, 2, 0, -1, X), (2, X, 4, 3, 1, X)), (1, (X, 0, 1, 2, 1, X), (X, 1, 2, 4, 3, X))],
    "aug": [(0, (0, X, 2, 1, 1, X), (1, X, 4, 2, 3, X)), (1, (X, 0, -1, -2, -2, X), (X, 3, 2, 1, 1, X))],
    "6": [(0, (0, X, -1, 1, 0, X), (2, X, 1, 4, 3, X)), (1, (X, 0, -1, -1, -2, X), (X, 4, 2, 3, 1, X))],
    "m6": [(0, (0, X, -1, 0, 0, X), (2, X, 1, 3, 4, X)), (1, (X, 0, -2, -1, -2, X), (X, 3, 1, 2, 1, X))],
    "7": [(0, (0, X, 0, 1, 0, X), (1, X, 1, 2, 1, X)), (1, (X, 0, 2, 0, 2, X), (X, 1, 3, 1, 4, X))],
    "maj7": [(0, (0, X, 1, 1, 0, X), (2, X, 3, 4, 1, X)), (1, (X, 0, 2, 1, 2, X), (X, 1, 3, 2, 4, X))],
    "m7": [(0, (0, X, 0, 0, 0, X), (1, X, 1, 1, 1, X)), (1, (X, 0, 2, 0, 1, X), (X, 1, 3, 1, 2, X))],
    "mMaj7": [(0, (0, X, 1, 0, 0, X), (1, X, 2, 1, 1, X)), (1, (X, 0, 2, 1, 1, X), (X, 1, 4, 2, 3, X))],
    "m7b5": [(0, (0, X, 0, 0, -1, X), (2, X, 3, 4, 1, X)), (1, (X, 0, 1, 0, 1, X), (X, 1, 3, 2, 4, X))],
    "dim7": [(0, (0, X, -1, 0, -1, X), (2, X, 1, 3, 1, X)), (1, (X, 0, 1, -1, 1, X), (X, 2, 3, 1, 4, X))],
    "7sus4": [(0, (0, X, 0, 2, 0, X), (1, X, 1, 3, 1, X)), (1, (X, 0, 2, 0, 3, X), (X, 1, 3, 1, 4, X))],
    "add9": [(0, (0, X, 2, 1, 0, 2), (1, X, 3, 2, 1, 4)), (1, (X, 0, -1, -3, 0, X), (X, 3, 2, 1, 4, X))],
    "madd9": [(0, (0, X, 2, 0, 0, 2), (1, X, 3, 1, 1, 4)), (1, (X, 0, -2, -3, 0, X), (X, 3, 2, 1, 4, X))],
    "6/9": [(0, (0, X, -1, 1, X, 2), (2, X, 1, 3, X, 4)), (1, (X, 0, -1, -1, 0, 0), (X, 2, 1, 1, 3, 4))],
    "m6/9": [(0, (0, X, -1, 0, 0, 2), (2, X, 1, 3, 3, 4)), (1, (X, 0, -2, -1, 0, 0), (X, 3, 1, 2, 4, 4))],
    "9": [(0, (0, X, 0, 1, X, 2), (1, X, 1, 2, X, 4)), (1, (X, 0, -1, 0, 0, 0), (X, 2, 1, 3, 3, 3))],
    "m9": [(0, (0, X, 0, 0, 0, 2), (1, X, 1, 1, 1, 3)), (1, (X, 0, -2, 0, 0, X), (X, 2, 1, 3, 4, X))],
    "maj9": [(0, (0, X, 1, 1, X, 2), (1, X, 2, 3, X, 4)), (1, (X, 0, -1, 1, 0, X), (X, 2, 1, 4, 3, X))],
    "9sus4": [(1, (X, 0, 0, 0, 0, X), (X, 1, 1, 1, 1, X)), (1, (X, 0, 0, 0, 0, 0), (X, 1, 1, 1, 1, 1))],
    "m11": [(0, (0, X, 0, 0, -2, X), (2, X, 3, 4, 1, X)), (1, (X, 0, 0, 0, 1, X), (X, 1, 1, 1, 2, X))],
    "7b9": [(0, (0, X, 0, 1, 0, 1), (1, X, 1, 2, 1, 3)), (1, (X, 0, -1, 0, -1, X), (X, 2, 1, 3, 1, X))],
    "7#9": [(1, (X, 0, -1, 0, 1, X), (X, 2, 1, 3, 4, X))],
    "7b13": [(0, (0, X, 0, 1, 1, X), (1, X, 1, 2, 3, X)), (1, (X, 0, -1, 0, X, 1), (X, 2, 1, 3, X, 4))],
    "13": [(0, (0, X, 0, 1, 2, X), (1, X, 1, 2, 4, X)), (1, (X, 0, -1, 0, 0, 2), (X, 2, 1, 3, 3, 4))],
}

# Barre chords: the E shape with the root on the sixth string and the A shape on the fifth.
BARRE = {
    "maj": [(0, (0, 2, 2, 1, 0, 0), (1, 3, 4, 2, 1, 1)), (1, (X, 0, 2, 2, 2, 0), (X, 1, 3, 3, 3, 1))],
    "m": [(0, (0, 2, 2, 0, 0, 0), (1, 3, 4, 1, 1, 1)), (1, (X, 0, 2, 2, 1, 0), (X, 1, 3, 4, 2, 1))],
    "7": [(0, (0, 2, 0, 1, 0, 0), (1, 3, 1, 2, 1, 1)), (1, (X, 0, 2, 0, 2, 0), (X, 1, 3, 1, 4, 1))],
    "m7": [(0, (0, 2, 0, 0, 0, 0), (1, 3, 1, 1, 1, 1)), (1, (X, 0, 2, 0, 1, 0), (X, 1, 3, 1, 2, 1))],
    "maj7": [(0, (0, X, 1, 1, 0, X), (2, X, 3, 4, 1, X)), (1, (X, 0, 2, 1, 2, 0), (X, 1, 3, 2, 4, 1))],
    "sus4": [(0, (0, 2, 2, 2, 0, 0), (1, 2, 3, 4, 1, 1)), (1, (X, 0, 2, 2, 3, 0), (X, 1, 2, 3, 4, 1))],
    "sus2": [(1, (X, 0, 2, 2, 0, 0), (X, 1, 3, 4, 1, 1))],
    "7sus4": [(0, (0, 2, 0, 2, 0, 0), (1, 3, 1, 4, 1, 1)), (1, (X, 0, 2, 0, 3, 0), (X, 1, 3, 1, 4, 1))],
    "5": [(0, (0, 2, 2, X, X, X), (1, 3, 4, X, X, X)), (1, (X, 0, 2, 2, X, X), (X, 1, 3, 4, X, X))],
    "6": [(1, (X, 0, 2, 2, 2, 2), (X, 1, 3, 3, 3, 3)), (0, (0, X, -1, 1, 0, X), (2, X, 1, 4, 3, X))],
    "m6": [(1, (X, 0, -2, -1, -2, X), (X, 3, 1, 2, 1, X)), (0, (0, X, -1, 0, 0, X), (2, X, 1, 3, 4, X))],
    "mMaj7": [(0, (0, 2, 1, 0, 0, 0), (1, 4, 2, 1, 1, 1)), (1, (X, 0, 2, 1, 1, 0), (X, 1, 4, 2, 3, 1))],
    "m7b5": JAZZ["m7b5"],
    "dim7": JAZZ["dim7"],
    "aug": JAZZ["aug"],
}

# Open chords: (root, quality) -> (frets, fingers). Used for "standard" whenever one exists.
OPEN = {
    (0, "maj"): ((X, 3, 2, 0, 1, 0), (X, 3, 2, X, 1, X)),
    (0, "7"): ((X, 3, 2, 3, 1, 0), (X, 3, 2, 4, 1, X)),
    (0, "maj7"): ((X, 3, 2, 0, 0, 0), (X, 3, 2, X, X, X)),
    (2, "maj"): ((X, X, 0, 2, 3, 2), (X, X, X, 1, 3, 2)),
    (2, "m"): ((X, X, 0, 2, 3, 1), (X, X, X, 2, 3, 1)),
    (2, "7"): ((X, X, 0, 2, 1, 2), (X, X, X, 2, 1, 3)),
    (2, "m7"): ((X, X, 0, 2, 1, 1), (X, X, X, 2, 1, 1)),
    (2, "maj7"): ((X, X, 0, 2, 2, 2), (X, X, X, 1, 1, 1)),
    (2, "sus4"): ((X, X, 0, 2, 3, 3), (X, X, X, 1, 3, 4)),
    (2, "sus2"): ((X, X, 0, 2, 3, 0), (X, X, X, 1, 3, X)),
    (2, "6"): ((X, X, 0, 2, 0, 2), (X, X, X, 1, X, 2)),
    (2, "m6"): ((X, X, 0, 2, 0, 1), (X, X, X, 2, X, 1)),
    (2, "7sus4"): ((X, X, 0, 2, 1, 3), (X, X, X, 2, 1, 4)),
    (2, "m7b5"): ((X, X, 0, 1, 1, 1), (X, X, X, 1, 1, 1)),
    (4, "maj"): ((0, 2, 2, 1, 0, 0), (X, 2, 3, 1, X, X)),
    (4, "m"): ((0, 2, 2, 0, 0, 0), (X, 2, 3, X, X, X)),
    (4, "7"): ((0, 2, 0, 1, 0, 0), (X, 2, X, 1, X, X)),
    (4, "m7"): ((0, 2, 0, 0, 0, 0), (X, 2, X, X, X, X)),
    (4, "maj7"): ((0, 2, 1, 1, 0, 0), (X, 3, 1, 2, X, X)),
    (4, "sus4"): ((0, 2, 2, 2, 0, 0), (X, 2, 3, 4, X, X)),
    (4, "7sus4"): ((0, 2, 0, 2, 0, 0), (X, 2, X, 3, X, X)),
    (4, "5"): ((0, 2, 2, X, X, X), (X, 1, 2, X, X, X)),
    (5, "maj7"): ((X, X, 3, 2, 1, 0), (X, X, 3, 2, 1, X)),
    (7, "maj"): ((3, 2, 0, 0, 0, 3), (2, 1, X, X, X, 3)),
    (7, "7"): ((3, 2, 0, 0, 0, 1), (3, 2, X, X, X, 1)),
    (7, "maj7"): ((3, 2, 0, 0, 0, 2), (3, 2, X, X, X, 1)),
    (7, "6"): ((3, 2, 0, 0, 0, 0), (2, 1, X, X, X, X)),
    (9, "maj"): ((X, 0, 2, 2, 2, 0), (X, X, 1, 2, 3, X)),
    (9, "m"): ((X, 0, 2, 2, 1, 0), (X, X, 2, 3, 1, X)),
    (9, "7"): ((X, 0, 2, 0, 2, 0), (X, X, 2, X, 3, X)),
    (9, "m7"): ((X, 0, 2, 0, 1, 0), (X, X, 2, X, 1, X)),
    (9, "maj7"): ((X, 0, 2, 1, 2, 0), (X, X, 2, 1, 3, X)),
    (9, "sus4"): ((X, 0, 2, 2, 3, 0), (X, X, 1, 2, 4, X)),
    (9, "sus2"): ((X, 0, 2, 2, 0, 0), (X, X, 1, 2, X, X)),
    (9, "7sus4"): ((X, 0, 2, 0, 3, 0), (X, X, 2, X, 4, X)),
    (9, "6"): ((X, 0, 2, 2, 2, 2), (X, X, 1, 1, 1, 1)),
    (9, "5"): ((X, 0, 2, 2, X, X), (X, X, 1, 2, X, X)),
    (11, "7"): ((X, 2, 1, 2, 0, 2), (X, 2, 1, 3, X, 4)),
}


@dataclass(frozen=True)
class Chord:
    root: int
    quality: str
    bass: int | None = None  # a bass note other than the root, written after a slash

    def tones(self) -> set[int]:
        return {(self.root + i) % 12 for i in QUALITIES[self.quality].intervals}

    def name(self, names: list[str]) -> str:
        text = names[self.root] + QUALITIES[self.quality].suffix
        return text if self.bass is None else f"{text}/{names[self.bass]}"


@dataclass(frozen=True)
class Shape:
    chord: Chord  # the chord the shape plays, which "standard" may have simplified
    frets: tuple[int | None, ...]
    fingers: tuple[int | None, ...]

    def pitches(self) -> list[int]:
        return [TUNING[s] + f for s, f in enumerate(self.frets) if f is not None]


# --------------------------------------------------------------------------------------------------
# Reading a Guitar Pro file
# --------------------------------------------------------------------------------------------------


class GuitarProError(ValueError):
    """The file cannot be read or written as Guitar Pro 7 or 8. The message is for the user."""


@dataclass
class Track:
    index: int
    name: str
    kind: str  # harmonic, bass, melodic or drums
    tuning: list[int] | None


@dataclass
class Bar:
    number: int
    beats: int
    unit: int  # the time signature's lower number
    section: str | None

    @property
    def length(self) -> Fraction:
        return Fraction(4 * self.beats, self.unit)


@dataclass(frozen=True)
class Note:
    track: int
    bar: int  # from 0
    start: Fraction  # quarters from the start of the bar
    length: Fraction
    pitch: int
    tied: bool  # continues a note of the previous beat


@dataclass
class Score:
    entries: list  # (ZipInfo, bytes) in file order
    gpif: str
    tracks: list[Track]
    bars: list[Bar]
    notes: list[Note]
    title: str = ""


VALUES = {
    "Whole": Fraction(4),
    "Half": Fraction(2),
    "Quarter": Fraction(1),
    "Eighth": Fraction(1, 2),
    "16th": Fraction(1, 4),
    "32nd": Fraction(1, 8),
    "64th": Fraction(1, 16),
    "128th": Fraction(1, 32),
    "256th": Fraction(1, 64),
    "DoubleWhole": Fraction(8),
}

MELODIC_WORDS = (
    "voice",
    "vocal",
    "vox",
    "sing",
    "lead",
    "solo",
    "wind",
    "sax",
    "trumpet",
    "horn",
    "brass",
    "flute",
    "clarinet",
    "oboe",
    "trombone",
    "violin",
    "whistle",
    "melody",
)
HARMONIC_WORDS = ("guitar", "piano", "key", "organ", "synth", "pad", "string", "rhodes", "harp", "chord")


def track_kind(name: str, instrument: str, tuning: list[int] | None, percussion: bool) -> str:
    """What a track says about the harmony, from its name first, then its instrument."""
    words = name.lower()
    kind = instrument.lower()
    if percussion or "drum" in words or "perc" in words or "drum" in kind:
        return "drums"
    for text in (words, kind):
        if "bass" in text and "bassoon" not in text:
            return "bass"
        if any(w in text for w in MELODIC_WORDS):
            return "melodic"
        if any(w in text for w in HARMONIC_WORDS):
            return "harmonic"
    if tuning and tuning[0] < 34:
        return "bass"
    return "harmonic"


def _ids(text: str | None) -> list[int]:
    return [int(x) for x in (text or "").split() if x != "-1"]


def _property(element, name: str):
    for prop in element.iter("Property"):
        if prop.get("name") == name:
            return prop
    return None


def read_gp(path: Path | str) -> Score:
    """Read a .gp file. Raises GuitarProError for anything that is not Guitar Pro 7 or 8."""
    try:
        with zipfile.ZipFile(path) as z:
            entries = [(info, z.read(info.filename)) for info in z.infolist()]
    except (zipfile.BadZipFile, OSError) as e:
        raise GuitarProError(f"{Path(path).name} is not a Guitar Pro 7 or 8 file ({e}).") from None
    files = {info.filename: data for info, data in entries}
    if "Content/score.gpif" not in files:
        raise GuitarProError(f"{Path(path).name} has no score: it is not a Guitar Pro 7 or 8 file.")
    gpif = files["Content/score.gpif"].decode("utf-8")
    try:
        root = ET.fromstring(files["Content/score.gpif"])
    except ET.ParseError as e:
        raise GuitarProError(f"The score of {Path(path).name} is damaged ({e}).") from None

    tracks = []
    for index, t in enumerate(root.find("Tracks")):
        tuning = None
        prop = _property(t, "Tuning")
        if prop is not None and prop.findtext("Pitches"):
            tuning = [int(x) for x in prop.findtext("Pitches").split()]
        instrument = t.findtext("InstrumentSet/Type") or ""
        percussion = instrument in ("drumKit", "percussion") or any(
            e.findtext("Type") == "drum" for e in t.iter("Element")
        )
        name = (t.findtext("Name") or f"Track {index + 1}").strip()
        tracks.append(Track(index, name, track_kind(name, instrument, tuning, percussion), tuning))

    rhythms = {}
    for r in root.find("Rhythms"):
        length = VALUES.get(r.findtext("NoteValue"), Fraction(1))
        dot = r.find("AugmentationDot")
        if dot is not None:
            length *= 2 - Fraction(1, 2 ** int(dot.get("count", "1")))
        for name in ("PrimaryTuplet", "SecondaryTuplet"):
            tuplet = r.find(name)
            if tuplet is not None:
                length = length * int(tuplet.get("den")) / int(tuplet.get("num"))
        rhythms[int(r.get("id"))] = length

    pitches = {}
    for n in root.find("Notes") if root.find("Notes") is not None else []:
        props = {p.get("name"): p for p in n.iter("Property")}
        if "Muted" in props and props["Muted"].find("Enable") is not None:
            continue  # a dead note has no pitch
        tie = n.find("Tie")
        tied = tie is not None and tie.get("destination") == "true"
        if "Midi" in props:
            value = ("midi", int(props["Midi"].findtext("Number")))
        elif "String" in props and "Fret" in props:
            value = ("fret", int(props["String"].findtext("String")), int(props["Fret"].findtext("Fret")))
        else:
            continue
        pitches[int(n.get("id"))] = (value, tied)

    beats = {}
    for b in root.find("Beats"):
        grace = b.find("GraceNotes") is not None
        beats[int(b.get("id"))] = (int(b.find("Rhythm").get("ref")), _ids(b.findtext("Notes")), grace)
    voices = {int(v.get("id")): _ids(v.findtext("Beats")) for v in root.find("Voices")}
    bar_voices = {int(b.get("id")): _ids(b.findtext("Voices")) for b in root.find("Bars")}

    bars, notes = [], []
    for number, mb in enumerate(root.find("MasterBars"), 1):
        upper, lower = (int(x) for x in (mb.findtext("Time") or "4/4").split("/"))
        section = mb.find("Section")
        text = None
        if section is not None:
            text = (section.findtext("Text") or section.findtext("Letter") or "").strip() or None
        bars.append(Bar(number, upper, lower, text))
        for track, bar_id in zip(tracks, [int(x) for x in mb.findtext("Bars").split()], strict=False):
            if track.kind == "drums" or bar_id < 0:
                continue
            for voice in bar_voices.get(bar_id, []):
                at = Fraction(0)
                for beat_id in voices.get(voice, []):
                    rhythm, note_ids, grace = beats[beat_id]
                    length = rhythms[rhythm]
                    if grace:
                        continue
                    for note_id in note_ids:
                        if note_id not in pitches:
                            continue
                        value, tied = pitches[note_id]
                        if value[0] == "midi":
                            pitch = value[1]
                        elif track.tuning and value[1] < len(track.tuning):
                            pitch = track.tuning[value[1]] + value[2]
                        else:
                            continue
                        notes.append(Note(track.index, number - 1, at, length, pitch, tied))
                    at += length
    title = (root.findtext("Score/Title") or "").strip()
    return Score(entries, gpif, tracks, bars, notes, title)


# --------------------------------------------------------------------------------------------------
# Evidence: what sounds in each slot
# --------------------------------------------------------------------------------------------------


@dataclass
class Slots:
    """The places where a chord can change: the beats of each bar."""

    bar: np.ndarray  # bar index of each slot
    index: np.ndarray  # slot number within its bar
    start: list[Fraction]  # quarters from the bar start
    length: list[Fraction]
    strength: np.ndarray  # 0 downbeat, 1 middle of the bar, 2 other beats

    def __len__(self) -> int:
        return len(self.bar)


def beat_of(bar: Bar) -> tuple[Fraction, int]:
    """Length in quarters and number of the beats of a bar; compound time counts dotted beats."""
    if bar.unit >= 8 and bar.beats % 3 == 0 and bar.beats >= 6:
        return Fraction(12, bar.unit), bar.beats // 3
    return Fraction(4, bar.unit), bar.beats


def make_slots(bars: list[Bar]) -> Slots:
    bar, index, start, length, strength = [], [], [], [], []
    for b, info in enumerate(bars):
        unit, count = beat_of(info)
        middle = count // 2 if count >= 4 or count == 2 else -1
        if count in (5, 7):
            middle = (count + 1) // 2
        for k in range(count):
            bar.append(b)
            index.append(k)
            start.append(unit * k)
            length.append(unit)
            strength.append(0 if k == 0 else 1 if k == middle else 2)
    return Slots(np.array(bar), np.array(index), start, length, np.array(strength))


@dataclass
class Evidence:
    chroma: np.ndarray  # slots x 12, loudest pitch class 1
    bass: np.ndarray  # slots x 12, sums to 1 where a bass is heard
    presence: np.ndarray  # slots, 0 silent to 1 everyone playing


def note_evidence(score: Score, slots: Slots, rules: Rules, skip: set[int]) -> tuple[np.ndarray, ...]:
    n = len(slots)
    chroma, bass, presence = np.zeros((n, 12)), np.zeros((n, 12)), np.zeros(n)
    first = {}
    for s, b in enumerate(slots.bar):
        first.setdefault(int(b), s)
    weights = {"harmonic": rules.weight_harmonic, "bass": rules.weight_bass, "melodic": rules.weight_melodic}
    lowest = np.full(n, 999)
    lowest_harmonic = np.full(n, 999)
    for note in score.notes:
        kind = score.tracks[note.track].kind
        if note.track in skip or kind not in weights:
            continue
        s = first.get(note.bar)
        if s is None:
            continue
        end = note.start + note.length
        while s < n and slots.bar[s] == note.bar:
            a, z = slots.start[s], slots.start[s] + slots.length[s]
            overlap = min(end, z) - max(note.start, a)
            if overlap > 0:
                share = float(overlap / slots.length[s])
                struck = a <= note.start < z and not note.tied
                w = share * (1.0 if struck else rules.sustain)
                chroma[s, note.pitch % 12] += weights[kind] * w
                if kind == "bass":
                    bass[s, note.pitch % 12] += w
                    lowest[s] = min(lowest[s], note.pitch)
                if kind != "melodic":
                    presence[s] += share
                if kind == "harmonic" and note.pitch < 55:
                    lowest_harmonic[s] = min(lowest_harmonic[s], note.pitch)
            s += 1
    for s in range(n):
        if lowest[s] < 999:
            bass[s, lowest[s] % 12] += rules.bass_lowest
        elif lowest_harmonic[s] < 999:
            bass[s, lowest_harmonic[s] % 12] += rules.bass_lowest  # no bass part: the lowest guitar note
    return chroma, bass, np.clip(presence, 0, 1)


HARMONIC_STEMS = {"guitar": 1.0, "piano": 1.0, "other": 0.6, "keys": 1.0, "rhythm": 1.0, "lead": 0.4}


def slot_times(slots: Slots, beats: np.ndarray, beats_per_bar: int, bars: list[Bar]) -> np.ndarray:
    """Start and end in seconds of each slot, from a beat grid with one bar per bar of the file."""
    position = np.arange(len(beats))
    times = np.zeros((len(slots), 2))
    for s in range(len(slots)):
        b = int(slots.bar[s])
        length = bars[b].length
        a = b * beats_per_bar + float(slots.start[s] / length) * beats_per_bar
        z = b * beats_per_bar + float((slots.start[s] + slots.length[s]) / length) * beats_per_bar
        times[s] = np.interp([a, z], position, beats)
    return times


def audio_evidence(stems: dict[str, Path], times: np.ndarray, report=print) -> dict[str, np.ndarray]:
    """Chroma, bass and loudness of each slot, from the stems that carry harmony and from the bass."""
    try:
        import librosa
    except ImportError:
        raise GuitarProError("Stems need librosa: pip install librosa") from None
    sr, hop = 22050, 512
    n = len(times)

    def load(path):
        y, _ = librosa.load(str(path), sr=sr, mono=True)
        return y

    def per_slot(spectrum):
        frame_times = librosa.frames_to_time(np.arange(spectrum.shape[1]), sr=sr, hop_length=hop)
        out = np.zeros((n, spectrum.shape[0]))
        for s, (a, z) in enumerate(times):
            inside = (frame_times >= a + 0.03) & (frame_times < z - 0.01)
            if inside.any():
                out[s] = spectrum[:, inside].mean(1)
        return out

    harmonic = {name: path for name, path in stems.items() if name in HARMONIC_STEMS}
    chroma, levels, tuning = np.zeros((n, 12)), {}, None
    for name, path in harmonic.items():
        report(f"listening to {name}")
        y = load(path)
        if tuning is None:
            tuning = float(librosa.estimate_tuning(y=y, sr=sr))
        c = np.abs(
            librosa.cqt(
                y,
                sr=sr,
                hop_length=hop,
                fmin=librosa.note_to_hz("C2"),
                n_bins=36 * 6,
                bins_per_octave=36,
                tuning=tuning,
            )
        )
        semis = per_slot(c.reshape(72, 3, -1)[:, 1, :])  # the centre bin of each semitone
        levels[name] = semis.sum(1)
        top = np.percentile(semis.max(1), 95) or 1.0
        compressed = np.log1p(semis / (0.05 * top))
        folded = np.zeros((n, 12))
        for k in range(72):
            folded[:, k % 12] += compressed[:, k]  # C2 is pitch class 0
        levels[name + ":chroma"] = folded
    loud = max((np.percentile(v, 90) for k, v in levels.items() if ":" not in k), default=0.0)
    presence = np.zeros(n)
    for name in harmonic:
        level = levels[name]
        if loud <= 0 or np.percentile(level, 90) < 0.1 * loud:
            continue  # a stem that is nearly empty in this song only adds leakage
        chroma += HARMONIC_STEMS[name] * levels[name + ":chroma"] * np.clip(level / loud, 0, 1)[:, None]
        presence = np.maximum(presence, level / loud)

    bass, bass_level = np.zeros((n, 12)), np.zeros(n)
    if "bass" in stems:
        report("listening to bass")
        y = load(stems["bass"])
        c = np.abs(
            librosa.cqt(
                y,
                sr=sr,
                hop_length=hop,
                fmin=librosa.note_to_hz("B0"),
                n_bins=36 * 5,
                bins_per_octave=36,
                tuning=tuning or 0.0,
            )
        )
        semis = per_slot(c.reshape(60, 3, -1)[:, 1, :])
        salience = np.zeros((n, 36))
        for k in range(36):  # a bass note's fundamental, octave, twelfth and second octave
            salience[:, k] = (
                semis[:, k] + 0.5 * semis[:, k + 12] + 0.33 * semis[:, k + 19] + 0.25 * semis[:, k + 24]
            )
        level = semis[:, :36].sum(1)
        top = np.percentile(level, 90) or 1.0
        bass_level = np.clip(level / top, 0, 1)
        sharp = (salience / (salience.max(1, keepdims=True) + 1e-12)) ** 4
        for k in range(36):
            bass[:, (11 + k) % 12] += sharp[:, k]  # B0 is pitch class 11
        bass /= bass.sum(1, keepdims=True) + 1e-12
    return {"chroma": chroma, "presence": presence, "bass": bass, "bass_level": bass_level}


def combine(notes: tuple[np.ndarray, ...], audio: dict | None, rules: Rules) -> Evidence:
    chroma_n, bass_n, presence_n = notes

    def peak(v):
        return v / (v.max(1, keepdims=True) + 1e-12)

    def unit(v):
        return v / (v.sum(1, keepdims=True) + 1e-12)

    has_n = chroma_n.sum(1) > 0
    if audio is None:
        return Evidence(peak(chroma_n), unit(bass_n), presence_n)
    chroma_a = audio["chroma"]
    has_a = chroma_a.sum(1) > 0
    mixed = rules.weight_notes * peak(chroma_n) + rules.weight_audio * peak(chroma_a)
    chroma = peak(mixed / (rules.weight_notes * has_n + rules.weight_audio * has_a + 1e-12)[:, None])
    present_a = np.clip(audio["presence"] / rules.audio_full, 0, 1)
    presence = np.maximum(0.5 * presence_n, present_a)
    has_bn = bass_n.sum(1) > 0
    bass = unit(unit(bass_n) + unit(audio["bass"]) * audio["bass_level"][:, None])
    bass[~has_bn & (audio["bass_level"] < 0.05)] = 0
    return Evidence(chroma, bass, presence)


# --------------------------------------------------------------------------------------------------
# Key
# --------------------------------------------------------------------------------------------------

MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


@dataclass(frozen=True)
class Key:
    tonic: int
    minor: bool
    fit: float = 0.0

    def names(self) -> list[str]:
        flats = {5, 10, 3, 8, 1, 6} if not self.minor else {2, 7, 0, 5, 10, 3}
        sharps = {7, 2, 9, 4, 11} if not self.minor else {4, 11, 6, 1, 8}
        return FLATS if self.tonic in flats else SHARPS if self.tonic in sharps else MIXED

    def text(self) -> str:
        return f"{self.names()[self.tonic]} {'minor' if self.minor else 'major'}"


def find_key(ev: Evidence, rules: Rules) -> Key:
    """Krumhansl's profiles against all that sounds, with the bass of the ends pointing to the tonic."""
    weight = ev.presence[:, None]
    profile = (ev.chroma * weight).sum(0) + 0.5 * (ev.bass * weight).sum(0)
    playing = np.flatnonzero(ev.presence > 0.3)
    ends = np.concatenate([playing[:8], playing[-8:]]) if len(playing) else playing
    end_bass = ev.bass[ends].mean(0) if len(ends) else np.zeros(12)
    best = None
    for tonic in range(12):
        for minor, shape in ((False, MAJOR_PROFILE), (True, MINOR_PROFILE)):
            fit = float(np.corrcoef(profile, np.roll(shape, tonic))[0, 1]) if profile.any() else 0.0
            fit = 0.0 if np.isnan(fit) else fit
            score = fit + rules.key_ends * end_bass[tonic]
            if best is None or score > best[0]:
                best = (score, Key(tonic, minor, round(fit, 3)))
    key = best[1]
    # Profiles weigh the dominant's leading tone against the mode; the tonic chord's third decides.
    t = key.tonic
    minor = (
        profile[(t + 3) % 12] + 0.5 * profile[(t + 8) % 12]
        > profile[(t + 4) % 12] + 0.5 * profile[(t + 9) % 12]
    )
    if minor != key.minor:
        shape = MINOR_PROFILE if minor else MAJOR_PROFILE
        fit = float(np.corrcoef(profile, np.roll(shape, t))[0, 1])
        if key.fit - fit < rules.mode_margin:
            key = Key(t, minor, round(fit, 3))
    return key


# Chords that belong to the key: degree from the tonic -> qualities. Primary, then secondary.
MAJOR_CHORDS = {
    0: ({"maj", "maj7", "6", "5", "sus4"}, {"7"}),
    2: ({"m", "m7"}, {"7"}),
    4: ({"m", "m7"}, {"7"}),
    5: ({"maj", "maj7", "6"}, {"m", "m6", "7"}),
    7: ({"maj", "7", "sus4", "7sus4"}, set()),
    9: ({"m", "m7"}, {"7"}),
    11: (set(), {"m7b5", "dim", "dim7"}),
    10: (set(), {"maj", "7"}),
    8: (set(), {"maj", "maj7"}),
    3: (set(), {"maj"}),
}
MINOR_CHORDS = {
    0: ({"m", "m7", "m6", "mMaj7", "5", "sus4"}, {"7"}),
    2: ({"m7b5", "dim"}, {"m7", "7"}),
    3: ({"maj", "maj7", "6"}, set()),
    5: ({"m", "m7", "m6"}, {"7", "maj"}),
    7: ({"maj", "7", "7sus4", "sus4"}, {"m", "m7"}),
    8: ({"maj", "maj7", "7"}, set()),
    10: ({"maj", "7"}, set()),
    11: (set(), {"dim7", "dim"}),
    1: (set(), {"maj", "maj7"}),
}


def prior(key: Key, root: int, quality: str, rules: Rules) -> float:
    primary, secondary = (MINOR_CHORDS if key.minor else MAJOR_CHORDS).get((root - key.tonic) % 12, ((), ()))
    if quality in primary:
        return rules.prior_primary
    if quality in secondary:
        return rules.prior_secondary
    return rules.prior_rare if quality in ("aug", "dim", "dim7") else 0.0


# --------------------------------------------------------------------------------------------------
# Choosing chords: a Viterbi pass over the slots, then colours and sequence rules
# --------------------------------------------------------------------------------------------------


def states() -> list[tuple[int, str] | None]:
    return [(r, q) for r in range(12) for q in BASIC] + [None]


class Scorer:
    """How well each chord explains some evidence: a template fit, the bass and the key."""

    def __init__(self, key: Key, rules: Rules):
        chords = states()[:-1]
        self.rules = rules
        self.template = np.zeros((len(chords), 12))
        self.inside = np.zeros((len(chords), 12))
        self.roots = np.zeros((len(chords), 12))
        self.thirds = np.zeros((len(chords), 12))
        self.priors = np.zeros(len(chords))
        for i, (root, quality) in enumerate(chords):
            for interval in QUALITIES[quality].intervals:
                self.template[i, (root + interval) % 12] = rules.template[interval]
                self.inside[i, (root + interval) % 12] = 1
            if not {3, 4} & set(QUALITIES[quality].intervals):
                self.thirds[i, (root + 3) % 12] = self.thirds[i, (root + 4) % 12] = 1
            self.roots[i, root] = 1
            self.priors[i] = prior(key, root, quality, rules)

    def __call__(self, c: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Rows of chroma (loudest 1) and bass (sums to 1 or 0) -> rows of scores, one per chord."""
        r = self.rules
        fit = (c @ self.template.T) / self.template.sum(1)
        extra = (c @ (1 - self.inside).T) / (c.sum(1, keepdims=True) + 1e-12)
        on_root = b @ self.roots.T
        on_tone = b @ self.inside.T - on_root
        outside = b.sum(1, keepdims=True) - on_root - on_tone
        third = (c[:, None, :] * self.thirds[None, :, :]).max(2)
        return (
            fit
            - r.extra * extra
            + r.bass_root * on_root
            + r.bass_tone * on_tone
            - r.bass_outside * outside
            - r.third_heard * third
            + self.priors
        )


def pooled(ev: Evidence, span: range, rules: Rules = RULES) -> tuple[np.ndarray, np.ndarray]:
    """The evidence of several slots taken together: louder slots count more, and so does the first,
    where a chord is struck; later slots carry more passing notes."""
    w = ev.presence[span.start : span.stop, None] + 1e-6
    w[1:] *= rules.later
    c = (ev.chroma[span.start : span.stop] * w).sum(0) / w.sum()
    b = (ev.bass[span.start : span.stop] * w).sum(0) / w.sum()
    return c / (c.max() + 1e-12), b


def transitions(key: Key, rules: Rules) -> np.ndarray:
    """Bonus for moving from one chord to another, before the cost of changing."""
    all_states = states()
    n = len(all_states)
    bonus = np.zeros((n, n))
    five = (key.tonic + 7) % 12
    for i, a in enumerate(all_states[:-1]):
        for j, b in enumerate(all_states[:-1]):
            if i == j:
                continue
            (ra, qa), (rb, qb) = a, b
            step = (rb - ra) % 12
            dominant = qa in DOMINANT or (qa == "maj" and ra == five)
            if step == 5:
                bonus[i, j] += rules.fifth_down + (rules.dominant_resolves if dominant else 0)
                if ra == five and rb == key.tonic:
                    bonus[i, j] += rules.cadence
            if key.minor and ra == (key.tonic + 8) % 12 and rb == five:
                bonus[i, j] += rules.flat_six_to_five
            if ra == (key.tonic + 5) % 12 and rb == five:
                bonus[i, j] += rules.four_to_five
            if step == 0 and qa in ("sus4", "7sus4") and qb in ("maj", "7"):
                bonus[i, j] += rules.sus_resolves
    return bonus


def compositions(n: int, parts: int):
    """Ways to cut ``n`` slots into at most ``parts`` stretches, as their lengths."""
    if n == 0:
        yield ()
        return
    if parts == 0:
        return
    for first in range(1, n + 1):
        for rest in compositions(n - first, parts - 1):
            yield (first, *rest)


def decode(ev: Evidence, slots: Slots, key: Key, rules: Rules) -> list[int]:
    """The best chord for each slot. Each bar is cut into stretches of one chord, each scored on its
    evidence taken together; cutting costs most off the beat, and moves between chords get the
    bonuses of ``transitions``."""
    scorer = Scorer(key, rules)
    bonus = transitions(key, rules)
    n_states = len(states())
    silent = n_states - 1
    costs = {0: rules.change_down, 1: rules.change_half, 2: rules.change_weak}
    changed = np.ones((n_states, n_states)) - np.eye(n_states)
    silence_edge = np.zeros((n_states, n_states), dtype=bool)
    silence_edge[:, silent] = silence_edge[silent, :] = True

    def move(strength: int) -> np.ndarray:
        return bonus - np.where(silence_edge, rules.change_silence, costs[strength]) * changed

    moves = {k: move(k) for k in costs}
    bars: dict[int, list[int]] = {}
    for s, b in enumerate(slots.bar):
        bars.setdefault(int(b), []).append(s)
    best = np.zeros(n_states)
    history = []  # per bar: {final state: (previous bar's state, [(start, stop, state), ...])}
    for b in sorted(bars):
        first, count = bars[b][0], len(bars[b])
        emit = {}  # (first slot, end slot) in the bar -> score of each state over that stretch
        for a in range(count):
            for z in range(a + 1, count + 1):
                c, bass = pooled(ev, range(first + a, first + z), rules)
                p = ev.presence[first + a : first + z]
                emit[(a, z)] = np.append(
                    scorer(c[None], bass[None])[0] * p.sum(), (rules.silence * (1 - 2 * p)).sum()
                )

        bar_best = np.full(n_states, -np.inf)
        bar_back = {}
        for lengths in compositions(count, rules.max_changes + 1):
            edges = np.cumsum((0, *lengths))
            total = best[:, None] + (moves[0] if b > 0 else np.zeros((n_states, n_states)))
            back = [total.argmax(0)]
            value = total.max(0) + emit[(edges[0], edges[1])]
            for k in range(1, len(lengths)):
                step = value[:, None] + moves[int(slots.strength[first + edges[k]])] - 1e9 * (1 - changed)
                back.append(step.argmax(0))
                value = step.max(0) + emit[(edges[k], edges[k + 1])]
            better = value > bar_best
            for j in np.flatnonzero(better):
                chain, state = [], int(j)
                for k in range(len(lengths) - 1, -1, -1):
                    chain.append((int(edges[k]), int(edges[k + 1]), state))
                    state = int(back[k][state])
                bar_back[int(j)] = (state, chain[::-1])
            bar_best = np.where(better, value, bar_best)
        history.append((bars[b], bar_back))
        best = bar_best
    path = [0] * len(slots)
    state = int(best.argmax())
    for members, back in reversed(history):
        previous, chain = back[state]
        for a, z, st in chain:
            for k in range(a, z):
                path[members[k]] = st
        state = previous
    return path


def colour(chord: Chord, c: np.ndarray, b: np.ndarray, key: Key, rules: Rules) -> Chord:
    """Name what the evidence of a whole segment supports beyond the basic chord."""
    r, q = chord.root, chord.quality

    def at(interval):
        return float(c[(r + interval) % 12])

    if q in ("maj", "7", "5") and at(5) >= rules.suspended and at(4) < 0.5 * at(5):
        q = "7sus4" if q == "7" or at(10) >= rules.seventh else "sus4"
    elif q == "5" and max(at(3), at(4)) >= rules.seventh:
        q = "m" if at(3) > at(4) else "maj"
    if q in ("maj", "m") and max(at(10), at(11)) >= rules.seventh:
        seventh = 10 if at(10) >= at(11) else 11
        q = {("maj", 10): "7", ("maj", 11): "maj7", ("m", 10): "m7", ("m", 11): "mMaj7"}[(q, seventh)]
    elif (
        q in ("7", "maj7", "m7", "mMaj7", "7sus4")
        and at(10 if q in ("7", "m7", "7sus4") else 11) < rules.no_seventh
    ):
        q = {"7": "maj", "maj7": "maj", "m7": "m", "mMaj7": "m", "7sus4": "sus4"}[q]
    dominant_of_minor = key.minor and r == (key.tonic + 7) % 12
    if dominant_of_minor and q in ("maj", "aug") and at(8) >= rules.minor_dominant:
        q = "7b13"  # the dominant of a minor key colours itself with the key's sixth
    elif dominant_of_minor and q == "maj" and at(1) >= rules.minor_dominant:
        q = "7b9"

    ninth = at(2) >= rules.colour and b[(r + 2) % 12] < 0.3
    sixth = at(9) >= rules.colour
    altered = rules.minor_dominant if dominant_of_minor else rules.alteration
    if q == "m7":
        q = "m11" if at(5) >= rules.colour and at(5) > at(2) else "m9" if ninth else q
    elif q == "m":
        q = "m6/9" if sixth and ninth else "m6" if sixth else "madd9" if ninth else q
    elif q == "m6" and ninth:
        q = "m6/9"
    elif q == "maj7" and ninth:
        q = "maj9"
    elif q == "6" and ninth:
        q = "6/9"
    elif q == "maj":
        q = "6/9" if sixth and ninth else "6" if sixth and at(9) > 0.8 * at(7) else "add9" if ninth else q
    elif q == "7":
        options = [
            ("7b13", at(8), altered),
            ("7b9", at(1), altered),
            ("7#9", at(3) if at(4) >= 0.5 else 0, altered),
            ("13", at(9), rules.colour),
            ("9", at(2) if ninth else 0, rules.colour),
        ]
        found = [(strength, name) for name, strength, limit in options if strength >= limit]
        if found:
            q = max(found)[1]
    elif q == "7sus4" and ninth:
        q = "9sus4"

    bass = None
    if b.sum() > 0:
        low = int(np.argmax(b))
        if low != r and b[low] >= rules.slash and b[r] < 0.5 * b[low]:
            bass = low
    return Chord(r, q, bass)


def cliche(run: list[int], ev: Evidence, root: int, rules: Rules) -> list[str | None]:
    """Over a minor chord held on its root in the bass, a line falling from the root through the
    major seventh, the seventh and the sixth: the name of each slot where it moves, else None."""
    order = [0, 11, 10, 9]
    tones = []
    for s in run:
        line = {k: ev.chroma[s, (root + k) % 12] for k in order[1:]}
        top = max(line, key=line.get)
        others = [v for k, v in line.items() if k != top]
        clear = line[top] >= rules.cliche and line[top] > max(others) + 0.1
        tones.append(top if clear and ev.bass[s, root] >= rules.slash else 0)
    names = {0: "m", 11: "mMaj7", 10: "m7", 9: "m6"}
    out: list[str | None] = [None] * len(run)
    i = 0
    while i < len(tones):
        j = i
        while j + 1 < len(tones) and order.index(tones[j + 1]) >= order.index(tones[j]):
            j += 1
        moving = [k for k in range(i, j + 1) if tones[k]]
        heard = {tones[k] for k in moving}
        if len(heard) >= 2 and 11 in heard:  # it moves twice and passes the major seventh
            for k in range(moving[0], j + 1):
                out[k] = names[tones[k]]
        i = j + 1
    return out


@dataclass
class Segment:
    bar: int
    start: Fraction  # quarters from the bar start
    length: Fraction
    chord: Chord | None
    note: str = ""


@dataclass
class Analysis:
    key: Key
    segments: list[Segment]  # in order, each inside one bar
    bars: list[Bar]
    names: list[str] = field(default_factory=list)
    sharp: set = field(default_factory=set)  # chords spelt with sharps whatever the key

    def spelling(self, chord: Chord) -> list[str]:
        return SHARPS if chord in self.sharp else self.names

    def label(self, played: Chord, chord: Chord | None = None) -> str:
        """The name of what a shape plays, spelt as the chord the analysis found."""
        return played.name(self.spelling(chord or played))


def analyse(
    score: Score, audio: dict | None = None, rules: Rules = RULES, skip: set[int] = frozenset()
) -> Analysis:
    slots = make_slots(score.bars)
    ev = combine(note_evidence(score, slots, rules, set(skip)), audio, rules)
    key = find_key(ev, rules)
    path = decode(ev, slots, key, rules)
    all_states = states()

    # Colour each stretch of one chord as a whole, across bar lines.
    labels: list[Chord | None] = [None] * len(slots)
    notes = [""] * len(slots)
    s = 0
    while s < len(slots):
        e = s
        while e + 1 < len(slots) and path[e + 1] == path[s]:
            e += 1
        state = all_states[path[s]]
        if state is not None:
            span = list(range(s, e + 1))
            w = ev.presence[span][:, None] + 1e-6
            c = (ev.chroma[span] * w).sum(0) / w.sum()
            c = c / (c.max() + 1e-12)
            b = (ev.bass[span] * w).sum(0) / w.sum()
            chord = colour(Chord(*state), c, b, key, rules)
            for k in span:
                labels[k] = chord
        s = e + 1
    # Line cliché over a minor chord held for a bar or more.
    s = 0
    while s < len(slots):
        e = s
        chord = labels[s]
        while (
            chord
            and e + 1 < len(slots)
            and labels[e + 1]
            and labels[e + 1].root == chord.root
            and labels[e + 1].quality in MINOR_LIKE
            and chord.quality in MINOR_LIKE
        ):
            e += 1
        if chord and e - s + 1 >= 4:  # a chord held for a bar or more
            found = cliche(list(range(s, e + 1)), ev, chord.root, rules)
            for k, quality in zip(range(s, e + 1), found, strict=True):
                if quality:
                    labels[k] = Chord(chord.root, quality, labels[k].bass)
                    if k == s or not found[k - s - 1]:
                        notes[k] = "line cliché"
        s = e + 1

    segments: list[Segment] = []
    for s in range(len(slots)):
        bar = int(slots.bar[s])
        if segments and segments[-1].bar == bar and segments[-1].chord == labels[s] and not notes[s]:
            segments[-1].length += slots.length[s]
        else:
            segments.append(Segment(bar, slots.start[s], slots.length[s], labels[s], notes[s]))
    segments = limit_changes(segments, rules)
    sharp = set()
    for i, seg in enumerate(segments):
        if seg.chord is None and i > 0 and segments[i - 1].chord is not None and not seg.note:
            seg.note = "N.C."
        following = next((n.chord for n in segments[i + 1 :] if n.chord is not None), None)
        if (
            seg.chord
            and seg.chord.quality in ("dim", "dim7")
            and following
            and following.root == (seg.chord.root + 1) % 12
        ):
            sharp.add(seg.chord)  # a leading-tone chord is spelt a half step under where it goes
    return Analysis(key, segments, score.bars, key.names(), sharp)


def limit_changes(segments: list[Segment], rules: Rules) -> list[Segment]:
    """Keep at most ``max_changes`` changes in a bar: the shortest chords join the one before."""
    out: list[Segment] = []
    by_bar: dict[int, list[Segment]] = {}
    for seg in segments:
        by_bar.setdefault(seg.bar, []).append(seg)
    for bar in sorted(by_bar):
        parts = by_bar[bar]
        while len(parts) > rules.max_changes + 1:
            k = min(range(1, len(parts)), key=lambda i: parts[i].length)
            parts[k - 1].length += parts[k].length
            del parts[k]
        merged = []
        for seg in parts:
            if merged and merged[-1].chord == seg.chord:
                merged[-1].length += seg.length
            else:
                merged.append(seg)
        out.extend(merged)
    return out


# --------------------------------------------------------------------------------------------------
# Shapes on the neck
# --------------------------------------------------------------------------------------------------


def reduce(chord: Chord, voicing: str) -> Chord:
    if voicing != "standard":
        return chord
    return Chord(chord.root, STANDARD_REDUCES.get(chord.quality, chord.quality), chord.bass)


def plays(chord: Chord, frets) -> bool:
    """Whether a shape plays the chord: its tones only, the ones that name it, the right bass."""
    pitches = [TUNING[s] + f for s, f in enumerate(frets) if f is not None]
    if len(pitches) < 2:
        return False
    found = {p % 12 for p in pitches}
    allowed = chord.tones() | ({chord.bass} if chord.bass is not None else set())
    required = {(chord.root + i) % 12 for i in QUALITIES[chord.quality].required}
    bottom = chord.bass if chord.bass is not None else chord.root
    return found <= allowed and required <= found and min(pitches) % 12 == bottom


def candidates(chord: Chord, voicing: str):
    """(frets, fingers, preference) of the known shapes for the chord; lower preference is better."""
    if chord.bass is not None:
        return
    if voicing == "standard" and (chord.root, chord.quality) in OPEN:
        frets, fingers = OPEN[(chord.root, chord.quality)]
        yield frets, fingers, -3.0
    lowest = 1
    for string, offsets, fingers in (BARRE if voicing == "standard" else JAZZ).get(chord.quality, []):
        base = (chord.root - TUNING[string]) % 12
        for fret in (base, base + 12):
            frets = tuple(None if o is None else fret + o for o in offsets)
            played = [f for f in frets if f is not None]
            if min(played) >= lowest and max(played) <= 14:
                yield frets, fingers, 0.0


def assign_fingers(frets) -> tuple[int | None, ...] | None:
    fretted = [f for f in frets if f]
    if not fretted:
        return tuple(None for _ in frets)
    low = min(fretted)
    if max(fretted) - low > 3:
        return None
    return tuple(None if not f else f - low + 1 for f in frets)


def search(chord: Chord, voicing: str):
    """Shapes for chords without a known grip, slash chords above all: bass low, three or four above it."""
    bottom = chord.bass if chord.bass is not None else chord.root
    allowed = chord.tones() | {bottom}
    for bass_string in (0, 1, 2):
        for bass_fret in range(0 if voicing == "standard" else 1, 13):
            if (TUNING[bass_string] + bass_fret) % 12 != bottom:
                continue
            low, high = max(1, bass_fret - 3), bass_fret + 3
            choices = [None] + ([0] if voicing == "standard" else []) + list(range(low, high + 1))
            upper = range(bass_string + 1, 6)
            for picked in itertools.product(choices, repeat=len(upper)):
                frets = [None] * 6
                frets[bass_string] = bass_fret
                for string, f in zip(upper, picked, strict=True):
                    if f is not None and (TUNING[string] + f) % 12 not in allowed:
                        break
                    frets[string] = f
                else:
                    sounding = [s for s, f in enumerate(frets) if f is not None]
                    if not 3 <= len(sounding) <= (4 if voicing == "jazz" else 6):
                        continue
                    gaps = sum(1 for a, b in zip(sounding, sounding[1:], strict=False) if b - a > 1)
                    if gaps > 1 or (gaps and sounding[1] - sounding[0] == 1):
                        continue  # one muted string at most, right above the bass
                    fingers = assign_fingers(frets)
                    if fingers is None or len({f for f in fingers if f}) > 4 or not plays(chord, frets):
                        continue
                    yield tuple(frets), fingers, 1.0 + 0.1 * (6 - len(sounding))


def shape_for(chord: Chord, voicing: str, previous: float | None) -> Shape:
    """The shape nearest the previous one on the neck, preferring low positions in "standard"."""
    played = reduce(chord, voicing)
    options = [o for o in candidates(played, voicing) if plays(played, o[0])]
    if not options:
        options = list(search(played, voicing))
    if not options and played.bass is not None:
        played = Chord(played.root, played.quality)
        return shape_for(played, voicing, previous)
    if not options:
        raise GuitarProError(f"No shape found for {played.name(SHARPS)}.")
    home = 4.5 if voicing == "jazz" else 2.0

    def cost(option):
        """Stay near the last chord, near the hand's home position, and below the ninth fret."""
        frets, _, preference = option
        fretted = [f for f in frets if f]
        centre = sum(fretted) / len(fretted) if fretted else 0.0
        near = abs(centre - previous) if previous is not None else 0.0
        return preference + 0.1 * near + 0.25 * abs(centre - home) + 0.3 * max(0.0, centre - 9)

    frets, fingers, _ = min(options, key=cost)
    return Shape(played, frets, fingers)


def shapes(analysis: Analysis, voicing: str) -> dict[Chord, Shape]:
    found: dict[Chord, Shape] = {}
    previous = None
    for seg in analysis.segments:
        if seg.chord is None:
            continue
        if seg.chord not in found:
            found[seg.chord] = shape_for(seg.chord, voicing, previous)
        fretted = [f for f in found[seg.chord].frets if f]
        previous = sum(fretted) / len(fretted) if fretted else previous
    return found


# --------------------------------------------------------------------------------------------------
# Writing the track
# --------------------------------------------------------------------------------------------------


def element_end(text: str, start: int) -> int:
    """Index just after the element that opens at ``start``."""
    name = re.match(r"<([\w:]+)", text[start:]).group(1)
    tag = re.compile(rf"<(/?){name}(?=[\s/>])[^>]*?(/?)>|<!\[CDATA\[.*?\]\]>", re.S)
    depth = 0
    for m in tag.finditer(text, start):
        if m.group(0).startswith("<![CDATA["):
            continue
        if m.group(1):
            depth -= 1
        elif not m.group(2):
            depth += 1
        else:
            if depth == 0:
                return m.end()
            continue
        if depth == 0:
            return m.end()
    raise GuitarProError("The score is damaged: an element is not closed.")


def section(text: str, name: str, child: str) -> tuple[int, int]:
    """Start of the content and index of the closing tag of the top-level list ``name``."""
    m = re.search(rf"<{name}>\s*<{child}[\s>]", text)
    if m is None:
        raise GuitarProError(f"The score has no {name.lower()}.")
    start = m.start() + len(name) + 2
    return start, text.index(f"</{name}>", start)


def spans(text: str, name: str, child: str) -> dict[int, tuple[int, int]]:
    start, end = section(text, name, child)
    found = {}
    for m in re.finditer(rf'<{child} id="(\d+)"', text[start:end]):
        a = start + m.start()
        found[int(m.group(1))] = (a, element_end(text, a))
    return found


def cdata(value: str) -> str:
    return "<![CDATA[" + value.replace("]]>", "]] >") + "]]>"


VALUE_NAMES = [
    (Fraction(6), "Whole", 1),
    (Fraction(4), "Whole", 0),
    (Fraction(3), "Half", 1),
    (Fraction(2), "Half", 0),
    (Fraction(3, 2), "Quarter", 1),
    (Fraction(1), "Quarter", 0),
    (Fraction(3, 4), "Eighth", 1),
    (Fraction(1, 2), "Eighth", 0),
    (Fraction(3, 8), "16th", 1),
    (Fraction(1, 4), "16th", 0),
]


def split_length(length: Fraction) -> list[tuple[str, int, Fraction]]:
    """Note values, longest first, that add up to ``length``."""
    out = []
    while length > 0:
        for value, name, dots in VALUE_NAMES:
            if value <= length:
                out.append((name, dots, value))
                length -= value
                break
        else:
            raise GuitarProError(f"Cannot write a chord of {length} quarters.")
    return out


FINGER_NAMES = {1: "Index", 2: "Middle", 3: "Ring", 4: "Pinky"}
GP_ACCIDENTAL = {"": "Natural", "b": "Flat", "#": "Sharp"}


def split_name(name: str) -> tuple[str, str]:
    return name[0], name[1:]


def diagram(item: int, label: str, shape: Shape, names: list[str]) -> str:
    played = [f for f in shape.frets if f is not None]
    base = 0 if max(played) <= 5 else min(f for f in played if f) - 1
    out = [
        f'<Item id="{item}" name="{escape(label)}">',
        f'<Diagram stringCount="6" fretCount="5" baseFret="{base}">',
    ]
    for string, fret in enumerate(shape.frets):
        if fret is not None:
            out.append(f'<Fret string="{string}" fret="{fret - base}"/>')
    out.append("<Fingering>")
    for string, (fret, finger) in enumerate(zip(shape.frets, shape.fingers, strict=True)):
        if fret and finger:
            out.append(f'<Position finger="{FINGER_NAMES[finger]}" fret="{fret - base}" string="{string}"/>')
    out.append("</Fingering>")
    out += [
        f'<Property name="{p}" type="bool" value="true"/>'
        for p in ("ShowName", "ShowDiagram", "ShowFingering")
    ]
    chord = shape.chord
    step, accidental = split_name(names[chord.root])
    low_step, low_accidental = split_name(names[chord.bass if chord.bass is not None else chord.root])
    out += [
        "<Chord>",
        f'<KeyNote step="{step}" accidental="{GP_ACCIDENTAL[accidental]}"/>',
        f'<BassNote step="{low_step}" accidental="{GP_ACCIDENTAL[low_accidental]}"/>',
    ]
    for interval, alteration in QUALITIES[chord.quality].degrees:
        out.append(f'<Degree interval="{interval}" alteration="{alteration}" omitted="false"/>')
    out += ["</Chord>", "</Diagram>", "</Item>"]
    return "".join(out)


def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def pitch_xml(midi: int, names: list[str], octave: int) -> str:
    step, accidental = split_name(names[midi % 12])
    return f"<Pitch><Step>{step}</Step><Accidental>{accidental}</Accidental><Octave>{octave}</Octave></Pitch>"


# A clean electric guitar, for files without a guitar track to copy.
TEMPLATE = (
    '<Track id="{id}"><Name><![CDATA[Harmony]]></Name><ShortName><![CDATA[Harm.]]></ShortName>'
    "<Color>30 110 200</Color><SystemsDefautLayout>3</SystemsDefautLayout><SystemsLayout></SystemsLayout>"
    "<AutoBrush/><PalmMute>0</PalmMute><PlayingStyle>StringedPick</PlayingStyle><UseOneChannelPerString/>"
    "<IconId>4</IconId><InstrumentSet><Name>Electric Guitar</Name><Type>electricGuitar</Type><LineCount>5</LineCount>"
    "<Elements><Element><Name>Pitched</Name><Type>pitched</Type><SoundbankName></SoundbankName><Articulations>"
    "<Articulation><Name></Name><StaffLine>0</StaffLine><Noteheads>noteheadBlack noteheadHalf noteheadWhole"
    "</Noteheads><TechniquePlacement>outside</TechniquePlacement><TechniqueSymbol></TechniqueSymbol>"
    "<InputMidiNumbers></InputMidiNumbers><OutputRSESound></OutputRSESound><OutputMidiNumber>0</OutputMidiNumber>"
    "</Articulation></Articulations></Element></Elements></InstrumentSet><Transpose><Chromatic>0</Chromatic>"
    '<Octave>-1</Octave></Transpose><RSE><ChannelStrip version="E56"><Parameters>0.5 0.5 0.5 0.5 0.5 0.5 0.5 0.5 '
    "0.5 1 0.5 0.5 0.9375 0.5 0.5 0.5</Parameters></ChannelStrip></RSE><ForcedSound>-1</ForcedSound>"
    "<MidiConnection><Port>1</Port><PrimaryChannel>0</PrimaryChannel><SecondaryChannel>0</SecondaryChannel>"
    "<ForeOneChannelPerString>false</ForeOneChannelPerString></MidiConnection><PlaybackState>Default"
    '</PlaybackState><AudioEngineState>MIDI</AudioEngineState><Lyrics dispatched="true"/><Staves><Staff>'
    '<Properties><Property name="CapoFret"><Fret>0</Fret></Property><Property name="FretCount"><Fret>24</Fret>'
    '</Property><Property name="Tuning"><Pitches>40 45 50 55 59 64</Pitches><Label><![CDATA[Guitar Standard '
    "Tuning]]></Label><LabelVisible>true</LabelVisible><Flat/><Instrument>Guitar</Instrument></Property>"
    '<Property name="PartialCapoFret"><Fret>0</Fret></Property><Property name="PartialCapoStringFlags">'
    '<Bitset>000000</Bitset></Property><Property name="TuningFlat"><Enable/></Property>'
    '<Property name="DiagramCollection"><Items/></Property><Property name="DiagramWorkingSet"><Items/>'
    "</Property></Properties></Staff></Staves><Sounds><Sound><Name><![CDATA[Harmony]]></Name><Label><![CDATA["
    "Harmony]]></Label><Path><![CDATA[Midi/27]]></Path><Role><![CDATA[Factory]]></Role><MIDI><LSB>0</LSB>"
    "<MSB>0</MSB><Program>27</Program></MIDI></Sound></Sounds><Automations><Automation><Type>Sound</Type>"
    "<Linear>false</Linear><Bar>0</Bar><Position>0</Position><Visible>true</Visible><Value><![CDATA[Midi/27;"
    "Harmony;Factory]]></Value></Automation></Automations></Track>"
)

PICKUP = (
    '<Properties><Property name="PrimaryPickupVolume"><Float>0.500000</Float></Property>'
    '<Property name="PrimaryPickupTone"><Float>0.500000</Float></Property></Properties>'
)


def track_xml(text: str, track_id: int, name: str, items: str, channels: tuple[int, int]) -> str:
    """The new track: a copy of the file's first guitar track in standard tuning, or the template."""
    template = None
    for m in re.finditer(r'<Track id="\d+">', text):
        candidate = text[m.start() : element_end(text, m.start())]
        if "<Pitches>40 45 50 55 59 64</Pitches>" in candidate and re.search(
            r"<Type>\w*[Gg]uitar\w*</Type>", candidate
        ):
            template = candidate
            break
    t = template or TEMPLATE.format(id=track_id)
    t = re.sub(r'<Track id="\d+">', f'<Track id="{track_id}">', t, count=1)
    t = re.sub(
        r"<Name>(<!\[CDATA\[.*?\]\]>|[^<]*)</Name>", lambda m: f"<Name>{cdata(name)}</Name>", t, count=1
    )
    t = re.sub(
        r"<ShortName>(<!\[CDATA\[.*?\]\]>|[^<]*)</ShortName>",
        lambda m: f"<ShortName>{cdata(name[:4] + '.')}</ShortName>",
        t,
        count=1,
    )
    t = re.sub(r"<Color>[^<]*</Color>", "<Color>30 110 200</Color>", t, count=1)
    t = re.sub(r"<PrimaryChannel>\d+</PrimaryChannel>", f"<PrimaryChannel>{channels[0]}</PrimaryChannel>", t)
    t = re.sub(
        r"<SecondaryChannel>\d+</SecondaryChannel>", f"<SecondaryChannel>{channels[1]}</SecondaryChannel>", t
    )
    t = re.sub(r"<PlaybackState>\w+</PlaybackState>", "<PlaybackState>Default</PlaybackState>", t)
    t = re.sub(
        r"(<Property name=\"Tuning\">.*?<Instrument>)\w+(</Instrument>)",
        r"\1Guitar\2",
        t,
        count=1,
        flags=re.S,
    )
    t = re.sub(
        r'<Lyrics dispatched="true">.*?</Lyrics>', '<Lyrics dispatched="true"/>', t, count=1, flags=re.S
    )
    for prop in ("DiagramCollection", "DiagramWorkingSet"):
        m = re.search(rf'<Property name="{prop}">', t)
        if m is None:
            k = t.index("</Properties>", t.index("<Staff>"))
            t = t[:k] + f'<Property name="{prop}">{items}</Property>' + t[k:]
        else:
            t = (
                t[: m.start()]
                + f'<Property name="{prop}">{items}</Property>'
                + t[element_end(t, m.start()) :]
            )
    return t


def transpose_of(track: str) -> int:
    m = re.search(
        r"<Transpose><Chromatic>(-?\d+)</Chromatic><Octave>(-?\d+)</Octave></Transpose>",
        re.sub(r">\s+<", "><", track),
    )
    return int(m.group(1)) + 12 * int(m.group(2)) if m else 0


def read_parts(data: bytes, tracks: int) -> tuple[list, bytes] | None:
    """PartConfiguration: the views of the score and of each track, and what follows them."""
    try:
        count = struct.unpack(">i", data[:4])[0]
        pos, views = 4, []
        for _ in range(count):
            multirest = data[pos]
            n = struct.unpack(">i", data[pos + 1 : pos + 5])[0]
            views.append([multirest, list(data[pos + 5 : pos + 5 + n])])
            pos += 5 + n
    except (struct.error, IndexError):
        return None
    if count != tracks + 1 or len(views[0][1]) != tracks:
        return None
    return views, data[pos:]


def write_parts(views: list, tail: bytes) -> bytes:
    out = struct.pack(">i", len(views))
    for multirest, flags in views:
        out += bytes([multirest]) + struct.pack(">i", len(flags)) + bytes(flags)
    return out + tail


def remove_track(score: Score, files: dict[str, bytes], name: str) -> str | None:
    """Take out a last track with this name, and what only it uses. Returns the new score text."""
    text = score.gpif
    if not score.tracks or score.tracks[-1].name != name:
        return None
    index = len(score.tracks) - 1
    root = ET.fromstring(text.encode("utf-8"))
    masterbars = root.find("MasterBars")
    bar_lists = [[int(x) for x in mb.findtext("Bars").split()] for mb in masterbars]
    voices = {int(v.get("id")): _ids(v.findtext("Beats")) for v in root.find("Voices")}
    bar_voices = {int(b.get("id")): _ids(b.findtext("Voices")) for b in root.find("Bars")}
    beat_notes = {int(b.get("id")): _ids(b.findtext("Notes")) for b in root.find("Beats")}

    def used(bars):
        v = {x for b in bars for x in bar_voices.get(b, [])}
        beats = {x for y in v for x in voices.get(y, [])}
        return set(bars), v, beats, {x for y in beats for x in beat_notes.get(y, [])}

    keep = used({b for row in bar_lists for b in row[:index]})
    gone = used({row[index] for row in bar_lists if len(row) > index})
    removals = []
    for (section_name, child), kept, dropped in zip(
        [("Bars", "Bar"), ("Voices", "Voice"), ("Beats", "Beat"), ("Notes", "Note")], keep, gone, strict=True
    ):
        found = spans(text, section_name, child) if dropped - kept else {}
        removals += [found[i] for i in dropped - kept if i in found]
    tracks_start = section(text, "Tracks", "Track")[0]
    last = [m.start() for m in re.finditer(r'<Track id="\d+">', text) if m.start() >= tracks_start][-1]
    removals.append((last, element_end(text, last)))
    for a, z in sorted(removals, reverse=True):
        text = text[:a] + text[z:]
    text = re.sub(
        r"(<MasterTrack>\s*<Tracks>)([^<]*)(</Tracks>)",
        lambda mm: mm.group(1) + " ".join(mm.group(2).split()[:index]) + mm.group(3),
        text,
        count=1,
    )
    a, z = text.index("<MasterBars>"), text.index("</MasterBars>")
    middle = re.sub(
        r"(<MasterBar>.*?<Bars>)([^<]*)(</Bars>)",
        lambda mm: mm.group(1) + " ".join(mm.group(2).split()[:index]) + mm.group(3),
        text[a:z],
        flags=re.S,
    )
    text = text[:a] + middle + text[z:]
    parts = read_parts(files.get("Content/PartConfiguration", b""), index + 1)
    if parts:
        views, tail = parts
        views[0][1].pop()
        views.pop()
        files["Content/PartConfiguration"] = write_parts(views, tail)
    layout = files.get("Content/LayoutConfiguration")
    if layout and len(layout) >= 6 + 2 * (index + 1):
        n = index + 1
        files["Content/LayoutConfiguration"] = (
            layout[: 6 + n - 1] + layout[6 + n : 6 + 2 * n - 1] + layout[6 + 2 * n :]
        )
    return text


def write_track(score: Score, analysis: Analysis, found: dict[Chord, Shape], name: str) -> dict[str, bytes]:
    """The files of the .gp with the harmony track added after the others."""
    files = {info.filename: data for info, data in score.entries}
    text = remove_track(score, files, name) or score.gpif
    names = analysis.names
    track_id = len(re.search(r"<MasterTrack>\s*<Tracks>([^<]*)</Tracks>", text).group(1).split())

    def next_id(tag):
        return max((int(x) for x in re.findall(rf'<{tag} id="(\d+)"', text)), default=-1) + 1

    note_id, beat_id, voice_id, bar_id, rhythm_id = (
        next_id(t) for t in ("Note", "Beat", "Voice", "Bar", "Rhythm")
    )
    used_channels = {int(x) for x in re.findall(r"<(?:Primary|Secondary)Channel>(\d+)<", text)}
    free = [c for c in range(16) if c != 9 and c not in used_channels] or [0, 0]
    channels = (free[0], free[1] if len(free) > 1 else free[0])

    rhythms: dict[tuple[str, int], int] = {}
    for m in re.finditer(r'<Rhythm id="(\d+)">(.*?)</Rhythm>', text, re.S):
        body = m.group(2)
        if "Tuplet" in body:
            continue
        value = re.search(r"<NoteValue>(\w+)</NoteValue>", body)
        dots = re.search(r'<AugmentationDot count="(\d+)"', body)
        if value:
            rhythms.setdefault((value.group(1), int(dots.group(1)) if dots else 0), int(m.group(1)))
    new_rhythms = []

    def rhythm(value, dots):
        nonlocal rhythm_id
        if (value, dots) not in rhythms:
            dot = f'<AugmentationDot count="{dots}"/>' if dots else ""
            new_rhythms.append(f'<Rhythm id="{rhythm_id}"><NoteValue>{value}</NoteValue>{dot}</Rhythm>')
            rhythms[(value, dots)] = rhythm_id
            rhythm_id += 1
        return rhythms[(value, dots)]

    order = []
    for seg in analysis.segments:
        if seg.chord is not None and seg.chord not in order:
            order.append(seg.chord)
    item = {chord: i for i, chord in enumerate(order)}
    labels = {chord: analysis.label(found[chord].chord, chord) for chord in order}
    items = (
        "<Items>"
        + "".join(diagram(item[c], labels[c], found[c], analysis.spelling(c)) for c in order)
        + "</Items>"
    )
    track = track_xml(text, track_id, name, items, channels)
    shift = transpose_of(track)

    bars_xml, voices_xml, beats_xml, notes_xml, new_bars = [], [], [], [], []
    by_bar: dict[int, list[Segment]] = {}
    for seg in analysis.segments:
        by_bar.setdefault(seg.bar, []).append(seg)
    for b in range(len(analysis.bars)):
        beat_ids = []
        for seg in by_bar.get(b, []):
            pieces = split_length(seg.length)
            for k, (value, dots, _) in enumerate(pieces):
                lines = [f'<Beat id="{beat_id}">', "<Dynamic>MF</Dynamic>"]
                if seg.chord is not None and k == 0:
                    lines.append(f"<Chord>{item[seg.chord]}</Chord>")
                lines.append(f'<Rhythm ref="{rhythm(value, dots)}"/>')
                if seg.note and k == 0:
                    lines.append(f"<FreeText>{cdata(seg.note)}</FreeText>")
                lines += [
                    "<TransposedPitchStemOrientation>Undefined</TransposedPitchStemOrientation>",
                    "<ConcertPitchStemOrientation>Undefined</ConcertPitchStemOrientation>",
                ]
                if seg.chord is not None:
                    ids = []
                    shape = found[seg.chord]
                    for string, fret in enumerate(shape.frets):
                        if fret is None:
                            continue
                        midi = TUNING[string] + fret
                        tie = ""
                        if len(pieces) > 1:
                            tie = (
                                f'<Tie origin="{"true" if k < len(pieces) - 1 else "false"}" '
                                f'destination="{"true" if k > 0 else "false"}"/>'
                            )
                        written = midi - shift
                        notes_xml.append(
                            f'<Note id="{note_id}">{tie}<InstrumentArticulation>0</InstrumentArticulation><Properties>'
                            f'<Property name="ConcertPitch">{pitch_xml(midi, names, midi // 12)}</Property>'
                            f'<Property name="Fret"><Fret>{fret}</Fret></Property>'
                            f'<Property name="Midi"><Number>{midi}</Number></Property>'
                            f'<Property name="String"><String>{string}</String></Property>'
                            f'<Property name="TransposedPitch">{pitch_xml(written, names, written // 12)}</Property>'
                            "</Properties></Note>"
                        )
                        ids.append(note_id)
                        note_id += 1
                    lines.append(f"<Notes>{' '.join(map(str, ids))}</Notes>")
                lines += [PICKUP, "</Beat>"]
                beats_xml.append("".join(lines))
                beat_ids.append(beat_id)
                beat_id += 1
        if not beat_ids:  # a bar the analysis did not reach: a whole rest
            for value, dots, _ in split_length(analysis.bars[b].length):
                beats_xml.append(
                    f'<Beat id="{beat_id}"><Dynamic>MF</Dynamic><Rhythm ref="{rhythm(value, dots)}"/>'
                    f"{PICKUP}</Beat>"
                )
                beat_ids.append(beat_id)
                beat_id += 1
        voices_xml.append(f'<Voice id="{voice_id}"><Beats>{" ".join(map(str, beat_ids))}</Beats></Voice>')
        bars_xml.append(f'<Bar id="{bar_id}"><Clef>G2</Clef><Voices>{voice_id} -1 -1 -1</Voices></Bar>')
        new_bars.append(bar_id)
        voice_id += 1
        bar_id += 1

    text = re.sub(
        r"(<MasterTrack>\s*<Tracks>)([^<]*)(</Tracks>)",
        lambda m: f"{m.group(1)}{' '.join([*m.group(2).split(), str(track_id)])}{m.group(3)}",
        text,
        count=1,
    )
    a, z = text.index("<MasterBars>"), text.index("</MasterBars>")
    ids = iter(new_bars)
    middle, count = re.subn(
        r"(<MasterBar>.*?<Bars>)([^<]*)(</Bars>)",
        lambda m: f"{m.group(1)}{' '.join([*m.group(2).split(), str(next(ids))])}{m.group(3)}",
        text[a:z],
        flags=re.S,
    )
    if count != len(analysis.bars):
        raise GuitarProError("The bars of the score could not be matched.")
    text = text[:a] + middle + text[z:]
    for list_name, child, payload in [
        ("Tracks", "Track", track),
        ("Bars", "Bar", "".join(bars_xml)),
        ("Voices", "Voice", "".join(voices_xml)),
        ("Beats", "Beat", "".join(beats_xml)),
        ("Notes", "Note", "".join(notes_xml)),
        ("Rhythms", "Rhythm", "".join(new_rhythms)),
    ]:
        _, end = section(text, list_name, child)
        text = text[:end] + payload + text[end:]
    try:
        ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as e:
        raise GuitarProError(f"The new score would be damaged ({e}).") from None
    files["Content/score.gpif"] = text.encode("utf-8")

    tracks = track_id  # tracks before this one
    parts = read_parts(files.get("Content/PartConfiguration", b""), tracks)
    if parts:
        views, tail = parts
        views[0][1].append(0x03)  # standard notation and tab
        views.append([0, [0x03]])
        files["Content/PartConfiguration"] = write_parts(views, tail)
    layout = files.get("Content/LayoutConfiguration")
    if layout and len(layout) >= 6 + 2 * tracks:
        head, multi, single, rest = (
            layout[:6],
            layout[6 : 6 + tracks],
            layout[6 + tracks : 6 + 2 * tracks],
            layout[6 + 2 * tracks :],
        )
        files["Content/LayoutConfiguration"] = head + multi + b"\xff" + single + b"\xff" + rest
    return files


def save(score: Score, files: dict[str, bytes], out: Path) -> None:
    """Write the zip with the same entries in the same order, through a temporary file."""
    out = Path(out)
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=".harmony-", suffix=".gp")
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w") as z:
            for info, _ in score.entries:
                entry = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                entry.compress_type = info.compress_type
                entry.external_attr = info.external_attr
                z.writestr(entry, files[info.filename])
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# --------------------------------------------------------------------------------------------------
# The chart as text, and the whole job
# --------------------------------------------------------------------------------------------------


def chart(analysis: Analysis, found: dict[Chord, Shape], voicing: str) -> str:
    lines = [f"Key: {analysis.key.text()} (fit {analysis.key.fit:.2f})   Shapes: {voicing}", ""]
    by_bar: dict[int, list[Segment]] = {}
    for seg in analysis.segments:
        by_bar.setdefault(seg.bar, []).append(seg)
    for b, bar in enumerate(analysis.bars):
        if bar.section:
            lines.append(f"[{bar.section}]")
        cells = []
        for seg in by_bar.get(b, []):
            label = analysis.label(found[seg.chord].chord, seg.chord) if seg.chord else "N.C."
            beats = seg.length / beat_of(bar)[0]
            cells.append(label + (f" ({beats})" if len(by_bar[b]) > 1 else ""))
        notes = "  " + "; ".join(s.note for s in by_bar.get(b, []) if s.note and s.note != "N.C.")
        lines.append(f"{bar.number:4d} | {'  '.join(cells)}{notes.rstrip()}")
    lines += ["", "Shapes:"]
    for chord, shape in found.items():
        frets = "".join("x" if f is None else str(f) if f < 10 else f"({f})" for f in shape.frets)
        lines.append(f"  {analysis.label(shape.chord, chord):10s} {frets}")
    return "\n".join(lines) + "\n"


def stems_of(song: Path) -> tuple[dict[str, Path], Path]:
    """The stems and the beat grid of a music-maker song folder."""
    folder = Path(song) / "stages" / "separate"
    grid = Path(song) / "stages" / "grid" / "grid.json"
    stems = {p.stem: p for p in folder.glob("*.wav")} if folder.exists() else {}
    return stems, grid


def add_harmony(
    src: Path | str,
    dst: Path | str,
    voicing: str = "jazz",
    stems: dict[str, Path] | None = None,
    grid: Path | str | None = None,
    name: str = "Harmony",
    rules: Rules = RULES,
    audio: dict | None = None,
    report=lambda message: None,
) -> tuple[Analysis, str]:
    """Add the harmony track to ``src`` and write ``dst``. Returns the analysis and the chart as text.

    ``audio`` is evidence already computed with ``audio_evidence`` for the same bars, so that it is
    not computed again.
    """
    if voicing not in ("jazz", "standard"):
        raise GuitarProError(f"Unknown voicing {voicing!r}: jazz or standard.")
    score = read_gp(src)
    skip = {t.index for t in score.tracks if t.name == name}
    slots = make_slots(score.bars)
    if audio is None and stems and grid and Path(grid).exists():
        data = json.loads(Path(grid).read_text(encoding="utf-8"))
        beats, per_bar = np.asarray(data["beats"], dtype=float), int(data["beats_per_bar"])
        if (len(beats) - 1) // per_bar == len(score.bars):
            audio = audio_evidence(stems, slot_times(slots, beats, per_bar, score.bars), report)
        else:
            report(
                f"the grid has {(len(beats) - 1) // per_bar} bars and the file {len(score.bars)}: notes only"
            )
    analysis = analyse(score, audio, rules, skip)
    found = shapes(analysis, voicing)
    files = write_track(score, analysis, found, name)
    save(score, files, Path(dst))
    return analysis, chart(analysis, found, voicing)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("file", type=Path, help="a Guitar Pro 7 or 8 file (.gp)")
    parser.add_argument("-o", "--output", type=Path, help='where to write; default "FILE (harmony).gp"')
    parser.add_argument("--replace", action="store_true", help="write over the file itself")
    parser.add_argument(
        "--voicing",
        choices=("jazz", "standard"),
        default="jazz",
        help="jazz grips (default) or open and barre chords",
    )
    parser.add_argument("--song", type=Path, help="a music-maker song folder, for its stems and bars")
    parser.add_argument(
        "--stems", type=Path, help="a folder of stems: guitar.wav, bass.wav, piano.wav, other.wav"
    )
    parser.add_argument(
        "--grid", type=Path, help="grid.json with the beat times, one bar per bar of the file"
    )
    parser.add_argument("--name", default="Harmony", help="name of the track")
    parser.add_argument("--chart", type=Path, help="also write the chart to this text file")
    parser.add_argument("--quiet", action="store_true", help="do not print the chart")
    args = parser.parse_args(argv)

    if args.replace and args.output:
        parser.error("--replace and --output exclude each other")
    out = args.file if args.replace else args.output or args.file.with_name(f"{args.file.stem} (harmony).gp")
    stems, grid = ({}, None)
    if args.song:
        stems, grid = stems_of(args.song)
    if args.stems:
        stems = {p.stem: p for p in args.stems.glob("*.wav")}
    grid = args.grid or grid
    try:
        _, text = add_harmony(
            args.file,
            out,
            args.voicing,
            stems or None,
            grid,
            args.name,
            report=lambda m: print(m, file=sys.stderr) if not args.quiet else None,
        )
    except GuitarProError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if args.chart:
        args.chart.write_text(text, encoding="utf-8")
    if not args.quiet:
        print(text)
    print(f"Written: {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
