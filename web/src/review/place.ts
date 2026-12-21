/**
 * Adding, removing and moving notes at a place in a bar. A part has one voice,
 * as the pipeline writes it: a new note ends the one that sounds before it.
 * Callers normalise the score afterwards (EditorController.transact does).
 */
import * as alphaTab from "@coderline/alphatab";
import { beatTicks } from "../editor/normalize.ts";
import { EditorValidationError } from "../editor/validation.ts";
import { type Bar, type Beat, beatsOf, continuations, type Note, pitchOf, type Score, setPitch, type Staff, staffOf } from "./notes.ts";

const QUARTER = 960;
export const MAX_FRET = 24;
/** How far a hand reaches, in frets. */
const REACH = 5;
/** Rests shorter than an eighth make a tab hard to read; the note before takes their place. */
const SHORTEST_REST = QUARTER / 2;

export interface NewNote {
    tick: number;
    length: number;
    pitch: number;
}

// --- rhythm ---

/** Lengths that can be written as one note: ticks, value, dots, triplet. */
type Written = [ticks: number, value: number, dots: number, triplet: boolean];
const LENGTHS: Written[] = [
    [3840, 1, 0, false],
    [2880, 2, 1, false],
    [1920, 2, 0, false],
    [1440, 4, 1, false],
    [960, 4, 0, false],
    [720, 8, 1, false],
    [640, 4, 0, true],
    [480, 8, 0, false],
    [360, 16, 1, false],
    [320, 8, 0, true],
    [240, 16, 0, false],
    [160, 16, 0, true],
    [120, 32, 0, false],
    [80, 32, 0, true],
    [60, 64, 0, false],
];
/** The quarters of a bar that are divided in three. */
type Triplets = Set<number>;
const quarterOf = (tick: number) => Math.floor(tick / QUARTER + 0.001);

/** Cut a length into written values that show where the beats are. */
function values(start: number, length: number, triplets: Triplets): Written[] {
    const result: Written[] = [];
    let at = Math.round(start);
    let left = Math.round(length);
    while (left > 0) {
        const onBeat = at % QUARTER === 0;
        const room = onBeat ? left : Math.min(left, QUARTER - (at % QUARTER));
        const three = room < QUARTER && (triplets.has(quarterOf(at)) || room % 60 !== 0);
        const found = LENGTHS.find(([ticks, , , triplet]) => ticks <= room && (ticks >= QUARTER ? onBeat : triplet === three));
        if (!found) {
            throw new EditorValidationError("This note does not fit the rhythm of its bar. Change the durations around it first.");
        }
        result.push(found);
        at += found[0];
        left -= found[0];
    }
    return result;
}

function write(beat: Beat, [, value, dots, triplet]: Written): void {
    beat.duration = value;
    beat.dots = dots;
    beat.tupletNumerator = triplet ? 3 : -1;
    beat.tupletDenominator = triplet ? 2 : -1;
}

function newBeat(near: Beat, length: Written): Beat {
    const beat = new alphaTab.model.Beat();
    write(beat, length);
    beat.voice = near.voice;
    return beat;
}

function copyNote(note: Note, tied: boolean): Note {
    const copy = new alphaTab.model.Note();
    copy.string = note.string;
    copy.fret = note.fret;
    copy.octave = note.octave;
    copy.tone = note.tone;
    copy.percussionArticulation = note.percussionArticulation;
    copy.isTieDestination = tied;
    return copy;
}

interface Place {
    /** The beat that sounds there, and where it starts. */
    index: number;
    start: number;
    /** The tick, moved to the nearest one that the rhythm of this beat can show. */
    exact: number;
    triplets: Triplets;
    /** The chord that starts exactly there, if any. */
    chord: Beat | null;
}

/** Beat starts are summed here; alphaTab's own are out of date during an edit. */
function locate(bar: Bar, tick: number): Place {
    const beats = beatsOf(bar);
    const starts: number[] = [];
    const triplets: Triplets = new Set();
    let at = 0;
    for (const beat of beats) {
        starts.push(at);
        if (beat.hasTuplet) {
            triplets.add(quarterOf(at));
        }
        at += beatTicks(beat);
    }
    const step = triplets.has(quarterOf(tick)) ? QUARTER / 3 : QUARTER / 8;
    const exact = Math.round(tick / step) * step;
    const index = Math.max(0, starts.findLastIndex((s) => s <= exact + 1));
    const chord = Math.abs(exact - starts[index]) < 1 && !beats[index].isRest ? beats[index] : null;
    return { index, start: starts[index], exact, triplets, chord };
}

