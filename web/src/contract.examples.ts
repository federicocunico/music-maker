// Written by `python tests/test_contract.py` from the server's code. Do not edit.

import type { Accuracy, AdminState, AnswerView, Computer, Consequences, Invited, Kinds, LineupValue, LogEntry, Me, PartsValue, People, Question, ReferenceInfo, RhythmValue, RunLog, ScoreInfo, SheetScoreInfo, Song, TracksQuestion, Version } from "./api.ts";

export const newSong = {
    "id": "tune",
    "title": "Tune",
    "url": null,
    "source": "sound",
    "pages": null,
    "pictures": 0,
    "duration": 16.0,
    "size": 1,
    "mode": "quality",
    "model": "muscriptor",
    "auto": false,
    "stages": [
        {
            "name": "separate",
            "title": "Separating instruments",
            "done": false
        },
        {
            "name": "lineup",
            "title": "Finding the lineup",
            "done": false
        },
        {
            "name": "rhythm",
            "title": "Finding the beat",
            "done": false
        },
        {
            "name": "grid",
            "title": "Drawing the bars",
            "done": false
        },
        {
            "name": "notes_mix",
            "title": "Transcribing the mix",
            "done": false
        },
        {
            "name": "notes_lineup",
            "title": "Transcribing known instruments",
            "done": false
        },
        {
            "name": "notes_shifted",
            "title": "Listening a second time",
            "done": false
        },
        {
            "name": "notes_stems",
            "title": "Transcribing the stems",
            "done": false
        },
        {
            "name": "drum_hits",
            "title": "Transcribing the drums",
            "done": false
        },
        {
            "name": "consensus",
            "title": "Combining the results",
            "done": false
        },
        {
            "name": "parts",
            "title": "Assigning notes to parts",
            "done": false
        },
        {
            "name": "arrange",
            "title": "Writing the tab",
            "done": false
        },
        {
            "name": "export",
            "title": "Exporting",
            "done": false
        },
        {
            "name": "techniques",
            "title": "Looking for playing techniques",
            "done": false
        }
    ],
    "ready": false,
    "waiting": null,
    "confirmed": [],
    "notes": null,
    "doubtful": null,
    "job": null,
    "after": null,
    "before": 0,
    "startsAt": null,
    "endsAt": null,
    "stopsAt": "lineup",
    "secondsLeft": 1,
    "runProgress": null,
    "stems": [],
    "exports": []
} satisfies Song;

export const askedSong = {
    "id": "tune",
    "title": "Tune",
    "url": null,
    "source": "sound",
    "pages": null,
    "pictures": 0,
    "duration": 16.0,
    "size": 1,
    "mode": "quality",
    "model": "muscriptor",
    "auto": false,
    "stages": [
        {
            "name": "separate",
            "title": "Separating instruments",
            "done": true
        },
        {
            "name": "lineup",
            "title": "Finding the lineup",
            "done": true
        },
        {
            "name": "rhythm",
            "title": "Finding the beat",
            "done": false
        },
        {
            "name": "grid",
            "title": "Drawing the bars",
            "done": false
        },
        {
            "name": "notes_mix",
            "title": "Transcribing the mix",
            "done": false
        },
        {
            "name": "notes_lineup",
            "title": "Transcribing known instruments",
            "done": false
        },
        {
            "name": "notes_shifted",
            "title": "Listening a second time",
            "done": false
        },
        {
            "name": "notes_stems",
            "title": "Transcribing the stems",
            "done": false
        },
        {
            "name": "drum_hits",
            "title": "Transcribing the drums",
            "done": false
        },
        {
            "name": "consensus",
            "title": "Combining the results",
            "done": false
        },
        {
            "name": "parts",
            "title": "Assigning notes to parts",
            "done": false
        },
        {
            "name": "arrange",
            "title": "Writing the tab",
            "done": false
        },
        {
            "name": "export",
            "title": "Exporting",
            "done": false
        },
        {
            "name": "techniques",
            "title": "Looking for playing techniques",
            "done": false
        }
    ],
    "ready": false,
    "waiting": "lineup",
    "confirmed": [],
    "notes": null,
    "doubtful": null,
    "job": {
        "state": "waiting",
        "active": false,
        "waits": null,
        "stage": null,
        "fraction": 0.0,
        "message": "",
        "error": null,
        "seconds": {
            "separate": 1.5
        },
        "device": "cuda",
        "download": null
    },
    "after": null,
    "before": 0,
    "startsAt": null,
    "endsAt": null,
    "stopsAt": "lineup",
    "secondsLeft": 1,
    "runProgress": null,
    "stems": [
        {
            "id": "guitar",
            "kind": "guitar",
            "name": "Guitar",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "bass",
            "kind": "bass",
            "name": "Bass",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "drums",
            "kind": "drums",
            "name": "Drums",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "lead_vocals",
            "kind": "voice",
            "name": "Voice",
            "part_of": null,
            "seconds": 0,
            "active": false
        },
        {
            "id": "backing_vocals",
            "kind": "backing_voice",
            "name": "Backing vocals",
            "part_of": null,
            "seconds": 0,
            "active": false
        },
        {
            "id": "other",
            "kind": "other",
            "name": "Everything else",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "piano",
            "kind": "piano",
            "name": "Piano",
            "part_of": null,
            "seconds": 0,
            "active": false
        }
    ],
    "exports": []
} satisfies Song;

