"""Short pieces of invented music, each written as a score and as the Guitar Pro file made from it.

    uv run python tests/sheets/pieces.py [NAME...]

They are exercises made up to show one thing each, which is in their name. Nothing comes from a song.
"""

from __future__ import annotations

import sys
from pathlib import Path

from notation import BASS, DROP_D, FIVE, GUITAR, SEVEN, score_of, track

from music_maker.stages import export
from music_maker.storage import write_json

HERE = Path(__file__).parent
G_CHORD, E_MINOR = "3/6+2/5+0/4+0/3+0/2+3/1", "0/6+2/5+2/4+0/3+0/2+0/1"


def guitar(bars: str, strings=GUITAR, name: str = "Guitar", **more) -> dict:
    return track("guitar", name, 27, bars, strings, **more)


def bass(bars: str, strings=BASS, **more) -> dict:
    return track("bass", "Bass", 33, bars, strings, **more)


def piano(bars: str, lower: dict, **more) -> dict:
    return track("piano", "Piano", 0, bars, lower=lower, **more)


def drums(bars: str, **more) -> dict:
    return track("drums", "Drums", 0, bars, **more)


def guitar_scales() -> dict:
    music = """
        4:3/6 5/6 2/5 3/5 | 5/5 2/4 4/4 5/4 | 8:2/3 4/3 5/3 3/2 5/2 2/1 3/1 5/1 | 2:3/1 4:r 3/1
        | 8:5/1 3/1 2/1 5/2 3/2 5/3 4/3 2/3 | 4.:5/4 8:4/4 4.:2/4 8:5/5
        | 8.:3/5 16:2/5 8.:5/6 16:3/6 4:2/6 r | 1:3/6
        | 16:3/6 5/6 2/5 3/5 5/5 2/4 4/4 5/4 2/3 4/3 5/3 3/2 5/2 2/1 3/1 5/1 | 2.:3/1 4:r
        | 8:r 3/1 r 2/1 r 5/2 r 3/2 | 4:3/6+2/5+0/4 8:r 3/6+2/5+0/4 2:3/6+2/5+0/4+0/3+3/2+3/1
        | 16:0/3 0/3 8:2/3 0/2 16:1/2 3/2 8:0/1 3/1 4:r | 2:12/1 15/1 | 4:10/2 12/2 8:12/1 14/1 15/1 r
        | 1:3/6+2/5+0/4+0/3+3/2+3/1"""
    return score_of("Scales", [guitar(music)], {0: (4, 4)}, {0: 96}, keys={0: 1})


def guitar_short_notes() -> dict:
    music = """
        32:5/3 7/3 5/3 7/3 5/3 7/3 5/3 7/3 16:5/2 6/2 8/2 6/2 8:5/2 16:r 5/2 4:8/1
        | 64:5/1 7/1 8/1 7/1 5/1 7/1 8/1 7/1 5/1 7/1 8/1 7/1 5/1 7/1 8/1 7/1 4:5/1 16.:7/2 32:5/2 16.:8/2 32:7/2 4:r
        | 4..:7/3 16:5/3 8..:7/3 32:5/3 4:7/4
        | 32:r 5/4 7/4 r 5/3 7/3 r 5/2 8:8/2 32:5/1 7/1 8/1 7/1 2:5/1
        | 8.:5/1 32:8/1 5/1 4:8/2 64:5/2 6/2 8/2 6/2 5/2 6/2 8/2 6/2 8:5/2 4:r
        | 16:5/4 32:7/4 5/4 16:7/4 5/3 32:7/3 5/3 16:7/3 32:5/2 7/2 16:8/2 8:r 64:r 5/1 r 8/1 16:5/1 4:r
        | 1:5/5+7/4+7/3"""
    return score_of("Short notes", [guitar(music)], {0: (4, 4)}, {0: 60})


