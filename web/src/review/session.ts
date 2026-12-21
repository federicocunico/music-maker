/**
 * An open tab: the score, what is still in doubt, and every way to change them.
 * Doubts and left-out notes live beside the score, because Guitar Pro files have
 * no place for them. They are undone together with the score.
 */
import type * as alphaTab from "@coderline/alphatab";
import { reactive } from "vue";
import type { Candidate, Mark, Review, SyncPoint } from "../api.ts";
import { stringOf } from "../editor/EditorCursor.ts";
import { type CommandResult, EditorController } from "../editor/EditorController.ts";
import { deleteBar, insertBar } from "../editor/mutations/bar.ts";
import { addTrack, moveTrack, removeTrack, type TrackTemplate } from "../editor/mutations/structure.ts";
import { beatTicks } from "../editor/normalize.ts";
import { EditorValidationError } from "../editor/validation.ts";
import { type Bar, type Beat, beatsOf, continuations, findNote, type Note, pitchOf, type Score, setPitch, staffOf } from "./notes.ts";
import { moveNotes, placeNotes, positions, removeNote, retune, rewrite } from "./place.ts";

export interface SessionState {
    /** Grows with every change, so that views know when to look again. */
    revision: number;
    track: number;
    /** The cursor. */
    bar: number;
    beat: number;
    string: number;
    dirty: boolean;
    canUndo: boolean;
    canRedo: boolean;
    message: string;
    tracks: { id: string; kind: string; name: string; percussion: boolean; strings: number }[];
    marks: Mark[];
    candidates: Candidate[];
    /** The doubtful note being looked at. */
    selected: string | null;
}

interface Hooks {
    /** Draw the score again. */
    render(score: Score): void;
}

const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value));

export class Session {
    readonly state: SessionState;
    readonly controller: EditorController;
    /** Tracks whose sound is out of date, by id. */
    readonly silent = new Set<string>();
    private trackIds: { id: string; kind: string }[];
    private readonly barTimes: number[];
    /** The notes behind the marks, while an edit runs. */
    private links = new Map<string, Note>();

    constructor(
        score: Score,
        settings: alphaTab.Settings,
        private readonly review: Review,
        private readonly hooks: Hooks,
    ) {
        this.trackIds = copy(review.tracks);
        this.barTimes = [...review.barTimes];
        this.state = reactive<SessionState>({
            revision: 0,
            track: 0,
            bar: 0,
            beat: 0,
            string: 1,
            dirty: false,
            canUndo: false,
            canRedo: false,
            message: "",
            tracks: [],
            marks: copy(review.marks),
            candidates: copy(review.candidates),
            selected: null,
        });
        this.controller = new EditorController({
            requestRender: () => this.hooks.render(this.score),
            onScoreReplaced: (next) => this.hooks.render(next),
            onStateChanged: () => this.refresh(),
            onEdited: ({ structural }) => this.follow(structural),
            side: { save: () => this.save(), restore: (data) => this.restore(data) },
        });
        this.controller.attach(score, settings, 0);
        this.allSilent();
        this.refresh();
    }

    get score(): Score {
        return this.controller.score;
    }

    // --- state beside the score ---

    private save() {
        this.links.clear();
        for (const mark of this.state.marks) {
            const note = this.noteOf(mark);
            if (note) {
                this.links.set(mark.id, note);
            }
        }
        return copy({ marks: this.state.marks, candidates: this.state.candidates, trackIds: this.trackIds });
    }

    private restore(data: unknown): void {
        const { marks, candidates, trackIds } = copy(data as ReturnType<Session["save"]>);
        Object.assign(this.state, { marks, candidates });
        this.trackIds = trackIds;
    }

    private allSilent(): void {
        for (const { id } of this.trackIds) {
            this.silent.add(id);
        }
    }

    /**
     * After an edit, marks follow their notes. A note that was changed or removed
     * by hand is no longer in doubt.
     */
    private follow(structural: boolean): void {
        if (structural) {
            this.allSilent();
        }
        this.state.marks = this.state.marks.flatMap((mark) => {
            const note = structural ? null : this.links.get(mark.id);
            if (!note) {
                return this.noteOf(mark) ? [mark] : [];
            }
            const { beat } = note;
            const there = beat.notes.includes(note) && beatsOf(beat.voice.bar).includes(beat);
            return there && pitchOf(note) === mark.pitch ? [{ ...mark, tick: Math.round(beat.playbackStart) }] : [];
        });
    }

    private refresh(): void {
        const { score, cursor, canUndo, canRedo, dirty } = this.controller;
        Object.assign(this.state, {
            revision: this.state.revision + 1,
            track: cursor.trackIndex,
            bar: cursor.pos.barIndex,
            beat: cursor.pos.beatIndex,
            string: cursor.pos.string,
            dirty,
            canUndo,
            canRedo,
            tracks: score.tracks.map((t, i) => ({
                ...this.trackIds[i],
                name: t.name,
                percussion: t.staves[0].isPercussion,
                strings: t.staves[0].tuning.length,
            })),
        });
    }

