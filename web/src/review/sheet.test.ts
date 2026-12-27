import * as alphaTab from "@coderline/alphatab";
import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from "vitest";
import type { Review, SheetDoubt } from "../api.ts";
import { commands } from "./commands.ts";
import { type Bar, beatsOf, noteName, pitchOf, type Score, staffOf } from "./notes.ts";
import { Session } from "./session.ts";
import { synthesize } from "./synth.ts";

const doubt = (id: string, track: string | null, bar: number, tick: number | null = null): SheetDoubt => ({ id, track, bar, tick, reason: "length", text: "Too short." });

const settings = new alphaTab.Settings();
const bytes = (score: Score) => new alphaTab.exporter.Gp7Exporter().export(score, settings);
const readBack = (gp: Uint8Array) => alphaTab.importer.ScoreLoader.loadScoreFromBytes(gp, settings);
/** Every beat of a bar, voice by voice: "tick+length:pitches". */
const beats = (bar: Bar) =>
    bar.voices.map((v) => v.beats.filter((b) => !b.isEmpty).map((b) => `${Math.round(b.playbackStart)}+${Math.round(b.playbackDuration)}:${b.notes.map(pitchOf).join()}`).join(" "));

let session: Session;
let score: Score;

/** A guitar with a second voice in the second bar and a piano with two staves. The first bar is in 3/4 and
 * its repeat ends after the second, in 6/8; the last two are in 4/4, slower. */
const TEX = `\\tempo 120
    \\track "Guitar" \\staff {tabs}
    \\voice \\ts 3 4 \\ro 3.6.4 5.6.4 7.6.4 | \\ts 6 8 \\rc 2 :8 3.6 5.6 7.6 3.6 5.6 7.6 | \\ts 4 4 \\tempo 60 3.6.1 | 5.6.1
    \\voice r.2{d} | 0.3.2{d} | r.1 | r.1
    \\track "Piano" \\instrument piano
    \\staff {score} C5.2{d} | C5.2{d} | C5.1 | r.1
    \\staff {score} \\clef F4 C3.2{d} | :4 C3 {d} E3 {d} | C3.1 | C2.1`;

function open(review: Partial<Review> = {}) {
    score = readBack(bytes(alphaTab.importer.ScoreLoader.loadAlphaTex(TEX, settings)));
    session = new Session(
        score,
        settings,
        {
            marks: [],
            candidates: [],
            passes: 0,
            barTimes: [0, 1.5, 3, 7, 11],
            tracks: [
                { id: "t1", kind: "guitar" },
                { id: "t2", kind: "piano" },
            ],
            doubts: [doubt("late", "t1", 3), doubt("piano", "t2", 0), doubt("early", "t1", 1, 1440), doubt("early2", "t1", 1, 1920)],
            ...review,
        },
        { render() {} },
    );
}
beforeEach(() => open());

const ids = () => session.state.doubts.map((d) => d.id).sort();
const at = (track: number, bar: number, beat = 0) => {
    session.showTrack(track);
    session.goTo(beatsOf(staffOf(session.score, track).bars[bar])[beat]);
};

