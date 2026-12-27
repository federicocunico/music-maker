/**
 * Beat-level mutations. Pure model operations — callers run normalizeScore()
 * afterwards to pad bars and recompute derived state.
 */
import * as alphaTab from "@coderline/alphatab";

type Beat = alphaTab.model.Beat;
type Note = alphaTab.model.Note;
type Voice = alphaTab.model.Voice;

export function setBeatDuration(beat: Beat, duration: alphaTab.model.Duration): void {
    beat.duration = duration;
}

export function setBeatDots(beat: Beat, dots: 0 | 1 | 2): void {
    beat.dots = dots;
}

/** Turn the beat into a rest by removing all of its notes. */
export function makeRest(beat: Beat): void {
    for (const note of [...beat.notes]) {
        beat.removeNote(note);
    }
}

/** Insert a new rest beat at `index`, shifting later beats right. */
export function insertBeatAt(voice: Voice, index: number, duration: alphaTab.model.Duration): Beat {
    const beat = new alphaTab.model.Beat();
    beat.duration = duration;
    voice.beats.splice(index, 0, beat);
    beat.voice = voice;
    return beat;
}

/** Remove the beat at `index`. The voice may become empty; normalization re-pads it. */
export function deleteBeat(voice: Voice, index: number): void {
    voice.beats.splice(index, 1);
}

/** Which note it is. Another part can have other strings, or its drums in another order. */
const WHICH = ["string", "fret", "octave", "tone", "percussionArticulation"] as const satisfies readonly (keyof Note)[];
/** How a note is played and written, which is the same in every part. */
const HOW = [
    "isPalmMute",
    "isLetRing",
    "isStaccato",
    "isGhost",
    "isDead",
    "isLeftHandTapped",
    "isHammerPullOrigin",
    "vibrato",
    "accentuated",
    "dynamics",
    "harmonicType",
    "harmonicValue",
    "slideInType",
    "slideOutType",
    "bendType",
    "bendStyle",
    "isContinuedBend",
    "trillValue",
    "trillSpeed",
    "ornament",
    "leftHandFinger",
    "rightHandFinger",
    "showStringNumber",
    "accidentalMode",
    "durationPercent",
    "isVisible",
] as const satisfies readonly (keyof Note)[];
const BEAT = [
    "duration",
    "dots",
    "tupletNumerator",
    "tupletDenominator",
    "graceType",
    "tap",
    "slap",
    "pop",
    "slashed",
    "deadSlapped",
    "pickStroke",
    "brushType",
    "brushDuration",
    "rasgueado",
    "golpe",
    "isLegatoOrigin",
    "whammyBarType",
    "whammyStyle",
    "isContinuedWhammy",
    "vibrato",
    "fade",
    "crescendo",
    "dynamics",
    "wahPedal",
    "ottava",
    "barreFret",
    "barreShape",
    "chordId",
    "text",
    "showTimer",
    "timer",
    "overrideDisplayDuration",
    "invertBeamDirection",
    "preferredBeamDirection",
    "beamingMode",
] as const satisfies readonly (keyof Beat)[];

const pick = <T, K extends keyof T>(from: T, keys: readonly K[]) => Object.fromEntries(keys.map((k) => [k, from[k]])) as Pick<T, K>;

interface Point {
    offset: number;
    value: number;
}
const points = (list: Point[] | null) => list?.map(({ offset, value }) => ({ offset, value })) ?? [];
const point = ({ offset, value }: Point) => new alphaTab.model.BendPoint(offset, value);

type How = Pick<Note, (typeof HOW)[number]> & { bendPoints: Point[] };
export type NoteData = Pick<Note, (typeof WHICH)[number] | "isTieDestination"> & How;

/** Plain-JSON snapshot of a beat for copy/paste: all that is written in it, and nothing that follows from its place. */
export type BeatData = Pick<Beat, (typeof BEAT)[number]> & {
    lyrics: string[] | null;
    whammyBarPoints: Point[];
    tremolo: { marks: number; style: alphaTab.model.TremoloPickingStyle } | null;
    notes: NoteData[];
};

const howPlayed = (note: Note): How => ({ ...pick(note, HOW), bendPoints: points(note.bendPoints) });

function playAs(note: Note, { bendPoints, ...how }: How): void {
    Object.assign(note, how);
    note.bendPoints = null;
    bendPoints.forEach((p) => note.addBendPoint(point(p)));
}

/** Play a note as another one is played, when it has moved to another part. */
export function copyPlaying(from: Note, to: Note): void {
    playAs(to, howPlayed(from));
}

export function serializeBeat(beat: Beat): BeatData {
    const { tremoloPicking: tremolo } = beat;
    return {
        ...pick(beat, BEAT),
        lyrics: beat.lyrics && [...beat.lyrics],
        whammyBarPoints: points(beat.whammyBarPoints),
        tremolo: tremolo ? { marks: tremolo.marks, style: tremolo.style } : null,
        notes: beat.notes.map((note) => ({ ...pick(note, WHICH), isTieDestination: note.isTieDestination, ...howPlayed(note) })),
    };
}

/** Overwrite `beat` with a previously serialized beat (paste). */
export function applyBeatData(beat: Beat, { notes, lyrics, whammyBarPoints, tremolo, ...written }: BeatData): void {
    Object.assign(beat, written);
    if (beat.chordId && !beat.voice.bar.staff.hasChord(beat.chordId)) {
        beat.chordId = null; // the diagram belongs to the other part
    }
    beat.lyrics = lyrics && [...lyrics];
    beat.whammyBarPoints = null;
    whammyBarPoints.forEach((p) => beat.addWhammyBarPoint(point(p)));
    beat.tremoloPicking = undefined;
    if (tremolo) {
        beat.tremoloPicking = Object.assign(new alphaTab.model.TremoloPickingEffect(), tremolo);
    }

    for (const note of [...beat.notes]) {
        beat.removeNote(note);
    }
    for (const { string, fret, octave, tone, percussionArticulation, isTieDestination, ...how } of notes) {
        const note = new alphaTab.model.Note();
        Object.assign(note, { string, fret, octave, tone, percussionArticulation, isTieDestination });
        playAs(note, how);
        beat.addNote(note);
        beat.isEmpty = false;
    }
}
