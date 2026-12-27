/**
 * Musical correctness rules enforced before mutations run.
 * Hard violations throw EditorValidationError and the transaction is rejected.
 */
import * as alphaTab from "@coderline/alphatab";

type Beat = alphaTab.model.Beat;
type Note = alphaTab.model.Note;
type Staff = alphaTab.model.Staff;

export const MAX_FRET = 30;

export class EditorValidationError extends Error {
    constructor(message: string) {
        super(message);
        this.name = "EditorValidationError";
    }
}

export function assertFret(fret: number): void {
    if (!Number.isInteger(fret) || fret < 0 || fret > MAX_FRET) {
        throw new EditorValidationError(`Invalid fret ${fret} (expected an integer 0..${MAX_FRET})`);
    }
}

export function assertString(staff: Staff, string: number): void {
    const stringCount = staff.tuning.length;
    if (stringCount === 0) {
        throw new EditorValidationError("This part has no strings. Use Higher, Lower or Add a note instead.");
    }
    if (!Number.isInteger(string) || string < 1 || string > stringCount) {
        throw new EditorValidationError(`Invalid string ${string} (staff has ${stringCount} strings)`);
    }
}

/**
 * How often a string is struck twice at one moment, by two voices. Only the first voice is
 * edited, so an edit there must not add one; what a file came with stays.
 */
export function struckTwice(score: alphaTab.model.Score): number {
    let count = 0;
    for (const bar of score.tracks.flatMap((t) => t.staves).flatMap((s) => (s.tuning.length ? s.bars : []))) {
        const voices = bar.voices.filter((v) => v.beats.some((b) => b.notes.length));
        if (voices.length < 2) {
            continue;
        }
        const struck = voices.flatMap((v) => v.beats).flatMap((b) => b.notes.map((n) => `${Math.round(b.playbackStart)}:${n.string}`));
        count += struck.length - new Set(struck).size;
    }
    return count;
}

/**
 * Find the note a tie on `string` would connect back to: the nearest previous
 * beat (walking the song-wide beat chain, across bars) with a note on that string.
 */
export function findTieOriginNote(beat: Beat, string: number): Note | null {
    let current: Beat | null = beat.previousBeat;
    while (current) {
        const note = current.getNoteOnString(string);
        if (note) {
            return note;
        }
        current = current.previousBeat;
    }
    return null;
}