describe("doubts about a sheet", () => {
    test("stepping goes through every part in order, and around", () => {
        const seen = [];
        for (let i = 0; i < 5; i++) {
            session.step(1);
            seen.push([session.state.selected, session.state.track, session.state.bar, session.state.beat]);
        }
        expect(seen).toEqual([
            ["early", 0, 1, 3],
            ["early2", 0, 1, 4],
            ["late", 0, 3, 0],
            ["piano", 1, 0, 0],
            ["early", 0, 1, 3],
        ]);
        session.step(-1);
        expect(session.state.selected).toBe("piano");
    });

    test("stepping starts from the cursor", () => {
        at(0, 2);
        session.state.selected = null;
        session.step(1);
        expect(session.state.selected).toBe("late");
        at(0, 2);
        session.step(-1);
        expect(session.state.selected).toBe("early2");
    });

    test("a bar with a doubt shows it when the cursor gets there", () => {
        at(0, 3);
        expect(session.state.selected).toBe("late");
        at(0, 2);
        expect(session.state.selected).toBeNull();
    });

    test("one that is accepted goes, the next is shown, and it can be undone", () => {
        session.step(1);
        commands(session, {})("keepNote");
        expect(ids()).toEqual(["early2", "late", "piano"]);
        expect(session.state.selected).toBe("early2");
        expect(session.state.dirty).toBe(true);
        session.undo();
        expect(ids()).toEqual(["early", "early2", "late", "piano"]);
        session.redo();
        expect(ids()).toEqual(["early2", "late", "piano"]);
    });

    test("those of a bar go when it is changed, in that part only", () => {
        open({ doubts: [doubt("a", "t1", 1), doubt("b", "t2", 1), doubt("all", null, 1), doubt("c", "t1", 2)] });
        at(0, 1);
        session.run(() => session.controller.setFretAtCursor(5));
        expect(ids()).toEqual(["b", "c"]);
        session.undo();
        expect(ids()).toEqual(["a", "all", "b", "c"]);
    });

    test("another tuning writes every bar again and settles none", () => {
        session.retune(0, [62, 57, 53, 48, 43, 38]);
        expect(ids()).toEqual(["early", "early2", "late", "piano"]);
        expect(session.score.tracks[0].staves[0].tuning[5]).toBe(38);
    });

    test("they stay with their bars, and go with their part", () => {
        at(0, 1);
        session.insertBar();
        expect(session.state.doubts.map((d) => [d.id, d.bar])).toEqual([["late", 4], ["piano", 0], ["early", 2], ["early2", 2]]);
        expect([0, 1, 2, 3, 4].map((bar) => session.printedBar(bar))).toEqual([0, null, 1, 2, 3]);
        session.undo();
        expect([0, 1, 2, 3].map((bar) => session.printedBar(bar))).toEqual([0, 1, 2, 3]);
        session.deleteBar();
        expect(ids()).toEqual(["late", "piano"]);
        expect([0, 1, 2].map((bar) => session.printedBar(bar))).toEqual([0, 2, 3]);
        session.removeTrack(1);
        expect(ids()).toEqual(["late"]);
    });

    test("what is saved has those still open and the printed bars, and opens the same", () => {
        at(0, 1);
        session.insertBar();
        session.step(1);
        session.acceptDoubt(session.state.doubts.find((d) => d.id === "early")!);
        const { gp, review } = session.export();
        expect(review).toMatchObject({ printed: [0, null, 1, 2, 3], barTimes: [0, 1.5, 3, 4.5, 8.5, 12.5] });
        const again = new Session(readBack(gp), settings, JSON.parse(JSON.stringify(review)), { render() {} });
        expect(again.state.doubts.map((d) => d.id).sort()).toEqual(["early2", "late", "piano"]);
        expect(again.printedBar(2)).toBe(1);
        expect(again.times()).toEqual(review.barTimes);
    });
});

describe("time without a recording", () => {
    test("each bar lasts what its time and the tempo say", () => {
        expect(session.times()).toEqual([0, 1.5, 3, 7, 11]);
        expect(session.placeAt(2.25)).toEqual({ bar: 1, tick: 1440 });
        expect(session.secondsAt(2, 1920)).toBe(5);
    });

    test("another time moves what comes after it, and settles its own bar only", () => {
        at(0, 0);
        session.setTime(4, 4, false);
        expect(session.times()).toEqual([0, 2, 3.5, 7.5, 11.5]);
        expect(ids()).toEqual(["early", "early2", "late"]);
        session.undo();
        expect(session.times()).toEqual([0, 1.5, 3, 7, 11]);
        expect(ids()).toContain("piano");
    });

    test("a new bar is as long as its time says, with a rest that fills it", () => {
        at(0, 1);
        session.insertBar();
        expect(beats(staffOf(session.score, 0).bars[1])[0]).toBe("0+2880:");
        expect(session.times().slice(1, 3)).toEqual([1.5, 3]);
    });
});