def guitar_triplets() -> dict:
    music = """
        8t3:5/3 7/3 5/2 8/2 5/2 7/3 5/3 7/3 5/2 4:8/2 | 4t3:5/4 7/4 5/3 7/3 5/2 8/2
        | 16t3:5/1 7/1 8/1 7/1 5/1 7/1 8:8/2 16t3:5/2 6/2 8/2 4:5/1 r
        | 4t3:5/3 8t3:7/3 4t3:5/2 8t3:7/2 r 5/1 8/1 5/1 r 8/1 | 8t3:r r 7/4 r r 5/4 2:7/5 | 2t3:5/5 7/5 5/4
        | 4t3:0/6 8t3:0/6 4t3:3/6 8t3:0/6 4t3:0/5 8t3:0/5 4t3:2/5 8t3:0/5
        | 8t3:12/1 15/1 12/1 4:~12/1 8t3:12/2 15/2 12/2 4:12/3
        | 8t3:3/5+2/4 3/5+2/4 3/5+2/4 5/5+4/4 r 5/5+4/4 8:7/5+6/4 5/5+4/4 4:3/5+2/4 | 1:0/6+2/5+2/4"""
    return score_of("Triplets", [guitar(music)], {0: (4, 4)}, {0: 108})


def guitar_tuplets() -> dict:
    music = """
        16t5:5/3 7/3 5/2 7/2 8/2 5/1 7/1 8/1 7/1 5/1 2:8/2
        | 16t6:5/3 7/3 5/2 8/2 5/2 7/3 4:r 8t5:5/4 7/4 5/3 7/3 5/2
        | 16t7:5/4 7/4 5/3 7/3 5/2 7/2 8/2 8t7:5/1 7/1 8/1 7/1 5/1 8/2 7/2 4:8/1
        | 32t9:5/1 7/1 8/1 7/1 5/1 8/2 7/2 5/2 7/3 16t9:5/3 7/3 5/2 7/2 8/2 5/1 7/1 8/1 10/1 4:5/3
        | 16t5:r 5/3 7/3 5/2 8/2 8t5:5/4 16t5:7/4 5/3 7/3 16t6:5/1 8/1 5/1 8/2 5/2 8/2 4:7/3
        | 4t5:0/6 2/6 3/6 0/5 2/5 | 1:3/5"""
    return score_of("Five, six, seven, nine", [guitar(music)], {0: (4, 4)}, {0: 72})


def guitar_riff_drop_d() -> dict:
    music = """
        8:0/6[palm] 0/6[palm] 5/6+5/5+5/4 0/6[palm] 0/6[palm] 3/6+3/5+3/4 0/6[palm] 0/6[palm]
        | 0/6[palm] 0/6[palm] 7/6+7/5+7/4 0/6[palm] 4:8/6+8/5+8/4 7/6+7/5+7/4
        | 8:0/6[palm] 0/6[palm] 5/6+5/5+5/4 0/6[palm] 0/6[palm] 3/6+3/5+3/4 0/6[palm] 0/6[palm]
        | 5/6+5/5+5/4 3/6+3/5+3/4 4:0/6+0/5+0/4
        | 16:0/6[palm] 0/6[palm] 8:0/6[palm] 16:x/6+x/5 x/6+x/5 8:3/6+3/5 r 5/6+5/5 4:0/6+0/5 | %
        | 8:0/6[palm] 0/6[palm] 3/6+3/5 0/6[palm] 0/6[palm] 5/6+5/5 3/6+3/5
        | 0/6[palm] 0/6[palm] 3/6+3/5 0/6[palm] 4.:6/6+6/5
        | 8:0/6[palm] 0/6[palm] 3/6+3/5 0/6[palm] 0/6[palm] 5/6+5/5 3/6+3/5
        | 4:5/6+5/5 3/6+3/5 4.:0/6+0/5+0/4 | 2:0/6+0/5+0/4 3/6+3/5+3/4 | 1:0/6+0/5+0/4"""
    times = {0: (4, 4), 3: (2, 4), 4: (4, 4), 6: (7, 8), 10: (4, 4)}
    marks = {
        0: {"section": "Start"},
        3: {"double": True},
        4: {"section": "Heavy part"},
        9: {"double": True},
        10: {"section": "End"},
    }
    return score_of("Low string", [guitar(music, DROP_D)], times, {0: 132, 10: 116}, marks)


