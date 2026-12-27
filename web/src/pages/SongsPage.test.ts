import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, nextTick } from "vue";
import { api, type Song } from "../api.ts";
import SongsPage from "./SongsPage.vue";

vi.mock("../api.ts", () => ({
    api: {
        songs: vi.fn(async () => []),
        computer: vi.fn(async () => ({ device: "cuda", lengths: { quality: 8, fast: 2 }, lighter: { quality: 4, fast: 1 }, suggested: null })),
        link: vi.fn(),
        peaks: vi.fn(async () => []),
        remove: vi.fn(async () => {}),
        run: vi.fn(async () => {}),
        upload: vi.fn(async () => ({ id: "a-song" })),
        sheetLineUrl: (id: string, known: boolean) => `/line/${id}/${known}`,
    },
    watch: () => () => {},
}));

let finish = () => {};
let page: App;
let box: HTMLElement;

beforeEach(async () => {
    location.hash = "#/";
    localStorage.clear();
    vi.mocked(api.run).mockClear();
    vi.mocked(api.link).mockClear();
    vi.mocked(api.link).mockImplementation(() => new Promise((done) => (finish = () => done({ id: "a-song" } as Song))));
    box = document.body.appendChild(document.createElement("div"));
    page = createApp(SongsPage);
    page.mount(box);
    const field = box.querySelector<HTMLInputElement>('input[type="url"]')!;
    field.value = "https://youtu.be/abc";
    field.dispatchEvent(new Event("input"));
    await nextTick();
});
afterEach(() => box.remove());

test("the files to choose are those the server takes", () => {
    expect(box.querySelector(".drop")!.textContent).toContain("MP3, WAV, FLAC, OGG, M4A or MP4");
    expect(box.querySelector<HTMLInputElement>('input[type="file"]')!.accept).toBe(".mp3,.wav,.flac,.ogg,.m4a,.mp4,audio/*");
});

const settled = () => new Promise((done) => setTimeout(done, 0));

const make = () => box.querySelector<HTMLButtonElement>("button.primary")!;
const said = () => box.querySelector('.options [role="status"]:not(.notice)')!.textContent!.trim();
const enter = () => box.querySelector('input[type="url"]')!.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
async function choose(...names: string[]) {
    for (const name of names) {
        [...box.querySelectorAll<HTMLButtonElement>("button.choice")].find((b) => b.querySelector("strong")!.textContent === name)!.click();
    }
    await nextTick();
}

const feature = (name: string) =>
    [...box.querySelectorAll<HTMLLabelElement>("label.feature")].find((l) => l.textContent!.startsWith(name))!.querySelector("input")!;

describe("before a tab is made", () => {
    test("nothing is chosen, and the page says what is missing", () => {
        expect(box.querySelectorAll('button.choice[aria-pressed="true"]')).toHaveLength(0);
        expect(make().disabled).toBe(true);
        expect(said()).toBe("Still to choose: the accuracy, what to do when it is unsure.");
        expect(make().parentElement!.title).toBe(said());
        page.unmount();
    });

    test("one choice is not enough, from the button or from Enter", async () => {
        await choose("Best");
        expect(make().disabled).toBe(true);
        expect(said()).toBe("Still to choose: what to do when it is unsure.");
        enter();
        await settled();
        expect(api.link).not.toHaveBeenCalled();
        page.unmount();
    });

    test("with both chosen the song is started with them", async () => {
        await choose("Quick draft", "Decide alone");
        expect(make().disabled).toBe(false);
        expect(make().parentElement!.title).toBe("");
        make().click();
        finish();
        await settled();
        expect(api.run).toHaveBeenCalledWith("a-song", { mode: "fast", auto: true, leadRhythm: false, harmony: false, lighter: false });
        page.unmount();
    });
});

