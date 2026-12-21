import * as alphaTab from "@coderline/alphatab";
import { beforeEach, describe, expect, test } from "vitest";
import type { Candidate, Mark, Review, Suggestion, TechniqueSuggestion } from "../api.ts";
import { beatsOf, findNote, pitchOf, staffOf } from "./notes.ts";
import { Session } from "./session.ts";

const mark = (id: string, track: string, bar: number, tick: number, pitch: number): Mark => ({
    id,
    track,
    bar,
    tick,
    pitch,
    confidence: 0.5,
    heard: ["clean_electric_guitar"],
});
const candidate = (id: string, track: string, bar: number, tick: number, pitch: number): Candidate => ({
    ...mark(id, track, bar, tick, pitch),
    length: 480,
    unplayable: false,
});

const suggestion = (id: string, bar: number, tick: number, pitch: number, was: number | null): Suggestion => ({
    id,
    track: "guitar",
    bar,
    tick,
    length: 960,
    pitch,
    was,
    support: 5,
    of: 6,
    bars: [0, 3, 4, 5, 6],
});

let session: Session;

beforeEach(() => {
    const settings = new alphaTab.Settings();
    const score = alphaTab.importer.ScoreLoader.loadAlphaTex(
        `\\track "Guitar" \\staff {tabs} :4 3.6 5.6 7.6 8.6 | :4 3.6 5.6 7.6 8.6 | r.1
         \\track "Winds" \\staff {score} \\instrument trumpet r.1 | C4.1 | r.1`,
        settings,
    );
    const review: Review = {
        marks: [mark("a", "guitar", 0, 960, 45), mark("b", "guitar", 1, 0, 43), mark("c", "winds", 1, 0, 60)],
        candidates: [candidate("x", "guitar", 2, 960, 50), candidate("y", "guitar", 2, 960, 55), candidate("z", "guitar", 0, 480, 52)],
        suggestions: [suggestion("change", 1, 960, 46, 45), suggestion("add", 2, 0, 43, null), suggestion("gone", 1, 0, 40, 41)],
        barTimes: [0, 2, 4, 6],
        tracks: [
            { id: "guitar", kind: "guitar" },
            { id: "winds", kind: "winds" },
        ],
        passes: 4,
    };
    session = new Session(score, settings, review, { render() {} });
});

const ids = () => session.state.marks.map((m) => m.id);
/** The whole score as written, for comparisons. */
const written = () => alphaTab.model.JsonConverter.scoreToJson(session.score);

describe("doubtful notes", () => {
    test("stepping goes through the shown part in order and around", () => {
        session.step(1);
        expect([session.state.selected, session.state.bar, session.state.beat]).toEqual(["a", 0, 1]);
        session.step(1);
        expect([session.state.selected, session.state.bar]).toEqual(["b", 1]);
        session.step(1);
        expect(session.state.selected).toBe("a");
        session.step(-1);
        expect(session.state.selected).toBe("b");
    });

    test("stepping starts from the cursor", () => {
        const from = () => session.goTo(beatsOf(staffOf(session.score, 0).bars[0])[2]);
        from();
        session.step(1);
        expect(session.state.selected).toBe("b");
        from();
        session.step(-1);
        expect(session.state.selected).toBe("a");
    });

    test("keeping a note settles it, goes to the next, and can be undone", () => {
        session.silent.clear();
        session.step(1);
        const before = written();
        session.accept(session.state.marks[0]);
        expect(ids()).toEqual(["b", "c"]);
        expect(session.state.selected).toBe("b");
        expect(session.state.dirty).toBe(true);
        expect(written()).toBe(before);
        expect(session.silent.size).toBe(0);
        session.undo();
        expect(ids()).toEqual(["a", "b", "c"]);
        session.redo();
        expect(ids()).toEqual(["b", "c"]);
    });

    test("a removed note can be added again from the left-out ones", () => {
        session.reject(session.state.marks[0]);
        expect(findNote(session.score, 0, 0, 960, 45)).toBe(null);
        const again = session.candidatesIn(0).find(([c]) => c.id === "a")!;
        session.add(again);
        expect(findNote(session.score, 0, 0, 960, 45)).not.toBe(null);
        expect(ids()).toEqual(["b", "c"]);
        session.undo();
        session.undo();
        expect(ids()).toEqual(["a", "b", "c"]);
        expect(session.candidatesIn(0)).toHaveLength(1);
        expect(findNote(session.score, 0, 0, 960, 45)).not.toBe(null);
    });

    test("a doubt follows its note when the notes before it change length", () => {
        const tick = () => session.state.marks.find((m) => m.id === "a")!.tick;
        session.goTo(beatsOf(staffOf(session.score, 0).bars[0])[0]);
        session.run(() => session.controller.setDurationAtCursor(alphaTab.model.Duration.Eighth));
        expect(tick()).toBe(480);
        session.undo();
        expect(tick()).toBe(960);
    });

    test("a note changed by hand is no longer in doubt", () => {
        session.step(1);
        session.run(() => session.controller.setFretAtCursor(6));
        expect(ids()).toEqual(["b", "c"]);
    });

    test("giving a doubtful note to another part settles it", () => {
        const [a] = session.state.marks;
        session.give([session.noteOf(a)!], 1, a);
        expect(findNote(session.score, 1, 0, 960, 45)).not.toBe(null);
        expect(findNote(session.score, 0, 0, 960, 45)).toBe(null);
        expect(ids()).toEqual(["b", "c"]);
        expect(session.state.selected).toBe("b");
    });

    test("another string keeps the pitch and the doubt", () => {
        session.step(1);
        session.changePosition(session.noteOf(session.state.marks[0])!);
        const note = session.noteOf(session.state.marks[0])!;
        expect([note.string, note.fret, pitchOf(note)]).toEqual([2, 0, 45]);
        expect(session.controller.cursor.resolve()!.note).toBe(note);
    });
});

