/**
 * An open tab: the score, what is still in doubt, and every way to change them.
 * Doubts and left-out notes live beside the score, because Guitar Pro files have
 * no place for them. They are undone together with the score.
 */
import { reactive } from "vue";
import * as alphaTab from "@coderline/alphatab";
import type { Candidate, Mark, NewNote, Review, SheetDoubt, Suggestion, SyncPoint, TechniqueSuggestion } from "../api.ts";
import { stringOf } from "../editor/EditorCursor.ts";
import { type CommandResult, EditorController } from "../editor/EditorController.ts";
import { deleteBar, insertBar } from "../editor/mutations/bar.ts";
import { addTrack, moveTrack, removeTrack, type TrackTemplate } from "../editor/mutations/structure.ts";
import { setNoteEffect } from "../editor/mutations/effects.ts";
import { beatTicks } from "../editor/normalize.ts";
import { EditorValidationError } from "../editor/validation.ts";
import { type Bar, type Beat, beatsOf, besides, continuations, findNote, type Note, pitchOf, type Score, setPitch, staffOf } from "./notes.ts";
import { moveNotes, placeNotes, positions, removeNote, retune, rewrite, tidy } from "./place.ts";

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
    suggestions: Suggestion[];
    techniques: TechniqueSuggestion[];
    /** Suggestions turned down, remembered so that later runs do not offer them again. */
    rejected: string[];
    /** Places of the sheet that were not clear, for a tab made from one. */
    doubts: SheetDoubt[];
    /** The doubtful note, or the doubt about the sheet, being looked at. */
    selected: string | null;
    /** Bars transcribed again, while the user compares them with the notes before. */
    alternative: Alternative | null;
}