    noteOf(mark: Mark): Note | null {
        const track = this.trackIndex(mark.track);
        return track < 0 ? null : findNote(this.score, track, mark.bar, mark.tick, mark.pitch);
    }

    private trackIndex(id: string): number {
        return this.trackIds.findIndex((t) => t.id === id);
    }

    get trackId(): string {
        return this.trackIds[this.controller.cursor.trackIndex].id;
    }

    // --- running edits ---

    /** Run any command of the editor and keep its message. */
    run(command: () => CommandResult): boolean {
        const before = this.state.revision;
        const result = command();
        this.state.message = result.ok ? "" : (result.message ?? "This cannot be done here.");
        if (result.ok && this.state.revision !== before) {
            this.silent.add(this.trackId);
        }
        return result.ok;
    }

    private edit(fn: (touched: Set<Bar>) => void): boolean {
        return this.run(() => this.controller.transact(fn));
    }

    private restructure(fn: () => void): boolean {
        return this.run(() => this.controller.transact(fn, { structural: true, skipNormalize: true }));
    }

    undo(): void {
        this.travel(() => this.controller.undo());
    }

    redo(): void {
        this.travel(() => this.controller.redo());
    }

    private travel(go: () => unknown): void {
        go();
        this.state.message = "";
        this.allSilent();
        if (!this.state.marks.some((m) => m.id === this.state.selected)) {
            this.state.selected = null;
        }
    }

    // --- moving around ---

    showTrack(index: number): void {
        if (index === this.state.track) {
            return;
        }
        const tick = this.controller.cursor.resolve()?.beat.playbackStart ?? 0;
        this.state.selected = null;
        this.state.message = "";
        this.controller.changeTrack(index);
        // The same moment, which is another beat when the rhythm differs.
        const beats = beatsOf(staffOf(this.score, index).bars[this.controller.cursor.pos.barIndex]);
        this.goTo(beats.findLast((b) => b.playbackStart <= tick + 1) ?? beats[0]);
    }

    /** Any movement of the cursor. A doubtful note that it reaches becomes the one to answer. */
    move(go: () => void): void {
        this.state.message = "";
        go();
        const r = this.controller.cursor.resolve();
        if (r) {
            this.goTo(r.beat, r.note);
        }
    }

    /** Put the cursor on a beat, and on one of its notes when given. */
    goTo(beat: Beat, note: Note | null = null, string?: number): void {
        const { cursor } = this.controller;
        cursor.setFromBeat(beat);
        cursor.pos.string = note ? stringOf(note) : (string ?? cursor.pos.string);
        cursor.clamp();
        this.state.selected = (note && this.state.marks.find((m) => this.noteOf(m) === note)?.id) ?? null;
        this.refresh();
    }

    /** The marks of the shown part, in the order they are heard. */
    marksHere(): Mark[] {
        return this.state.marks
            .filter((m) => m.track === this.trackId)
            .sort((a, b) => a.bar - b.bar || a.tick - b.tick || b.pitch - a.pitch);
    }

    select(mark: Mark): void {
        this.showTrack(this.trackIndex(mark.track));
        const note = this.noteOf(mark);
        if (note) {
            this.goTo(note.beat, note);
            this.state.selected = mark.id;
        }
    }

    /** Step to the next doubtful note from the cursor. */
    step(direction: 1 | -1): void {
        this.state.message = "";
        const marks = this.marksHere();
        if (!marks.length) {
            return;
        }
        let at = marks.findIndex((m) => m.id === this.state.selected);
        if (at < 0) {
            const { bar } = this.state;
            const tick = this.controller.cursor.resolve()?.beat.playbackStart ?? 0;
            const after = marks.findIndex((m) => m.bar > bar || (m.bar === bar && m.tick >= tick));
            at = (after < 0 ? marks.length : after) - (direction === 1 ? 1 : 0);
        }
        this.select(marks[(at + direction + marks.length) % marks.length]);
    }

    // --- doubtful notes ---

    /** The doubt after this one, to continue there once it is settled. */
    private afterwards(mark: Mark): () => void {
        const marks = this.marksHere();
        const next = marks[marks.findIndex((m) => m.id === mark.id) + 1];
        return () => {
            const there = next && this.state.marks.find((m) => m.id === next.id);
            if (there) {
                this.select(there);
            } else {
                this.state.selected = null;
            }
        };
    }

    accept(mark: Mark): void {
        const next = this.afterwards(mark);
        this.controller.annotate(() => {
            this.state.marks = this.state.marks.filter((m) => m.id !== mark.id);
        });
        this.state.message = "";
        next();
    }

