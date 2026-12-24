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

let hidden = true;
beforeEach(() => {
    vi.resetModules();
    shown.length = 0;
    hidden = true;
    vi.stubGlobal("Notification", Notice);
    vi.stubGlobal("isSecureContext", true);
    vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
});
afterEach(() => vi.unstubAllGlobals());

const as = (song: object) => song as unknown as Song;

test("a song that was at work tells once that it needs an answer", async () => {
    const { tellAbout } = await import("./notice.ts");
    tellAbout(as(askedSong)); // it was waiting before the page was opened
    expect(shown).toEqual([]);
    tellAbout(as(running));
    tellAbout(as(askedSong));
    tellAbout(as(askedSong));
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
    expect(shown).toEqual([]);
});