def guitar_signs() -> dict:
    music = """
        4:5/3[ghost] 7/3[staccato] 5/2[accent=1] 8/2[accent=2]
        | 8:0/6[palm] 0/6[palm] 2/5[palm] 2/5 2:2/4[vibrato=1]
        | 2:7/3[vibrato=2] 8:0/4[ring] 2/3[ring] 3/2[ring] 2/1[ring]
        | 5/3[legato] 7/3 7/3[legato] 5/3 16:5/2[legato] 7/2[legato] 8/2[legato] 7/2 4:5/2
        | 5/3[slide=next] 7/3 5/2[slide=legato] 8/2
        | 7/3[slide=out_down] 7/3[slide=out_up] 9/2[slide_in=below] 9/2[slide_in=above]
        | 7/3[bend=0:0;30:4] 8/2[bend=0:0;30:2] 2:7/3[bend=0:0;20:4;40:0]
        | 4:7/3[bend=0:4;60:4] 8/2[bend=0:4;40:0] 2:8/2[bend=0:0;30:6]
        | 4:12/1[harmonic=natural] 7/2[harmonic=natural] 5/3[harmonic=natural]
            3/3[harmonic=natural,harmonic_at=3.2]
        | 5/3[harmonic=artificial] 7/3[harmonic=pinch] 5/2[harmonic=tap] 5/2[harmonic=semi]
        | 2:5/4[harmonic=feedback] 8:12/2[tap,legato] 5/2[legato] 8/2 5/2
        | 4:x/5 x/4+x/3 x/5 ~x/5 | 7/3[bend=0:0;60:4] ~7/3[bend=0:4;60:0] 2:5/3 | 1:5/5+7/4+7/3[ring]"""
    return score_of("Signs of the notes", [guitar(music)], {0: (4, 4)}, {0: 90})


def guitar_beat_signs() -> dict:
    music = f"""
        8:5/3{{stroke=down}} 5/3{{stroke=up}} 7/3{{stroke=down}} 7/3{{stroke=up}}
            5/2{{stroke=down}} 5/2{{stroke=up}} 8/2{{stroke=down}} r
        | 4:{G_CHORD}{{brush=down}} 8:{G_CHORD}{{brush=down}} {G_CHORD}{{brush=up}} 2:{E_MINOR}{{brush=down}}
        | 4:5/1{{tremolo=8}} 7/1{{tremolo=16}} 2:8/1{{tremolo=32}}
        | 4:7/3{{fade=in}} 7/3{{fade=out}} 2:5/2{{fade=swell}}
        | 7/3{{bar=0:0;30:-4}} 7/3{{bar=0:0;30:-4;60:0}} | 5/2{{bar=0:-2;60:-2}} 12/1{{bar=0:0;20:4;40:0}}
        | 1:{G_CHORD}{{brush=up}}"""
    return score_of("Signs of the hand", [guitar(music)], {0: (4, 4)}, {0: 100}, keys={0: 1})


def guitar_grace_notes() -> dict:
    music = """
        8g:5/3[legato] 4:7/3 8g:7/3[slide=next] 4:9/3 8g:8/2 4:5/2 4:5/1
        | 16g:5/2[legato] 7/2[legato] 4:8/2 2:5/1 4:r | 32g:5/1 7/1 8/1 2:7/1 8g:4/4+4/3 4:5/4+5/3 r
        | 2:5/3 4:7/3 8:5/3 7/3 | 8g:7/3[legato] 1:9/3"""
    return score_of("Grace notes", [guitar(music)], {0: (4, 4)}, {0: 80})


def guitar_two_voices() -> dict:
    melody = """
        4:2/1 3/1 5/1 2/1 | 2:3/2 8:2/3 3/2 5/2 3/2 | 4:r 2/1 8:3/1 2/1 3/2 r | 2.:2/1+3/2 4:r
        | 8:2/3 3/2 2/1 3/2 2/3 3/2 2/1 3/2 | 8.:2/1 16:3/1 4:2/1 2:3/2 | 4:3/2 2/2 3/2 5/2
        | 1:2/1+3/2+2/3 | R | 1:2/1+3/2"""
    low = """
        2:0/4 0/5 | 4:0/4 r 0/5 r | 2.:0/6 4:2/6 | 4:0/5 2/5 4/5 0/4 | 1:0/4 | 2:2/6 4:3/6 r
        | 8:0/5 r 0/5 r 4:0/5 2/5 | | 4:0/4 2/4 4/4 0/3 | 1:0/4"""
    return score_of("Two voices", [guitar(melody, voices=[low])], {0: (4, 4)}, {0: 84}, keys={0: 2})