describe("experimental features", () => {
    const split = () => feature("Separate lead and rhythm guitar");

    test("are off, and not needed to start", async () => {
        expect(split().checked).toBe(false);
        await choose("Best", "Ask me");
        expect(make().disabled).toBe(false);
        page.unmount();
    });

    test("turned on, are sent with the run", async () => {
        split().click();
        await choose("Best", "Ask me");
        make().click();
        finish();
        await settled();
        expect(api.run).toHaveBeenCalledWith("a-song", { mode: "quality", auto: false, leadRhythm: true, harmony: false, lighter: false });
        page.unmount();
    });

    const chords = () => feature("Add a harmony track");
    const shapes = () => box.querySelector(".shapes");
    const shape = (name: string) =>
        [...box.querySelectorAll<HTMLLabelElement>(".shapes label")].find((l) => l.textContent === name)!.querySelector("input")!;

    test("the harmony track is off, and its shapes are shown only when it is on", async () => {
        expect(chords().closest("label")!.textContent).toContain("Add a harmony track");
        expect(chords().checked).toBe(false);
        expect(shapes()).toBeNull();
        chords().click();
        await settled();
        expect(shapes()!.getAttribute("role")).toBe("radiogroup");
        expect(shape("Jazz grips").checked).toBe(true);
        expect(shape("Open and barre chords").checked).toBe(false);
        page.unmount();
    });

    test.each([
        ["Jazz grips", "jazz"],
        ["Open and barre chords", "standard"],
    ])("the harmony track is sent with %s", async (name, voicing) => {
        chords().click();
        await settled();
        shape(name).click();
        await choose("Best", "Ask me");
        make().click();
        finish();
        await settled();
        expect(api.run).toHaveBeenCalledWith("a-song", { mode: "quality", auto: false, leadRhythm: false, harmony: true, voicing, lighter: false });
        page.unmount();
    });

    test("turned off again, the harmony track is sent as off, without shapes", async () => {
        chords().click();
        await settled();
        shape("Open and barre chords").click();
        chords().click();
        await settled();
        expect(shapes()).toBeNull();
        await choose("Best", "Ask me");
        make().click();
        finish();
        await settled();
        expect(api.run).toHaveBeenCalledWith("a-song", { mode: "quality", auto: false, leadRhythm: false, harmony: false, lighter: false });
        page.unmount();
    });
});

describe("after a link has downloaded", () => {
    beforeEach(async () => {
        await choose("Best", "Ask me");
        make().click();
    });

    test("the listen page of its song opens", async () => {
        finish();
        await settled();
        expect(location.hash).toBe("#/song/a-song/listen");
        page.unmount();
    });

    test("someone who has left the songs page stays where they are", async () => {
        page.unmount();
        location.hash = "#/song/other/tab";
        finish();
        await settled();
        expect(api.run).toHaveBeenCalledWith("a-song", { mode: "quality", auto: false, leadRhythm: false, harmony: false, lighter: false });
        expect(location.hash).toBe("#/song/other/tab");
    });
});

describe("deleting a song", () => {
    const song = (job: unknown = null) => ({ id: "old", title: "Old one", duration: 10, size: 802_400_000, stages: [], ready: false, waiting: null, job });
    const button = (label: string) => [...box.querySelectorAll("button")].find((b) => b.textContent!.trim() === label)!;

    async function reopen(job: unknown = null) {
        page.unmount();
        vi.mocked(api.songs).mockResolvedValueOnce([song(job) as unknown as Song]);
        page = createApp(SongsPage);
        page.mount(box);
        await settled();
    }

    beforeEach(() => vi.mocked(api.remove).mockClear());

    test("the list says how much disk the song takes", async () => {
        await reopen();
        expect(box.querySelector(".title")!.textContent).toContain("802 MB");
        page.unmount();
    });

    test("asks first, and Cancel keeps it", async () => {
        await reopen();
        button("Delete").click();
        await settled();
        expect(box.querySelector("dialog")!.textContent).toContain("cannot be undone");
        button("Cancel").click();
        await settled();
        expect(api.remove).not.toHaveBeenCalled();
        expect(box.querySelector("dialog")).toBeNull();
        page.unmount();
    });

    test("confirmed, removes it", async () => {
        await reopen();
        button("Delete").click();
        await settled();
        button("Delete song").click();
        await settled();
        expect(api.remove).toHaveBeenCalledWith("old");
        expect(box.querySelector("dialog")).toBeNull();
        page.unmount();
    });

    test("is not offered while the song is processed", async () => {
        await reopen({ state: "running", active: true, stage: null, fraction: 0, download: null });
        expect(button("Delete").disabled).toBe(true);
        page.unmount();
    });
});

