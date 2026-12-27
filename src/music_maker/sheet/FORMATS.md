# What the steps of a sheet write

Every step writes JSON in its own folder, `stages/<step>/`. Bars are counted from 0, strings from the lowest, starting at 0, and pitches are the sounding ones in MIDI numbers, as in the rest of the project. Lengths are in twelfths of a quarter note (`quantize.TICKS`), with fractions for 32nd notes and groups of five or seven. An optional field is left out when it has nothing to say.

```
pages/pages.json     Page.as_json() for every page
staves/staves.json   staves, systems, bars
staves/proposal.json the question "tracks"
notes/notes.json     what each staff says, bar by bar
arrange/score.json   the tab, as for a recording, with more fields
arrange/report.json  what was read, assumed and doubted
```

## staves.json

```jsonc
{
  "title": "Song",                 // null when none is printed
  "staves": [                      // one entry for each staff of the whole sheet, not of each system
    {"id": "s1", "kind": "staff", "name": "Guitar", "strings": null, "tuning": null, "capo": 0},
    {"id": "s2", "kind": "tab", "name": "Guitar", "strings": 6, "tuning": [40,45,50,55,59,64], "capo": 0}
  ],                               // kind: staff, tab or drums; tuning: null when not printed
  "systems": [
    {"page": 1, "top": 101.5, "bottom": 230.0,
     "staves": {"s1": {"lines": [120.1, 126.9, 133.7, 140.5, 147.3], "x0": 60, "x1": 830}, "s2": {"lines": [], "x0": 60, "x1": 830}},
     "first": 0, "bars": 3, "unsure": false}   // unsure: which staves these are is a guess
  ],
  "bars": [
    {"number": 1, "system": 0, "x0": 96.0, "x1": 310.5, "time": [4, 4],
     "tempo": 136,                 // only where one is printed
     "section": "Verse", "repeat_start": true, "repeat_end": 2, "endings": [1], "double": true}
  ],                               // number: as printed; repeat_end: how many times it is played
  "doubts": []                     // see below
}
```

## The question "tracks": proposal.json, and the answer in decisions.json

```jsonc
{
  "value": {                       // the answer has this shape
    "tempo": 136,
    "tracks": [
      {"id": "t1", "name": "Guitar", "kind": "guitar", "staves": ["s1", "s2"], "strings": [40,45,50,55,59,64], "capo": 0},
      {"id": "t2", "name": "Piano", "kind": "piano", "staves": ["s3", "s4"], "strings": null, "capo": 0}
    ]                              // a staff in no track is left out; kind: one of types.KINDS
  },
  "staves": [{"id": "s1", "kind": "staff", "strings": null}],
  "assumed": [{"what": "tempo", "track": null, "text": "No tempo is printed, so 120 was taken."}],
  "picture": {"page": 1, "top": 90, "bottom": 330, "staves": {"s1": [118, 150], "s2": [170, 225]}},
  "unsure": [4, 9]                 // systems whose staves are a guess
}
```

`what` is `kind`, `tuning`, `tempo`, `time` or `staves`: the last says that there are staves with fewer than four lines, which are not read. `strings` is null for drums and for a track without strings. The kind of a single staff of notes may be changed to `drums`, whatever its clef; one with the clef of drums stays that of drums. A track has at most two staves of notes (a piano) and at most one tab.

## notes.json

```jsonc
{
  "staves": {
    "s1": [                        // one entry for each bar; null when the staff is hidden there
      {"voices": [[BEAT, BEAT], [BEAT]]}
    ]
  },
  "octaves": {"s1": -1},           // optional: staves whose clef has an 8, so that their pitches sound as they are
  "keys": {"s1": [-2, -2, null]},  // optional: sharps, or flats when negative, at the start of each bar
  "clefs": {"s1": ["G2", "C3", null]},  // optional, as is keys: also "C4" and "F4"; null where the staff is hidden
  "doubts": []
}
```

A beat is `{"value": 8, "dots": 0, "tuplet": 0, "start": 6, "ticks": 6, "x": 245.3, "notes": [NOTE]}`. No notes means a rest. `tuplet` is 0, 3, 5, 6, 7 or 9. `grace: true` marks a grace note, with 0 ticks. In a tab without rhythm the lengths are estimated and the bar has `"estimated": true`. A beat of a tab with 0 ticks that is no grace note is a held note with a sign, which only the staff over the tab shows: `score` gives it a length when the tab is a track of its own.

| Staff | A note has |
|---|---|
| `staff` | `pitch` as written on the staff, an octave above a guitar or bass; `tie`; `dead`; optional `bent_from`, the pitch before the bend or dive when the staff writes the one after it |
| `tab` | `string`, `fret` (0 for a dead note), `tie` for a number held over, and the signs below; optional `implied` when only a stem without a number says that it is held |
| `drums` | `drum`, the number of the sound in Guitar Pro (38 snare, 42 closed hi-hat…), and `percussion`, the MIDI number it is heard with |

Bars that a sheet writes in short are written out: a sign that repeats one or two bars gives a copy of them in every staff of its track, and a rest of many bars as many silent ones. Slashes in place of notes give rests of their lengths, with a doubt, because no pitch is printed.