/** Make an empty beat inside a longer note or a rest, about as long as asked. */
function openBeat(bar: Bar, tick: number, length: number): Beat {
    const beats = beatsOf(bar);
    if (beats.every((b) => b.isRest)) {
        // A whole-bar rest can be written with any value.
        const pieces = values(0, bar.masterBar.calculateDuration(), new Set());
        const [near] = beats;
        beats.splice(0, beats.length, ...pieces.map((p) => newBeat(near, p)));
    }
    const { index, start, exact, triplets } = locate(bar, tick);
    const beat = beats[index];
    const unit = triplets.has(quarterOf(exact)) ? QUARTER / 3 : QUARTER / 4;
    const wanted = Math.max(1, Math.round(length / unit)) * unit;

    // Free space: the end of this beat, and the rests after it while they are needed.
    const keep = Math.max(0, exact - start);
    let space = beatTicks(beat) - keep;
    if (space < 1) {
        throw new EditorValidationError("This bar is too short for a note here.");
    }
    let after = index + 1;
    while (space < wanted && beats[after]?.isRest) {
        space += beatTicks(beats[after++]);
    }

    for (const tied of beat.notes.flatMap(continuations)) {
        tied.beat.removeNote(tied);
    }
    const kept = keep ? values(start, keep, triplets) : [];
    const whole = values(exact, space, triplets);
    const [asked] = values(exact, Math.min(wanted, space), triplets);
    const mine = whole.length === 1 && space - asked[0] < SHORTEST_REST ? whole[0] : asked;
    const rests = values(exact + mine[0], space - mine[0], triplets);

    const made = newBeat(beat, mine);
    const head = kept.map((piece, i) => {
        if (i === 0) {
            write(beat, piece);
            return beat;
        }
        const next = newBeat(beat, piece);
        beat.notes.forEach((note) => next.addNote(copyNote(note, true)));
        return next;
    });
    beats.splice(index, after - index, ...head, made, ...rests.map((r) => newBeat(beat, r)));
    return made;
}

/** One rest for a bar that lost its last note. */
export function tidy(bar: Bar): void {
    const beats = beatsOf(bar);
    if (beats.length > 1 && beats.every((b) => b.isRest)) {
        beats.splice(1);
        write(beats[0], LENGTHS[0]);
    }
}

// --- strings ---

export interface Position {
    string: number;
    fret: number;
}

/** Pitches of the open strings, highest first, as alphaTab keeps them. String 1 is the lowest. */
type Strings = Pick<Staff, "tuning">;

/** Every place where a pitch can be played, from the lowest fret. */
export function positions({ tuning }: Strings, pitch: number): Position[] {
    return tuning
        .map((_, i) => ({ string: i + 1, fret: pitch - tuning[tuning.length - 1 - i] }))
        .filter((p) => p.fret >= 0 && p.fret <= MAX_FRET)
        .sort((a, b) => a.fret - b.fret);
}

const pressed = (places: Position[]) => places.map((p) => p.fret).filter((f) => f > 0);
const middle = (frets: number[], otherwise: number) => (frets.length ? frets.reduce((a, b) => a + b) / frets.length : otherwise);
function span(places: Position[]): number {
    const frets = pressed(places);
    return frets.length ? Math.max(...frets) - Math.min(...frets) : 0;
}

/**
 * The easiest way to play pitches on different strings, close to where the hand
 * is. Notes in ``fixed`` stay where they are.
 */
export function fingering(staff: Strings, pitches: number[], near: number, fixed: Position[] = []): Position[] | null {
    let best: Position[] | null = null;
    let cost = Infinity;
    const search = (index: number, chosen: Position[]) => {
        if (index === pitches.length) {
            const at = middle(pressed(chosen), near);
            const total = span(chosen) * 2 + Math.abs(at - near) + Math.max(0, at - 12);
            if (span(chosen) <= REACH && total < cost) {
                [best, cost] = [chosen.slice(fixed.length), total];
            }
            return;
        }
        for (const place of positions(staff, pitches[index])) {
            if (!chosen.some((c) => c.string === place.string)) {
                search(index + 1, [...chosen, place]);
            }
        }
    };
    search(0, fixed);
    return best;
}

