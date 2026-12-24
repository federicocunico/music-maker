import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { type App, createApp, nextTick, reactive, shallowRef } from "vue";
import { api, type Song } from "../api.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import RhythmPage from "./RhythmPage.vue";

const { answer } = vi.hoisted(() => ({
    answer: (bpm: number) => ({ value: { bpm, tempo: "constant", beats_per_bar: 4, first_downbeat: 0 }, beats: [0, 0.5] }),
}));
vi.mock("../api.ts", () => ({
    api: {
        question: vi.fn(async () => ({ ...answer(118), proposal: { value: answer(118).value, uncertain: [] }, confirmed: false })),
        change: vi.fn(async () => answer(59)),
        peaks: vi.fn(async () => []),
    },
}));
vi.mock("../components/SongStrip.vue", () => ({ default: { render: () => null } }));
vi.mock("../components/WaveForm.vue", () => ({ default: { render: () => null } }));

const state = reactive({ playing: false, position: 0, loading: [] as string[], error: null });
const player = { duration: 2, state, mix: vi.fn(), samples16: vi.fn(), setLoop: vi.fn(), seek: vi.fn(), pause: vi.fn() };
let page: App;
const settled = () => new Promise((done) => setTimeout(done, 0));
const speed = () => document.querySelector<HTMLInputElement>('input[aria-label="Beats per minute"]')!;
function type(text: string) {
    speed().value = text;
    speed().dispatchEvent(new Event("input"));
}

beforeEach(async () => {
    page = createApp(RhythmPage, { song: { id: "tune", duration: 2, stems: [] } as unknown as Song });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(document.body.appendChild(document.createElement("div")));
    await settled();
});
afterEach(() => {
    page.unmount();
    document.body.innerHTML = "";
});

test("a speed being typed stays while the song plays", async () => {
    type("12");
    state.position = 9; // the close-up moves on
    await nextTick();
    expect(speed().value).toBe("12");
});

test("a speed typed back to what it was does not hide the next one", async () => {
    type("1180");
    type("118");
    speed().dispatchEvent(new Event("blur")); // the browser tells of no change
    [...document.querySelectorAll("button")].find((b) => b.textContent!.trim() === "59")!.click();
    await vi.waitFor(() => expect(api.change).toHaveBeenCalled());
    await settled();
    expect(speed().value).toBe("59");
});
