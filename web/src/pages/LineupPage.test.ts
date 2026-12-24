import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, nextTick, reactive, shallowRef } from "vue";
import type { Song } from "../api.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import LineupPage from "./LineupPage.vue";

vi.mock("../api.ts", () => {
    const value = {
        parts: [
            { id: "bass", kind: "bass", name: "Bass" },
            { id: "drums", kind: "drums", name: "Drums" },
            { id: "lead_guitar", kind: "guitar", name: "Lead guitar" },
        ],
    };
    return {
        api: {
            kinds: vi.fn(async () => ({
                kinds: [
                    { id: "bass", name: "Bass", stem: "bass" },
                    { id: "drums", name: "Drums", stem: "drums" },
                    { id: "guitar", name: "Guitar", stem: "guitar" },
                ],
            })),
            question: vi.fn(async () => ({
                value,
                heard: { bass: "bass", drums: "drums", lead_guitar: "lead_guitar" },
                proposal: { value, uncertain: [] },
                confirmed: false,
            })),
            peaks: vi.fn(async () => [0.1, 0.2]),
        },
    };
});

const song = {
    id: "tune",
    duration: 200,
    stems: [
        { id: "bass", seconds: 180 },
        { id: "drums", seconds: 190 },
        { id: "guitar", seconds: 190 },
        { id: "lead_guitar", seconds: 40 },
    ],
} as Song;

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
    pause: vi.fn(() => (state.playing = false)),
};

let page: App;
let box: HTMLElement;

beforeEach(async () => {
    Object.assign(state, { playing: false, position: 0 });
    vi.clearAllMocks();
    box = document.body.appendChild(document.createElement("div"));
    page = createApp(LineupPage, { song });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(box);
    await settled();
});
afterEach(() => {
    page.unmount();
    box.remove();
});

const settled = () => new Promise((done) => setTimeout(done, 0));
const field = (name: string) => box.querySelector<HTMLInputElement>(`input[aria-label="Play ${name} from"]`)!;
const heads = () => [...box.querySelectorAll<HTMLElement>(".head")];

async function choose(name: string, seconds: number) {
    field(name).value = String(seconds);
    field(name).dispatchEvent(new Event("input"));
    await nextTick();
}

test("a name being typed stays while the rest of the page moves", async () => {
    const name = box.querySelector<HTMLInputElement>('input[aria-label="Name of the instrument"]')!;
    name.value = "Upright b";
    name.dispatchEvent(new Event("input"));
    state.loading.push("bass"); // a recording begins to load
    await nextTick();
    state.loading.pop();
    await nextTick();
    expect(name.value).toBe("Upright b");
    // Typed back to what it was: the browser tells of no change, and what is typed is over all the same.
    name.dispatchEvent(new Event("blur"));
    await nextTick();
    expect(name.value).toBe("Bass");
});

describe("the waveform of an instrument", () => {
    test("of a lead guitar is that of the lead track alone", async () => {
        await choose("Lead guitar", 20);
        expect(player.mix).toHaveBeenLastCalledWith({ lead_guitar: 1 });
    });

    test("plays it alone from the chosen place", async () => {
        await choose("Drums", 100);
        expect(player.mix).toHaveBeenLastCalledWith({ drums: 1 });
        expect(player.seek).toHaveBeenLastCalledWith(100);
        expect(state.playing).toBe(true);
    });

    test("a click that does not move the value still plays", async () => {
        field("Bass").click();
        await nextTick();
        expect(player.mix).toHaveBeenLastCalledWith({ bass: 1 });
        expect(player.seek).toHaveBeenLastCalledWith(0);
    });

    test("shows the listening place only on the chosen instrument, also while paused", async () => {
        expect(heads()).toHaveLength(0);
        await choose("Bass", 50);
        expect(heads().map((h) => h.style.left)).toEqual(["25%"]);
        state.playing = false;
        await choose("Drums", 150);
        state.playing = false;
        await nextTick();
        expect(heads().map((h) => h.style.left)).toEqual(["75%"]);
        expect(field("Drums").value).toBe("150");
    });
});