/** Write a note, and what prolongs it, at another place of the same pitch. */
export function rewrite(note: Note, { string, fret }: Position): void {
    for (const n of [note, ...continuations(note)]) {
        const { noteStringLookup } = n.beat;
        if (noteStringLookup.get(n.string) === n) {
            noteStringLookup.delete(n.string);
        }
        n.string = string;
        n.fret = fret;
        noteStringLookup.set(string, n);
    }
}

/** The fret where the hand is before a beat. */
function handBefore(beat: Beat | null): number {
    for (let n = 0; beat && n < 8; beat = beat.previousBeat, n++) {
        const frets = beat.notes.map((note) => note.fret).filter((f) => f > 0);
        if (frets.length) {
            return middle(frets, 3);
        }
    }
    return 3;
}

// --- notes ---

/** How to add pitches to a chord: places for the new notes, and for the old ones when they must move. */
interface Plan {
    pitches: number[];
    places: Position[];
    old: Position[] | null;
}

/** Nothing is changed here, so a note that cannot be played leaves the tab as it was. */
function plan(staff: Staff, chord: Note[], pitches: number[], near: number): Plan {
    const present = new Set(chord.map(pitchOf));
    const wanted = [...new Set(pitches)].filter((p) => !present.has(p));
    if (!staff.tuning.length) {
        if (staff.isPercussion && wanted.some((p) => !staff.track.percussionArticulations.some((a) => a.outputMidiNumber === p))) {
            throw new EditorValidationError("This drum sound is not part of the track.");
        }
        return { pitches: wanted, places: [], old: null };
    }
    if (wanted.some((p) => !positions(staff, p).length)) {
        throw new EditorValidationError("This note is outside the range of the instrument.");
    }
    const fixed = chord.map((n) => ({ string: n.string, fret: n.fret }));
    const hand = middle(pressed(fixed), near);
    const places = fingering(staff, wanted, hand, fixed);
    if (places) {
        return { pitches: wanted, places, old: null };
    }
    const all = fingering(staff, [...chord.map(pitchOf), ...wanted], hand);
    if (!all) {
        throw new EditorValidationError("One hand cannot play this note with the others. Remove or move one of them first.");
    }
    return { pitches: wanted, places: all.slice(chord.length), old: all.slice(0, chord.length) };
}

function apply(beat: Beat, staff: Staff, { pitches, places, old }: Plan): void {
    const chord = [...beat.notes];
    old?.forEach((place, i) => rewrite(chord[i], place));
    pitches.forEach((pitch, i) => {
        const note = new alphaTab.model.Note();
        if (staff.tuning.length) {
            note.string = places[i].string;
            note.fret = places[i].fret;
        } else {
            setPitch(note, staff, pitch);
        }
        beat.addNote(note);
    });
    beat.isEmpty = false;
}

/** Add notes that start together. Returns the beat that holds them. */
export function placeNotes(score: Score, track: number, bar: number, notes: NewNote[], touched: Set<Bar>): Beat {
    const staff = staffOf(score, track);
    const target = staff.bars[bar];
    const { tick } = notes[0];
    if (!target || tick >= target.masterBar.calculateDuration()) {
        throw new EditorValidationError("This place does not exist in the tab any more.");
    }
    const { chord, index } = locate(target, tick);
    const how = plan(staff, chord?.notes ?? [], notes.map((n) => n.pitch), handBefore(beatsOf(target)[index]));
    touched.add(target);
    const beat = chord ?? openBeat(target, tick, Math.max(...notes.map((n) => n.length)));
    apply(beat, staff, how);
    return beat;
}

