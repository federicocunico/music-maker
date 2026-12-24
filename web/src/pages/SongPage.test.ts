import { afterEach, describe, expect, test, vi } from "vitest";
import { createApp, nextTick } from "vue";
import { api, type Song } from "../api.ts";
import SongPage from "./SongPage.vue";

vi.mock("../api.ts", () => ({ api: { song: vi.fn(), audioUrl: () => "" }, watch: vi.fn(() => () => {}) }));
vi.mock("../playback/player.ts", () => ({
    Player: class {
        file() {}
        pause() {}
        setLoop() {}
        setSpeed() {}
        close() {}
    },
}));
vi.mock("./ListenPage.vue", () => ({ default: { render: () => null } }));
vi.mock("./LineupPage.vue", () => ({ default: { render: () => null } }));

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
