import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, h, nextTick, reactive, shallowRef } from "vue";
import { api, type Song } from "../api.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import type { Session } from "../review/session.ts";
import { synthesize } from "../review/synth.ts";
import TabPage from "./TabPage.vue";

// A tab made from a sheet: a guitar with a second voice in 3/4 and then 4/4, and drums.
vi.mock("../api.ts", async () => {
    const alphaTab = await import("@coderline/alphatab");
    const settings = new alphaTab.Settings();
    const tex = `\\tempo 120
        \\track "Guitar" \\staff {tabs} \\voice \\ts 3 4 3.6.4 5.6.4 7.6.4 | \\ts 4 4 :4 3.6 5.6 7.6 8.6 | 3.6.1 \\voice 0.3.2{d} | r.1 | r.1
        \\track "Drums" \\staff {score} \\instrument percussion \\articulation defaults "Snare (hit)".2{d} | "Snare (hit)".1 | r.1`;
    const score = alphaTab.importer.ScoreLoader.loadAlphaTex(tex, settings);
    const place = (number: number, page: number, x0: number, tracks: object) => ({ number, page, top: 60, bottom: 340, x0, x1: x0 + 200, tracks });
    const both = { t1: [100, 180], t2: [260, 300] };
    const info = {
        source: "sheet",
        score: "first",
        barTimes: [0, 1.5, 3.5, 5.5],
        times: [[3, 4], [4, 4], [4, 4]],
        passes: 0,
        tracks: [{ id: "t1", kind: "guitar", name: "Guitar", stem: null }, { id: "t2", kind: "drums", name: "Drums", stem: null }],
        marks: [],
        candidates: [],
        suggestions: [],
        techniques: [],
        rejected: [],
        doubts: [
            { id: "d1", track: "t1", bar: 1, tick: 960, reason: "disagree", text: "The staff has G4, the tab has A4." },
            { id: "d2", track: "t2", bar: 0, tick: null, reason: "drum", text: "A square head stands for no known drum." },
        ],
        repeats: true,
        assumed: [{ what: "tempo", track: null, text: "No tempo is printed, so 120 was taken." }],
        pages: [{ width: 600, height: 800 }, { width: 600, height: 800 }],
        places: [place(1, 1, 60, both), place(2, 1, 260, both), place(3, 2, 60, both)],
    };
    const generated = new alphaTab.exporter.Gp7Exporter().export(score, settings);
    const saved: { gp: Uint8Array; review: unknown }[] = [];
    return {
        api: {
            score: vi.fn(),
            sheetScore: vi.fn(async () => JSON.parse(JSON.stringify(info))),
            sheetUrl: (_: string, page: number, strip: object) => `/sheet/${page}?${JSON.stringify(strip)}`,
            versions: vi.fn(async () => [{ id: "generated" }, ...saved.map((_, i) => ({ id: String(i + 1), outdated: false })).reverse()]),
            version: vi.fn(async (_: string, id: string) => ({ score: "first", review: saved[Number(id) - 1].review })),
            kinds: vi.fn(async () => ({ kinds: [], tunings: [] })),
            save: vi.fn(async (_: string, body: { gp: string; review: unknown }) => {
                saved.push({ gp: Uint8Array.from(atob(body.gp), (c) => c.charCodeAt(0)), review: body.review });
                return { id: String(saved.length) };
            }),
            export: vi.fn(async () => ({ folder: null, files: ["Tune.gp", "Tune.mid"] })),
            exportUrl: (_: string, file: string) => file,
            tab: vi.fn(async (_: string, id: string) => (id === "generated" ? generated : saved[Number(id) - 1].gp)),
            forget: () => saved.splice(0),
        },
    };
});
vi.mock("../review/synth.ts", () => ({ synthesize: vi.fn(async () => ({})) }));
vi.mock("../tab/ScoreView.vue", async () => {
    const alphaTab = await import("@coderline/alphatab");
    return {
        default: {
            props: ["session"],
            emits: ["pick"],
            setup: (props: { session: Session }, { expose, emit }: { expose(o: object): void; emit(...args: unknown[]): void }) => {
                expose({ api: { settings: new alphaTab.Settings() }, draw() {} });
                picked.now = (...args) => emit("pick", ...args);
                picked.session = () => props.session;
                return () => null;
            },
        },
    };
});
/** A click on the score, and what the score is given. */
const picked = vi.hoisted(() => ({ now: (..._: unknown[]) => {}, session: () => null as unknown as Session }));

