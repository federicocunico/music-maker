import { afterEach, expect, test, vi } from "vitest";
import { small } from "./player.ts";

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