describe("a second voice and a second staff", () => {
    const further = () => session.score.tracks.map((t) => t.staves.map((s) => s.bars.map((bar) => beats(bar).slice(s.index ? 0 : 1))));

    test("stay as they are through editing, saving and reading back", () => {
        const before = further();
        expect(before[0][0][1]).toEqual(["0+2880:55"]);
        expect(before[1][1][1][0]).toBe("0+1440:48 1440+1440:52");
        at(0, 1, 1);
        session.run(() => session.controller.setFretAtCursor(8));
        session.run(() => session.controller.deleteBeatAtCursor());
        at(1, 1);
        session.changePitch(beatsOf(staffOf(session.score, 1).bars[1])[0].notes[0], 74);
        expect(further()).toEqual(before);
        const again = readBack(session.export().gp);
        expect(again.tracks.map((t) => t.staves.map((s) => s.bars.map((bar) => beats(bar).slice(s.index ? 0 : 1))))).toEqual(before);
    });

    test("are named, and a click on them goes to what the first voice has then", () => {
        expect(session.further()).toBe("a second voice");
        const low = session.score.tracks[1].staves[1].bars[1].voices[0].beats[1];
        session.showTrack(1);
        expect(session.further()).toBe("a second staff");
        session.goTo(low);
        const { bar, beat } = session.state;
        expect([bar, beat]).toEqual([1, 0]);
        expect(session.controller.cursor.resolve()!.beat).toBe(staffOf(session.score, 1).bars[1].voices[0].beats[0]);
    });

    test("a new tuning of a guitar keeps the pitch of both voices", () => {
        const pitches = () => staffOf(session.score, 0).bars.flatMap((bar) => bar.voices.flatMap((v) => v.beats.flatMap((b) => b.notes.map(pitchOf))));
        const before = pitches();
        session.retune(0, [62, 57, 53, 48, 43, 38]);
        expect(pitches()).toEqual(before);
    });
});

describe("one string has one note at a time", () => {
    const REFUSED = "The second voice has a note on that string at the same moment, and a string plays one at a time. Nothing was changed.";
    const written = () => alphaTab.model.JsonConverter.scoreToJson(session.score);
    const type = (command: string, arg?: number) => commands(session, {})(command, arg);
    const strings = (bar: number) => staffOf(session.score, 0).bars[bar].voices.map((v) => v.beats.map((b) => b.notes.map((n) => `${n.string}:${n.fret}`).join(",")));

    test("a number is refused where the second voice has a note, and taken where it has none", () => {
        const before = written();
        at(0, 1);
        session.controller.cursor.pos.string = 4; // the open third string, from the lowest
        type("setFret", 5);
        expect(session.state.message).toBe(REFUSED);
        expect(written()).toBe(before);
        expect([session.state.canUndo, session.state.dirty, session.state.bar, session.state.string]).toEqual([false, false, 1, 4]);
        expect(ids()).toContain("early");
        type("moveRight");
        type("setFret", 5);
        expect(session.state.message).toBe("");
        expect(strings(1)[0][1]).toBe("1:5,4:5");
    });

    test("nor can a change of the rhythm or a copy bring one there", () => {
        at(0, 1, 1);
        session.controller.cursor.pos.string = 4;
        type("setFret", 5);
        type("copyBeat");
        const before = written();
        type("moveLeft");
        for (const command of ["deleteBeat", "pasteBeat"]) {
            type(command);
            expect(session.state.message).toBe(REFUSED);
            expect(written()).toBe(before);
        }
    });

    const guitar = (first: string, second: string) => {
        const tex = `\\track "Guitar" \\staff {tabs} \\voice ${first} \\voice ${second}`;
        session = new Session(
            alphaTab.importer.ScoreLoader.loadAlphaTex(tex, settings),
            settings,
            { marks: [], candidates: [], passes: 0, barTimes: [0, 2], tracks: [{ id: "t1", kind: "guitar" }], doubts: [] },
            { render() {} },
        );
    };

    test("a note goes to a string that is free in both voices", () => {
        guitar("10.6.1", "7.5.1");
        const [note] = beatsOf(staffOf(session.score, 0).bars[0])[0].notes;
        session.goTo(note.beat, note);
        session.changePosition(note);
        expect(session.state.message).toBe("");
        expect(strings(0)).toEqual([["3:0"], ["2:7"]]);
    });

    test("a note is added on a string that is free in both voices", () => {
        guitar("0.1.1", "7.5.1");
        at(0, 0);
        session.addPitch(45); // open on the string of the second voice
        expect(session.state.message).toBe("");
        expect(strings(0)).toEqual([["6:0,1:5"], ["2:7"]]);
    });

    test("a new tuning puts the notes of both voices on strings of their own", () => {
        // Each voice alone would have both notes on the lowest string of the new tuning.
        guitar("3.5.1", "3.6.1");
        const pitches = () => staffOf(session.score, 0).bars[0].voices.map((v) => v.beats[0].notes.map(pitchOf).join());
        const before = pitches();
        session.retune(0, [57, 52, 48, 43]);
        expect(session.state.message).toBe("");
        expect(pitches()).toEqual(before);
        const [[a], [b]] = strings(0);
        expect(a.split(":")[0]).not.toBe(b.split(":")[0]);
        // The same note in both voices is played once, on one string.
        guitar("3.5.1", "3.5.1");
        session.retune(0, [62, 57, 53, 48, 43, 38]);
        expect(session.state.message).toBe("");
        expect(strings(0)[0]).toEqual(strings(0)[1]);
    });
});

