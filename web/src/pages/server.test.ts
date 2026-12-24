/** The pages of the server: who sees which, and what happens to a page whose session ends. */
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { createApp, nextTick } from "vue";
import { adminState, accuracy, invited, log, nobody, people, runLog, spans, theAdmin } from "../contract.examples.ts";
import { gigabytes, roughly, route } from "../common.ts";
import { me } from "../who.ts";
import App from "../App.vue";

vi.mock("./SongsPage.vue", () => ({ default: { setup: () => () => "the songs" } }));
vi.mock("./SongPage.vue", () => ({ default: { setup: () => () => "one song" } }));

/** Answers of the server by address; a function decides at the moment. */
let answers: Record<string, unknown> = {};
const asked: string[] = [];
const box = document.body;
let app: ReturnType<typeof createApp> | null = null;

const settle = async () => {
    for (let i = 0; i < 6; i++) {
        await new Promise((done) => setTimeout(done));
        await nextTick();
    }
};

async function open(hash = "") {
    location.hash = hash;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    app = createApp(App);
    app.mount(box.appendChild(document.createElement("div")));
    await vi.dynamicImportSettled();
    await settle();
}

const button = (name: string) => [...box.querySelectorAll("button")].find((b) => (b.getAttribute("aria-label") ?? b.textContent!.trim()) === name)!;
function type(field: Element | null, text: string) {
    (field as HTMLInputElement).value = text;
    field!.dispatchEvent(new Event("input"));
}

beforeEach(() => {
    asked.length = 0;
    HTMLDialogElement.prototype.showModal ??= () => {};
    vi.stubGlobal("scrollTo", () => {});
    vi.stubGlobal("fetch", async (url: string, options: RequestInit = {}) => {
        const what = `${options.method ?? "GET"} ${url.replace("/api", "")}`;
        asked.push(options.body ? `${what} ${options.body}` : what);
        const found = answers[what];
        const [status, data] = Array.isArray(found) && typeof found[0] === "number" ? found : found === undefined ? [404, null] : [200, found];
        return { ok: status < 400, status, json: async () => data };
    });
});
afterEach(() => {
    app?.unmount();
    box.innerHTML = "";
    vi.unstubAllGlobals();
    me.value = { server: false, remote: false, name: null, admin: false, again: null };
});

const signedIn = { ...nobody, name: "marta" };

describe("who sees which page", () => {
    test("make studio shows the songs, and has no other page", async () => {
        answers = { "GET /me": { ...theAdmin, server: false } };
        await open("#/admin");
        expect(box.textContent).toContain("the songs");
    });

    test("someone not signed in sees only the sign-in, whatever the address", async () => {
        answers = { "GET /me": nobody };
        for (const hash of ["", "#/admin", "#/song/tune/tab"]) {
            await open(hash);
            expect(button("Sign in")).toBeTruthy();
            expect(box.textContent).not.toMatch(/the songs|one song/);
            app!.unmount();
            box.innerHTML = "";
        }
        expect(new Set(asked)).toEqual(new Set(["GET /me"]));
    });

    test("an invitation says for whom it is, and refuses two different passwords", async () => {
        answers = { "GET /me": nobody, "POST /invitation": { name: "marta" } };
        await open(`#/invite/${"x".repeat(43)}`);
        expect(route.value.secret).toHaveLength(43);
        expect(box.textContent).toContain("Your name here is marta");
        const [password, again] = box.querySelectorAll("input[type=password]");
        type(password, "a long password");
        type(again, "another password");
        box.querySelector("form")!.dispatchEvent(new Event("submit"));
        await settle();
        expect(box.textContent).toContain("The two passwords are not the same.");
        expect(asked.filter((a) => a.includes("password"))).toEqual([]);
    });

    test("an invitation that is over says so, with the way to sign in", async () => {
        answers = { "GET /me": nobody, "POST /invitation": [403, { detail: "Ask the admin for a new one." }] };
        await open("#/invite/old");
        expect(box.textContent).toContain("Ask the admin for a new one.");
        expect(box.querySelector("form")).toBeNull();
    });
});

describe("a session that ends", () => {
    test("keeps the page and asks for the password of the same person", async () => {
        answers = { "GET /me": signedIn, "GET /songs": [401, { detail: "Sign in first." }] };
        await open();
        const { api } = await import("../api.ts");
        await api.songs().catch(() => {});
        await settle();
        expect(box.textContent).toContain("the songs");
        expect(box.querySelector("dialog h2")!.textContent).toBe("Sign in again to go on");
        answers = { "GET /me": signedIn, "POST /session": { name: "marta" } };
        type(box.querySelector("dialog input[type=password]"), "a long password");
        box.querySelector("dialog form")!.dispatchEvent(new Event("submit"));
        await settle();
        expect(asked).toContain('POST /session {"name":"marta","password":"a long password"}');
        expect(box.querySelector("dialog")).toBeNull();
    });
});