export const song = {
    "id": "tune",
    "title": "Tune",
    "url": null,
    "source": "sound",
    "pages": null,
    "pictures": 0,
    "duration": 16.0,
    "size": 1,
    "mode": "quality",
    "model": "muscriptor",
    "auto": true,
    "stages": [
        {
            "name": "separate",
            "title": "Separating instruments",
            "done": true
        },
        {
            "name": "lead_rhythm",
            "title": "Separating lead and rhythm guitar",
            "done": true
        },
        {
            "name": "lineup",
            "title": "Finding the lineup",
            "done": true
        },
        {
            "name": "rhythm",
            "title": "Finding the beat",
            "done": true
        },
        {
            "name": "grid",
            "title": "Drawing the bars",
            "done": true
        },
        {
            "name": "notes_mix",
            "title": "Transcribing the mix",
            "done": true
        },
        {
            "name": "notes_lineup",
            "title": "Transcribing known instruments",
            "done": true
        },
        {
            "name": "notes_shifted",
            "title": "Listening a second time",
            "done": true
        },
        {
            "name": "notes_stems",
            "title": "Transcribing the stems",
            "done": true
        },
        {
            "name": "drum_hits",
            "title": "Transcribing the drums",
            "done": true
        },
        {
            "name": "consensus",
            "title": "Combining the results",
            "done": true
        },
        {
            "name": "parts",
            "title": "Assigning notes to parts",
            "done": true
        },
        {
            "name": "arrange",
            "title": "Writing the tab",
            "done": true
        },
        {
            "name": "export",
            "title": "Exporting",
            "done": true
        },
        {
            "name": "harmony",
            "title": "Adding the harmony track",
            "done": true
        },
        {
            "name": "techniques",
            "title": "Looking for playing techniques",
            "done": true
        }
    ],
    "ready": true,
    "waiting": null,
    "confirmed": [],
    "notes": 182,
    "doubtful": 2,
    "job": {
        "state": "running",
        "active": true,
        "waits": null,
        "stage": "techniques",
        "fraction": 0.0,
        "message": "",
        "error": null,
        "seconds": {
            "separate": 1.5
        },
        "device": "cpu",
        "download": {
            "name": "Model",
            "done": 1,
            "total": null,
            "checking": false
        }
    },
    "after": null,
    "before": 0,
    "startsAt": null,
    "endsAt": null,
    "stopsAt": null,
    "secondsLeft": 1,
    "runProgress": 1.0,
    "stems": [
        {
            "id": "guitar",
            "kind": "guitar",
            "name": "Guitar",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "lead_guitar",
            "kind": "guitar",
            "name": "Lead guitar",
            "part_of": "guitar",
            "seconds": 1,
            "active": true
        },
        {
            "id": "rhythm_guitar",
            "kind": "guitar",
            "name": "Rhythm guitar",
            "part_of": "guitar",
            "seconds": 1,
            "active": true
        },
        {
            "id": "bass",
            "kind": "bass",
            "name": "Bass",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "drums",
            "kind": "drums",
            "name": "Drums",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "lead_vocals",
            "kind": "voice",
            "name": "Voice",
            "part_of": null,
            "seconds": 0,
            "active": false
        },
        {
            "id": "backing_vocals",
            "kind": "backing_voice",
            "name": "Backing vocals",
            "part_of": null,
            "seconds": 0,
            "active": false
        },
        {
            "id": "other",
            "kind": "other",
            "name": "Everything else",
            "part_of": null,
            "seconds": 1,
            "active": true
        },
        {
            "id": "piano",
            "kind": "piano",
            "name": "Piano",
            "part_of": null,
            "seconds": 0,
            "active": false
        }
    ],
    "exports": []
} satisfies Song;

