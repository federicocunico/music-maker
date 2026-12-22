import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, nextTick } from "vue";
import { api, type Song } from "../api.ts";
import SongsPage from "./SongsPage.vue";

vi.mock("../api.ts", () => ({
    api: {
        songs: vi.fn(async () => []),
        computer: vi.fn(async () => ({ device: "cuda", lengths: { quality: 8, fast: 2 } })),
        link: vi.fn(),
        run: vi.fn(async () => {}),
    },
    watch: () => () => {},
}));

let finish = () => {};
let page: App;
let box: HTMLElement;

beforeEach(async () => {
    location.hash = "#/";
    vi.mocked(api.run).mockClear();
    vi.mocked(api.link).mockImplementation(() => new Promise((done) => (finish = () => done({ id: "a-song" } as Song))));
    box = document.body.appendChild(document.createElement("div"));
    page = createApp(SongsPage);
    page.mount(box);
    const field = box.querySelector<HTMLInputElement>('input[type="url"]')!;
    field.value = "https://youtu.be/abc";
    field.dispatchEvent(new Event("input"));
    await nextTick();
    box.querySelector<HTMLButtonElement>("button.primary")!.click();
});
afterEach(() => box.remove());

const settled = () => new Promise((done) => setTimeout(done, 0));

describe("after a link has downloaded", () => {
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
        expect(api.run).toHaveBeenCalledWith("a-song", "quality", false);
        expect(location.hash).toBe("#/song/other/tab");
    });
});