export interface Alternative {
    track: string;
    first: number;
    last: number;
    /** Which notes are in the tab now. */
    showing: "new" | "old";
    /** New notes that could not be written, because no hand could play them with the others. */
    skipped: number;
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
    /** Made from a sheet, so there is no recording to be in time with. */
    readonly sheet: boolean;
    /** For a sheet: the printed bar behind each bar of the tab, null for one that was added. */
    private printed: (number | null)[];
    /** For a sheet: when each bar starts, until the next change. */
    private written: number[] | null = null;
    /** What was clicked, when it is beside the first voice, which alone can be changed. */
    private apart: "voice" | "staff" | null = null;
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
        this.sheet = review.doubts !== undefined;
        this.printed = [...(review.printed ?? score.masterBars.keys())];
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
            suggestions: copy(review.suggestions ?? []),
            techniques: copy(review.techniques ?? []),
            rejected: copy(review.rejected ?? []),
            doubts: copy(review.doubts ?? []),
            selected: null,
            alternative: null,
        });
        this.controller = new EditorController({
            requestRender: () => this.hooks.render(this.score),
            onScoreReplaced: (next) => this.hooks.render(next),
            onStateChanged: () => this.refresh(),
            onEdited: ({ structural, touched }) => this.follow(structural, touched),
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
        const { marks, candidates, suggestions, techniques, rejected, doubts } = this.state;
        return copy({ marks, candidates, suggestions, techniques, rejected, doubts, trackIds: this.trackIds, printed: this.printed });
    }

    private restore(data: unknown): void {
        const { trackIds, printed, ...lists } = copy(data as ReturnType<Session["save"]>);
        Object.assign(this.state, lists);
        this.trackIds = trackIds;
        this.printed = printed;
    }

    private allSilent(): void {
        for (const { id } of this.trackIds) {
            this.silent.add(id);
        }
    }

    /**
     * After an edit, marks follow their notes. A note that was changed or removed
     * by hand is no longer in doubt, nor is a bar of a sheet.
     */
    private follow(structural: boolean, touched: ReadonlySet<Bar>): void {
        if (structural) {
            this.allSilent();
        } else {
            for (const bar of touched) {
                this.settleBar(bar.index, this.trackIds[bar.staff.track.index].id);
            }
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

    /** The user has written this bar, so what the sheet has there is no longer in doubt. */
    private settleBar(bar: number, track?: string): void {
        this.state.doubts = this.state.doubts.filter((d) => d.bar !== bar || (track && d.track && d.track !== track));
    }

    private refresh(): void {
        this.written = null;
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

    trackIndex(id: string): number {
        return this.trackIds.findIndex((t) => t.id === id);
    }

    get trackId(): string {
        return this.trackIds[this.controller.cursor.trackIndex].id;
    }

    // --- running edits ---

    /** Run any command of the editor and keep its message. */
    run(command: () => CommandResult): boolean {
        const before = this.state.revision;
        // Any other change settles a comparison: the new notes stay, as they are now in the tab.
        this.state.alternative = null;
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

    /** A change at the cursor. It would hit another note than the one that was clicked, when that one is only read here. */
    here(change: () => void): void {
        if (this.apart) {
            this.state.message = `Nothing was changed. The ${this.apartText()}`;
        } else {
            change();
        }
    }

    private apartText(): string {
        return `note you clicked is in the second ${this.apart}, which can only be changed in Guitar Pro.`;
    }

    undo(): void {
        this.state.alternative = null;
        this.travel(() => this.controller.undo());
    }

    redo(): void {
        this.state.alternative = null;
        this.travel(() => this.controller.redo());
    }

    private travel(go: () => unknown): void {
        const before = new Set(this.state.doubts.map((d) => d.id));
        go();
        this.apart = null;
        this.state.message = "";
        this.allSilent();
        if (![...this.state.marks, ...this.state.doubts].some((m) => m.id === this.state.selected)) {
            this.state.selected = null;
        }
        // A doubt that is open again is the one to look at. Several come back with the bar they are in.
        const back = this.state.doubts.filter((d) => !before.has(d.id));
        if (back.length === 1) {
            this.showDoubt(back[0]);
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

    /** What the first voice of the first staff has at the moment of a beat. The others are only read here. */
    inFirstVoice(beat: Beat): Beat {
        const { staff, index } = beat.voice.bar;
        if (!beat.voice.index && !staff.index) {
            return beat;
        }
        const beats = beatsOf(staff.track.staves[0].bars[index]);
        return beats.findLast((b) => b.playbackStart <= beat.playbackStart + 1) ?? beats[0];
    }

    /** Put the cursor on a beat, and on one of its notes when given. */
    goTo(beat: Beat, note: Note | null = null, string?: number): void {
        const { cursor } = this.controller;
        const { index, staff } = beat.voice.bar;
        const first = this.inFirstVoice(beat);
        this.apart = first === beat ? null : staff.index ? "staff" : "voice";
        note = first === beat ? note : null;
        cursor.setFromBeat(first);
        cursor.pos.string = note ? stringOf(note) : (string ?? cursor.pos.string);
        cursor.clamp();
        this.state.selected = this.sheet ? this.doubtIn(index) : ((note && this.state.marks.find((m) => this.noteOf(m) === note)?.id) ?? null);
        this.refresh();
    }

    /** A click on the score. The message says so when nothing can change what is there. */
    pick(beat: Beat, note: Note | null, string?: number): void {
        this.goTo(beat, note, string);
        this.state.message = this.apart ? `The ${this.apartText()} It is kept as it is.` : "";
    }

    /** What the shown part has beside its first voice, in words; empty when that is all. */
    further(): string {
        const { staves } = this.score.tracks[this.state.track];
        const voices = staves.some((s) => s.bars.some((bar) => bar.voices.slice(1).some((v) => v.beats.some((b) => !b.isEmpty))));
        return [voices ? "a second voice" : "", staves.length > 1 ? "a second staff" : ""].filter(Boolean).join(" and ");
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
        if (this.sheet) {
            this.stepDoubt(direction);
            return;
        }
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

    // --- doubts about a sheet ---

    /** Those of every part, one part after the other, each from its start. */
    doubtsInOrder(): SheetDoubt[] {
        const place = (d: SheetDoubt) => [d.track ? this.trackIndex(d.track) : -1, d.bar, d.tick ?? 0];
        return this.state.doubts
            .map((doubt) => ({ doubt, at: place(doubt) }))
            .sort(({ at: a }, { at: b }) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2])
            .map(({ doubt }) => doubt);
    }

    /** Those to see in the shown part: its own, and those of no part. */
    doubtsHere(): SheetDoubt[] {
        return this.doubtsInOrder().filter((d) => !d.track || d.track === this.trackId);
    }

    /** The doubt to show in a bar: the one being looked at, or the first there. */
    private doubtIn(bar: number): string | null {
        const here = this.doubtsHere().filter((d) => d.bar === bar);
        return (here.find((d) => d.id === this.state.selected) ?? here[0])?.id ?? null;
    }

    private stepDoubt(direction: 1 | -1): void {
        const doubts = this.doubtsInOrder();
        if (!doubts.length) {
            return;
        }
        let at = doubts.findIndex((d) => d.id === this.state.selected);
        if (at < 0) {
            const { track, bar } = this.state;
            const after = doubts.findIndex((d) => {
                const index = d.track ? this.trackIndex(d.track) : -1;
                return index > track || (index === track && d.bar >= bar);
            });
            at = (after < 0 ? doubts.length : after) - (direction === 1 ? 1 : 0);
        }
        this.showDoubt(doubts[(at + direction + doubts.length) % doubts.length]);
    }

    showDoubt(doubt: SheetDoubt): void {
        if (doubt.track) {
            this.showTrack(this.trackIndex(doubt.track));
        }
        const beats = beatsOf(staffOf(this.score, this.state.track).bars[doubt.bar]);
        this.state.selected = doubt.id;
        this.goTo(beats.findLast((b) => b.playbackStart <= (doubt.tick ?? 0) + 1) ?? beats[0]);
    }

    /** The tab is right there: the doubt goes, and the next one is shown, after the last the first that is left. */
    acceptDoubt(doubt: SheetDoubt): void {
        const doubts = this.doubtsInOrder();
        const next = doubts[(doubts.findIndex((d) => d.id === doubt.id) + 1) % doubts.length];
        this.controller.annotate(() => {
            this.state.doubts = this.state.doubts.filter((d) => d.id !== doubt.id);
            this.state.selected = null;
        });
        this.state.message = "";
        if (next && next.id !== doubt.id) {
            this.showDoubt(next);
        }
    }

    /** The bar of the sheet that a bar of the tab was read from; null for one that was added, and for a recording. */
    printedBar(bar: number): number | null {
        return this.sheet ? (this.printed[bar] ?? null) : null;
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

    /** The strings of what is struck together with a note, in every voice. */
    private takenBeside(note: Note): Set<number> {
        const { beat } = note;
        return new Set([...beat.notes.filter((n) => n !== note), ...besides(beat.voice.bar, beat.playbackStart)].map((n) => n.string));
    }

    /** Write the same pitch on the next string where it exists. */
    changePosition(note: Note): void {
        const { staff } = note.beat.voice.bar;
        const places = positions(staff, pitchOf(note)).sort((a, b) => a.string - b.string);
        const taken = this.takenBeside(note);
        const at = places.findIndex((p) => p.string === note.string);
        const place = [...places.slice(at + 1), ...places.slice(0, Math.max(at, 0))].find((p) => !taken.has(p.string));
        if (!place) {
            this.state.message = "No other free string can play this note here.";
            return;
        }
        this.here(() =>
            this.edit((touched) => {
                rewrite(note, place);
                touched.add(note.beat.voice.bar);
                this.controller.cursor.pos.string = place.string;
            }),
        );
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

    // --- suggestions from repeated bars ---

    /** Suggestions for a bar of the shown part that still fit what is written there. */
    suggestionsIn(bar: number): Suggestion[] {
        const track = this.trackIndex(this.trackId);
        return this.state.suggestions
            .filter((s) => s.track === this.trackId && s.bar === bar)
            .filter((s) => (s.was === null ? !findNote(this.score, track, bar, s.tick, s.pitch) : findNote(this.score, track, bar, s.tick, s.was)))
            .sort((a, b) => a.tick - b.tick);
    }

    takeSuggestion(suggestion: Suggestion): void {
        const track = this.trackIndex(suggestion.track);
        const { bar, tick, pitch, was } = suggestion;
        const note = was === null ? null : findNote(this.score, track, bar, tick, was);
        if (was !== null && !note) {
            return;
        }
        if (note?.beat.notes.some((n) => n !== note && pitchOf(n) === pitch)) {
            this.state.message = "This note is already there.";
            return;
        }
        const done = this.edit((touched) => {
            if (note) {
                const { staff } = note.beat.voice.bar;
                if (staff.tuning.length) {
                    // The same string if it can, otherwise the nearest free one.
                    const taken = this.takenBeside(note);
                    const place = positions(staff, pitch)
                        .filter((p) => !taken.has(p.string))
                        .sort((a, b) => Math.abs(a.string - note.string) - Math.abs(b.string - note.string))[0];
                    if (!place) {
                        throw new EditorValidationError("No free string can play this note here.");
                    }
                    rewrite(note, place);
                } else {
                    for (const n of [note, ...continuations(note)]) {
                        setPitch(n, staff, pitch);
                    }
                }
                for (const n of [note, ...continuations(note)]) {
                    touched.add(n.beat.voice.bar);
                }
            } else {
                placeNotes(this.score, track, bar, [{ tick, length: suggestion.length, pitch }], touched);
                // Written in the wrong part: it moves here instead of being doubled.
                const other = suggestion.elsewhere;
                const twin = other && findNote(this.score, this.trackIndex(other.track), bar, other.tick, pitch);
                if (twin) {
                    removeNote(twin, touched);
                    this.silent.add(other.track);
                }
            }
            this.state.suggestions = this.state.suggestions.filter((s) => s.id !== suggestion.id);
        });
        if (done) {
            this.silent.add(suggestion.track);
        }
    }

    /** The bar really differs: keep it and do not ask again. */
    declineSuggestion(suggestion: Suggestion): void {
        this.controller.annotate(() => {
            this.state.suggestions = this.state.suggestions.filter((s) => s.id !== suggestion.id);
            this.state.rejected = [...this.state.rejected, suggestion.id];
        });
    }

    // --- playing techniques ---

    /** Techniques of the shown part whose notes are still in the tab, in the order they are heard. */
    techniquesHere(hidden: ReadonlySet<string> = new Set()): TechniqueSuggestion[] {
        const track = this.trackIndex(this.trackId);
        return this.state.techniques
            .filter((t) => t.track === this.trackId && !hidden.has(t.technique))
            .filter((t) => t.notes.every((n) => findNote(this.score, track, n.bar, n.tick, n.pitch)))
            .sort((a, b) => a.notes[0].bar - b.notes[0].bar || a.notes[0].tick - b.notes[0].tick);
    }

    /** Write the technique on its notes, moving them to the string it needs. */
    takeTechnique(t: TechniqueSuggestion): void {
        const track = this.trackIndex(t.track);
        const done = this.edit((touched) => {
            const notes = t.notes.map((n) => findNote(this.score, track, n.bar, n.tick, n.pitch));
            if (notes.some((n) => !n)) {
                throw new EditorValidationError("These notes have changed since the technique was heard.");
            }
            const [first, second] = notes as Note[];
            t.notes.forEach(({ place }, i) => {
                const note = notes[i]!;
                if (place && (note.string !== place[0] || note.fret !== place[1])) {
                    if (note.beat.notes.some((n) => n !== note && n.string === place[0])) {
                        throw new EditorValidationError("Another note of the chord uses the string this technique needs.");
                    }
                    rewrite(note, { string: place[0], fret: place[1] });
                }
                touched.add(note.beat.voice.bar);
            });
            const { model } = alphaTab;
            switch (t.technique) {
                case "palm_mute":
                    setNoteEffect(first, { kind: "palmMute", on: true });
                    break;
                case "vibrato":
                    setNoteEffect(first, { kind: "vibrato", type: model.VibratoType.Slight });
                    break;
                case "hammer":
                case "pull":
                    setNoteEffect(first, { kind: "hammerPull", on: true });
                    break;
                case "slide":
                    setNoteEffect(first, { kind: "slideOut", type: model.SlideOutType.Legato });
                    break;
                case "bend": {
                    // One picked note that rises: the second note becomes its held continuation.
                    const value = Math.round(t.amount * 2);
                    if (second.beat.notes.some((n) => n !== second && n.string === first.string)) {
                        throw new EditorValidationError("Another note of the chord uses this string.");
                    }
                    setNoteEffect(first, { kind: "bend", type: model.BendType.Bend, points: [{ offset: 0, value: 0 }, { offset: 60, value }] });
                    rewrite(second, { string: first.string, fret: first.fret });
                    second.isTieDestination = true;
                    setNoteEffect(second, { kind: "bend", type: model.BendType.Hold, points: [{ offset: 0, value }, { offset: 60, value }] });
                    touched.add(second.beat.voice.bar);
                    break;
                }
            }
            this.state.techniques = this.state.techniques.filter((x) => x.id !== t.id);
        });
        if (done) {
            this.silent.add(t.track);
        }
    }

    declineTechnique(t: TechniqueSuggestion): void {
        this.controller.annotate(() => {
            this.state.techniques = this.state.techniques.filter((x) => x.id !== t.id);
            this.state.rejected = [...this.state.rejected, t.id];
        });
    }

    /** Put the cursor on the first note of a technique. */
    showTechnique(t: TechniqueSuggestion): void {
        const track = this.trackIndex(t.track);
        const note = findNote(this.score, track, t.notes[0].bar, t.notes[0].tick, t.notes[0].pitch);
        if (note) {
            this.goTo(note.beat, note);
        }
    }

    // --- bars transcribed again ---

    /**
     * Put new notes in some bars of a part, in place of the notes there. Notes
     * held from before the first bar, or beyond the last, keep their place.
     */
    tryAlternative(trackId: string, first: number, last: number, notes: NewNote[]): boolean {
        const track = this.trackIndex(trackId);
        let skipped = 0;
        const inside = (n: Note) => n.beat.voice.bar.index >= first && n.beat.voice.bar.index <= last;
        const done = this.edit((touched) => {
            const old = staffOf(this.score, track)
                .bars.slice(first, last + 1)
                .flatMap((bar) => beatsOf(bar).flatMap((beat) => beat.notes.filter((n) => !n.isTieDestination)));
            for (const note of old) {
                for (const after of continuations(note).filter((n) => !inside(n))) {
                    after.isTieDestination = false;
                    after.tieOrigin = null;
                }
                for (const n of [...continuations(note).filter(inside), note]) {
                    n.beat.removeNote(n);
                    touched.add(n.beat.voice.bar);
                }
            }
            for (const bar of staffOf(this.score, track).bars.slice(first, last + 1)) {
                tidy(bar);
            }
            const groups = new Map<string, typeof notes>();
            for (const n of notes) {
                groups.set(`${n.bar}:${n.tick}`, [...(groups.get(`${n.bar}:${n.tick}`) ?? []), n]);
            }
            for (const group of groups.values()) {
                try {
                    placeNotes(this.score, track, group[0].bar, group, touched);
                } catch (e) {
                    if (!(e instanceof EditorValidationError)) {
                        throw e;
                    }
                    skipped += group.length;
                }
            }
            this.state.marks = this.state.marks.filter((m) => m.track !== trackId || m.bar < first || m.bar > last);
        });
        if (done) {
            this.silent.add(trackId);
            this.state.alternative = { track: trackId, first, last, showing: "new", skipped };
        }
        return done;
    }

    /** Swap between the notes before and the new ones, to hear both. */
    compare(): void {
        const alternative = this.state.alternative;
        if (!alternative) {
            return;
        }
        this.travel(() => (alternative.showing === "new" ? this.controller.undo() : this.controller.redo()));
        this.state.alternative = { ...alternative, showing: alternative.showing === "new" ? "old" : "new" };
    }

    /** Keep the notes that are in the tab now. */
    settle(): void {
        this.state.alternative = null;
    }

    // --- parts without strings ---

    /** Add a pitch, or a drum, to the beat at the cursor. */
    addPitch(pitch: number): void {
        const r = this.controller.cursor.resolve();
        if (!r) {
            return;
        }
        const note = { tick: r.beat.playbackStart, length: beatTicks(r.beat), pitch };
        this.here(() =>
            this.edit((touched) => {
                const beat = placeNotes(this.score, this.state.track, r.bar.index, [note], touched);
                this.controller.cursor.pos.beatIndex = beat.voice.beats.indexOf(beat);
                const added = beat.notes.find((n) => pitchOf(n) === pitch);
                this.controller.cursor.pos.string = added ? stringOf(added) : 1;
            }),
        );
    }

    changePitch(note: Note, pitch: number): void {
        const { staff } = note.beat.voice.bar;
        if (pitch < 12 || pitch > 119 || note.beat.notes.some((n) => n !== note && pitchOf(n) === pitch)) {
            this.state.message = "This note is already there, or out of range.";
            return;
        }
        this.here(() =>
            this.edit((touched) => {
                for (const n of [note, ...continuations(note)]) {
                    setPitch(n, staff, pitch);
                    touched.add(n.beat.voice.bar);
                }
                this.controller.cursor.pos.string = stringOf(note);
            }),
        );
    }

    // --- bars and tracks ---

    /** Marks and left-out notes stay with their bars. */
    private shiftBars(from: number, by: 1 | -1): void {
        const move = <T extends { bar: number }>(list: T[]) =>
            list.filter((m) => by === 1 || m.bar !== from).map((m) => (m.bar >= from ? { ...m, bar: m.bar + by } : m));
        this.state.marks = move(this.state.marks);
        this.state.candidates = move(this.state.candidates);
        this.state.doubts = move(this.state.doubts);
        this.printed.splice(from, by === 1 ? 0 : 1, ...(by === 1 ? [null] : []));
        // A suggestion compares bars by number, which no longer holds.
        this.state.suggestions = [];
        this.state.techniques = this.state.techniques
            .filter((t) => by === 1 || t.notes.every((n) => n.bar !== from))
            .map((t) => ({ ...t, notes: t.notes.map((n) => (n.bar >= from ? { ...n, bar: n.bar + by } : n)) }));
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

    /** Another time for the bar at the cursor, and for those after it when ``following``. */
    setTime(beats: number, value: number, following: boolean): boolean {
        const { bar } = this.state;
        const done = this.run(() => this.controller.setTimeSignatureAtCursor(beats, value, following));
        if (done) {
            this.settleBar(bar);
        }
        return done;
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
        const { doubts } = this.state;
        this.edit((touched) => retune(this.score, index, tuning, touched));
        this.state.doubts = doubts; // every bar was written again, but none was looked at
    }

    removeTrack(index: number): void {
        const { id } = this.trackIds[index];
        this.restructure(() => {
            removeTrack(this.score, index);
            this.trackIds.splice(index, 1);
            this.state.marks = this.state.marks.filter((m) => m.track !== id);
            this.state.candidates = this.state.candidates.filter((c) => c.track !== id);
            this.state.suggestions = this.state.suggestions.filter((s) => s.track !== id);
            this.state.techniques = this.state.techniques.filter((t) => t.track !== id);
            this.state.doubts = this.state.doubts.filter((d) => d.track !== id);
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
     * written after it, not the recording. A sheet has none: its bars last what
     * their time and the tempo say, each heard once.
     */
    times(): number[] {
        if (this.sheet) {
            return (this.written ??= this.timesAsWritten());
        }
        const bars = this.score.masterBars.length;
        const times = this.barTimes.slice(0, bars + 1);
        const last = this.barTimes[this.barTimes.length - 1] - this.barTimes[this.barTimes.length - 2];
        while (times.length <= bars) {
            times.push(times[times.length - 1] + last);
        }
        return times;
    }

    private timesAsWritten(): number[] {
        const times = [0];
        let { tempo } = this.score;
        for (const bar of this.score.masterBars) {
            tempo = bar.tempoAutomations.find((a) => a.ratioPosition === 0)?.value ?? tempo;
            times.push(times[times.length - 1] + ((bar.calculateDuration() / 960) * 60) / tempo);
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
                suggestions: copy(this.state.suggestions),
                techniques: copy(this.state.techniques),
                rejected: copy(this.state.rejected),
                ...(this.sheet ? { doubts: copy(this.state.doubts), printed: [...this.printed] } : {}),
                barTimes: this.sheet ? this.times() : [...this.barTimes],
                tracks: copy(this.trackIds),
                passes: this.review.passes,
            },
        };
    }
}