export const songs = [
    {
        "id": "tune",
        "title": "Tune",
        "url": null,
        "source": "sound",
        "pages": null,
        "pictures": 0,
        "duration": 16.0,
        "size": 1,
        "mode": "quality",
        "model": "muscriptor",
        "auto": true,
        "stages": [
            {
                "name": "separate",
                "title": "Separating instruments",
                "done": true
            },
            {
                "name": "lead_rhythm",
                "title": "Separating lead and rhythm guitar",
                "done": true
            },
            {
                "name": "lineup",
                "title": "Finding the lineup",
                "done": true
            },
            {
                "name": "rhythm",
                "title": "Finding the beat",
                "done": true
            },
            {
                "name": "grid",
                "title": "Drawing the bars",
                "done": true
            },
            {
                "name": "notes_mix",
                "title": "Transcribing the mix",
                "done": true
            },
            {
                "name": "notes_lineup",
                "title": "Transcribing known instruments",
                "done": true
            },
            {
                "name": "notes_shifted",
                "title": "Listening a second time",
                "done": true
            },
            {
                "name": "notes_stems",
                "title": "Transcribing the stems",
                "done": true
            },
            {
                "name": "drum_hits",
                "title": "Transcribing the drums",
                "done": true
            },
            {
                "name": "consensus",
                "title": "Combining the results",
                "done": true
            },
            {
                "name": "parts",
                "title": "Assigning notes to parts",
                "done": true
            },
            {
                "name": "arrange",
                "title": "Writing the tab",
                "done": true
            },
            {
                "name": "export",
                "title": "Exporting",
                "done": true
            },
            {
                "name": "harmony",
                "title": "Adding the harmony track",
                "done": true
            },
            {
                "name": "techniques",
                "title": "Looking for playing techniques",
                "done": true
            }
        ],
        "ready": true,
        "waiting": null,
        "confirmed": [],
        "notes": 182,
        "doubtful": 2,
        "job": null,
        "after": null,
        "before": 0,
        "startsAt": null,
        "endsAt": null,
        "stopsAt": null,
        "secondsLeft": 1,
        "runProgress": null
    }
] satisfies Song[];

export const computer = {
    "device": "cuda",
    "lengths": {
        "quality": 8.5,
        "fast": 2.9
    },
    "lighter": {
        "quality": 4.0,
        "fast": 1.8
    },
    "suggested": {
        "model": "muscriptor",
        "why": "MuScriptor large is suggested for this computer: it is the most accurate, and fits in the 24 GB of the graphics card and the 32 GB of memory."
    }
} satisfies Computer;

export const kinds = {
    "kinds": [
        {
            "id": "guitar",
            "name": "Guitar",
            "stem": "guitar",
            "program": 27
        },
        {
            "id": "bass",
            "name": "Bass",
            "stem": "bass",
            "program": 33
        },
        {
            "id": "drums",
            "name": "Drums",
            "stem": "drums",
            "program": 0
        },
        {
            "id": "voice",
            "name": "Voice",
            "stem": "lead_vocals",
            "program": 54
        },
        {
            "id": "backing_voice",
            "name": "Backing vocals",
            "stem": "backing_vocals",
            "program": 52
        },
        {
            "id": "winds",
            "name": "Winds",
            "stem": "other",
            "program": 61
        },
        {
            "id": "trumpet",
            "name": "Trumpet",
            "stem": "other",
            "program": 56
        },
        {
            "id": "trombone",
            "name": "Trombone",
            "stem": "other",
            "program": 57
        },
        {
            "id": "sax",
            "name": "Saxophone",
            "stem": "other",
            "program": 65
        },
        {
            "id": "piano",
            "name": "Piano",
            "stem": "piano",
            "program": 0
        },
        {
            "id": "organ",
            "name": "Organ",
            "stem": "other",
            "program": 16
        },
        {
            "id": "synth",
            "name": "Synth",
            "stem": "other",
            "program": 81
        },
        {
            "id": "strings",
            "name": "Strings",
            "stem": "other",
            "program": 48
        }
    ],
    "tunings": [
        {
            "name": "guitar-standard",
            "kind": "guitar",
            "strings": [
                40,
                45,
                50,
                55,
                59,
                64
            ]
        },
        {
            "name": "guitar-drop-d",
            "kind": "guitar",
            "strings": [
                38,
                45,
                50,
                55,
                59,
                64
            ]
        },
        {
            "name": "guitar-half-step-down",
            "kind": "guitar",
            "strings": [
                39,
                44,
                49,
                54,
                58,
                63
            ]
        },
        {
            "name": "guitar-d-standard",
            "kind": "guitar",
            "strings": [
                38,
                43,
                48,
                53,
                57,
                62
            ]
        },
        {
            "name": "guitar-drop-c",
            "kind": "guitar",
            "strings": [
                36,
                43,
                48,
                53,
                57,
                62
            ]
        },
        {
            "name": "guitar-7-string",
            "kind": "guitar",
            "strings": [
                35,
                40,
                45,
                50,
                55,
                59,
                64
            ]
        },
        {
            "name": "bass-standard",
            "kind": "bass",
            "strings": [
                28,
                33,
                38,
                43
            ]
        },
        {
            "name": "bass-drop-d",
            "kind": "bass",
            "strings": [
                26,
                33,
                38,
                43
            ]
        },
        {
            "name": "bass-5-string",
            "kind": "bass",
            "strings": [
                23,
                28,
                33,
                38,
                43
            ]
        }
    ]
} satisfies Kinds;