describe("the transcription model", () => {
    const why = "MuScriptor medium is suggested for this computer: MuScriptor large needs 6 GB.";
    const mac = { device: "mps" as const, lengths: { quality: 30, fast: 14 }, lighter: { quality: 13, fast: 9 } };

    /** The page on another computer. */
    async function on(computer: Awaited<ReturnType<typeof api.computer>>) {
        page.unmount();
        vi.mocked(api.computer).mockResolvedValueOnce(computer);
        page = createApp(SongsPage);
        page.mount(box);
        await settled();
    }

    test("the one that suits this computer is said beside the choice, and not chosen", async () => {
        await on({ ...mac, suggested: { model: "muscriptor-medium", why } });
        expect(box.querySelector(".suggested")!.textContent).toBe(why);
        expect(feature("Use the lighter model").checked).toBe(false);
        page.unmount();
    });

    test("nothing is said where the memory is not known", async () => {
        await on({ ...mac, suggested: null });
        expect(box.querySelector(".suggested")).toBeNull();
        page.unmount();
    });

    test("the lighter one is sent with the run, and its times are shown", async () => {
        await on({ ...mac, suggested: null });
        const notice = () => box.querySelector(".notice")!.textContent!;
        expect(notice()).toContain("on the graphics of this Mac");
        expect(notice()).not.toContain("No usable graphics card");
        const before = notice();
        feature("Use the lighter model").click();
        await settled();
        expect(notice()).not.toBe(before);
        const field = box.querySelector<HTMLInputElement>('input[type="url"]')!;
        field.value = "https://youtu.be/abc";
        field.dispatchEvent(new Event("input"));
        await choose("Best", "Ask me");
        make().click();
        finish();
        await settled();
        expect(vi.mocked(api.run).mock.lastCall![1]).toMatchObject({ mode: "quality", lighter: true });
        page.unmount();
    });
});

describe("the two ways to make a tab", () => {
    const way = () => box.querySelector('.way[aria-pressed="true"] strong')!.textContent;
    const press = (name: string) => [...box.querySelectorAll<HTMLButtonElement>(".way")].find((b) => b.textContent!.includes(name))!.click();
    /** Files dropped on the page, by their names. */
    async function drop(...names: string[]) {
        const event = new Event("drop", { bubbles: true, cancelable: true });
        Object.assign(event, { dataTransfer: { files: names.map((n) => new File(["x"], n)) } });
        box.querySelector(".drop")!.dispatchEvent(event);
        await settled();
    }
    /** The names of what was sent, each time. */
    const sent = () => vi.mocked(api.upload).mock.calls.map(([files]) => files.map((f) => f.name));
    const headings = () => [...box.querySelectorAll(".new h2, .new h3")].map((h) => h.textContent);

    test("sound comes first, and each has only its own choices", async () => {
        expect(way()).toBe("GP from Sound");
        const sound = headings();
        press("GP from Sheet");
        await settled();
        expect(way()).toBe("GP from Sheet");
        expect(headings()).toEqual(["When it is unsure"]);
        expect(sound.length).toBeGreaterThan(1);
        expect(box.querySelector('input[type="url"]')).toBeNull();
        expect(box.querySelector<HTMLInputElement>('input[type="file"]')!.accept).toBe(".pdf,.png,.jpg,.jpeg");
        expect(box.querySelector(".drop")!.textContent).toContain("Drop a sheet here");
        expect(said()).toBe("Still to choose: a sheet, what to do when it is unsure.");
        page.unmount();
    });

    test("the one used last is there the next time", async () => {
        press("GP from Sheet");
        await settled();
        page.unmount();
        page = createApp(SongsPage);
        page.mount(box);
        expect(way()).toBe("GP from Sheet");
        page.unmount();
    });

    test("a sheet dropped on the side of sound changes the way and starts nothing", async () => {
        await choose("Best", "Ask me");
        await drop("Tune.PDF");
        expect(way()).toBe("GP from Sheet");
        expect(box.querySelector(".drop")!.textContent).toContain("Tune.PDF");
        expect(api.upload).not.toHaveBeenCalled();
        await drop("Tune.mp3");
        expect(way()).toBe("GP from Sound");
        // What was given to the other way waits there.
        press("GP from Sheet");
        await settled();
        expect(box.querySelector(".drop")!.textContent).toContain("Tune.PDF");
        page.unmount();
    });

    test("both kinds together are refused, and nothing changes", async () => {
        await drop("Tune.mp3", "Tune.pdf");
        expect(box.querySelector('[role="alert"]')!.textContent).toBe("These are recordings and sheets together. Add them one kind at a time.");
        expect(way()).toBe("GP from Sound");
        expect(box.querySelector(".drop")!.textContent).toContain("Drop a song here");
        page.unmount();
    });

    test("a sheet starts without the choices of sound", async () => {
        await drop("Tune.pdf");
        await choose("Decide alone");
        make().click();
        await settled();
        expect(sent()).toEqual([["Tune.pdf"]]);
        expect(api.link).not.toHaveBeenCalled(); // the link waits on the other side
        expect(api.run).toHaveBeenCalledWith("a-song", { auto: true });
        page.unmount();
    });

    test("pictures together are the pages of one sheet, and every PDF is a song of its own", async () => {
        await drop("Page 1.png", "Tune.pdf", "Page 2.JPG", "Other.pdf");
        expect(way()).toBe("GP from Sheet");
        await choose("Decide alone");
        make().click();
        await settled();
        expect(sent()).toEqual([["Tune.pdf"], ["Other.pdf"], ["Page 1.png", "Page 2.JPG"]]);
        expect(api.run).toHaveBeenCalledTimes(3);
        page.unmount();
    });
});