describe("left-out notes", () => {
    test("notes of one moment are added together on playable strings", () => {
        const [group] = session.candidatesIn(2);
        expect(group.map((c) => c.id)).toEqual(["x", "y"]);
        session.add(group);
        const { notes } = beatsOf(staffOf(session.score, 0).bars[2])[1];
        expect(notes.map(pitchOf).sort()).toEqual([50, 55]);
        expect(notes.every((n) => n.fret >= 0 && n.fret <= 24 && n.string >= 1 && n.string <= 6)).toBe(true);
        expect(session.candidatesIn(2)).toEqual([]);
        expect([session.state.bar, session.state.beat]).toEqual([2, 1]);
    });

    test("a note that cannot be played stays in the list and says why", () => {
        session.state.candidates.push(candidate("low", "guitar", 0, 0, 20));
        session.add([session.state.candidates[3]]);
        expect(session.state.message).toContain("range");
        expect(session.state.candidates).toHaveLength(4);
        expect(session.state.canUndo).toBe(false);
    });
});

describe("moving bars", () => {
    test("two bars move with pitch, timing and doubts, and one undo brings everything back", () => {
        const before = written();
        session.give(session.notesIn(0, 1), 1);
        expect(session.state.message).toBe("");
        for (const bar of [0, 1]) {
            [43, 45, 47, 48].forEach((pitch, i) => {
                expect(findNote(session.score, 1, bar, i * 960, pitch)).not.toBe(null);
            });
        }
        expect(findNote(session.score, 1, 1, 0, 60)).not.toBe(null);
        expect(session.notesIn(0, 1)).toEqual([]);
        expect(session.state.marks.map((m) => m.id + m.track)).toEqual(["awinds", "bwinds", "cwinds"]);
        session.undo();
        expect(written()).toBe(before);
        expect(session.state.marks.map((m) => m.track)).toEqual(["guitar", "guitar", "winds"]);
    });
});