export const lineupQuestion = {
    "value": {
        "parts": [
            {
                "id": "lead_guitar",
                "kind": "guitar",
                "name": "Lead guitar"
            },
            {
                "id": "rhythm_guitar",
                "kind": "guitar",
                "name": "Rhythm guitar"
            },
            {
                "id": "bass",
                "kind": "bass",
                "name": "Bass"
            },
            {
                "id": "drums",
                "kind": "drums",
                "name": "Drums"
            },
            {
                "id": "winds",
                "kind": "winds",
                "name": "Winds"
            }
        ]
    },
    "heard": {
        "lead_guitar": "lead_guitar",
        "rhythm_guitar": "rhythm_guitar",
        "bass": "bass",
        "drums": "drums",
        "winds": "other"
    },
    "proposal": {
        "value": {
            "parts": [
                {
                    "id": "lead_guitar",
                    "kind": "guitar",
                    "name": "Lead guitar"
                },
                {
                    "id": "rhythm_guitar",
                    "kind": "guitar",
                    "name": "Rhythm guitar"
                },
                {
                    "id": "bass",
                    "kind": "bass",
                    "name": "Bass"
                },
                {
                    "id": "drums",
                    "kind": "drums",
                    "name": "Drums"
                },
                {
                    "id": "winds",
                    "kind": "winds",
                    "name": "Winds"
                }
            ]
        },
        "uncertain": [
            {
                "about": "lead_guitar",
                "reason": "A lead guitar is heard apart from the rhythm for 12 s (experimental).",
                "options": [
                    "-lead_guitar"
                ],
                "listen": [
                    "stages/lead_rhythm/lead_guitar.wav",
                    "stages/lead_rhythm/rhythm_guitar.wav"
                ]
            },
            {
                "about": "winds",
                "reason": "The 'other' stem mixes everything that is not a band instrument; a wind detector recognises 100% of it.",
                "options": [
                    "winds=trumpet",
                    "winds=trombone",
                    "winds=sax",
                    "winds=synth",
                    "winds=organ",
                    "winds=strings",
                    "-winds"
                ],
                "listen": [
                    "stages/separate/other.wav"
                ]
            }
        ],
        "inactive": [
            "piano",
            "vocals",
            "lead_vocals",
            "backing_vocals",
            "drum_snare",
            "drum_toms",
            "drum_hihat",
            "drum_ride",
            "drum_crash"
        ]
    },
    "confirmed": false,
    "problem": null,
    "barTimes": null,
    "notes": null
} satisfies Question<LineupValue>;

export const lineupAnswer = {
    "value": {
        "parts": [
            {
                "id": "lead_guitar",
                "kind": "guitar",
                "name": "Lead guitar"
            },
            {
                "id": "rhythm_guitar",
                "kind": "guitar",
                "name": "Rhythm guitar"
            },
            {
                "id": "bass",
                "kind": "bass",
                "name": "Bass"
            },
            {
                "id": "drums",
                "kind": "drums",
                "name": "Drums"
            },
            {
                "id": "winds",
                "kind": "winds",
                "name": "Winds"
            }
        ]
    },
    "heard": {
        "lead_guitar": "lead_guitar",
        "rhythm_guitar": "rhythm_guitar",
        "bass": "bass",
        "drums": "drums",
        "winds": "other"
    }
} satisfies AnswerView<LineupValue>;

export const rhythmQuestion = {
    "value": {
        "tempo": "constant",
        "bpm": 120.0,
        "beats_per_bar": 4,
        "first_downbeat": 2.0
    },
    "beats": [
        0.0,
        0.5
    ],
    "proposal": {
        "value": {
            "tempo": "constant",
            "bpm": 120.0,
            "beats_per_bar": 4,
            "first_downbeat": 2.0
        },
        "alternatives": [
            {
                "label": "half tempo",
                "value": {
                    "tempo": "constant",
                    "bpm": 60.0,
                    "beats_per_bar": 4,
                    "first_downbeat": 2.0
                }
            },
            {
                "label": "double tempo",
                "value": {
                    "tempo": "constant",
                    "bpm": 240.0,
                    "beats_per_bar": 4,
                    "first_downbeat": 2.0
                }
            }
        ],
        "uncertain": []
    },
    "confirmed": false,
    "problem": null,
    "barTimes": null,
    "notes": null
} satisfies Question<RhythmValue>;

export const rhythmAnswer = {
    "value": {
        "tempo": "constant",
        "bpm": 120.0,
        "beats_per_bar": 4,
        "first_downbeat": 2.0
    },
    "beats": [
        0.0,
        0.5
    ]
} satisfies AnswerView<RhythmValue>;

