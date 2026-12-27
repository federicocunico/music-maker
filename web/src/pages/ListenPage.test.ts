import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, nextTick, reactive, shallowRef } from "vue";
import { api, type Song } from "../api.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import ListenPage from "./ListenPage.vue";

vi.mock("../api.ts", () => ({ api: { computer: vi.fn(async () => ({ device: "mps", suggested: { model: "muscriptor", why: "Large fits." } })), run: vi.fn(async () => ({})), peaks: vi.fn(async () => [0.1, 0.2]), prepareDownload: vi.fn(), exportUrl: (_: string, file: string) => `/exports/${file}`, sheetUrl: (_: string, page: number) => `/sheet/${page}` } }));

const song = {
    id: "tune",
    model: "muscriptor",
    duration: 200,
    stages: [],
    confirmed: [],
    job: null,
    stems: [
        { id: "bass", kind: "bass", name: "Bass", part_of: null, active: true },
        { id: "drums", kind: "drums", name: "Drums", part_of: null, active: true },
    ],
} as unknown as Song;

const state = reactive({ playing: false, position: 0, loading: [] as string[], error: null });
const player = {
    duration: 200,
    state,
    mix: vi.fn(),
    setLoop: vi.fn(),
    seek: vi.fn((seconds: number) => (state.position = seconds)),
    play: vi.fn(async () => {
        state.playing = true;
    }),
    pause: vi.fn(),
};

let page: App;
let box: HTMLElement;

beforeEach(() => {
    Object.assign(state, { playing: false, position: 0 });
    vi.clearAllMocks();
    box = document.body.appendChild(document.createElement("div"));
    box.innerHTML = '<div id="actions"></div><div></div>';
    page = createApp(ListenPage, { song });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(box.lastElementChild!);
});
afterEach(() => {
    page.unmount();
    box.remove();
});

describe("a separated instrument while the song is processed", () => {
    test("plays from the chosen place, marked on its own waveform only", async () => {
        const field = box.querySelector<HTMLInputElement>('input[aria-label="Play Drums from"]')!;
        field.value = "50";
        field.dispatchEvent(new Event("input"));
        await nextTick();
        expect(player.mix).toHaveBeenLastCalledWith({ drums: 1 });
        expect(player.seek).toHaveBeenLastCalledWith(50);
        expect(box.querySelector(".strip .head")).toBeNull();
        const heads = box.querySelectorAll<HTMLElement>(".stems .head");
        expect([...heads].map((h) => h.style.left)).toEqual(["25%"]);
    });
});

test("tabs exported before are offered while the song has none to open", async () => {
    page.unmount();
    page = createApp(ListenPage, { song: { ...song, ready: false, exports: ["Tune.gp"] }, refusal: "The disk is full." });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(box.lastElementChild!);
    expect(box.querySelector(".files a")!.getAttribute("href")).toBe("/exports/Tune.gp");
    expect(box.querySelector("[role=alert]")!.textContent).toBe("The disk is full.");
});

test("a sheet shows its pages, and nothing of a recording or a model", async () => {
    page.unmount();
    vi.clearAllMocks();
    const stages = [{ name: "pages", title: "Reading the pages", done: true, seconds: 1 }, { name: "staves", title: "Finding staves and tracks", done: true, seconds: 1 }, { name: "notes", title: "Reading the notes", done: false }];
    page = createApp(ListenPage, { song: { ...song, source: "sheet", pages: 2, duration: null, stems: [], stages, waiting: "tracks", job: { state: "waiting", seconds: {} } } });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(box.lastElementChild!);
    await nextTick();
    expect([...box.querySelectorAll("img")].map((i) => [i.getAttribute("src"), i.alt])).toEqual([["/sheet/1", "Page 1"], ["/sheet/2", "Page 2"]]);
    expect(box.querySelector(".strip")).toBeNull();
    expect(box.textContent).not.toMatch(/model|MuScriptor|instrument|Download/);
    expect(api.computer).not.toHaveBeenCalled();
    expect(api.peaks).not.toHaveBeenCalled();
});

const button = (name: string) => [...box.querySelectorAll("button")].find((b) => b.textContent!.trim() === name)!;
const inputs = (type: string) => [...box.querySelectorAll<HTMLInputElement>(`dialog input[type="${type}"]`)];
const settled = () => new Promise((done) => setTimeout(done, 0));

async function open() {
    button("Download").click();
    await nextTick();
}
const confirm = () => box.querySelector<HTMLButtonElement>("dialog button.primary")!;