describe("bars and tracks", () => {
    test("doubts stay with their bars, the recording does not move", () => {
        session.goTo(beatsOf(staffOf(session.score, 0).bars[1])[0]);
        session.insertBar();
        expect(session.state.marks.map((m) => m.bar)).toEqual([0, 2, 2]);
        expect(session.state.candidates.map((c) => c.bar)).toEqual([3, 3, 0]);
        expect(session.times()).toEqual([0, 2, 4, 6, 8]);
        expect(session.syncPoints()[3].millisecondOffset).toBe(6000);
        session.deleteBar();
        expect(session.state.marks.map((m) => m.bar)).toEqual([0, 1, 1]);
        session.deleteBar();
        expect(ids()).toEqual(["a"]);
        session.undo();
        expect(ids()).toEqual(["a", "b", "c"]);
    });

    test("tracks can be added, reordered and removed without mixing up doubts", () => {
        const tracks = () => session.state.tracks.map((t) => t.id);
        session.moveTrack(0, 1);
        expect(tracks()).toEqual(["winds", "guitar"]);
        expect(session.trackId).toBe("guitar");
        expect(ids()).toEqual(["a", "b", "c"]);
        session.addTrack({ name: "Guitar 2", program: 27, tuning: [64, 59, 55, 50, 45, 40] }, "guitar");
        expect(tracks()).toEqual(["winds", "guitar", "new-1"]);
        expect(session.trackId).toBe("new-1");
        session.removeTrack(1);
        expect(ids()).toEqual(["c"]);
        session.undo();
        expect(ids()).toEqual(["a", "b", "c"]);
        expect(tracks()).toEqual(["winds", "guitar", "new-1"]);
    });
});

describe("tunings", () => {
    test("another tuning keeps every pitch and every doubt", () => {
        const pitches = () => session.notesIn(0, 2).map(pitchOf);
        const before = pitches();
        session.retune(0, [64, 59, 55, 50, 45, 38]);
        expect(session.state.message).toBe("");
        expect(pitches()).toEqual(before);
        expect(session.notesIn(0, 0)[0].fret).toBe(5);
        expect(ids()).toEqual(["a", "b", "c"]);
        session.retune(0, [43, 38, 33, 28]);
        expect(pitches()).toEqual(before);
        expect(session.state.tracks[0].strings).toBe(4);
        session.undo();
        session.undo();
        expect(session.state.tracks[0].strings).toBe(6);
        expect(pitches()).toEqual(before);
    });

    test("a tuning that loses notes is refused", () => {
        session.retune(0, [76, 71, 67, 62, 57, 52]);
        expect(session.state.message).toContain("cannot be played");
        expect(session.state.canUndo).toBe(false);
    });
});

describe("parts without strings", () => {
    test("notes are selected, moved by semitones, added and deleted", () => {
        session.showTrack(1);
        const beat = beatsOf(staffOf(session.score, 1).bars[1])[0];
        session.goTo(beat, beat.notes[0]);
        expect(session.state.selected).toBe("c");
        session.changePitch(beat.notes[0], 62);
        const cursorPitch = () => pitchOf(session.controller.cursor.resolve()!.note!);
        expect(cursorPitch()).toBe(62);
        session.addPitch(65);
        expect(cursorPitch()).toBe(65);
        session.run(() => session.controller.deleteNoteAtCursor());
        expect(beat.notes.map(pitchOf)).toEqual([62]);
    });
});

describe("time and saving", () => {
    test("places and seconds agree", () => {
        expect(session.placeAt(3)).toEqual({ bar: 1, tick: 1920 });
        expect(session.secondsAt(1, 1920)).toBe(3);
        expect(session.placeAt(99).bar).toBe(2);
    });

    test("a saved tab opens with the same notes and doubts", () => {
        session.reject(session.state.marks[0]);
        const { gp, review } = session.export();
        const settings = new alphaTab.Settings();
        const score = alphaTab.importer.ScoreLoader.loadScoreFromBytes(gp, settings);
        const again = new Session(score, settings, review, { render() {} });
        expect(again.state.marks.every((m) => again.noteOf(m))).toBe(true);
        expect(again.state.tracks).toEqual(session.state.tracks);
        expect(again.state.dirty).toBe(false);
    });
});