export const partsQuestion = {
    "value": {
        "parts": [
            {
                "id": "lead_guitar",
                "kind": "guitar",
                "name": "Lead guitar",
                "tuning": "guitar-standard"
            },
            {
                "id": "rhythm_guitar",
                "kind": "guitar",
                "name": "Rhythm guitar",
                "tuning": "guitar-standard"
            },
            {
                "id": "bass",
                "kind": "bass",
                "name": "Bass",
                "tuning": "bass-standard"
            },
            {
                "id": "drums",
                "kind": "drums",
                "name": "Drums"
            },
            {
                "id": "winds",
                "kind": "winds",
                "name": "Winds"
            }
        ],
        "operations": []
    },
    "heard": {
        "lead_guitar": "lead_guitar",
        "rhythm_guitar": "rhythm_guitar",
        "bass": "bass",
        "drums": "drums",
        "winds": "other"
    },
    "owners": [
        "bass",
        "lead_guitar"
    ],
    "proposal": {
        "value": {
            "parts": [
                {
                    "id": "lead_guitar",
                    "kind": "guitar",
                    "name": "Lead guitar",
                    "tuning": "guitar-standard"
                },
                {
                    "id": "rhythm_guitar",
                    "kind": "guitar",
                    "name": "Rhythm guitar",
                    "tuning": "guitar-standard"
                },
                {
                    "id": "bass",
                    "kind": "bass",
                    "name": "Bass",
                    "tuning": "bass-standard"
                },
                {
                    "id": "drums",
                    "kind": "drums",
                    "name": "Drums"
                },
                {
                    "id": "winds",
                    "kind": "winds",
                    "name": "Winds"
                }
            ],
            "operations": []
        },
        "uncertain": [
            {
                "about": "empty part",
                "part": "rhythm_guitar",
                "reason": "No reliable notes were found for this instrument."
            }
        ],
        "counts": {
            "lead_guitar": 107,
            "rhythm_guitar": 0,
            "bass": 32,
            "winds": 11,
            "drums": 32
        }
    },
    "confirmed": false,
    "problem": null,
    "barTimes": [
        0.0,
        2.0
    ],
    "notes": [
        {
            "on": 0.0,
            "off": 0.2,
            "pitch": 33,
            "second": null
        },
        {
            "on": 0.25,
            "off": 0.45,
            "pitch": 52,
            "second": null
        }
    ]
} satisfies Question<PartsValue>;

export const partsAnswer = {
    "value": {
        "parts": [
            {
                "id": "lead_guitar",
                "kind": "guitar",
                "name": "Lead guitar",
                "tuning": "guitar-standard"
            },
            {
                "id": "rhythm_guitar",
                "kind": "guitar",
                "name": "Rhythm guitar",
                "tuning": "guitar-standard"
            },
            {
                "id": "bass",
                "kind": "bass",
                "name": "Bass",
                "tuning": "bass-standard"
            },
            {
                "id": "drums",
                "kind": "drums",
                "name": "Drums"
            },
            {
                "id": "winds",
                "kind": "winds",
                "name": "Winds"
            }
        ],
        "operations": []
    },
    "heard": {
        "lead_guitar": "lead_guitar",
        "rhythm_guitar": "rhythm_guitar",
        "bass": "bass",
        "drums": "drums",
        "winds": "other"
    },
    "owners": [
        "bass",
        "lead_guitar"
    ]
} satisfies AnswerView<PartsValue>;

export const consequences = {
    "stages": [
        {
            "name": "separate",
            "title": "Separating instruments",
            "again": false,
            "asks": false
        },
        {
            "name": "lead_rhythm",
            "title": "Separating lead and rhythm guitar",
            "again": false,
            "asks": false
        },
        {
            "name": "lineup",
            "title": "Finding the lineup",
            "again": false,
            "asks": false
        },
        {
            "name": "rhythm",
            "title": "Finding the beat",
            "again": false,
            "asks": false
        },
        {
            "name": "grid",
            "title": "Drawing the bars",
            "again": false,
            "asks": false
        },
        {
            "name": "notes_mix",
            "title": "Transcribing the mix",
            "again": false,
            "asks": false
        },
        {
            "name": "notes_lineup",
            "title": "Transcribing known instruments",
            "again": false,
            "asks": false
        },
        {
            "name": "notes_shifted",
            "title": "Listening a second time",
            "again": false,
            "asks": false
        },
        {
            "name": "notes_stems",
            "title": "Transcribing the stems",
            "again": false,
            "asks": false
        },
        {
            "name": "drum_hits",
            "title": "Transcribing the drums",
            "again": false,
            "asks": false
        },
        {
            "name": "consensus",
            "title": "Combining the results",
            "again": false,
            "asks": false
        },
        {
            "name": "parts",
            "title": "Assigning notes to parts",
            "again": false,
            "asks": false
        },
        {
            "name": "arrange",
            "title": "Writing the tab",
            "again": false,
            "asks": false
        },
        {
            "name": "export",
            "title": "Exporting",
            "again": false,
            "asks": false
        },
        {
            "name": "harmony",
            "title": "Adding the harmony track",
            "again": false,
            "asks": false
        },
        {
            "name": "techniques",
            "title": "Looking for playing techniques",
            "again": false,
            "asks": false
        }
    ],
    "again": false,
    "seconds": 0,
    "edited": false
} satisfies Consequences;