def guitar_seven_strings() -> dict:
    music = """
        8:0/7[palm] 0/7[palm] 3/7+3/6 0/7[palm] 0/7[palm] 5/7+5/6 0/7[palm] 6/7+6/6
        | 16:0/7[palm] 0/7[palm] 0/7[palm] 0/7[palm] 8:7/7+7/6 5/7+5/6 4:3/7+3/6 0/7+0/6
        | 8:12/1 11/1 12/1 15/1 12/2 11/2 12/2 15/2
        | 16:2/6 3/6 2/6 0/6 5/7 3/7 0/7 r 4:0/7+2/6+2/5 r | 1:0/7+2/6+2/5+2/4"""
    return score_of("Seven strings", [guitar(music, SEVEN)], {0: (4, 4)}, {0: 150}, keys={0: 1})


def guitar_capo() -> dict:
    music = """
        8:3/5[ring] 2/4[ring] 0/3[ring] 1/2[ring] 0/3[ring] 2/4[ring]
        | 0/5[ring] 2/4[ring] 2/3[ring] 1/2[ring] 2/3[ring] 2/4[ring]
        | 1/4[ring] 3/4 2/3 4.:1/2+1/1 | 8:3/6[ring] 0/4[ring] 0/3[ring] 4:3/2 8:1/2
        | 4.:0/2+0/3 1/2+0/3 | 2.:3/5+2/4+0/3+1/2+0/1"""
    return score_of("Third fret", [guitar(music, capo=3)], {0: (6, 8)}, {0: 66}, keys={0: -3})


def guitar_ties_and_repeats() -> dict:
    music = """
        4:5/4 7/4 2:5/3 | 4.:7/3 8:5/2 2:~5/2 | 8:5/2 8/2 5/1 4.:8/1 4:5/1 | 1:~5/1 | 2:5/1 r
        | 8:5/6 5/6 7/5 5/6 8/6 5/6 7/5 r | 4:5/6+7/5 5/6+7/5 2:5/6+7/5
        | 2:5/5+7/4+7/3 ~5/5+~7/4+5/3 | 1:~5/5+~7/4+~5/3 | 4:x/5 x/5 2:x/5 | 4:~x/5 r 2:5/5
        | 2:5/4 8:7/4 5/3 7/3 5/2 | 1:~5/2 | 5/1 | 5/5+7/4"""
    marks = {
        0: {"repeat_start": True},
        3: {"repeat_end": 2, "endings": [1]},
        4: {"endings": [2], "double": True},
        5: {"repeat_start": True},
        6: {"repeat_end": 5},
        8: {"double": True},
        9: {"section": "Held"},
        11: {"repeat_start": True},
        12: {"repeat_end": 3, "endings": [1, 2]},
        13: {"endings": [3]},
    }
    return score_of("Again and again", [guitar(music)], {0: (4, 4)}, {0: 120}, marks)


def guitar_keys() -> dict:
    music = """
        4:0/6 2/6 4/6 0/5 | 2/5 4/5 1/4 2/4 | 8:2/4 3/4 4/4 3/4 2/4 1/4 0/4 2/4 | 2:2/4 2/5
        | 4:4/6 6/6 3/5 4/5 | 8:6/5 7/5 6/5 4/5 3/5 4/5 5/5 6/5 | 4:6/4 5/4 4/4 r | 2:4/6 4:1/3 2/3
        | 8:2/6 4/6 1/5 2/5 4/5 1/4 3/4 4/4 | 4:4/4 3/4 2/4 3/4 | 1:4/4+3/3+2/2
        | 4:1/6 3/6 0/5 1/5 | 8:3/5 4/5 3/5 0/4 2/4 3/4 2/4 1/4 | 1:3/4+2/3+1/2"""
    keys = {0: 4, 4: -4, 8: 6, 11: -1}
    return score_of("Sharp and flat", [guitar(music)], {0: (4, 4)}, {0: 88}, keys=keys)


