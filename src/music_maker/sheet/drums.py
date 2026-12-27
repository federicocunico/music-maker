"""What the heads of a drum staff stand for in Guitar Pro."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from .heads import Head
from .page import Page, Symbol
from .words import words_of

Sounds = Mapping[tuple[int, str], tuple[int, int]]

# Place on the staff, one for each line and space from the last line up, and shape of the head: the number
# of the sound in Guitar Pro, and the MIDI number that it is heard with. Where several sounds are drawn
# the same, the commonest is here: a snare is also an electric snare (40), a hand clap (39) or a metronome
# (34), and a low floor tom (45) a very low one (41).
SOUNDS = {
    (5, "round"): (38, 38),  # snare
    (5, "x"): (37, 37),  # side stick
    (5, "diamond"): (91, 38),  # rim shot
    (5, "slash"): (31, 40),  # sticks
    (5, "triangle"): (54, 54),  # tambourine
    (9, "x"): (42, 42),  # closed hi-hat
    (9, "circle slash"): (92, 46),  # half open hi-hat
    (9, "circle x"): (46, 46),  # open hi-hat
    (-1, "x"): (44, 44),  # hi-hat with the foot
    (0, "round"): (35, 35),  # acoustic kick
    (1, "round"): (36, 36),  # kick
    (7, "round"): (50, 50),  # toms from the highest
    (6, "round"): (48, 48),
    (4, "round"): (47, 47),
    (3, "round"): (45, 45),
    (2, "round"): (43, 43),
    (8, "x"): (51, 51),  # ride
    (8, "diamond"): (53, 53),  # bell of the ride
    (6, "x"): (126, 59),  # second ride
    (6, "diamond"): (127, 59),
    (10, "x"): (55, 55),  # splash
    (11, "heavy x hat"): (52, 52),  # china
    (10, "heavy x"): (49, 49),  # crash, high
    (9, "heavy x"): (57, 57),  # crash, medium
    (11, "x"): (30, 49),  # reverse cymbal
    (7, "triangle"): (99, 56),  # cowbells
    (7, "x"): (100, 56),
    (8, "triangle"): (56, 56),
    (9, "triangle"): (102, 56),
    (6, "triangle"): (111, 54),  # tambourine
    (15, "x"): (113, 54),
    (17, "triangle"): (77, 77),  # woodblocks
    (18, "triangle"): (76, 76),
    (12, "round"): (60, 60),  # bongos
    (13, "round"): (104, 60),
    (14, "x"): (105, 60),
    (15, "round"): (61, 61),
    (16, "round"): (106, 61),
    (24, "x"): (107, 61),
    (-2, "round"): (66, 66),  # timbales
    (-1, "round"): (65, 65),
    (-4, "round"): (68, 68),  # agogos
    (-3, "round"): (67, 67),
    (-9, "round"): (64, 64),  # congas
    (-8, "x"): (108, 64),
    (-7, "round"): (109, 64),
    (-6, "round"): (63, 63),
    (-5, "x"): (110, 63),
    (-11, "round"): (62, 62),
    (19, "round"): (72, 72),  # whistles
    (25, "round"): (71, 71),
    (-30, "round"): (73, 73),  # guiro
    (-29, "round"): (74, 74),
    (-28, "round"): (86, 86),  # surdo
    (-27, "x"): (87, 87),
    (-22, "round"): (79, 79),  # cuica
    (-21, "x"): (78, 78),
    (-20, "round"): (58, 58),  # vibraslap
    (-19, "round"): (81, 81),  # triangle
    (-18, "x"): (80, 80),
    (-17, "round"): (114, 43),  # concert bass drum
    (-10, "round"): (115, 49),  # clash cymbals
    (-16, "x"): (116, 49),
    (-15, "round"): (69, 69),  # cabasa
    (-14, "round"): (117, 69),
    (-13, "round"): (85, 85),  # castanets
    (-12, "round"): (75, 75),  # claves
    (20, "round"): (70, 70),  # maracas
    (21, "round"): (118, 70),
    (22, "round"): (119, 70),
    (23, "round"): (120, 70),
    (31, "round"): (82, 82),  # shaker
    (32, "round"): (122, 82),
    (26, "round"): (84, 53),  # bell tree
    (27, "round"): (123, 53),
    (28, "round"): (83, 53),  # small bell
}
# Guitar Pro and alphaTab have heads of their own for a crash, a china cymbal and a half open hi-hat. All
# others draw every cymbal with one cross, and then the first ledger line over the staff is that of the crash.
# The letter of every semitone from C on, and that of the last line of a staff by its clef, from C0.
LETTERS = (0, 0, 1, 1, 2, 3, 3, 4, 4, 5, 5, 6)
FIRST_LINE = {"G2": 30, "F4": 18, "C3": 24, "C4": 22}
CROSSES = ("noteheadX", "noteheadHeavyX", "noteheadCircleX")
# From how many heads on, and from which part of them, crosses at the top of a staff make it one of drums.
FEWEST, MANY = 8, 0.3
OWN_NAME = "alphatab"  # as it writes at the end of every sheet
OWN_HEADS = ("noteheadHeavyX", "noteheadHeavyXHat", "noteheadCircleSlash")
USUAL: Sounds = {**SOUNDS, (10, "x"): (49, 49), (11, "x"): (57, 57)}
# Over that line each program has another cymbal.
UNSURE = (57,)


def sounds_of(pages: Iterable[Page]) -> Sounds:
    """What the heads of a sheet stand for."""
    for page in pages:
        if any(q.name in OWN_HEADS for q in page.symbols):
            return SOUNDS
        if any(OWN_NAME in word.text.lower() for word in words_of(page)):
            return SOUNDS
    return USUAL


def drum_of(note: dict, clef: str | None, octave: int) -> dict:
    """A note that was read from a staff of notes, as the drum that its place stands for. ``octave``: by how
    many the clef moves it."""
    pitch = note["pitch"] - 12 * octave
    place = 7 * (pitch // 12 - 1) + LETTERS[pitch % 12] - FIRST_LINE.get(clef, FIRST_LINE["G2"])
    shape = "x" if note.get("dead") else "round"
    sound = USUAL.get((place, shape))
    found = {"drum": sound[0], "percussion": sound[1]} if sound else {"place": place, "shape": shape}
    return {k: v for k, v in note.items() if k not in ("pitch", "dead", "bent_from")} | found


def looks_like_drums(rows: Iterable[tuple[Iterable[Symbol], float, float]]) -> bool:
    """Has a staff so many crosses at its top as only cymbals have? A dead note of a guitar is anywhere on it.
    ``rows``: the signs of the page, and the first and last line of the staff."""
    heads = high = 0
    for signs, top, bottom in rows:
        space = (bottom - top) / 4
        for q in signs:
            if q.name.startswith("notehead") and top - 3 * space < (q.y0 + q.y1) / 2 < bottom + 2 * space:
                heads += 1
                high += q.name.startswith(CROSSES) and (q.y0 + q.y1) / 2 < top + 0.3 * space
    return heads >= FEWEST and high > MANY * heads


def sound_of(head: Head, sounds: Sounds = SOUNDS) -> tuple[int, int] | None:
    """Guitar Pro's number and the MIDI number of a head, or None when it stands for no known drum."""
    return sounds.get((head.place, head.shape))
