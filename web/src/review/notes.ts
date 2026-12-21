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

const PIECES: Record<number, string> = {
    36: "Kick",
    38: "Snare",
    42: "Closed hi-hat",
    46: "Open hi-hat",
    43: "Low tom",
    47: "Mid tom",
    50: "High tom",
    49: "Crash",
    51: "Ride",
};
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