def guitar_times() -> dict:
    music = """
        4:0/5 2/4 2/3 | R | 0/5 2/4 2/3 1/2 0/1 | 8:0/6 2/5 2/4 0/3 2/4 2/5 | 4.:0/6 8:r 0/3 2/4
        | 8:0/6 2/5 2/4 0/3 0/2 0/1 0/1 0/2 0/3 2/4 2/5 0/6 | 8:0/5 2/4 2/3 1/2 4.:0/1
        | 8:0/5 2/4 2/3 1/2 2/3 2/4 0/5 2/4 2/3 | 4:0/5 2/5 | R | 2:0/6 2/5 | 1:0/6+2/5+2/4"""
    times = {
        0: (3, 4),
        2: (5, 4),
        3: (6, 8),
        5: (12, 8),
        6: (7, 8),
        7: (9, 8),
        8: (2, 4),
        10: (2, 2),
        11: (4, 4),
    }
    return score_of("Changing times", [guitar(music)], times, {0: 100, 3: 72, 8: 160.5})


def bass_slap() -> dict:
    music = """
        8:0/4{slap} 16:x/4{slap} 0/4{slap} 8:2/2{pop} 0/4{slap} 16:3/4{slap} x/4{slap} 8:0/3{slap} 2/1{pop} r
        | 16:0/3 r 0/3 2/3 r 3/3 r 4/3 8:5/3 5/3 4:~5/3 | 8.:3/4 16:5/4 8:r 7/4 4:5/4[slide=next] 7/4
        | 4:3/3 ~3/3 8:~3/3 5/3 7/3 5/3 | 16:x/3 x/3 0/3 x/3 3/4[legato] 5/4 0/3 r 2:0/3
        | 8t3:0/4 3/4 5/4 0/3 5/4 3/4 4:0/4[staccato] 0/4[accent=1] | 1:0/4"""
    return score_of("Thumb", [bass(music)], {0: (4, 4)}, {0: 104})


def bass_five_strings() -> dict:
    music = """
        2:1/5 4:3/5 0/4 | 8:1/4 1/4 r 1/4 3/4 r 4/4 3/4 | 4.:1/3 3/3 4:0/2 | 2.:1/2 4:~1/2
        | 16:1/5 1/5 3/5 3/5 0/4 0/4 1/4 1/4 8:3/4 1/4 4:3/5 | 8:12/1 10/1 8/1 7/1 4:8/2 r
        | 1:1/5"""
    marks = {0: {"section": "Deep"}, 3: {"double": True}}
    return score_of("Five strings", [bass(music, FIVE)], {0: (4, 4)}, {0: 76}, marks, {0: -3})


def piano_two_staves() -> dict:
    right = """
        4:D5 F5 Bb5 | 2:A5 4:G5 | 8:F5 Eb5 D5 C5 Bb4 A4 | 2.:Bb4 | 4:G4+Bb4+Eb5 G4+Bb4+Eb5 r
        | 8.:F5 16:G5 4:F5 Eb5 | 2.:D5+F5 | R | 8t3:F4 G4 A4 Bb4 C5 D5 4:Eb5 | 2:C5+Eb5 4:A4 | 2.:D4+F4+Bb4"""
    left = """
        2.:Bb2 | 4:r F3+C4 F3+C4 | F2 F3+A3 F3+A3 | Bb2 D3 F3 | 2.:Eb2+Eb3 | 4:r F3+A3 F3+A3
        | 8:Bb2 F3 Bb3 D4 Bb3 F3 | 4:G2 G3+Bb3+D4 r | 2.:C3+G3 | 4:F2 8:F3 E3 Eb3 C3 | 2.:Bb1+Bb2"""
    marks = {7: {"double": True}, 8: {"section": "Last time"}}
    tracks = [piano(right, {"bars": left})]
    return score_of("Slow turn", tracks, {0: (3, 4)}, {0: 92, 8: 80}, marks, {0: -2})