const song = { id: "tune", source: "sheet", pages: 2, duration: 5.5, stages: [{ name: "staves", done: true }], job: null, stems: [] } as unknown as Song;
const state = reactive({ playing: false, position: 0, speed: 1, loop: null as object | null, loading: [] as string[], error: null });
const makers = new Map<string, () => Promise<unknown>>();
const player = {
    duration: 0,
    state,
    setDuration: vi.fn((seconds: number) => (player.duration = seconds)),
    mix: vi.fn(),
    make: vi.fn((id: string, maker: () => Promise<unknown>) => void makers.set(id, maker)),
    seek: vi.fn((seconds: number) => (state.position = seconds)),
    setLoop: vi.fn((loop: object | null) => (state.loop = loop)),
    setSpeed: vi.fn(),
    play: vi.fn(async () => {}),
    pause: vi.fn(),
    toggle: vi.fn(),
};

let page: App;
let box: HTMLElement;

async function open() {
    box = document.body.appendChild(document.createElement("div"));
    box.innerHTML = '<div id="actions"></div><div></div>';
    page = createApp({ render: () => h(TabPage, { song }) });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(box.lastElementChild!);
    await vi.waitFor(() => expect(box.querySelector("aside.side")).not.toBeNull());
    await nextTick();
}
function close() {
    page.unmount();
    box.remove();
}
beforeEach(async () => {
    vi.clearAllMocks();
    makers.clear();
    Object.assign(state, { playing: false, position: 0, loop: null });
    localStorage.clear();
    (api as unknown as { forget(): void }).forget();
    await open();
});
afterEach(close);

const button = (text: string) => [...box.querySelectorAll("button")].find((b) => b.textContent!.trim() === text)!;
async function press(text: string) {
    button(text).click();
    await nextTick();
    await nextTick();
}
async function key(code: string, init: KeyboardEventInit = {}) {
    document.body.dispatchEvent(new KeyboardEvent("keydown", { code, key: code, bubbles: true, cancelable: true, ...init }));
    await nextTick();
    await nextTick();
}
const side = () => box.querySelector("aside.side")!.textContent!;
const count = () => box.querySelector(".steps span")!.textContent!.trim();
/** What the picture of the sheet shows: its address, and where the bar is marked. */
const picture = () => {
    const mark = box.querySelector<HTMLElement>("section.sheet .mark")?.style;
    return [box.querySelector("section.sheet img")!.getAttribute("src"), mark && [mark.left, mark.width].map(parseFloat).map(Math.round).join(" ")];
};

describe("the sound of a sheet", () => {
    test("is that of its tracks, heard without asking for them", () => {
        expect(api.score).not.toHaveBeenCalled();
        expect(player.setDuration).toHaveBeenLastCalledWith(5.5);
        expect(player.mix).toHaveBeenLastCalledWith({ "tab:t1": 0.8, "tab:t2": 0.8, click: 0 });
        expect([...makers.keys()].sort()).toEqual(["click", "tab:t1", "tab:t2"]);
    });

    test("has the times of the bars, which another time changes", async () => {
        await makers.get("tab:t2")!();
        expect(vi.mocked(synthesize).mock.lastCall!.slice(2)).toEqual([1, [0, 1.5, 3.5, 5.5], 5.5]);
        await press("Repeat");
        expect(state.loop).toEqual({ start: 0, end: 1.5 });
        button("Edit").click();
        await nextTick();
        await press("Bar settings…");
        const beats = box.querySelector<HTMLInputElement>('dialog input[type="number"]')!;
        beats.value = "4";
        beats.dispatchEvent(new Event("input"));
        await press("Apply");
        await vi.waitFor(() => expect(player.duration).toBe(6));
        expect(state.loop).toEqual({ start: 0, end: 2 });
    });

    test("repeats bars that are still there when the last ones are deleted", async () => {
        const fields = () => [...box.querySelectorAll<HTMLInputElement>(".bars input")].map((i) => i.value);
        await key("End", { ctrlKey: true });
        await press("Repeat");
        expect(state.loop).toEqual({ start: 3.5, end: 5.5 });
        await key("Delete", { ctrlKey: true });
        expect(fields()).toEqual(["2", "2"]);
        expect(state.loop).toEqual({ start: 1.5, end: 3.5 });
        await vi.waitFor(() => expect(player.duration).toBe(3.5));
        expect(state.loop).toEqual({ start: 1.5, end: 3.5 });
    });

    test("can be that of one track, and the mixer has no recording", async () => {
        const mixer = box.querySelector('aside[aria-label="Mixer"]')!;
        expect([...mixer.querySelectorAll("h3")].map((x) => x.textContent)).toEqual(["Played by the computer"]);
        await press("Play guitar only");
        expect(player.mix).toHaveBeenLastCalledWith({ "tab:t1": 0.8, "tab:t2": 0, click: 0 });
    });
});