describe("suggestions from repeated bars", () => {
    const at = (bar: number, tick: number) => beatsOf(staffOf(session.score, 0).bars[bar]).find((b) => b.playbackStart === tick);

    test("only suggestions that still fit the bar are shown", () => {
        expect(session.suggestionsIn(1).map((s) => s.id)).toEqual(["change"]);
        expect(session.suggestionsIn(2).map((s) => s.id)).toEqual(["add"]);
    });

    test("a change is made only when taken, and can be undone", () => {
        const before = written();
        session.takeSuggestion(session.suggestionsIn(1)[0]);
        expect(at(1, 960)?.notes.map(pitchOf)).toEqual([46]);
        expect(session.suggestionsIn(1)).toEqual([]);
        session.undo();
        expect(written()).toEqual(before);
        expect(session.suggestionsIn(1).map((s) => s.id)).toEqual(["change"]);
    });

    test("a missing note is added with the length the repetitions give it", () => {
        session.takeSuggestion(session.suggestionsIn(2)[0]);
        const added = findNote(session.score, 0, 2, 0, 43);
        expect(added && added.beat.playbackDuration).toBe(960);
    });

    test("a note written in another part moves here, in one step", () => {
        const before = written();
        const winds = session.score.tracks[1].index;
        const twin = findNote(session.score, winds, 1, 0, 60)!;
        expect(twin).toBeTruthy();
        session.state.suggestions = [{ ...suggestion("move", 1, 480, 60, null), length: 480, elsewhere: { track: "winds", tick: 0 } }];
        session.takeSuggestion(session.suggestionsIn(1)[0]);
        expect(findNote(session.score, 0, 1, 480, 60)).toBeTruthy();
        expect(findNote(session.score, winds, 1, 0, 60)).toBeFalsy();
        session.undo();
        expect(written()).toEqual(before);
    });

    test("a declined suggestion is remembered in the saved version", () => {
        const before = written();
        session.declineSuggestion(session.suggestionsIn(1)[0]);
        expect(written()).toEqual(before);
        expect(session.suggestionsIn(1)).toEqual([]);
        const { review } = session.export();
        expect(review.rejected).toEqual(["change"]);
        expect(review.suggestions?.map((s) => s.id)).toEqual(["add", "gone"]);
        session.undo();
        expect(session.state.rejected).toEqual([]);
    });
});

describe("bars transcribed again", () => {
    const bars = () => JSON.stringify(staffOf(session.score, 0).bars.map((bar) => beatsOf(bar).map((b) => [b.playbackStart, b.notes.map(pitchOf)])));
    const bar = (index: number) => beatsOf(staffOf(session.score, 0).bars[index]).map((b) => [b.playbackStart, b.notes.map(pitchOf)]);

    test("only the chosen bars change, and both versions can be heard in turn", () => {
        const before = bars();
        const first = JSON.stringify(bar(0));
        expect(session.tryAlternative("guitar", 1, 1, [
            { bar: 1, tick: 0, length: 1920, pitch: 50 },
            { bar: 1, tick: 1920, length: 1920, pitch: 52 },
        ])).toBe(true);
        expect(bar(1)).toEqual([[0, [50]], [1920, [52]]]);
        expect(JSON.stringify(bar(0))).toBe(first);
        expect(session.state.marks.map((m) => m.id)).toEqual(["a", "c"]);
        expect(session.state.alternative).toMatchObject({ first: 1, last: 1, showing: "new", skipped: 0 });

        session.compare();
        expect(bars()).toBe(before);
        expect(session.state.alternative?.showing).toBe("old");
        session.compare();
        expect(bar(1)).toEqual([[0, [50]], [1920, [52]]]);
        session.settle();
        expect(session.state.alternative).toBeNull();
        expect(bar(1)).toEqual([[0, [50]], [1920, [52]]]);
    });

    test("keeping the old notes puts everything back", () => {
        const before = bars();
        session.tryAlternative("guitar", 1, 2, [{ bar: 2, tick: 0, length: 960, pitch: 47 }]);
        expect(bar(1)).toEqual([[0, []]]);
        session.compare();
        session.settle();
        expect(bars()).toBe(before);
    });

    test("another edit ends the comparison with the new notes", () => {
        session.tryAlternative("guitar", 2, 2, [{ bar: 2, tick: 0, length: 960, pitch: 47 }]);
        session.showTrack(1);
        session.run(() => session.controller.deleteNoteAtCursor());
        expect(session.state.alternative).toBeNull();
    });
});

