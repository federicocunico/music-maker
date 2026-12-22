import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, nextTick, reactive, shallowRef } from "vue";
import type { Song } from "../api.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import ListenPage from "./ListenPage.vue";

vi.mock("../api.ts", () => ({ api: { peaks: vi.fn(async () => [0.1, 0.2]) } }));

const song = {
    id: "tune",
    duration: 200,
    stages: [],
    confirmed: [],
    job: null,
    stems: [
        { id: "bass", kind: "bass", active: true },
        { id: "drums", kind: "drums", active: true },
    ],
} as unknown as Song;

const state = reactive({ playing: false, position: 0, loading: [] as string[], error: null });
const player = {
    duration: 200,
    state,
    mix: vi.fn(),
    setLoop: vi.fn(),
    seek: vi.fn((seconds: number) => (state.position = seconds)),
    play: vi.fn(async () => {
        state.playing = true;
    }),
    pause: vi.fn(),
};

let page: App;
let box: HTMLElement;

beforeEach(() => {
    Object.assign(state, { playing: false, position: 0 });
    vi.clearAllMocks();
    box = document.body.appendChild(document.createElement("div"));
    box.innerHTML = '<div id="actions"></div><div></div>';
    page = createApp(ListenPage, { song });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(box.lastElementChild!);
});
afterEach(() => {
    page.unmount();
    box.remove();
});

describe("a separated instrument while the song is processed", () => {
    test("plays from the chosen place, marked on its own waveform only", async () => {
        const field = box.querySelector<HTMLInputElement>('input[aria-label="Play Drums from"]')!;
        field.value = "50";
        field.dispatchEvent(new Event("input"));
        await nextTick();
        expect(player.mix).toHaveBeenLastCalledWith({ drums: 1 });
        expect(player.seek).toHaveBeenLastCalledWith(50);
        expect(box.querySelector(".strip .head")).toBeNull();
        const heads = box.querySelectorAll<HTMLElement>(".stems .head");
        expect([...heads].map((h) => h.style.left)).toEqual(["25%"]);
    });
});