    /** Remove the note. It can be added again from the list of left-out notes. */
    reject(mark: Mark): void {
        const note = this.noteOf(mark);
        if (!note) {
            return;
        }
        const next = this.afterwards(mark);
        const length = [note, ...continuations(note)].reduce((sum, n) => sum + beatTicks(n.beat), 0);
        const done = this.edit((touched) => {
            removeNote(note, touched);
            this.state.candidates.push({ ...mark, length, unplayable: false });
        });
        if (done) {
            next();
        }
    }

    /** Give notes to another part. The doubt in ``settled`` is answered by it; others move along. */
    give(notes: Note[], target: number, settled?: Mark): void {
        const next = settled && this.afterwards(settled);
        const from = this.trackId;
        const to = this.trackIds[target].id;
        const marked = new Map(this.state.marks.map((m) => [this.noteOf(m), m.id]));
        let left = 0;
        const done = this.edit((touched) => {
            const result = moveNotes(this.score, notes, target, touched);
            if (!result.moved.length) {
                throw new EditorValidationError(`${this.score.tracks[target].name} cannot play these notes there.`);
            }
            left = result.left;
            const gone = new Set(result.moved.map((n) => marked.get(n)));
            this.state.marks = this.state.marks
                .filter((m) => m.id !== settled?.id)
                .map((m) => {
                    if (!gone.has(m.id)) {
                        return m;
                    }
                    this.links.delete(m.id);
                    return { ...m, track: to };
                });
        });
        if (done) {
            this.silent.add(from).add(to);
            next?.();
            if (left) {
                this.state.message = `${left} of these notes stay here: ${this.score.tracks[target].name} cannot play them there.`;
            }
        }
    }

    /** Notes of some bars of the shown part, without the ones tied from before. */
    notesIn(first: number, last: number): Note[] {
        return staffOf(this.score, this.state.track)
            .bars.slice(first, last + 1)
            .flatMap((bar) => beatsOf(bar).flatMap((beat) => beat.notes.filter((n) => !n.isTieDestination)));
    }

    /** Write the same pitch on the next string where it exists. */
    changePosition(note: Note): void {
        const { staff } = note.beat.voice.bar;
        const places = positions(staff, pitchOf(note)).sort((a, b) => a.string - b.string);
        const taken = new Set(note.beat.notes.filter((n) => n !== note).map((n) => n.string));
        const at = places.findIndex((p) => p.string === note.string);
        const place = [...places.slice(at + 1), ...places.slice(0, Math.max(at, 0))].find((p) => !taken.has(p.string));
        if (!place) {
            this.state.message = "No other free string can play this note here.";
            return;
        }
        this.edit((touched) => {
            rewrite(note, place);
            touched.add(note.beat.voice.bar);
            this.controller.cursor.pos.string = place.string;
        });
    }

    // --- notes that were left out ---

    /** Left-out notes of a bar in the shown part, grouped by the moment they start. */
    candidatesIn(bar: number): Candidate[][] {
        const groups = new Map<number, Candidate[]>();
        for (const c of this.state.candidates) {
            if (c.track === this.trackId && c.bar === bar) {
                groups.set(c.tick, [...(groups.get(c.tick) ?? []), c]);
            }
        }
        return [...groups].sort(([a], [b]) => a - b).map(([, list]) => list.sort((a, b) => a.pitch - b.pitch));
    }

    /** Add left-out notes that start together. */
    add(candidates: Candidate[]): void {
        const [{ track: id, bar }] = candidates;
        const track = this.trackIndex(id);
        let index = -1;
        const done = this.edit((touched) => {
            const beat = placeNotes(this.score, track, bar, candidates, touched);
            const ids = new Set(candidates.map((c) => c.id));
            this.state.candidates = this.state.candidates.filter((c) => !ids.has(c.id));
            index = beat.voice.beats.indexOf(beat);
        });
        if (done) {
            const beat = beatsOf(staffOf(this.score, track).bars[bar])[index];
            this.goTo(beat, beat.notes.find((n) => pitchOf(n) === candidates[candidates.length - 1].pitch) ?? null);
        }
    }

    // --- parts without strings ---

    /** Add a pitch, or a drum, to the beat at the cursor. */
    addPitch(pitch: number): void {
        const r = this.controller.cursor.resolve();
        if (!r) {
            return;
        }
        const note = { tick: r.beat.playbackStart, length: beatTicks(r.beat), pitch };
        this.edit((touched) => {
            const beat = placeNotes(this.score, this.state.track, r.bar.index, [note], touched);
            this.controller.cursor.pos.beatIndex = beat.voice.beats.indexOf(beat);
            const added = beat.notes.find((n) => pitchOf(n) === pitch);
            this.controller.cursor.pos.string = added ? stringOf(added) : 1;
        });
    }