export const score = {
    "source": "sound",
    "score": "0000000000000000",
    "title": "Tune",
    "beatsPerBar": 4,
    "barTimes": [
        0.0,
        2.0
    ],
    "passes": 4,
    "tracks": [
        {
            "id": "lead_guitar",
            "kind": "guitar",
            "name": "Lead guitar",
            "percussion": false,
            "strings": [
                40,
                45,
                50,
                55,
                59,
                64
            ],
            "stem": "lead_guitar"
        },
        {
            "id": "rhythm_guitar",
            "kind": "guitar",
            "name": "Rhythm guitar",
            "percussion": false,
            "strings": [
                40,
                45,
                50,
                55,
                59,
                64
            ],
            "stem": "rhythm_guitar"
        },
        {
            "id": "bass",
            "kind": "bass",
            "name": "Bass",
            "percussion": false,
            "strings": [
                28,
                33,
                38,
                43
            ],
            "stem": "bass"
        },
        {
            "id": "drums",
            "kind": "drums",
            "name": "Drums",
            "percussion": true,
            "strings": null,
            "stem": "drums"
        },
        {
            "id": "winds",
            "kind": "winds",
            "name": "Winds",
            "percussion": false,
            "strings": [
                40,
                45,
                50,
                55,
                59,
                64
            ],
            "stem": "other"
        }
    ],
    "marks": [
        {
            "id": "n17",
            "track": "lead_guitar",
            "bar": 1,
            "tick": 240,
            "pitch": 64,
            "confidence": 0.4,
            "heard": [
                "clean_electric_guitar",
                "clean_electric_guitar"
            ]
        },
        {
            "id": "n35",
            "track": "lead_guitar",
            "bar": 2,
            "tick": 240,
            "pitch": 66,
            "confidence": 0.41,
            "heard": [
                "clean_electric_guitar",
                "clean_electric_guitar"
            ]
        }
    ],
    "candidates": [
        {
            "id": "n56",
            "track": "lead_guitar",
            "bar": 3,
            "tick": 240,
            "length": 480,
            "pitch": 62,
            "confidence": 0.2,
            "heard": [
                "clean_electric_guitar"
            ],
            "unplayable": false
        }
    ],
    "suggestions": [
        {
            "id": "lead_guitar:5:6:60:59",
            "track": "lead_guitar",
            "bar": 5,
            "length": 480,
            "pitch": 59,
            "was": 60,
            "support": 7,
            "of": 8,
            "bars": [
                0,
                1
            ],
            "elsewhere": null,
            "tick": 1440
        }
    ],
    "rejected": [],
    "techniques": []
} satisfies ScoreInfo;

export const versions = [
    {
        "id": "generated",
        "created": null,
        "open": null,
        "outdated": false
    }
] satisfies Version[];

export const references = [
    {
        "id": "1",
        "created": "2026-01-01T00:00:00+00:00",
        "source": "imported",
        "label": "tab.gp from bar 1",
        "bars": [
            1,
            8
        ],
        "start": 0.0,
        "end": 16.0,
        "tracks": [
            "bass",
            "drums",
            "guitar",
            "winds"
        ],
        "count": 182
    }
] satisfies ReferenceInfo[];

export const newSheet = {
    "id": "sheet",
    "title": "Sheet",
    "url": null,
    "source": "sheet",
    "pages": 2,
    "pictures": 0,
    "duration": null,
    "size": 1,
    "mode": "quality",
    "model": "muscriptor",
    "auto": false,
    "stages": [
        {
            "name": "pages",
            "title": "Reading the pages",
            "done": false
        },
        {
            "name": "staves",
            "title": "Finding staves and tracks",
            "done": false
        },
        {
            "name": "notes",
            "title": "Reading the notes",
            "done": false
        },
        {
            "name": "arrange",
            "title": "Writing the tab",
            "done": false
        },
        {
            "name": "export",
            "title": "Exporting",
            "done": false
        }
    ],
    "ready": false,
    "waiting": null,
    "confirmed": [],
    "notes": null,
    "doubtful": null,
    "job": null,
    "after": null,
    "before": 0,
    "startsAt": null,
    "endsAt": null,
    "stopsAt": "tracks",
    "secondsLeft": 1,
    "runProgress": null,
    "stems": [],
    "exports": []
} satisfies Song;