describe("the admin page", () => {
    const all = {
        "GET /me": theAdmin,
        "GET /admin/state": adminState,
        "GET /admin/people": people,
        "GET /admin/accuracy": accuracy,
        "GET /admin/log": log,
    };

    test("shows the computer, the queue, people, estimates and what happened", async () => {
        answers = all;
        await open("#/admin");
        const text = box.textContent!.replace(/\s+/g, " ");
        for (const part of ["NVIDIA GeForce RTX 3090, 40% busy", "The queue is paused", "marta", "1 of 1 took what was expected, give or take 15%", "set the address: studio.example.ts.net"]) {
            expect(text).toContain(part);
        }
        expect(box.querySelectorAll(".over")).toHaveLength(0);
        button("Stop Tune of marta").click();
        await settle();
        expect(asked).toContain("POST /admin/jobs/1/stop");
    });

    test("marks who has used all the space allowed", async () => {
        const [boss, marta] = people.people;
        answers = { ...all, "GET /admin/people": { ...people, people: [boss, { ...marta, over: true }] } };
        await open("#/admin");
        expect(box.querySelectorAll(".over")).toHaveLength(1);
    });

    test("says what it cannot do, and asks before it deletes anything", async () => {
        const [boss, marta] = people.people;
        const failed = { ...marta, songs: [{ ...marta.songs[0], failed: true }] };
        answers = {
            ...all,
            "GET /admin/state": { ...adminState, card: null },
            "GET /admin/people": { ...people, address: null, adminFromElsewhere: false, people: [boss, failed] },
            "GET /admin/songs/marta/tune/log": { ...runLog, error: "it broke", lines: ["Traceback"] },
            "POST /admin/users": { ...invited, link: null },
        };
        await open("#/admin");
        for (const part of ["Songs are transcribed on the processor.", "The server has no address yet", "fewer than 12 characters"]) {
            expect(box.textContent).toContain(part);
        }
        button("Delete marta").click();
        await settle();
        expect(asked.some((a) => a.startsWith("DELETE"))).toBe(false);
        expect(box.querySelector("dialog")!.textContent).toContain("1 song");
        button("Cancel").click();
        await settle();
        box.querySelector<HTMLButtonElement>(".person:nth-child(2) .who")!.click();
        await settle();
        expect(button("Log of the last run of Tune")).toBeFalsy();
        button("Why Tune failed").click();
        await settle();
        expect(box.querySelector("dialog")!.textContent).toContain("Traceback");
        button("Close").click();
        await settle();
        type(box.querySelector("#new-person"), "Luca ");
        box.querySelector("#new-person")!.closest("form")!.dispatchEvent(new Event("submit"));
        await settle();
        expect(asked).toContain('POST /admin/users {"name":"luca"}');
        expect(box.querySelector("dialog")!.textContent).toContain("has no address to make the link with");
    });
});

describe("runs and times in the admin page", () => {
    test("bars are counted as in the tab, and a log can be read after a restart too", async () => {
        const [boss, marta] = people.people;
        const [run] = adminState.queue;
        answers = {
            "GET /me": theAdmin,
            "GET /admin/state": { ...adminState, queue: [{ ...run, bars: [0, 3] }] },
            "GET /admin/people": { ...people, people: [boss, { ...marta, songs: [{ ...marta.songs[0], failed: false, log: true }] }] },
            "GET /admin/accuracy": { ...accuracy, lately: 0, right: 41, all: 50 },
            "GET /admin/log": log,
            "GET /admin/songs/marta/tune/log": { error: null, lines: ["the last words"] },
        };
        await open("#/admin");
        const text = box.textContent!.replace(/\s+/g, " ");
        expect(text).toContain("bars 1 to 4 again");
        expect(text).toContain("0 of 1 took what was expected");
        expect(text).toContain("Of all the runs so far, 41 of 50.");
        box.querySelector<HTMLButtonElement>(".person:nth-child(2) .who")!.click();
        await settle();
        button("Log of the last run of Tune").click();
        await settle();
        expect(box.querySelector("dialog")!.textContent).toContain("the last words");
    });

    test("before the first run there is nothing measured", async () => {
        answers = {
            "GET /me": theAdmin,
            "GET /admin/state": adminState,
            "GET /admin/people": people,
            "GET /admin/accuracy": { latest: [], lately: 0, right: 0, all: 0 },
            "GET /admin/log": log,
        };
        await open("#/admin");
        expect(box.textContent).toContain("Nothing measured yet");
    });
});

test("someone else who signs in in another tab does not get the page of the first", async () => {
    const reload = vi.fn();
    vi.spyOn(window.location, "reload").mockImplementation(reload);
    answers = { "GET /me": signedIn };
    await open();
    window.dispatchEvent(new Event("focus"));
    await settle();
    expect(reload).not.toHaveBeenCalled();
    answers = { "GET /me": { ...signedIn, name: "luca" } };
    document.dispatchEvent(new Event("visibilitychange")); // the tab is looked at again
    await settle();
    expect(reload).toHaveBeenCalledOnce();
    expect(box.textContent).not.toContain("the songs"); // closed first: it cannot ask to stay
});

test("times are said in the same words as in the terminal", () => {
    expect(spans.map(([seconds]) => [seconds, roughly(seconds)])).toEqual(spans);
});

test("sizes read as disks are sold", () => {
    expect([0, 3e5, 7.65e8, 1.6e9, 2.4e11].map((b) => gigabytes(b))).toEqual(["0 MB", "1 MB", "765 MB", "1.6 GB", "240 GB"]);
    expect(gigabytes(24 * 2 ** 30, 2 ** 30)).toBe("24.0 GB");
});