test("nothing that needs a recording is offered", async () => {
    expect(box.querySelector("select option")!.textContent).toBe("As read");
    expect(box.querySelector("svg[viewBox='0 0 1000 100'] rect")).not.toBeNull(); // the notes of each bar instead of a waveform
    await press("Edit");
    expect(side()).not.toMatch(/Transcribe|known to be right/);
    await press("Export");
    await vi.waitFor(() => expect(box.querySelector("dialog")).not.toBeNull());
    expect(box.querySelector("dialog")!.textContent).not.toContain("audio");
    expect(box.querySelector("dialog")!.textContent).toContain("Repeats are written in it as on the sheet.");
});

test("the page says how repeats are played, what was assumed, and what only Guitar Pro can change", () => {
    expect(side()).toContain("Repeated bars are played once here. Guitar Pro plays them as the sheet says.");
    expect(side()).toContain("No tempo is printed, so 120 was taken.");
    expect(side()).toContain("Guitar has a second voice.");
});

describe("the picture of the sheet", () => {
    const first = '/sheet/1?{"top":60,"bottom":340}';
    const second = '/sheet/2?{"top":60,"bottom":340}';

    test("has the bar of the cursor marked", async () => {
        expect(picture()).toEqual([first, "10 33"]);
        await key("ArrowRight", { ctrlKey: true });
        expect(picture()[1]).toBe("43 33");
        await key("ArrowRight", { ctrlKey: true });
        expect(picture()).toEqual([second, "10 33"]);
    });

    test("follows the sound, then the cursor again", async () => {
        state.playing = true;
        state.position = 4;
        await nextTick();
        await nextTick();
        expect(picture()[0]).toBe(second);
        state.playing = false;
        await nextTick();
        expect(picture()[0]).toBe(second);
        await key("ArrowRight");
        expect(picture()[0]).toBe(first);
    });

    test("stays for a bar that was added, which is not marked", async () => {
        await key("ArrowRight", { ctrlKey: true });
        await key("Insert", { ctrlKey: true });
        expect(picture()).toEqual([first, undefined]);
        expect(box.querySelector("section.sheet")!.textContent).toContain("Bar 2 was added here and is not on the sheet");
        await key("ArrowRight", { ctrlKey: true });
        expect(picture()[1]).toBe("43 33");
        // The third bar of the tab is the second on the sheet, whose number is said.
        expect(box.querySelector("section.sheet")!.textContent).toContain("Bar 2 on the sheet, page 1");
        expect(box.querySelector("section.sheet .box")!.getAttribute("aria-label")).toBe("Bar 2 on the sheet, page 1. Guitar is in view.");
    });

    test("has the keys while it has the focus, but for those that are not of the score", async () => {
        const strip = box.querySelector<HTMLElement>("section.sheet .box")!;
        const send = async (code: string, init: KeyboardEventInit = {}) => {
            const e = new KeyboardEvent("keydown", { code, key: code.replace("Digit", ""), bubbles: true, cancelable: true, ...init });
            strip.dispatchEvent(e);
            await nextTick();
            return e.defaultPrevented;
        };
        strip.focus();
        const { score, state: at } = picked.session();
        const before = [at.bar, at.beat, at.string, at.revision];
        for (const code of ["ArrowDown", "ArrowRight", "PageDown", "Digit7", "KeyR", "Delete"]) {
            expect(await send(code), code).toBe(false);
        }
        expect([at.bar, at.beat, at.string, at.revision]).toEqual(before);
        expect(picked.session().score).toBe(score);
        expect(await send("Space")).toBe(true);
        expect(player.toggle).toHaveBeenCalledOnce();
    });

    test("can be hidden, and stays so", async () => {
        await press("Hide the sheet");
        expect(box.querySelector("section.sheet img")).toBeNull();
        close();
        await open();
        expect(box.querySelector("section.sheet img")).toBeNull();
        await press("Show the sheet");
        expect(box.querySelector("section.sheet img")).not.toBeNull();
    });
});