export const askedSheet = {
    "id": "sheet",
    "title": "Printed Title",
    "url": null,
    "source": "sheet",
    "pages": 2,
    "pictures": 0,
    "duration": null,
    "size": 1,
    "mode": "quality",
    "model": "muscriptor",
    "auto": false,
    "stages": [
        {
            "name": "pages",
            "title": "Reading the pages",
            "done": true
        },
        {
            "name": "staves",
            "title": "Finding staves and tracks",
            "done": true
        },
        {
            "name": "notes",
            "title": "Reading the notes",
            "done": false
        },
        {
            "name": "arrange",
            "title": "Writing the tab",
            "done": false
        },
        {
            "name": "export",
            "title": "Exporting",
            "done": false
        }
    ],
    "ready": false,
    "waiting": "tracks",
    "confirmed": [],
    "notes": null,
    "doubtful": null,
    "job": null,
    "after": null,
    "before": 0,
    "startsAt": null,
    "endsAt": null,
    "stopsAt": "tracks",
    "secondsLeft": 1,
    "runProgress": null,
    "stems": [],
    "exports": []
} satisfies Song;

export const tracksQuestion = {
    "value": {
        "tempo": 120,
        "tracks": [
            {
                "id": "t1",
                "name": "Guitar",
                "kind": "guitar",
                "staves": [
                    "s1",
                    "s2"
                ],
                "strings": [
                    40,
                    45,
                    50,
                    55,
                    59,
                    64
                ],
                "capo": 0
            },
            {
                "id": "t2",
                "name": "Piano",
                "kind": "piano",
                "staves": [
                    "s3",
                    "s4"
                ],
                "strings": null,
                "capo": 0
            },
            {
                "id": "t3",
                "name": "Drums",
                "kind": "drums",
                "staves": [
                    "s5"
                ],
                "strings": null,
                "capo": 0
            }
        ]
    },
    "proposal": {
        "value": {
            "tempo": 120,
            "tracks": [
                {
                    "id": "t1",
                    "name": "Guitar",
                    "kind": "guitar",
                    "staves": [
                        "s1",
                        "s2"
                    ],
                    "strings": [
                        40,
                        45,
                        50,
                        55,
                        59,
                        64
                    ],
                    "capo": 0
                },
                {
                    "id": "t2",
                    "name": "Piano",
                    "kind": "piano",
                    "staves": [
                        "s3",
                        "s4"
                    ],
                    "strings": null,
                    "capo": 0
                },
                {
                    "id": "t3",
                    "name": "Drums",
                    "kind": "drums",
                    "staves": [
                        "s5"
                    ],
                    "strings": null,
                    "capo": 0
                }
            ]
        },
        "staves": [
            {
                "id": "s1",
                "kind": "staff",
                "strings": null
            },
            {
                "id": "s2",
                "kind": "tab",
                "strings": 6
            },
            {
                "id": "s3",
                "kind": "staff",
                "strings": null
            },
            {
                "id": "s4",
                "kind": "staff",
                "strings": null
            },
            {
                "id": "s5",
                "kind": "drums",
                "strings": null
            }
        ],
        "assumed": [
            {
                "what": "tempo",
                "track": null,
                "text": "No tempo is printed, so 120 was taken."
            }
        ],
        "picture": {
            "page": 1,
            "top": 30,
            "bottom": 400,
            "staves": {
                "s1": [
                    114,
                    142
                ],
                "s2": [
                    214,
                    242
                ]
            }
        },
        "unsure": [
            0
        ]
    },
    "confirmed": false,
    "problem": null,
    "barTimes": null,
    "notes": null,
    "systems": [
        {
            "page": 1,
            "top": 30,
            "bottom": 400,
            "first": 0,
            "bars": 2
        }
    ]
} satisfies TracksQuestion;

export const sheet = {
    "id": "sheet",
    "title": "Printed Title",
    "url": null,
    "source": "sheet",
    "pages": 2,
    "pictures": 0,
    "duration": 3.0,
    "size": 1,
    "mode": "quality",
    "model": "muscriptor",
    "auto": true,
    "stages": [
        {
            "name": "pages",
            "title": "Reading the pages",
            "done": true
        },
        {
            "name": "staves",
            "title": "Finding staves and tracks",
            "done": true
        },
        {
            "name": "notes",
            "title": "Reading the notes",
            "done": true
        },
        {
            "name": "arrange",
            "title": "Writing the tab",
            "done": true
        },
        {
            "name": "export",
            "title": "Exporting",
            "done": true
        }
    ],
    "ready": true,
    "waiting": null,
    "confirmed": [],
    "notes": 18,
    "doubtful": 1,
    "job": null,
    "after": null,
    "before": 0,
    "startsAt": null,
    "endsAt": null,
    "stopsAt": null,
    "secondsLeft": 1,
    "runProgress": null,
    "stems": [],
    "exports": []
} satisfies Song;