describe("downloading the instruments", () => {
    let report: (fraction: number) => void;
    let finish: (url: string) => void;
    let fail: (error: Error) => void;
    let signal: AbortSignal;

    beforeEach(() => {
        vi.mocked(api.prepareDownload).mockImplementation((_id, _kind, _stems, progress, stop) => {
            report = progress;
            signal = stop;
            return new Promise((done, refuse) => [(finish = done), (fail = refuse)]);
        });
    });

    test("every instrument is ticked and no kind is chosen", async () => {
        await open();
        expect(inputs("checkbox").map((c) => c.checked)).toEqual([true, true]);
        expect(inputs("radio").map((r) => r.checked)).toEqual([false, false]);
    });

    const split = (...parts: string[]) => {
        page.unmount();
        const stems = ["guitar", ...parts, "bass"].map((id) => {
            const part_of = parts.includes(id) ? "guitar" : null;
            return { id, kind: id === "bass" ? "bass" : "guitar", name: id, part_of, active: true };
        });
        page = createApp(ListenPage, { song: { ...song, stems } });
        page.provide(playerKey, shallowRef(player as unknown as Player));
        page.mount(box.lastElementChild!);
    };
    const listed = () => inputs("checkbox").map((c) => c.value);

    test.each([
        ["without the split", [], ["guitar", "bass"]],
        ["with both parts", ["lead_guitar", "rhythm_guitar"], ["lead_guitar", "rhythm_guitar", "bass"]],
        ["with only the rhythm heard", ["rhythm_guitar"], ["guitar", "bass"]],
        ["with only the lead heard", ["lead_guitar"], ["guitar", "bass"]],
    ])("the guitar is shown and offered once, %s", async (_name, parts, offered) => {
        split(...parts);
        const rows = [...box.querySelectorAll(".stems .name")].map((n) => n.textContent);
        expect(rows).toEqual(offered);
        await open();
        expect(listed()).toEqual(offered);
        expect(inputs("checkbox").every((c) => c.checked)).toBe(true);
    });

    test("the ticked ones are asked for as chosen, with a bar, then fetched", async () => {
        const clicked = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
        await open();
        inputs("checkbox")[0].click();
        inputs("radio")[1].click();
        await nextTick();
        confirm().click();
        expect(api.prepareDownload).toHaveBeenCalledWith("tune", "tracks", ["drums"], expect.any(Function), expect.any(AbortSignal));
        report(0.42);
        await nextTick();
        expect(box.querySelector('[role="progressbar"]')!.getAttribute("aria-valuenow")).toBe("42");
        expect(confirm().disabled).toBe(true);
        finish("/api/songs/tune/downloads/abc");
        await settled();
        expect(clicked).toHaveBeenCalledOnce();
        expect(box.querySelector("dialog")).toBeNull();
        clicked.mockRestore();
    });

    const why = () => confirm().parentElement!.title;

    test("all instruments can be ticked or unticked at once", async () => {
        await open();
        const ticked = () => inputs("checkbox").map((c) => c.checked);
        button("Deselect all").click();
        await nextTick();
        expect(ticked()).toEqual([false, false]);
        expect(button("Deselect all").disabled).toBe(true);
        button("Select all").click();
        await nextTick();
        expect(ticked()).toEqual([true, true]);
        expect(button("Select all").disabled).toBe(true);
        expect(inputs("radio").map((r) => r.checked)).toEqual([false, false]);
    });

    test("a kind must be chosen, and the button says so", async () => {
        await open();
        expect(confirm().disabled).toBe(true);
        expect(why()).toBe("Choose a mix or separate tracks.");
        inputs("radio")[0].click();
        await nextTick();
        expect(confirm().disabled).toBe(false);
        expect(why()).toBe("");
    });

    test("nothing ticked cannot be downloaded", async () => {
        await open();
        inputs("radio")[0].click();
        for (const box of inputs("checkbox")) {
            box.click();
            await nextTick(); // as between two clicks of a hand
        }
        expect(confirm().disabled).toBe(true);
        expect(why()).toBe("Tick at least one instrument.");
    });

    test("closing while preparing stops the work and fetches nothing", async () => {
        const clicked = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
        await open();
        inputs("radio")[0].click();
        await nextTick();
        confirm().click();
        button("Cancel").click();
        await nextTick();
        expect(signal.aborted).toBe(true);
        finish("/late");
        await settled();
        expect(clicked).not.toHaveBeenCalled();
        clicked.mockRestore();
    });

    test("a failure is said and can be tried again", async () => {
        await open();
        inputs("radio")[0].click();
        await nextTick();
        confirm().click();
        fail(new Error("Could not read Bass."));
        await settled();
        expect(box.querySelector('dialog [role="alert"]')!.textContent).toBe("Could not read Bass.");
        expect(confirm().disabled).toBe(false);
    });
});

describe("the model a song is transcribed with", () => {
    async function shown(model: string, job: object | null = null) {
        page.unmount();
        page = createApp(ListenPage, { song: { ...song, model, job, ready: false } });
        page.provide(playerKey, shallowRef(player as unknown as Player));
        page.mount(box.lastElementChild!);
        await new Promise((done) => setTimeout(done, 0));
        return box.querySelector(".model")!.textContent!;
    }

    test("is named, with the suggested one and why when it is another", async () => {
        expect(await shown("muscriptor-medium")).toContain("MuScriptor medium, the lighter model. Large fits.");
        expect(await shown("muscriptor")).toContain("MuScriptor large. It is the one suggested for this computer.");
        vi.mocked(api.computer).mockResolvedValueOnce({ suggested: null } as never);
        expect((await shown("muscriptor")).trim()).toBe("Transcribed with MuScriptor large.");
    });

    test("can be changed to the lighter one after a failure", async () => {
        await shown("muscriptor", { state: "failed", error: "The graphics card ran out of memory." });
        [...box.querySelectorAll("button")].find((b) => b.textContent!.includes("lighter model"))!.click();
        expect(api.run).toHaveBeenLastCalledWith("tune", { lighter: true });
        await shown("muscriptor-medium", { state: "failed", error: "The graphics card ran out of memory." });
        expect([...box.querySelectorAll("button")].some((b) => b.textContent!.includes("lighter model"))).toBe(false);
    });
});