A cross on the first ledger line over a drum staff is a crash. Only a sheet that draws the crash with another head, as Guitar Pro and alphaTab do, means a splash there. One space higher the programs differ, so it is a second crash with a doubt. A circle over a hi-hat opens it, and a plus closes it.

## Signs, in notes.json and score.json alike

| On a note | Value |
|---|---|
| `dead`, `ghost`, `palm`, `ring`, `staccato`, `tap` | `true` |
| `accent`, `vibrato` | 1 normal, 2 strong or wide |
| `harmonic` | `natural`, `artificial`, `pinch`, `tap`, `semi`, `feedback`; with `harmonic_at` for a fret like 3.2 |
| `slide` | `next`, `legato`, `out_up`, `out_down` |
| `slide_in` | `below`, `above` |
| `legato` | `true` on the first of two notes joined by a hammer-on or pull-off |
| `bend` | `[[0, 0], [30, 4]]`: place from 0 to 60, height in quarter tones |

| On a beat | Value |
|---|---|
| `slap`, `pop` | `true` |
| `stroke`, `brush` | `up`, `down` |
| `tremolo` | 8, 16 or 32 |
| `fade` | `in`, `out`, `swell` |
| `bar` | the whammy bar, like `bend` |

## score.json

The fields of a recording's score stay (`title`, `beats_per_bar`, `tempos`, `bar_times`, `tracks` with `id`, `kind`, `name`, `program`, `percussion`, `strings`, `bars`). Only a sheet has these:

| Field | Meaning |
|---|---|
| `source` | `"sheet"` |
| `times` | `[[4, 4], [2, 4]]`, one for each bar. `beats_per_bar` is the length of the first bar in quarter notes |
| `marks` | `[{"bar": 4, "repeat_start": true, "repeat_end": 2, "endings": [1], "double": true, "section": "Verse"}]` |
| `keys` | optional: sharps, or flats when negative, one for each bar and for all tracks. It is what most staves show, without the winds, which may be written in another key |
| `tracks[].clefs` | optional, also in `lower`: `G2`, `F4`, `C3` or `C4` for each bar. Without it the instrument has its usual clef |
| `tracks[].capo` | fret of the capo |
| `tracks[].voices` | the further voices, each a list of bars like `bars`; a bar without that voice is `[]` |
| `tracks[].lower` | the second staff of a piano: `{"bars": [], "voices": []}` |

`strings` is null for a piano, which is then written on staves. Notes have an `id`, unique in the score, `tie`, `confidence` 1, and `pitch` with `string` and `fret`, or `percussion` with `drum`. `bar_times` has one more entry than there are bars: they follow from tempos and times, starting at 0.

## Doubts, and report.json

```jsonc
{"id": "d3", "track": "t1", "bar": 36, "start": 12, "reason": "length", "text": "The notes last 3 quarters instead of 4."}
```

`start` is left out when the whole bar is meant. In `staves.json` and `notes.json`, `track` is a staff, as `"staff": "s1"`.

| Reason | When |
|---|---|
| `length` | the bar does not add up |
| `disagree` | staff and tab give different pitches |
| `sign` | a sign that is not known, not understood or used by no rule, one that the tab has no place for (segno, coda, D.S., fermata), or a place that no file can hold and that was left out |
| `drum` | a head that stands for no known drum |
| `estimated` | a tab without rhythm |
| `staves` | which track a staff belongs to is a guess |
| `bars` | the number printed on the next line does not go on from this one, so a bar was missed or invented here |
| `string` | a note that no string can play |
| `page` | a page that is a picture and could not be read: its bars are missing here. Added by `stages/sheet.py` |

No sign vanishes: what is inside a system and was used by no rule becomes a doubt of its bar (`leftover.py`), except the few that change neither notes, lengths nor sound, such as dynamics, fingers and breath marks. So does a bar that holds stems, beams or figures and in which no note was read.

`report.json` is `{"tracks": 1, "bars": 132, "notes": 1933, "doubtful": 0, "assumed": [], "doubts": [], "repeats": false}`.

## Added by `stages/sheet.py`

What calls the rules writes these itself, so the rules need not.

| Field | Meaning |
|---|---|
| `pages` in `staves.json` | `[{"width": 595, "height": 842}]`, the size of each page |
| `unread` in `staves.json` | `[3]`, the pages that are pictures and could not be read |
| `assumed` in `proposal.json` | one more, `"what": "page"`, for each page that could not be read, and for what is unsure on one that is a picture: a small or blurred picture, a staff that its edge cuts, a tempo or tuning that was not clear |
| `assumed` in `report.json` | those of the proposal that the answer did not change: `tuning` is compared with `strings`, any other `what` with the field of that name |
| `duration` in `report.json` | seconds, the last of `bar_times` |

It calls `staves.find(pages)` for `staves.json` and `proposal.json`, `notes.read(pages, staves, report)` for `notes.json`, where `report(fraction, message)` tells how far it is, and `score.arrange(staves, notes, answer, title)` for `score.json` and `report.json`.