export const sheetScore = {
    "source": "sheet",
    "score": "0000000000000000",
    "title": "Printed Title",
    "beatsPerBar": 4,
    "barTimes": [
        0,
        2.0
    ],
    "times": [
        [
            4,
            4
        ],
        [
            2,
            4
        ]
    ],
    "passes": 0,
    "tracks": [
        {
            "id": "t1",
            "kind": "guitar",
            "name": "Guitar",
            "percussion": false,
            "strings": [
                40,
                45,
                50,
                55,
                59,
                64
            ],
            "stem": null
        },
        {
            "id": "t2",
            "kind": "piano",
            "name": "Piano",
            "percussion": false,
            "strings": null,
            "stem": null
        },
        {
            "id": "t3",
            "kind": "drums",
            "name": "Drums",
            "percussion": true,
            "strings": null,
            "stem": null
        }
    ],
    "marks": [],
    "candidates": [],
    "suggestions": [],
    "rejected": [],
    "techniques": [],
    "doubts": [
        {
            "id": "d1",
            "track": "t1",
            "bar": 1,
            "reason": "sign",
            "text": "An unknown sign.",
            "tick": 960
        }
    ],
    "repeats": true,
    "assumed": [
        {
            "what": "tempo",
            "track": null,
            "text": "No tempo is printed, so 120 was taken."
        }
    ],
    "pages": [
        {
            "width": 595.0,
            "height": 842.0
        },
        {
            "width": 595.0,
            "height": 842.0
        }
    ],
    "places": [
        {
            "page": 1,
            "top": 30,
            "bottom": 400,
            "x0": 60,
            "x1": 300,
            "number": 1,
            "tracks": {
                "t1": [
                    214,
                    342
                ]
            }
        },
        {
            "page": 1,
            "top": 30,
            "bottom": 400,
            "x0": 300,
            "x1": 540,
            "number": 2,
            "tracks": {
                "t1": [
                    214,
                    342
                ]
            }
        }
    ]
} satisfies SheetScoreInfo;

export const nobody = {
    "server": true,
    "remote": true,
    "name": null,
    "admin": false,
    "again": null
} satisfies Me;

export const theAdmin = {
    "server": true,
    "remote": false,
    "name": "admin",
    "admin": true,
    "again": "with make server"
} satisfies Me;

export const invited = {
    "link": "https://studio.example.ts.net/#/invite/x",
    "secret": "x"
} satisfies Invited;

export const adminState = {
    "card": {
        "name": "NVIDIA GeForce RTX 3090",
        "total": 1,
        "used": 9663676416,
        "busy": 40
    },
    "memory": {
        "used": 8589934592,
        "total": 1
    },
    "processor": 10,
    "places": 1,
    "choices": [
        1,
        2
    ],
    "paused": true,
    "queue": [
        {
            "number": 1,
            "user": "marta",
            "song": "tune",
            "title": "Tune",
            "bars": null,
            "job": {
                "state": "queued",
                "active": true,
                "waits": {
                    "for": "paused"
                },
                "stage": null,
                "fraction": 0.0,
                "message": "",
                "error": null,
                "seconds": {},
                "device": null,
                "download": null
            },
            "step": null,
            "startsAt": 1,
            "endsAt": 1
        }
    ]
} satisfies AdminState;

export const accuracy = {
    "latest": [
        {
            "user": "marta",
            "song": "tune",
            "ended": 1,
            "expected": 100,
            "took": 110,
            "right": true
        }
    ],
    "right": 1,
    "all": 1,
    "lately": 1
} satisfies Accuracy;

export const people = {
    "disk": {
        "free": 1,
        "total": 1,
        "floor": 5000000000
    },
    "models": 1,
    "address": "https://studio.example.ts.net",
    "adminFromElsewhere": true,
    "people": [
        {
            "name": "admin",
            "disabled": false,
            "made": 1,
            "seen": null,
            "space": 20000000000,
            "active": true,
            "invited": null,
            "songs": [],
            "size": 1,
            "over": false,
            "results": 0
        },
        {
            "name": "marta",
            "disabled": false,
            "made": 1,
            "seen": 1,
            "space": 20000000000,
            "active": true,
            "invited": null,
            "songs": [
                {
                    "id": "tune",
                    "title": "Tune",
                    "size": 1,
                    "results": 0,
                    "changed": 1,
                    "failed": false,
                    "log": false,
                    "busy": false
                }
            ],
            "size": 1,
            "over": false,
            "results": 0
        }
    ]
} satisfies People;

export const log = [
    {
        "time": 1,
        "who": "marta",
        "what": "accepted the invitation",
        "about": "from testclient"
    },
    {
        "time": 1,
        "who": "admin",
        "what": "added",
        "about": "marta"
    },
    {
        "time": 1,
        "who": "admin",
        "what": "set the address",
        "about": "studio.example.ts.net"
    }
] satisfies LogEntry[];

export const runLog = {
    "error": null,
    "lines": []
} satisfies RunLog;

export const spans = [[0, "less than a minute"], [49, "less than a minute"], [50, "about 1 minute"], [89, "about 1 minute"], [91, "about 2 minutes"], [150, "about 3 minutes"], [5369, "about 89 minutes"], [5370, "about 1.5 hours"], [8100, "about 2.5 hours"], [9100, "about 2.5 hours"], [36000, "about 10 hours"]] satisfies [number, string][];