def piano_voices_and_clefs() -> dict:
    high = """
        2:E5 4:F#5 G#5 | 2.:A5 4:~A5 | 8:C#6 B5 A5 G#5 4:F#5[staccato] E5[staccato] | 1:E5+A5
        | 16:A4 B4 C#5 D5 E5 F#5 G#5 A5 2:B5[accent=1] | 8g:G#5 4:A5 F5 2:E5 | 1:C#5+E5+A5"""
    inner = """
        4:C#5 A4 2:D5 | 4:r C#5 B4 A4 | 2:E5 4:D5 C#5 | 8t3:A4 B4 C#5 B4 A4 G#4 2:A4 | | 2:C5 4:B4 G#4 | """
    low = """
        1:A2+E3 | 2:F#2 4:F#3 E3 | 4:D4 E4 F#4 G#4 | 8:A4 E4 C#4 E4 A3 C#4 E4 A4 | 4:E3 r E2+E3 r
        | 2:D3+F3 E3+G#3 | 1:A2+E3"""
    deep = """ | | | | | 4:D2 r 2:E2 | """
    lower = {"bars": low, "voices": [deep], "clefs": {0: "F4", 2: "G2", 4: "F4"}}
    tracks = [piano(high, lower, voices=[inner])]
    return score_of("Four hands", tracks, {0: (4, 4)}, {0: 70}, keys={0: 3})


def viola_clefs() -> dict:
    music = """
        4:C3 E3 G3 B3 | 8:C4 D4 E4 F4 4:G4 r | 4:D4 C4 B3 A3 | 2:G3 4:F3 E3 | 4:C3 D3 E3 F#3 | 8:G3 A3 G3 F3 2:E3
        | 4:C5 D5 E5 F5 | 1:G5 | C4"""
    clefs = {0: "C3", 2: "C4", 4: "F4", 6: "G2", 8: "C3"}
    return score_of("Four clefs", [track("strings", "Viola", 41, music, clefs=clefs)], {0: (4, 4)}, {0: 112})


def drums_groove() -> dict:
    music = """
        8:crash+kick hat hat+snare hat hat+kick hat+kick hat+snare hat
        | hat+kick hat hat+snare hat+kick hat hat+kick hat+snare open
        | 16:hat+kick hat hat hat hat+snare hat hat+kick hat hat hat hat+kick hat hat+snare hat open r
        | 8:ride+kick ride ride+snare ride bell+kick ride bell+snare ride
        | 4:ride+side 8t3:ride+kick r ride 4:ride+side 8t3:ride+kick r ride
        | 8:kick+hat r snare+hat r 16:snare snare tom1 tom1 tom3 tom3 tom5 tom5
        | 4:crash+kick snare[accent=1] 8:kick kick snare r | 8g:snare 4:snare 16g:snare snare 4:snare 2:r
        | 1:crash+kick"""
    marks = {0: {"repeat_start": True}, 1: {"repeat_end": 2}, 3: {"section": "Ride"}}
    return score_of("One pair of sticks", [drums(music)], {0: (4, 4)}, {0: 110}, marks)


def drums_two_voices() -> dict:
    hands = """
        8:crash hat hat+snare hat hat hat hat+snare hat | hat hat hat+snare hat hat hat hat+snare open
        | 16:hat hat hat hat hat+snare hat snare[ghost] hat hat snare[ghost] hat hat hat+snare hat hat hat
        | 4:ride 8:snare ride 8t3:ride r ride snare+ride r ride
        | 32:snare snare snare snare snare snare snare snare 16:tom1 tom1 tom2 tom2 8:tom3 tom4 4:tom5
        | 8:hat hat hat+snare[accent=2] hat hat hat | 4.:crash snare | R"""
    feet = """
        4:kick r kick r | 8:kick r r kick 4:kick r | 4:kick 8:r kick 4:r 8:kick kick | 4:kick pedal kick pedal
        | 4:kick kick kick kick | 4.:kick 8:r r kick | 2.:kick | 4.:pedal pedal"""
    times = {0: (4, 4), 5: (6, 8)}
    return score_of("Hands and feet", [drums(hands, voices=[feet])], times, {0: 98})


def drums_kit() -> dict:
    music = """
        4:kick kick2 snare side | rim hat half open | pedal tom1 tom2 tom3 | tom4 tom5 ride bell
        | crash crash2 splash china | cowbell cowbell 2:snare+crash | 8:cowbell china splash rim half pedal bell side
        | 1:kick+crash"""
    return score_of("The whole kit", [drums(music)], {0: (4, 4)}, {0: 100})