describe("a click beside the first voice", () => {
    test("is followed by no change of the first voice, until the cursor goes there", () => {
        const before = alphaTab.model.JsonConverter.scoreToJson(session.score);
        const run = commands(session, {});
        const second = staffOf(session.score, 0).bars[1].voices[1].beats[0];
        session.pick(second, null);
        expect(session.state.message).toBe("The note you clicked is in the second voice, which can only be changed in Guitar Pro. It is kept as it is.");
        for (const [command, arg] of [["setFret", 9], ["deleteNote"], ["setDuration", 8], ["toggleDot"], ["insertBeat"], ["toggleDead"], ["copyBeat"], ["cutBeat"]] as const) {
            session.state.message = "";
            run(command, arg);
            expect(session.state.message).toBe("Nothing was changed. The note you clicked is in the second voice, which can only be changed in Guitar Pro.");
        }
        session.addPitch(60);
        session.changePitch(beatsOf(staffOf(session.score, 0).bars[1])[0].notes[0], 60);
        expect(alphaTab.model.JsonConverter.scoreToJson(session.score)).toBe(before);
        run("moveRight");
        run("setFret", 9);
        expect(session.state.message).toBe("");
        expect(beatsOf(staffOf(session.score, 0).bars[1])[1].notes.map((n) => n.fret)).toContain(9);
    });
});