describe("playing techniques", () => {
    const technique = (id: string, kind: TechniqueSuggestion["technique"], notes: TechniqueSuggestion["notes"], amount = 0): TechniqueSuggestion => ({
        id,
        track: "guitar",
        technique: kind,
        notes,
        confidence: 0.8,
        amount,
    });
    // Bar 1 of the guitar: G2, A2, B2, C3 on the lowest string, frets 3, 5, 7 and 8.
    const at = (tick: number, pitch: number, place: [number, number] | null = null) => ({ bar: 0, tick, pitch, place });
    const noteAt = (tick: number, pitch: number) => findNote(session.score, 0, 0, tick, pitch)!;

    beforeEach(() => {
        session.state.techniques = [
            technique("pm", "palm_mute", [at(0, 43)]),
            technique("ham", "hammer", [at(960, 45), at(1920, 47)]),
            technique("bend", "bend", [at(1920, 47), at(2880, 48)], 1),
            technique("slide", "slide", [at(960, 45, [2, 0]), at(1920, 47, [2, 2])]),
        ];
    });

    test("switched off techniques are not shown", () => {
        expect(session.techniquesHere().map((t) => t.id)).toEqual(["pm", "ham", "slide", "bend"]);
        expect(session.techniquesHere(new Set(["bend", "slide"])).map((t) => t.id)).toEqual(["pm", "ham"]);
    });

    test("techniques are written on the notes, and undone", () => {
        const before = written();
        session.takeTechnique(session.state.techniques[0]);
        expect(noteAt(0, 43).isPalmMute).toBe(true);
        session.takeTechnique(session.state.techniques[0]);
        expect(noteAt(960, 45).isHammerPullOrigin).toBe(true);
        session.undo();
        session.undo();
        expect(written()).toEqual(before);
    });

    test("a bend makes the second note a held continuation of the first", () => {
        session.takeTechnique(session.state.techniques.find((t) => t.id === "bend")!);
        const first = noteAt(1920, 47);
        expect(first.bendType).toBe(alphaTab.model.BendType.Bend);
        expect(first.bendPoints?.map((p) => p.value)).toEqual([0, 2]);
        const held = beatsOf(staffOf(session.score, 0).bars[0])[3].notes[0];
        expect([held.isTieDestination, held.fret, held.string]).toEqual([true, 7, first.string]);
    });

    test("a slide moves both notes to the string it needs", () => {
        session.takeTechnique(session.state.techniques.find((t) => t.id === "slide")!);
        const [a, b] = [noteAt(960, 45), noteAt(1920, 47)];
        expect([a.string, a.fret, b.string, b.fret]).toEqual([2, 0, 2, 2]);
        expect(a.slideOutType).toBe(alphaTab.model.SlideOutType.Legato);
    });

    test("a declined technique is remembered", () => {
        session.declineTechnique(session.state.techniques[0]);
        expect(session.export().review.rejected).toEqual(["pm"]);
        expect(session.techniquesHere().map((t) => t.id)).not.toContain("pm");
    });
});

describe("techniques in the Guitar Pro file", () => {
    test("accepted techniques survive writing the file and reading it back", () => {
        const notes = (tick: number, pitch: number) => ({ bar: 0, tick, pitch, place: null });
        const make = (id: string, technique: TechniqueSuggestion["technique"], list: TechniqueSuggestion["notes"], amount = 0): TechniqueSuggestion => ({
            id,
            track: "guitar",
            technique,
            notes: list,
            confidence: 1,
            amount,
        });
        session.state.techniques = [
            make("pm", "palm_mute", [notes(0, 43)]),
            make("ham", "hammer", [notes(960, 45), notes(1920, 47)]),
            make("bend", "bend", [notes(1920, 47), notes(2880, 48)], 2),
        ];
        for (const id of ["pm", "ham", "bend"]) {
            session.takeTechnique(session.state.techniques.find((t) => t.id === id)!);
        }
        const settings = new alphaTab.Settings();
        const back = alphaTab.importer.ScoreLoader.loadScoreFromBytes(session.export().gp, settings);
        const beats = back.tracks[0].staves[0].bars[0].voices[0].beats;
        const [first, second, third, fourth] = beats.map((b) => b.notes[0]);
        expect(first.isPalmMute).toBe(true);
        expect(second.isHammerPullOrigin).toBe(true);
        expect(third.bendType).toBe(alphaTab.model.BendType.Bend);
        expect(third.bendPoints?.at(-1)?.value).toBe(4);
        expect(fourth.isTieDestination).toBe(true);
    });
});