def band() -> dict:
    lead = """
        R | R | 8:5/3 7/3 4:5/2 8:7/3 5/3 4:7/3 | 2:7/3[vibrato=1] r | 8:5/2 8/2 4:5/1 8:8/2 5/2 4:7/3 | 1:5/3
        | 4:5/1[bend=0:0;30:4] 5/1 2:8/2 | 1:7/3 | 4:5/6+7/5[palm] 5/6+7/5[palm] 2:5/6+7/5 | 1:5/6+7/5+7/4"""
    low = """
        R | 8:0/3 0/3 0/3 0/3 0/3 0/3 3/3 2/3 | 0/3 0/3 0/3 0/3 5/3 5/3 5/3 3/3 | 1/4 1/4 1/4 1/4 3/4 3/4 3/4 3/4
        | 0/3 0/3 0/3 0/3 5/3 5/3 5/3 3/3 | 1/4 1/4 1/4 1/4 3/4 3/4 3/4 3/4 | 4:0/3 0/3 3/3 2/3 | 2:1/4 3/4
        | 4:0/3 0/3 2:0/3 | 1:0/3"""
    right = """
        8:A4 C5 E5 C5 A4 C5 E5 C5 | % | 2:A4+C5+E5 A4+D5+F5 | 2:A4+C5+F5 G4+B4+D5 | 4:r A4+C5+E5 r A4+D5+F5
        | 4:r A4+C5+F5 r G4+B4+D5 | 1:A4+C5+E5 | 2:A4+C5+F5 G4+B4+D5 | 4:A4+C5 A4+C5 2:A4+C5 | 1:A4+C5+E5"""
    left = """
        1:A2 | A2+E3 | 2:A2 D3 | F2 G2 | 4:A2 E3 D3 A3 | F2 C3 G2 D3 | 1:A2+A3 | 2:F2 G2 | 4:A2 A2 2:A2 | 1:A1+A2"""
    hands = """
        R | 4:hat hat hat hat | 8:crash hat hat+snare hat hat hat hat+snare hat
        | 8:hat hat hat+snare hat hat hat hat+snare hat | % | hat hat hat+snare hat 16:snare snare tom1 tom1 tom3 tom3 tom5 tom5
        | 4:ride ride+snare ride ride+snare | 8:ride ride ride+snare ride ride ride ride+snare ride
        | 4:crash crash 2:crash | 1:crash"""
    feet = """
        | | 4:kick r kick 8:r kick | 4:kick r kick r | 4:kick r kick 8:r kick | 4:kick r kick r
        | 2:kick kick | 4:kick r kick r | 4:kick kick 2:kick | 1:kick"""
    marks = {
        0: {"section": "Before"},
        1: {"double": True},
        2: {"section": "First part", "repeat_start": True},
        5: {"repeat_end": 2, "endings": [1]},
        6: {"endings": [2]},
        8: {"section": "Close"},
    }
    tracks = [
        guitar(lead, name="Lead guitar"),
        bass(low),
        piano(right, {"bars": left}),
        drums(hands, voices=[feet]),
    ]
    return score_of("Four of them", tracks, {0: (4, 4)}, {0: 124, 8: 96}, marks)


PIECES = {
    make.__name__.replace("_", "-"): make
    for make in [
        guitar_scales,
        guitar_short_notes,
        guitar_triplets,
        guitar_tuplets,
        guitar_riff_drop_d,
        guitar_signs,
        guitar_beat_signs,
        guitar_grace_notes,
        guitar_two_voices,
        guitar_seven_strings,
        guitar_capo,
        guitar_ties_and_repeats,
        guitar_keys,
        guitar_times,
        bass_slap,
        bass_five_strings,
        piano_two_staves,
        piano_voices_and_clefs,
        viola_clefs,
        drums_groove,
        drums_two_voices,
        drums_kit,
        band,
    ]
}


def main(names: list[str]) -> None:
    for name in names or PIECES:
        score = PIECES[name]()
        write_json(HERE / f"{name}.json", score)
        export.write_gp(HERE / f"{name}.json", HERE / f"{name}.gp", None)
        problems = export.compare(score, export.read_gp(HERE / f"{name}.gp"), with_audio=False)
        print(name, *(problems or ["written"]), sep=": ", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