describe("a copied beat", () => {
    /** A piano, guitars with other tunings, and drums, all with an empty second bar. */
    const PARTS = `\\track "Piano" \\instrument piano \\staff {score} (C4 E4).4 {txt "x"} r.2{d} | r.1
        \\track "Guitar" \\staff {tabs} (3.5{pm} 2.4).4 r.2{d} | r.1
        \\track "Low guitar" \\staff {tabs} \\tuning D4 A3 F3 C3 G2 D2 0.1.1 | r.1
        \\track "Two strings" \\staff {tabs} \\tuning E1 E1 0.1.1 | r.1
        \\track "Drums" \\staff {score} \\instrument percussion \\articulation defaults ("Kick (hit)" "Crash high (hit)"{g}).4 r.2{d} | r.1`;
    beforeEach(() => {
        score = readBack(bytes(alphaTab.importer.ScoreLoader.loadAlphaTex(PARTS, settings)));
        const tracks = ["piano", "guitar", "low", "two", "drums"].map((id) => ({ id, kind: id }));
        session = new Session(score, settings, { marks: [], candidates: [], passes: 0, barTimes: [0, 2, 4], tracks, doubts: [] }, { render() {} });
    });
    const run = (command: string) => commands(session, {})(command);
    const notesOf = (track: number, bar: number) => beatsOf(staffOf(session.score, track).bars[bar])[0].notes;
    const heard = (track: number, bar: number) => notesOf(track, bar).map(pitchOf).sort((a, b) => a - b);

    test.each([["piano", 0, [60, 64]], ["drums", 4, [35, 49]]] as const)("of the %s keeps its notes, also in the file", (_, track, pitches) => {
        expect(heard(track, 0)).toEqual(pitches);
        at(track, 0);
        run("copyBeat");
        at(track, 1);
        run("pasteBeat");
        expect(session.state.message).toBe("");
        expect(heard(track, 1)).toEqual(pitches);
        at(track, 0);
        run("cutBeat");
        expect(heard(track, 0)).toEqual([]);
        run("pasteBeat");
        expect(heard(track, 0)).toEqual(pitches);
        const again = readBack(session.export().gp);
        expect(beatsOf(staffOf(again, track).bars[1])[0].notes.map(pitchOf).sort((a, b) => a - b)).toEqual(pitches);
    });

    test("sounds the same in another part, written as that part is", () => {
        at(1, 0);
        run("copyBeat");
        at(2, 1);
        run("pasteBeat");
        expect(heard(2, 1)).toEqual(heard(1, 0));
        expect(notesOf(2, 1).map((n) => n.fret).sort()).toEqual([4, 5]);
        expect(notesOf(2, 1).filter((n) => n.isPalmMute)).toHaveLength(1);
        at(0, 1);
        run("pasteBeat");
        expect(heard(0, 1)).toEqual([48, 52]);
    });

    test("is refused where it cannot be played", () => {
        const before = alphaTab.model.JsonConverter.scoreToJson(session.score);
        for (const [from, to, message] of [
            [0, 4, "These notes cannot be pasted into a drum part."],
            [4, 0, "Drums can only be pasted into a drum part."],
            [0, 3, "This part cannot play the copied notes here."],
        ] as const) {
            at(from, 0);
            run("copyBeat");
            at(to, 1);
            run("pasteBeat");
            expect(session.state.message).toBe(message);
        }
        expect(alphaTab.model.JsonConverter.scoreToJson(session.score)).toBe(before);
    });

    test("and notes that move to another part keep how they are played", () => {
        at(1, 0);
        session.give(session.notesIn(0, 0), 2);
        expect(heard(2, 0)).toEqual([48, 52, 62]);
        expect(notesOf(2, 0).filter((n) => n.isPalmMute)).toHaveLength(1);
    });

    test("and grace notes stay grace notes before theirs, in an empty bar and in one with notes", () => {
        const tex = `\\track "Guitar" \\staff {tabs} 3.3{gr}.8 5.3.4{tp 16} 7.3.2{d} | 5.3{gr}.8 7.3.1
            \\track "Other" \\staff {tabs} 0.1.1 | 0.1.1`;
        score = alphaTab.importer.ScoreLoader.loadAlphaTex(tex, settings);
        const tracks = ["guitar", "other"].map((id) => ({ id, kind: "guitar" }));
        session = new Session(score, settings, { marks: [], candidates: [], passes: 0, barTimes: [0, 2, 4], tracks, doubts: [] }, { render() {} });
        const [none, before] = [alphaTab.model.GraceType.None, alphaTab.model.GraceType.BeforeBeat];
        const written = (bar: number) => beatsOf(staffOf(session.score, 1).bars[bar]).map((b) => [b.graceType, b.notes.map(pitchOf).join(), b.isTremolo]);
        at(1, 1);
        run("deleteNote");
        session.showTrack(0);
        session.give(session.notesIn(0, 1), 1);
        expect(session.state.message).toBe("");
        expect(written(0)).toEqual([[before, "58", false], [none, "64,60", false], [none, "62", false]]);
        expect(written(1)).toEqual([[before, "60", false], [none, "62", false]]);
        expect(session.controller.barFill()).toMatchObject({ used: 3840, capacity: 3840 });
        expect(session.notesIn(0, 1)).toEqual([]);
    });
});

