/** Reading notes of any kind of part: frets, plain pitches, or drums. */
import * as alphaTab from "@coderline/alphatab";

export type Score = alphaTab.model.Score;
export type Staff = alphaTab.model.Staff;
export type Bar = alphaTab.model.Bar;
export type Beat = alphaTab.model.Beat;
export type Note = alphaTab.model.Note;

/** The pitch as it sounds, or the drum sound. It matches the marks from the pipeline. */
export function pitchOf(note: Note): number {
    const staff = note.beat.voice.bar.staff;
    if (staff.isPercussion) {
        return staff.track.percussionArticulations[note.percussionArticulation]?.outputMidiNumber ?? -1;
    }
    return note.realValueWithoutHarmonic;
}

export function setPitch(note: Note, staff: Staff, pitch: number): void {
    if (staff.isPercussion) {
        note.percussionArticulation = staff.track.percussionArticulations.findIndex((a) => a.outputMidiNumber === pitch);
    } else {
        note.octave = Math.floor(pitch / 12);
        note.tone = pitch % 12;
    }
}

export function staffOf(score: Score, track: number): Staff {
    return score.tracks[track].staves[0];
}

/** The beats that can hold notes. Other voices are left alone. */
export function beatsOf(bar: Bar): Beat[] {
    return bar.voices[0].beats;
}

/** What the voices that are only read here strike at a moment of a bar. The same hand plays it. */
export function besides(bar: Bar, tick: number): Note[] {
    return bar.voices.slice(1).flatMap((voice) => voice.beats.filter((b) => Math.abs(b.playbackStart - tick) < 2).flatMap((b) => b.notes));
}

export function findNote(score: Score, track: number, bar: number, tick: number, pitch: number): Note | null {
    const found = staffOf(score, track)?.bars[bar];
    const beat = found && beatsOf(found).find((b) => Math.abs(b.playbackStart - tick) < 2);
    return beat?.notes.find((n) => pitchOf(n) === pitch && !n.isTieDestination) ?? null;
}

/** The tied notes that only prolong this one. */
export function continuations(note: Note): Note[] {
    const result: Note[] = [];
    const pitch = pitchOf(note);
    let beat = note.beat.nextBeat;
    while (beat) {
        const next = beat.notes.find((n) => n.isTieDestination && pitchOf(n) === pitch);
        if (!next) {
            break;
        }
        result.push(next);
        beat = beat.nextBeat;
    }
    return result;
}

/** Drums by the MIDI number they are heard with, named as Guitar Pro does. A recording gives nine of them, a sheet can have any. */
const PIECES: Record<number, string> = {
    35: "Second kick",
    36: "Kick",
    37: "Side stick",
    38: "Snare",
    39: "Hand clap",
    40: "Electric snare",
    41: "Lowest tom",
    42: "Closed hi-hat",
    43: "Low tom",
    44: "Pedal hi-hat",
    45: "Low mid tom",
    46: "Open hi-hat",
    47: "Mid tom",
    48: "High mid tom",
    49: "Crash",
    50: "High tom",
    51: "Ride",
    52: "China",
    53: "Ride bell",
    54: "Tambourine",
    55: "Splash",
    56: "Cowbell",
    57: "Second crash",
    58: "Vibraslap",
    59: "Second ride",
    60: "High bongo",
    61: "Low bongo",
    62: "Muted conga",
    63: "High conga",
    64: "Low conga",
    65: "High timbale",
    66: "Low timbale",
    67: "High agogo",
    68: "Low agogo",
    69: "Cabasa",
    70: "Maraca",
    71: "High whistle",
    72: "Low whistle",
    73: "Short guiro",
    74: "Long guiro",
    75: "Claves",
    76: "High wood block",
    77: "Low wood block",
    78: "Muted cuica",
    79: "Cuica",
    80: "Muted triangle",
    81: "Triangle",
    82: "Shaker",
    83: "Jingle bell",
    84: "Bell tree",
    85: "Castanets",
    86: "Surdo",
    87: "Muted surdo",
};
/** Those of most drum kits, by how often they are played: kick and snare, hi-hats, toms from the highest, cymbals. */
const KIT = [36, 38, 37, 42, 46, 44, 50, 48, 47, 45, 43, 41, 49, 57, 51, 53, 59, 55, 52];

/** The sounds that a drum part has: those of a kit, and the rest by their names. */
export function drumsOf(track: alphaTab.model.Track): { kit: number[]; more: number[] } {
    const all = [...new Set(track.percussionArticulations.map((a) => a.outputMidiNumber))];
    const name = (pitch: number) => noteName(pitch, true);
    return {
        kit: KIT.filter((pitch) => all.includes(pitch)),
        more: all.filter((pitch) => !KIT.includes(pitch)).sort((a, b) => name(a).localeCompare(name(b))),
    };
}

const NAMES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"];

/** C4 is the middle C. */
export function noteName(pitch: number, percussion: boolean, octave = true): string {
    if (percussion) {
        return PIECES[pitch] ?? `Sound ${pitch}`;
    }
    return NAMES[((pitch % 12) + 12) % 12] + (octave ? String(Math.floor(pitch / 12) - 1) : "");
}

/** Where in a bar a tick falls, as a musician counts it: "2 and a half". */
export function beatName(tick: number, denominator = 4): string {
    const size = 3840 / denominator;
    const beat = Math.floor(tick / size + 0.001) + 1;
    const rest = tick / size - beat + 1;
    const parts: [number, string][] = [
        [0, ""],
        [0.25, " and a quarter"],
        [1 / 3, " and a third"],
        [0.5, " and a half"],
        [2 / 3, " and two thirds"],
        [0.75, " and three quarters"],
    ];
    const near = parts.reduce((a, b) => (Math.abs(b[0] - rest) < Math.abs(a[0] - rest) ? b : a));
    return `${beat}${near[1]}`;
}
