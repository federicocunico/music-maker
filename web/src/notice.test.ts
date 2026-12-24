import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { askedSong, song as running } from "./contract.examples.ts";
import type { Song } from "./api.ts";

const shown: { title: string; body: string }[] = [];
class Notice {
    static permission = "granted";
    static requestPermission = async () => "granted";
    onclick = () => {};
    constructor(title: string, options: { body: string }) {
        shown.push({ title, body: options.body });
    }
    close() {}
}

class Tabs {
    static open: Tabs[] = [];
    heard: ((e: { data: unknown }) => void)[] = [];
    constructor() {
        Tabs.open.push(this);
    }
    addEventListener(_: string, hear: (e: { data: unknown }) => void) {
        this.heard.push(hear);
    }
    postMessage(data: unknown) {
        Tabs.open.filter((t) => t !== this).forEach((t) => t.heard.forEach((hear) => hear({ data })));
    }
}

let hidden = true;
beforeEach(() => {
    vi.useFakeTimers();
    Tabs.open = [];
    vi.stubGlobal("BroadcastChannel", Tabs);
    vi.resetModules();
    shown.length = 0;
    hidden = true;
    vi.stubGlobal("Notification", Notice);
    vi.stubGlobal("isSecureContext", true);
    vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
});
afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
});

const as = (song: object) => song as unknown as Song;

test("a song that was at work tells once that it needs an answer", async () => {
    const { tellAbout } = await import("./notice.ts");
    tellAbout(as(askedSong)); // it was waiting before the page was opened
    expect(shown).toEqual([]);
    tellAbout(as(running));
    tellAbout(as(askedSong));
    tellAbout(as(askedSong));
    vi.runAllTimers();
    expect(shown).toEqual([{ title: "Tune", body: "A question waits for you: the lineup." }]);
});

test("nothing is said to who is looking, or did not allow it", async () => {
    const { tellAbout, notices } = await import("./notice.ts");
    hidden = false;
    tellAbout(as(running));
    tellAbout(as(askedSong));
    hidden = true;
    notices.value = "off";
    tellAbout(as(running));
    tellAbout(as(askedSong));
    vi.runAllTimers();
    expect(shown).toEqual([]);
});

test("a tab behind says nothing of what another tab shows, whichever hears of it first", async () => {
    const behind = await import("./notice.ts");
    vi.resetModules();
    const front = await import("./notice.ts");
    const tell = (it: typeof front, song: object, away: boolean) => {
        hidden = away;
        it.tellAbout(as(song));
    };
    for (const order of [[front, behind], [behind, front]]) {
        order.forEach((it) => tell(it, running, it === behind));
        order.forEach((it) => tell(it, askedSong, it === behind));
        vi.runAllTimers();
        expect(shown).toEqual([]);
    }
    tell(behind, running, true);
    vi.advanceTimersByTime(5000);
    tell(behind, askedSong, true); // the one in front is on another page by now
    vi.runAllTimers();
    expect(shown).toHaveLength(1);
});

test("where a page may not notify, although it was allowed, nothing breaks", async () => {
    vi.stubGlobal(
        "Notification",
        class {
            static permission = "granted";
            constructor() {
                throw new TypeError("Illegal constructor");
            }
        },
    );
    const { tellAbout, notices } = await import("./notice.ts");
    tellAbout(as(running));
    tellAbout(as(askedSong));
    vi.runAllTimers();
    expect(notices.value).toBe("off");
});
