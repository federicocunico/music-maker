import { afterEach, describe, expect, test, vi } from "vitest";
import { api } from "./api.ts";

/** The studio answers with these parts, which may end inside a line. */
function answers(...parts: string[]) {
    const encoder = new TextEncoder();
    const body = new ReadableStream({
        start(stream) {
            parts.forEach((part) => stream.enqueue(encoder.encode(part)));
            stream.close();
        },
    });
    vi.stubGlobal("fetch", async () => new Response(body));
}

describe("a song from a link", () => {
    afterEach(() => vi.unstubAllGlobals());

    test("reports the download and gives the song", async () => {
        answers('{"fraction": 0.5}\n{"frac', 'tion": 1}\n{"song": {"id": "tune"}}\n');
        const seen: number[] = [];
        expect(await api.link("https://youtu.be/abc", (f) => seen.push(f))).toEqual({ id: "tune" });
        expect(seen).toEqual([0.5, 1]);
    });

    test("fails with the reason, or when the answer stops early", async () => {
        answers('{"detail": "nope"}\n');
        await expect(api.link("x", () => {})).rejects.toThrow("nope");
        answers('{"fraction": 0.5}\n');
        await expect(api.link("x", () => {})).rejects.toThrow("The studio is not running");
    });
});