/** Give a part other strings. The sound stays the same, the frets are written again. */
export function retune(score: Score, track: number, tuning: number[], touched: Set<Bar>): void {
    const staff = staffOf(score, track);
    const chosen = new Map<Note, Position>();
    let hand = 3;
    let lost = 0;
    for (const beat of staff.bars.flatMap(beatsOf)) {
        const struck = beat.notes.filter((n) => !n.isTieDestination);
        // Tied notes were placed together with the note they prolong.
        const held = beat.notes.flatMap((n) => (n.isTieDestination ? (chosen.get(n) ?? []) : []));
        const places = struck.length ? (fingering({ tuning }, struck.map(pitchOf), hand, held) ?? fingering({ tuning }, struck.map(pitchOf), hand)) : [];
        if (!places) {
            lost += struck.length;
            continue;
        }
        struck.forEach((note, i) => [note, ...continuations(note)].forEach((n) => chosen.set(n, places[i])));
        hand = middle(pressed(places), hand);
    }
    if (lost) {
        throw new EditorValidationError(`${lost === 1 ? "One note" : `${lost} notes`} cannot be played with this tuning. Nothing was changed.`);
    }
    staff.stringTuning.tunings = [...tuning];
    for (const beat of staff.bars.flatMap(beatsOf)) {
        touched.add(beat.voice.bar);
        beat.noteStringLookup.clear();
        for (const note of beat.notes) {
            Object.assign(note, chosen.get(note));
            beat.noteStringLookup.set(note.string, note);
        }
    }
}

/** Remove a note and what prolongs it. */
export function removeNote(note: Note, touched: Set<Bar>): void {
    for (const n of [...continuations(note), note]) {
        const { beat } = n;
        beat.removeNote(n);
        touched.add(beat.voice.bar);
        tidy(beat.voice.bar);
    }
}

export interface Moved {
    moved: Note[];
    /** Notes that stay, because the other instrument cannot play them there. */
    left: number;
}

/** Give notes to another part. Pitch and place stay the same. */
export function moveNotes(score: Score, notes: Note[], target: number, touched: Set<Bar>): Moved {
    const staff = staffOf(score, target);
    const wanted = new Set(notes.filter((n) => !n.isTieDestination));
    const moved: Note[] = [];
    const bars = [...new Set([...wanted].map((n) => n.beat.voice.bar))].sort((a, b) => a.index - b.index);
    for (const from of bars) {
        const to = staff.bars[from.index];
        touched.add(to);
        if (beatsOf(to).every((b) => b.isRest)) {
            copyRhythm(from, to);
        }
        beatsOf(from).forEach((beat, i) => {
            const tick = beatsOf(from)
                .slice(0, i)
                .reduce((sum, b) => sum + beatTicks(b), 0);
            for (const note of beat.notes.filter((n) => wanted.has(n))) {
                if (copyInto(to, tick, note)) {
                    moved.push(note);
                }
            }
        });
        tidy(to);
    }
    for (const note of moved) {
        removeNote(note, touched);
    }
    return { moved, left: wanted.size - moved.length };
}

/** Write one note with its whole sound, up to the bar line. False when it cannot be played. */
function copyInto(to: Bar, tick: number, note: Note): boolean {
    const { staff } = to;
    const sound = [note, ...continuations(note)].filter((n) => n.beat.voice.bar === note.beat.voice.bar).map((n) => beatTicks(n.beat));
    const { chord, index } = locate(to, tick);
    let how: Plan;
    try {
        how = plan(staff, chord?.notes ?? [], [pitchOf(note)], handBefore(beatsOf(to)[index]));
    } catch {
        return false;
    }
    // When the beats have the same lengths, the ties are copied too.
    const beats = beatsOf(to);
    const fits = sound.every((ticks, i) => {
        const beat = beats[index + i];
        return beat && Math.abs(beatTicks(beat) - ticks) < 1 && (i === 0 || beat.notes.every((n) => n.isTieDestination));
    });
    const first = chord ?? (fits ? beats[index] : openBeat(to, tick, sound.reduce((a, b) => a + b)));
    const known = new Set(first.notes);
    apply(first, staff, how);
    const added = first.notes.find((n) => !known.has(n));
    if (fits && added) {
        sound.slice(1).forEach((_, i) => {
            beats[index + 1 + i].addNote(copyNote(added, true));
            beats[index + 1 + i].isEmpty = false;
        });
    }
    return true;
}

/** An empty bar takes the rhythm of the notes that move into it. */
function copyRhythm(from: Bar, to: Bar): void {
    const [near] = beatsOf(to);
    const copies = beatsOf(from).map((beat) => {
        const copy = new alphaTab.model.Beat();
        copy.duration = beat.duration;
        copy.dots = beat.dots;
        copy.tupletNumerator = beat.tupletNumerator;
        copy.tupletDenominator = beat.tupletDenominator;
        copy.voice = near.voice;
        return copy;
    });
    beatsOf(to).splice(0, beatsOf(to).length, ...copies);
}
