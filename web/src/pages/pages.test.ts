import { describe, expect, test } from "vitest";
import type { Operation } from "../api.ts";
import type { Song } from "../api.ts";
import { downloadState, roughly, timesOf, waitsFor } from "../common.ts";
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

describe("downloads", () => {
    test("say how far they are, and when they cannot", () => {
        const model = { name: "MuScriptor large", done: 1.2e9, total: 3.1e9, checking: false };
        expect(downloadState(model)).toEqual({
            label: "Downloading MuScriptor large, needed only the first time",
            value: 1.2e9 / 3.1e9,
            note: "1.2 of 3.1 GB",
        });
        expect(downloadState({ ...model, done: 5e8, total: null }).value).toBeNull();
        expect(downloadState({ ...model, checking: true })).toEqual({ label: "Checking MuScriptor large", value: null, note: "" });
    });
});

describe("expected times", () => {
    test("long ones are told in hours", () => {
        expect([20, 61, 3600, 9100].map(roughly)).toEqual([
            "less than a minute",
            "about 1 minute",
            "about 60 minutes",
            "about 2.5 hours",
        ]);
    });
});

test("a queued song says what it waits for", () => {
    const memory = { for: "memory" as const, free: 6 * 2 ** 30, needed: 11 * 2 ** 30, ours: false };
    expect(waitsFor(memory, 1)).toBe("Waiting for graphics memory: 6 GB free, 11 GB needed");
    expect(waitsFor({ ...memory, ours: true }, 1)).toBe("Waiting for graphics memory until a run ends: 6 GB free, 11 GB needed");
    expect(waitsFor({ for: "paused" })).toBe("Waiting: the queue is paused");
    expect(waitsFor({ for: "place" }, 1, "Tune")).toBe("Waiting for Tune to finish");
    expect(waitsFor({ for: "place" }, 2)).toBe("Waiting for its turn, 2 runs ahead");
});

test("times are those of the clock", () => {
    const noon = new Date().setHours(12, 0, 0, 0) / 1000;
    const song = (more: object) => ({ startsAt: noon, endsAt: noon + 1800, stopsAt: null, job: { state: "queued", waits: { for: "place" } }, ...more }) as Song;
    const clock = (seconds: number) => new Date(1000 * seconds).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    expect(timesOf(song({}))).toBe(`Starts at about ${clock(noon)} and is ready at about ${clock(noon + 1800)}`);
    expect(timesOf(song({ job: { state: "running", waits: null }, stopsAt: "parts" }))).toBe(`The song asks you at about ${clock(noon + 1800)}`);
    expect(timesOf(song({ job: { state: "queued", waits: { for: "memory" } } }))).toMatch(/if that memory is freed soon$/);
    expect(timesOf(song({ job: { state: "queued", waits: { for: "memory", ours: true } } }))).not.toMatch(/if/);
    expect(timesOf(song({ endsAt: null }))).toBe("");
});