describe("a sheet in the list", () => {
    async function list(more: object) {
        page.unmount();
        const sheet = { id: "tune", title: "Tune", source: "sheet", pages: 3, duration: null, size: 200_000, stages: [], ready: false, waiting: null, job: null };
        vi.mocked(api.songs).mockResolvedValueOnce([{ ...sheet, ...more } as unknown as Song]);
        page = createApp(SongsPage);
        page.mount(box);
        await settled();
    }

    test("says that it is one and its pages, and shows its first line instead of a waveform", async () => {
        await list({});
        const song = box.querySelector(".title")!.closest("li")!;
        expect(song.textContent).toContain("Sheet, 3 pages");
        expect(song.textContent).not.toContain("0:00");
        expect(song.querySelector("img")!.getAttribute("src")).toBe("/line/tune/false");
        expect(api.peaks).not.toHaveBeenCalled();
        page.unmount();
    });

    test("has a length once its bars are read, and places to check instead of notes", async () => {
        await list({ pages: 1, duration: 75, ready: true, doubtful: 1, stages: [{ name: "staves", done: true }] });
        const song = box.querySelector(".title")!.closest("li")!;
        expect(song.textContent).toContain("Sheet, 1 page · 1:15");
        expect(song.textContent).toContain("Tab ready, 1 place to check");
        expect(song.querySelector("img")!.getAttribute("src")).toBe("/line/tune/true");
        page.unmount();
    });

    test.each([
        [1, 1, "Sheet, 1 page read as a picture"],
        [3, 3, "Sheet, 3 pages read as pictures"],
        [3, 1, "Sheet, 3 pages, 1 of them read as a picture"],
        [3, 2, "Sheet, 3 pages, 2 of them read as pictures"],
    ])("of %i pages says that %i were read from their pixels", async (pages, pictures, text) => {
        await list({ pages, pictures });
        expect(box.querySelector(".title")!.closest("li")!.textContent).toContain(text);
        page.unmount();
    });

    test("the question of its tracks is named", async () => {
        await list({ waiting: "tracks", job: { state: "waiting" } });
        expect(box.textContent).toContain("Question: which tracks are these?");
        page.unmount();
    });
});
