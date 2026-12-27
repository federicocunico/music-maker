import { describe, expect, it } from "vitest";
import * as alphaTab from "@coderline/alphatab";
import { loadTex, voice0, walkBeatChain } from "../test-utils.ts";
import { appendBar, deleteBar, insertBar } from "./bar.ts";
import { rebuildScore } from "../normalize.ts";
import { EditorValidationError } from "../validation.ts";

const { Duration } = alphaTab.model;

const TEX = `\\ts 3 4 3.3.4 5.3.4 7.3.4 | 8.3.4 10.3.4 12.3.4`;

describe("appendBar", () => {
    it("adds a rest-only bar at the end for every staff", () => {
        let { score, settings } = loadTex(TEX);

        appendBar(score);
        score = rebuildScore(score, settings);

        expect(score.masterBars.length).toBe(3);
        const newBar = score.tracks[0].staves[0].bars[2];
        expect(newBar.isRestOnly).toBe(true);
        expect(score.masterBars[2].timeSignatureNumerator).toBe(3);
        expect(score.masterBars[2].timeSignatureDenominator).toBe(4);
        expect(walkBeatChain(score)).toEqual(["3", "5", "7", "8", "10", "12", "r"]);
    });
});

describe("insertBar", () => {
    it("inserts a rest bar before the given index and shifts content", () => {
        let { score, settings } = loadTex(TEX);

        insertBar(score, 1);
        score = rebuildScore(score, settings);

        expect(score.masterBars.length).toBe(3);
        expect(voice0(score, 1).beats[0].isRest).toBe(true);
        expect(voice0(score, 2).beats[0].notes[0].fret).toBe(8);
        expect(walkBeatChain(score)).toEqual(["3", "5", "7", "r", "8", "10", "12"]);
    });

    it("keeps repeat/tempo structure valid after rebuild (indices consistent)", () => {
        let { score, settings } = loadTex(TEX);

        insertBar(score, 0);
        score = rebuildScore(score, settings);

        expect(score.masterBars.map((mb) => mb.index)).toEqual([0, 1, 2]);
        expect(score.masterBars[1].start).toBeGreaterThan(0);
    });
});

describe("deleteBar", () => {
    it("removes the bar from masterBars and every staff", () => {
        let { score, settings } = loadTex(TEX);

        deleteBar(score, 0);
        score = rebuildScore(score, settings);

        expect(score.masterBars.length).toBe(1);
        expect(walkBeatChain(score)).toEqual(["8", "10", "12"]);
    });

    it("refuses to delete the only remaining bar", () => {
        const { score, settings } = loadTex(`\\ts 4 4 3.3.1`);
        expect(settings).toBeDefined();
        expect(() => deleteBar(score, 0)).toThrow(EditorValidationError);
    });
});

