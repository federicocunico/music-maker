import { describe, expect, test } from "vitest";
import type { Operation } from "../api.ts";
import { assign, ownerIn } from "./assignment.ts";
import { snapTempo, TapTempo } from "./tempo.ts";

const PAIR: [string, string] = ["guitar", "winds"];
const move = (to: string, start: number, end: number): Operation => ({
    op: "reassign",
    part: PAIR.find((p) => p !== to)!,
    to,
    start,
    end,
    doubtful: true,
});

describe("answers about parts", () => {
    test("a new answer replaces the old one, and null restores the suggestion", () => {
        const other: Operation = { op: "remove", part: "voice" };
        const winds = assign([other], PAIR, { start: 2, end: 8 }, "winds");
        expect(winds).toEqual([other, move("winds", 2, 8)]);
        expect(ownerIn(winds, PAIR, { start: 2, end: 8 })).toBe("winds");
        const guitar = assign(winds, PAIR, { start: 2, end: 8 }, "guitar");
        expect(guitar).toEqual([other, move("guitar", 2, 8)]);
        expect(assign(guitar, PAIR, { start: 2, end: 8 }, null)).toEqual([other]);
    });

    test("one bar can differ from the answer for all of them", () => {
        const all = assign([], PAIR, { start: 2, end: 8 }, "winds");
        const mixed = assign(all, PAIR, { start: 4, end: 6 }, "guitar");
        expect(mixed).toEqual([move("winds", 2, 4), move("winds", 6, 8), move("guitar", 4, 6)]);
        expect(ownerIn(mixed, PAIR, { start: 2, end: 8 })).toBe(null);
        expect(ownerIn(mixed, PAIR, { start: 4, end: 6 })).toBe("guitar");
        expect(ownerIn(mixed, PAIR, { start: 6, end: 8 })).toBe("winds");
    });

    test("moves made by hand and other instruments are not touched", () => {
        const hand: Operation = { ...move("winds", 2, 8), doubtful: undefined };
        const bass: Operation = { op: "reassign", part: "bass", to: "winds", start: 2, end: 8, doubtful: true };
        expect(assign([hand, bass], PAIR, { start: 2, end: 8 }, null)).toEqual([hand, bass]);
    });
});

describe("tapping", () => {
    test("four taps give a tempo, and a pause starts again", () => {
        const taps = new TapTempo();
        expect([0, 0.5, 1].map((t) => taps.tap(t))).toEqual([null, null, null]);
        expect(taps.tap(1.5)).toBeCloseTo(120);
        expect(taps.tap(9)).toBe(null);
    });

    test("uneven fingers still mean the detected beat", () => {
        expect(snapTempo(119, 122).bpm).toBe(122);
        expect(snapTempo(63, 122)).toEqual({ bpm: 61, factor: 0.5 });
        expect(snapTempo(100, 122)).toEqual({ bpm: 100, factor: null });
    });
});
