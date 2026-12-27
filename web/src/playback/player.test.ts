import { afterEach, expect, test, vi } from "vitest";
import { Player, small } from "./player.ts";

const answer = (status: number, detail?: string) => {
    const said = { ok: status < 400, status, arrayBuffer: async () => new ArrayBuffer(8), json: async () => ({ detail }) };
    vi.stubGlobal("fetch", vi.fn(async () => said));
};
afterEach(() => vi.unstubAllGlobals());

/** The original is ten times as large, and would be asked for by every page at once. */
test("the original is asked for only when compressed sound cannot be had", async () => {
    answer(501, "This recording could not be compressed.");
    expect(await small("/listen/mix")).toBeNull();
    answer(429, "The server is busy.");
    await expect(small("/listen/mix")).rejects.toThrow("The server is busy.");
    answer(200);
    vi.stubGlobal(
        "OfflineAudioContext",
        class {
            decodeAudioData = async () => Promise.reject(new Error("unknown format"));
        },
    );
    expect(await small("/listen/mix")).toBeNull();
});

test("a tab without a recording can become longer or shorter", () => {
    const player = new Player(10);
    player.seek(9);
    player.setDuration(12);
    player.seek(11);
    expect([player.duration, player.state.position]).toEqual([12, 11]);
    player.setDuration(8);
    expect([player.duration, player.state.position]).toEqual([8, 8]);
});

test("a song's recordings are asked for compressed where that is offered", async () => {
    answer(501);
    const player = new Player(1);
    const made = vi.spyOn(player, "make");
    player.file("mix", "/audio/mix", "/listen/mix");
    player.file("bass", "/audio/bass");
    for (const [, maker] of made.mock.calls) {
        await maker().catch(() => {}); // the answers here are no recordings
    }
    expect(vi.mocked(fetch).mock.calls.map(([url]) => url)).toEqual(["/listen/mix", "/audio/mix", "/audio/bass"]);
});