describe("places to check", () => {
    test("are shown one by one, with the reason in words, across the tracks", async () => {
        expect(count()).toBe("2 places to check");
        await press("Next");
        expect(count()).toBe("1 of 2 places to check");
        expect(side()).toContain("Is this the right note?");
        expect(side()).toContain("Guitar, bar 2, beat 2. The staff has G4, the tab has A4.");
        await key("PageDown");
        expect(side()).toContain("Drums, bar 1. A square head stands for no known drum.");
        expect(box.querySelector('[role="tab"][aria-selected="true"]')!.textContent!.trim()).toBe("Drums");
    });

    test("go when accepted or when their bar is changed, and stay away after a reload", async () => {
        await press("Next");
        await press("It is right");
        expect(count()).toBe("1 of 1 place to check");
        await key("Delete");
        expect(side()).toContain("Nothing left to check.");
        await press("Save a version");
        await vi.waitFor(() => expect(api.save).toHaveBeenCalledOnce());
        expect(vi.mocked(api.save).mock.calls[0][1].review.doubts).toEqual([]);
        close();
        await open();
        expect(side()).toContain("Nothing left to check.");
        expect(side()).toContain("Guitar has a second voice."); // it was read again from what was saved
    });

    test("keep the focus when the last one goes, and come back with an undo", async () => {
        const right = () => button("It is right");
        await press("Next");
        right().focus();
        await press("It is right");
        expect(document.activeElement).toBe(right()); // now of the other one
        await press("It is right");
        expect(document.activeElement!.textContent).toBe("Nothing left to check.");
        await press("Undo");
        expect(count()).toBe("1 of 1 place to check");
        expect(side()).toContain("Drums, bar 1. A square head");
        await press("Undo");
        expect(count()).toBe("1 of 2 places to check");
        expect(side()).toContain("Guitar, bar 2, beat 2. The staff has G4");
    });

    test("after the last one, those before it are left", async () => {
        await press("Previous");
        expect(side()).toContain("Drums, bar 1.");
        await press("It is right");
        expect(side()).toContain("Guitar, bar 2, beat 2.");
        expect(count()).toBe("1 of 1 place to check");
    });

    test("are read out as they come", async () => {
        const live = () => box.querySelector('aside.side [aria-live="polite"][aria-atomic="true"]')!;
        const region = live();
        expect(region.textContent).toContain("These places were not clear");
        await press("Next");
        expect(live()).toBe(region); // the same element, or nothing is said
        expect(region.textContent).toContain("Is this the right note?Guitar, bar 2, beat 2.");
        expect(region.querySelector("button")).toBeNull();
    });

    test("saved twice, the last version is the one that opens", async () => {
        for (const [saves, left] of [[1, "1 of 1 place to check"], [2, "0 places to check"]] as const) {
            await press("Next");
            await press("It is right");
            expect(count()).toBe(left);
            await press("Save a version");
            await vi.waitFor(() => expect(api.save).toHaveBeenCalledTimes(saves));
            await vi.waitFor(() => expect(box.querySelector<HTMLSelectElement>('select[aria-label="Version"]')!.value).toBe(String(saves)));
        }
        close();
        await open();
        expect(count()).toBe("0 places to check");
        expect(box.querySelector<HTMLSelectElement>('select[aria-label="Version"]')!.value).toBe("2");
    });
});

test("a click on the second voice says what can change it, and one on the first says nothing", async () => {
    const [first, second] = picked.session().score.tracks[0].staves[0].bars[0].voices;
    picked.now(second.beats[0], null, undefined, false);
    await nextTick();
    expect(side()).toContain("The note you clicked is in the second voice, which can only be changed in Guitar Pro. It is kept as it is.");
    picked.now(first.beats[1], first.beats[1].notes[0], undefined, false);
    await nextTick();
    expect(side()).not.toContain("in the second voice, which");
});

test("drums are offered by name, those of a kit first and the others on request", async () => {
    await press("Drums");
    await press("Edit");
    const names = (at: string) => [...box.querySelectorAll(`aside.side ${at} button`)].map((b) => b.textContent!.trim());
    expect(box.querySelector("aside.side details")).toBeNull(); // this song has only a snare
    const { score } = picked.session();
    const [snare] = score.tracks[1].percussionArticulations;
    for (const outputMidiNumber of [77, 49, 60, 36]) {
        score.tracks[1].percussionArticulations.push(Object.assign(Object.create(Object.getPrototypeOf(snare)), snare, { outputMidiNumber }));
    }
    await press("Guitar");
    await press("Drums");
    expect(names("section:nth-of-type(2) > .row")).toEqual(["Kick", "Snare", "Crash"]);
    expect(names("details")).toEqual(["High bongo", "Low wood block"]);
    expect(box.querySelector("aside.side summary")!.textContent).toBe("More sounds");
});