    changePitch(note: Note, pitch: number): void {
        const { staff } = note.beat.voice.bar;
        if (pitch < 12 || pitch > 119 || note.beat.notes.some((n) => n !== note && pitchOf(n) === pitch)) {
            this.state.message = "This note is already there, or out of range.";
            return;
        }
        this.edit((touched) => {
            for (const n of [note, ...continuations(note)]) {
                setPitch(n, staff, pitch);
                touched.add(n.beat.voice.bar);
            }
            this.controller.cursor.pos.string = stringOf(note);
        });
    }

    // --- bars and tracks ---

    /** Marks and left-out notes stay with their bars. */
    private shiftBars(from: number, by: 1 | -1): void {
        const move = <T extends Mark>(list: T[]) =>
            list.filter((m) => by === 1 || m.bar !== from).map((m) => (m.bar >= from ? { ...m, bar: m.bar + by } : m));
        this.state.marks = move(this.state.marks);
        this.state.candidates = move(this.state.candidates);
    }

    insertBar(): void {
        const at = this.state.bar;
        this.restructure(() => {
            insertBar(this.score, at);
            this.shiftBars(at, 1);
        });
    }

    deleteBar(): void {
        const at = this.state.bar;
        this.restructure(() => {
            deleteBar(this.score, at);
            this.shiftBars(at, -1);
        });
    }

    addTrack(template: TrackTemplate, kind: string): void {
        const taken = new Set(this.trackIds.map((t) => t.id));
        let n = 1;
        while (taken.has(`new-${n}`)) {
            n++;
        }
        const done = this.restructure(() => {
            addTrack(this.score, template);
            this.trackIds.push({ id: `new-${n}`, kind });
        });
        if (done) {
            this.silent.add(`new-${n}`);
            this.showTrack(this.score.tracks.length - 1);
        }
    }

    /** ``tuning`` is highest string first. The notes keep their pitch. */
    retune(index: number, tuning: number[]): void {
        this.showTrack(index);
        this.edit((touched) => retune(this.score, index, tuning, touched));
    }

    removeTrack(index: number): void {
        const { id } = this.trackIds[index];
        this.restructure(() => {
            removeTrack(this.score, index);
            this.trackIds.splice(index, 1);
            this.state.marks = this.state.marks.filter((m) => m.track !== id);
            this.state.candidates = this.state.candidates.filter((c) => c.track !== id);
            this.state.selected = null;
        });
    }

    moveTrack(from: number, to: number): void {
        const shown = this.trackId;
        this.restructure(() => {
            moveTrack(this.score, from, to);
            const [moved] = this.trackIds.splice(from, 1);
            this.trackIds.splice(to, 0, moved);
            this.controller.cursor.trackIndex = this.trackIndex(shown);
        });
    }

    // --- time ---

    /**
     * Start of every bar in the recording, and the end of the last. Bar 10 of the
     * tab is always heard at the place of bar 10: inserting a bar moves what is
     * written after it, not the recording.
     */
    times(): number[] {
        const bars = this.score.masterBars.length;
        const times = this.barTimes.slice(0, bars + 1);
        const last = this.barTimes[this.barTimes.length - 1] - this.barTimes[this.barTimes.length - 2];
        while (times.length <= bars) {
            times.push(times[times.length - 1] + last);
        }
        return times;
    }

    syncPoints(): SyncPoint[] {
        return this.times()
            .slice(0, -1)
            .map((time, barIndex) => ({ barIndex, barPosition: 0, barOccurence: 0, millisecondOffset: Math.round(time * 1000) }));
    }

    /** Where a moment of the recording is written. */
    placeAt(seconds: number): { bar: number; tick: number } {
        const times = this.times();
        const bar = Math.min(Math.max(times.findLastIndex((t) => t <= seconds), 0), times.length - 2);
        const share = Math.min(Math.max((seconds - times[bar]) / (times[bar + 1] - times[bar]), 0), 0.9999);
        return { bar, tick: share * this.score.masterBars[bar].calculateDuration() };
    }

    secondsAt(bar: number, tick: number): number {
        const times = this.times();
        return times[bar] + (tick / this.score.masterBars[bar].calculateDuration()) * (times[bar + 1] - times[bar]);
    }

    // --- saving ---

    /** The file and what belongs to it. Nothing about doubts is written in the file. */
    export(): { gp: Uint8Array; sync: SyncPoint[]; review: Review } {
        return {
            gp: this.controller.exportGp(),
            sync: this.syncPoints(),
            review: {
                marks: copy(this.state.marks),
                candidates: copy(this.state.candidates),
                barTimes: [...this.barTimes],
                tracks: copy(this.trackIds),
                passes: this.review.passes,
            },
        };
    }
}