describe("a deleted bar", () => {
    test("leaves the repeat and the tempo to its neighbours, and undo brings all back", () => {
        const signs = () => session.score.masterBars.map((b) => [b.isRepeatStart, b.repeatCount, b.tempoAutomations.map((a) => a.value).join(), b.section?.text ?? ""]);
        session.score.masterBars[2].section = Object.assign(new alphaTab.model.Section(), { text: "Verse" });
        const before = signs();
        expect(before).toEqual([[true, 0, "120", ""], [false, 2, "", ""], [false, 0, "60", "Verse"], [false, 0, "", ""]]);
        at(0, 2);
        session.deleteBar();
        expect(signs()[2]).toEqual([false, 0, "60", "Verse"]);
        expect(session.times()).toEqual([0, 1.5, 3, 7]);
        at(0, 1);
        session.deleteBar();
        expect(signs()[0]).toEqual([true, 2, "120", ""]);
        session.undo();
        session.undo();
        expect(signs()).toEqual(before);
    });
});

describe("the sound of a tab", () => {
    beforeAll(() => void vi.stubGlobal("fetch", async () => new Response(new Uint8Array(8)))); // the sounds
    afterAll(() => void vi.unstubAllGlobals());
    const signs = () => session.score.masterBars.map((b) => [b.isRepeatStart, b.repeatCount, b.alternateEndings, b.directions?.size ?? 0, b.tempoAutomations.map((a) => a.value).join()]);

    /** What alphaTab's player would play, bar by bar, when the notes are read. */
    function played(): number[] {
        const controller = new alphaTab.midi.MidiFileGenerator(session.score, settings, new Proxy({}, { get: () => () => {} }) as never);
        controller.generate();
        return controller.tickLookup.masterBars.map((b) => b.masterBar.index);
    }

    test("has each bar once at the time of the page, and the score is as before at once", async () => {
        session.score.masterBars[1].alternateEndings = 1;
        session.score.masterBars[2].addDirection(alphaTab.model.Direction.TargetFine);
        const before = signs();
        expect(played()).toEqual([0, 1, 0, 2, 3]);
        let heard: { bars: number[]; tempos: (number | undefined)[] } | null = null;
        const exportAudio = vi.fn(async () => {
            heard = { bars: played(), tempos: session.score.masterBars.map((b) => b.tempoAutomation?.value) };
            throw new Error("no sound here");
        });
        const making = synthesize({ exportAudio, score: session.score } as never, session.score, 0, session.times(), 11).catch((e: Error) => e.message);
        expect(signs()).toEqual(before);
        expect(await making).toBe("no sound here");
        expect(heard).toEqual({ bars: [0, 1, 2, 3], tempos: [120, 120, 60, 60] });
    });

    test("puts the score back also when it cannot begin", async () => {
        const before = signs();
        const exportAudio = () => {
            throw new Error("no worker");
        };
        await expect(synthesize({ exportAudio, score: session.score } as never, session.score, 0, session.times(), 11)).rejects.toThrow("no worker");
        expect(signs()).toEqual(before);
    });
});

test("every drum that Guitar Pro writes has a name", () => {
    const sounds = Array.from({ length: 53 }, (_, i) => 35 + i);
    const names = sounds.map((pitch) => noteName(pitch, true));
    expect(names.filter((name) => name.startsWith("Sound"))).toEqual([]);
    expect(new Set(names).size).toBe(sounds.length);
});
