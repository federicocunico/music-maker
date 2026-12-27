import { afterEach, describe, expect, test, vi } from "vitest";
import { createApp, h, nextTick, shallowReactive } from "vue";
import { api, type Song } from "../api.ts";
import { guard } from "../common.ts";
import { me } from "../who.ts";
import SongPage from "./SongPage.vue";

const asked = vi.hoisted(() => vi.fn());
vi.mock("../api.ts", () => ({ api: { song: vi.fn(), run: vi.fn(), audioUrl: () => "whole", listenUrl: () => "small" }, watch: vi.fn(() => () => {}) }));
vi.mock("../playback/player.ts", () => ({
    Player: class {
        file = asked;
        pause() {}
        setLoop() {}
        setSpeed() {}
        close() {}
    },
}));
vi.mock("./ListenPage.vue", () => ({ default: { props: ["refusal"], render: (it: { refusal: string }) => `listen: ${it.refusal}` } }));
vi.mock("./LineupPage.vue", () => ({ default: { emits: ["answered"], render: (it: { $emit: (what: string) => void }) => h("button", { onClick: () => it.$emit("answered") }, "Answer") } }));
vi.mock("./TracksPage.vue", () => ({ default: { render: () => "the tracks" } }));
vi.mock("./TabPage.vue", () => ({ __esModule: true, default: { render: () => "the editor" } }));

let app: ReturnType<typeof createApp> | null = null;
const box = document.body;

async function open(url: string | null, step = "listen", ready = false) {
    const song = { id: "tune", title: "Tune", url, duration: 10, stages: [{ name: "lineup", done: true }], ready, waiting: null, confirmed: [], job: null };
    vi.mocked(api.song).mockResolvedValue(song as unknown as Song);
    app = createApp(SongPage, { id: "tune", step });
    app.mount(box.appendChild(document.createElement("div")));
    await new Promise((done) => setTimeout(done));
    await nextTick();
}

afterEach(() => {
    app?.unmount();
    box.innerHTML = "";
});

describe("where a song came from", () => {
    test("a song added from a link shows it, opening apart from the studio", async () => {
        await open("https://www.youtube.com/watch?v=abc");
        const link = box.querySelector<HTMLAnchorElement>("a.source")!;
        expect(link.getAttribute("href")).toBe("https://www.youtube.com/watch?v=abc");
        expect(link.textContent!.trim()).toBe("youtube.com/watch?v=abc");
        expect(link.target).toBe("_blank");
        expect(link.rel).toContain("noopener");
    });

    test("a song added as a file shows none", async () => {
        await open(null);
        expect(box.querySelector("h1")!.textContent).toBe("Tune");
        expect(box.querySelector("a.source")).toBeNull();
    });
});

describe("the steps of a song", () => {
    const steps = () =>
        [...box.querySelectorAll("nav > *")].map((s) => ({ text: s.textContent!.trim(), marked: !!s.querySelector("svg") }));

    test("hold the same content whichever is selected, so none moves", async () => {
        await open(null, "listen", true);
        const before = steps();
        app!.unmount();
        box.innerHTML = "";
        await open(null, "lineup", true);
        expect(steps()).toEqual(before);
        expect(box.querySelector("[aria-current]")!.textContent!.trim()).toBe("Lineup");
    });
});

describe("a song made from a sheet", () => {
    const sheet = { id: "tune", title: "Tune", source: "sheet", pages: 2, url: null, duration: null, ready: false, waiting: "tracks", confirmed: [], stages: [{ name: "staves", done: true }], job: { state: "waiting" } };

    test("has its own steps, no recording, and asks about its tracks", async () => {
        asked.mockClear();
        vi.mocked(api.song).mockResolvedValue(sheet as unknown as Song);
        app = createApp(SongPage, { id: "tune", step: null });
        app.mount(box.appendChild(document.createElement("div")));
        await new Promise((done) => setTimeout(done));
        expect([...box.querySelectorAll("nav > *")].map((s) => s.textContent!.trim())).toEqual(["Reading", "Tracks", "Tab"]);
        expect(box.querySelector("[aria-current]")!.textContent!.trim()).toBe("Tracks");
        expect(box.textContent).toContain("the tracks");
        expect(document.title).toBe("Tune · Tracks");
        expect(asked).not.toHaveBeenCalled();
    });
});

describe("a run that stops while its page is open", () => {
    test("shows the next question, also when it was never seen at work", async () => {
        const at = (waiting: string) => ({ id: "tune", title: "Tune", url: null, duration: 10, stages: [{ name: "lineup", done: true }, { name: "rhythm", done: true }], ready: false, waiting, confirmed: [], job: { state: "waiting" } });
        let told: (songs: "all") => void = () => {};
        const { watch } = await import("../api.ts");
        vi.mocked(watch).mockImplementation((changed) => {
            told = changed as typeof told;
            return () => {};
        });
        vi.mocked(api.song).mockResolvedValue(at("lineup") as unknown as Song);
        location.hash = "#/song/tune/listen";
        app = createApp(SongPage, { id: "tune", step: "listen" });
        app.mount(box.appendChild(document.createElement("div")));
        await new Promise((done) => setTimeout(done));
        expect(location.hash).toBe("#/song/tune/listen"); // it was opened on purpose
        vi.mocked(api.song).mockResolvedValue(at("rhythm") as unknown as Song);
        told("all");
        await new Promise((done) => setTimeout(done));
        expect(location.hash).toBe("#/song/tune/rhythm");
    });
});

test("compressed sound is asked for only from elsewhere", async () => {
    await open(null);
    expect(asked).toHaveBeenLastCalledWith("mix", "whole", undefined);
    app!.unmount();
    me.value = { server: true, remote: true, name: "marta", admin: false, again: null };
    await open(null);
    expect(asked).toHaveBeenLastCalledWith("mix", "whole", "small");
    me.value = { server: false, remote: false, name: null, admin: false, again: null };
});

const settled = () => new Promise((done) => setTimeout(done));

test("an answer after which nothing can run says why", async () => {
    await open(null, "lineup");
    app!.unmount();
    vi.mocked(api.run).mockRejectedValue(new Error("The server's disk is almost full."));
    const now = shallowReactive<{ id: string; step: "lineup" | "listen" }>({ id: "tune", step: "lineup" });
    app = createApp({ render: () => h(SongPage, now) });
    app.mount(box.appendChild(document.createElement("div")));
    await settled();
    [...box.querySelectorAll("button")].find((b) => b.textContent === "Answer")!.click();
    await settled();
    expect(location.hash).toBe("#/song/tune/listen");
    now.step = "listen"; // as the address says
    await settled();
    expect(box.textContent).toContain("Your answer is saved, but the run did not go on. The server's disk is almost full.");
});

test("a tab being edited stays open when the results it was made from are removed", async () => {
    let told: (songs: "all") => void = () => {};
    const { watch } = await import("../api.ts");
    vi.mocked(watch).mockImplementation((changed) => {
        told = changed as typeof told;
        return () => {};
    });
    await open(null, "tab", true);
    await vi.dynamicImportSettled();
    expect(box.textContent).toContain("the editor");
    const gone = { ...(await vi.mocked(api.song).mock.results.at(-1)!.value), ready: false };
    vi.mocked(api.song).mockResolvedValue(gone);
    guard.unsaved = () => true;
    told("all");
    await settled();
    expect(box.textContent).toContain("the editor");
    guard.unsaved = () => false;
    told("all");
    await settled();
    expect(box.textContent).not.toContain("the editor");
});
