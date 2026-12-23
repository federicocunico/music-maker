import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, nextTick, reactive, shallowRef } from "vue";
import type { Song } from "../api.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import TabPage from "./TabPage.vue";

// The page is tested for its keys: the score, the panels and the server are stand-ins.
vi.mock("../api.ts", async () => {
    const alphaTab = await import("@coderline/alphatab");
    const settings = new alphaTab.Settings();
    const score = alphaTab.importer.ScoreLoader.loadAlphaTex('\\track "Guitar" \\staff {tabs} :4 3.6 5.6 7.6 8.6', settings);
    const info = { barTimes: [0, 2], passes: 1, tracks: [{ id: "guitar", kind: "guitar" }], marks: [], candidates: [], suggestions: [], techniques: [] };
    return {
        api: {
            score: vi.fn(async () => info),
            versions: vi.fn(async () => []),
            kinds: vi.fn(async () => ({ kinds: [], tunings: [] })),
            tab: vi.fn(async () => new alphaTab.exporter.Gp7Exporter().export(score, settings)),
        },
    };
});
vi.mock("../review/synth.ts", () => ({ synthesize: vi.fn() }));
vi.mock("../tab/ScoreView.vue", async () => {
    const alphaTab = await import("@coderline/alphatab");
    return {
    default: { setup: (_: unknown, { expose }: { expose(o: object): void }) => (expose({ api: { settings: new alphaTab.Settings() }, draw() {} }), () => null) },
    };
});
const { nothing } = vi.hoisted(() => ({ nothing: { default: { render: () => null } } }));
vi.mock("../components/SongStrip.vue", () => nothing);
vi.mock("../tab/CheckPanel.vue", () => nothing);
vi.mock("../tab/TabDialogs.vue", () => nothing);

const song = { id: "tune", duration: 2, stages: [], job: null, stems: [] } as unknown as Song;

const state = reactive({ playing: false, position: 0, speed: 1, loop: null, loading: [] as string[], error: null });
const player = {
    duration: 2,
    state,
    mix: vi.fn(),
    make: vi.fn(),
    seek: vi.fn(),
    setLoop: vi.fn(),
    setSpeed: vi.fn(),
    play: vi.fn(async () => {}),
    pause: vi.fn(),
    toggle: vi.fn(),
};

let page: App;
let box: HTMLElement;

beforeEach(async () => {
    vi.clearAllMocks();
    box = document.body.appendChild(document.createElement("div"));
    box.innerHTML = '<div id="actions"></div><div></div>';
    page = createApp(TabPage, { song });
    page.provide(playerKey, shallowRef(player as unknown as Player));
    page.mount(box.lastElementChild!);
    await vi.waitFor(() => expect(box.querySelector('[role="tab"]')).not.toBeNull());
});
afterEach(() => {
    page.unmount();
    box.remove();
});

const button = (text: string) => [...box.querySelectorAll("button")].find((b) => b.textContent!.trim() === text)!;
/** Press or release a key, and say whether the browser was told not to act on it. */
function key(type: "keydown" | "keyup", at: Element, code: string, init: KeyboardEventInit = {}): boolean {
    const event = new KeyboardEvent(type, { code, key: code === "Space" ? " " : code, bubbles: true, cancelable: true, ...init });
    at.dispatchEvent(event);
    return event.defaultPrevented;
}

describe("keys on a focused button", () => {
    test("Space plays and does not press the button", () => {
        const metronome = button("Metronome");
        expect(key("keydown", metronome, "Space")).toBe(true);
        expect(key("keyup", metronome, "Space")).toBe(true);
        expect(player.toggle).toHaveBeenCalledOnce();
    });

    test("Shift+Space plays from the bar", () => {
        const half = button("50%");
        expect(key("keydown", half, "Space", { shiftKey: true })).toBe(true);
        expect(key("keyup", half, "Space", { shiftKey: true })).toBe(true);
        expect(player.play).toHaveBeenCalledOnce();
        expect(player.setSpeed).not.toHaveBeenCalled();
    });

    test("Enter still belongs to the button", () => {
        expect(key("keydown", button("Metronome"), "Enter")).toBe(false);
    });

    test("in a dialog Space presses the button and nothing plays", async () => {
        key("keydown", document.body, "Slash", { key: "?", shiftKey: true });
        await nextTick();
        const metronome = button("Metronome");
        expect(key("keydown", metronome, "Space")).toBe(false);
        expect(key("keyup", metronome, "Space")).toBe(false);
        expect(player.toggle).not.toHaveBeenCalled();
    });
});
