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

describe("bars transcribed again", () => {
    afterEach(() => vi.unstubAllGlobals());

    test("tells how the work goes, passes over empty lines and gives the notes", async () => {
        answers('{"fraction": 0, "job": {"state": "queued"}}\n\n{"fraction": 0.5, "job": {"state": "running"}}\n', '{"notes": [{"bar": 3}]}\n');
        const seen: string[] = [];
        const body = { first: 3, last: 3, source: "mix", kinds: ["bass"] };
        expect(await api.retry("tune", body, (job) => seen.push(job.state), new AbortController().signal)).toEqual([{ bar: 3 }]);
        expect(seen).toEqual(["queued", "running"]);
    });
});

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
        await expect(api.link("x", () => {})).rejects.toThrow("The studio is not running. Start it again with make studio, then reload this page.");
    });
});

describe("files that are sent", () => {
    afterEach(() => vi.unstubAllGlobals());

    /** Stands for the request of the browser, and keeps what was asked. */
    async function asked(...files: File[]) {
        const seen: { url?: string; body?: Blob } = {};
        vi.stubGlobal(
            "XMLHttpRequest",
            class {
                upload = {};
                status = 200;
                responseText = '{"id": "tune"}';
                onload = () => {};
                open(_: string, url: string) {
                    seen.url = url;
                }
                send(body: Blob) {
                    seen.body = body;
                    this.onload();
                }
            },
        );
        expect(await api.upload(files, () => {})).toEqual({ id: "tune" });
        return seen;
    }

    test("one is the body itself", async () => {
        const file = new File(["abc"], "My song & I.pdf");
        expect(await asked(file)).toEqual({ url: "/api/songs?filename=My%20song%20%26%20I.pdf", body: file });
    });

    test("several come one after the other, each with its size", async () => {
        const seen = await asked(new File(["abc"], "1.png"), new File(["de"], "2.png"));
        expect(seen.url).toBe("/api/songs?filename=1.png&filename=2.png&size=3&size=2");
        expect(seen.body!.size).toBe(5);
    });
});