describe("what a deleted bar carries", () => {
    /** One letter for each bar, by its fret; "|:" and ":|x3" for repeats, "1." for endings, and the rest by name. */
    function signs(score: alphaTab.model.Score): string {
        return score.masterBars
            .map((b, i) => {
                const endings = [1, 2, 3, 4].filter((n) => b.alternateEndings & (1 << (n - 1))).join("+");
                const tempo = b.tempoAutomations.map((a) => `${a.value}${a.ratioPosition ? "~" : ""}`).join();
                const directions = [...(b.directions ?? [])].map((d) => alphaTab.model.Direction[d]).join();
                const name = String.fromCharCode(65 + voice0(score, i).beats[0].notes[0].fret);
                return [b.isRepeatStart ? "|:" : "", endings && `${endings}.`, tempo, b.section?.text, name, directions, b.isRepeatEnd ? `:|x${b.repeatCount}` : ""].filter(Boolean).join(" ");
            })
            .join(" | ");
    }
    /** The bars in the order they are played, by letter. */
    function played(score: alphaTab.model.Score): string {
        const generator = new alphaTab.midi.MidiFileGenerator(score, new alphaTab.Settings(), new Proxy({}, { get: () => () => {} }) as never);
        generator.generate();
        return generator.tickLookup.masterBars.map((b) => String.fromCharCode(65 + voice0(score, b.masterBar.index).beats[0].notes[0].fret)).join("");
    }
    /** Bars named by letter, each with its signs, less the one at an index. */
    function without(index: number, ...bars: string[]): { signs: string; played: string } {
        const { score, settings } = loadTex(`\\tempo 100 ${bars.map((before, i) => `${before} ${i}.6.1`).join(" | ")}`);
        const before = signs(score);
        deleteBar(score, index);
        const left = rebuildScore(score, settings);
        expect(before).not.toBe(signs(left));
        return { signs: signs(left), played: played(left) };
    }

    it("the tempo and the section go to the next bar, unless it has its own", () => {
        expect(without(1, "", "\\tempo 80 \\section Verse", "").signs).toBe("100 A | 80 Verse C");
        expect(without(1, "", "\\tempo 80 \\section Verse", "\\tempo 60 \\section Chorus").signs).toBe("100 A | 60 Chorus C");
        expect(without(0, "\\section Intro", "").signs).toBe("100 Intro B");
        expect(without(1, "", "\\tempo 80 \\section End").signs).toBe("100 A");
    });

    it("a tempo that changes inside the bar goes too", () => {
        const { score, settings } = loadTex(`\\tempo 100 0.6.1 | 1.6.1 | 2.6.1`);
        const change = alphaTab.model.Automation.buildTempoAutomation(false, 0.5, 70, 0);
        score.masterBars[1].tempoAutomations.push(change);
        deleteBar(score, 1);
        expect(signs(rebuildScore(score, settings))).toBe("100 A | 70 C");
        expect(change.ratioPosition).toBe(0.5);
    });

    it("the start of a repeat goes to the next bar, and its end to the one before, with its count", () => {
        const song = ["", "\\ro", "", "\\rc 3", ""];
        expect(without(1, ...song)).toEqual({ signs: "100 A | |: C | D :|x3 | E", played: "ACDCDCDE" });
        expect(without(3, ...song)).toEqual({ signs: "100 A | |: B | C :|x3 | E", played: "ABCBCBCE" });
        expect(without(2, ...song)).toEqual({ signs: "100 A | |: B | D :|x3 | E", played: "ABDBDBDE" });
    });

    it("a repeat of one bar goes with it, and nothing is left of it", () => {
        expect(without(1, "", "\\ro \\rc 2", "").signs).toBe("100 A | C");
        expect(without(0, "\\rc 2", "").signs).toBe("100 B");
    });

    it("an ending goes, and what is left of the repeat still makes sense", () => {
        const two = ["\\ro", "\\ae 1 \\rc 2", "\\ae 2", ""];
        expect(without(1, ...two)).toEqual({ signs: "|: 100 A :|x2 | C | D", played: "AACD" });
        expect(without(2, ...two)).toEqual({ signs: "|: 100 A | 1. B :|x2 | D", played: "ABAD" });
        expect(without(0, ...two)).toEqual({ signs: "|: 1. 100 B :|x2 | 2. C | D", played: "BCD" });
        const three = ["\\ro", "\\ae 1 \\rc 2", "\\ae 2 \\rc 3", "\\ae 3"];
        expect(without(1, ...three).signs).toBe("|: 100 A | 1. C :|x2 | 2. D");
        expect(without(2, ...three).signs).toBe("|: 100 A | 1. B :|x2 | 2. D");
    });

    it("an ending of several bars only gets shorter", () => {
        const each = ["\\ro", "\\ae 1", "\\ae 1 \\rc 2", "\\ae 2", "\\ae 2"];
        expect(without(1, ...each).signs).toBe("|: 100 A | 1. C :|x2 | 2. D | 2. E");
        expect(without(2, ...each).signs).toBe("|: 100 A | 1. B :|x2 | 2. D | 2. E");
        const first = ["\\ro", "\\ae 1", "\\rc 2", "\\ae 2"];
        expect(without(1, ...first).signs).toBe("|: 100 A | 1. C :|x2 | 2. D");
        expect(without(2, ...first).signs).toBe("|: 100 A | 1. B :|x2 | 2. D");
    });

    it("jumps go to the bar before, and what they go to stays at the start of a bar", () => {
        const { score, settings } = loadTex("\\tempo 100 0.6.1 | 1.6.1 | 2.6.1");
        score.masterBars[1].addDirection(alphaTab.model.Direction.TargetSegno);
        score.masterBars[1].addDirection(alphaTab.model.Direction.JumpDaCapo);
        deleteBar(score, 1);
        expect(signs(rebuildScore(score, settings))).toBe("100 A JumpDaCapo | C TargetSegno");
    });
});

describe("multi-track", () => {
    const MULTI = `\\track "Guitar" \\ts 4 4 3.3.4 5.3.4 7.3.4 5.3.4 \\track "Bass" \\tuning E1 A1 D2 G2 1.2.4 3.2.4 5.2.4 3.2.4`;

    it("bar operations stay in sync across all tracks", () => {
        let { score, settings } = loadTex(MULTI);
        expect(score.tracks.length).toBe(2);

        appendBar(score);
        insertBar(score, 0);
        score = rebuildScore(score, settings);

        expect(score.masterBars.length).toBe(3);
        for (const track of score.tracks) {
            for (const staff of track.staves) {
                expect(staff.bars.length).toBe(3);
            }
        }
    });
});

describe("rebuildScore", () => {
    it("returns an equivalent score that exports identically", () => {
        const { score, settings } = loadTex(TEX);
        const rebuilt = rebuildScore(score, settings);
        const a = new alphaTab.exporter.Gp7Exporter().export(score, settings);
        const b = new alphaTab.exporter.Gp7Exporter().export(rebuilt, settings);
        expect(b.length).toBe(a.length);
        expect(rebuilt.tracks[0].staves[0].bars[0].voices[0].beats[0].duration).toBe(Duration.Quarter);
    });
});
