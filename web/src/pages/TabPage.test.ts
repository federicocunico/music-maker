import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, h, nextTick, reactive, shallowRef } from "vue";
import { api, type ScoreInfo, type Song } from "../api.ts";
import { guard } from "../common.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import TabPage from "./TabPage.vue";

// The page is tested for its keys: the score, the panels and the server are stand-ins.
vi.mock("../api.ts", async () => {
    const alphaTab = await import("@coderline/alphatab");
    const settings = new alphaTab.Settings();
    const score = alphaTab.importer.ScoreLoader.loadAlphaTex('\\track "Guitar" \\staff {tabs} :4 3.6 5.6 7.6 8.6', settings);
    const info = { score: "first", barTimes: [0, 2], passes: 1, tracks: [{ id: "guitar", kind: "guitar" }], marks: [], candidates: [], suggestions: [], techniques: [] };
    return {
        api: {
            score: vi.fn(async () => info),
            versions: vi.fn(async () => [{ id: "generated" }, { id: "1", outdated: true }]),
            version: vi.fn(async () => ({ score: "older", review: info })),
            kinds: vi.fn(async () => ({ kinds: [], tunings: [] })),
            save: vi.fn(async () => ({ id: "2" })),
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

const looked = (done: boolean) =>
    ({ id: "tune", duration: 2, stages: [{ name: "techniques", done }], job: null, stems: [] }) as unknown as Song;
const song = shallowRef(looked(false));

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
    song.value = looked(false);
    page = createApp({ render: () => h(TabPage, { song: song.value }) });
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

test("what is saved says which tab it was made from, also when that was written again meanwhile", async () => {
    expect(guard.unsaved()).toBe(false);
    key("keydown", document.body, "Digit5", { key: "5" }); // another fret
    await nextTick();
    expect(guard.unsaved()).toBe(true); // so the page stays when the tab it was made from goes
    const info = await api.score("tune");
    vi.mocked(api.score).mockResolvedValueOnce({ ...info, score: "second" } as ScoreInfo);
    song.value = looked(true); // run again in another window, techniques included
    await vi.waitFor(() => expect(api.score).toHaveBeenCalledTimes(3));
    button("Save a version").click();
    await vi.waitFor(() => expect(api.save).toHaveBeenCalledOnce());
    expect(vi.mocked(api.save).mock.calls[0][1]).toMatchObject({ score: "first" });
});

async function choose(version: string) {
    const list = box.querySelector<HTMLSelectElement>('select[aria-label="Version"]')!;
    list.value = version;
    list.dispatchEvent(new Event("change"));
    await vi.waitFor(() => expect(list.value).toBe(version));
}

test("a version made from an earlier tab stays one of that tab, also when the generated one is gone", async () => {
    vi.mocked(api.score).mockRejectedValueOnce(new Error("There is no tab yet."));
    await choose("1");
    expect(box.querySelector('[role="alert"]')).toBeNull();
    key("keydown", document.body, "Digit5", { key: "5" });
    await nextTick();
    button("Save a version").click();
    await vi.waitFor(() => expect(api.save).toHaveBeenCalledOnce());
    expect(vi.mocked(api.save).mock.calls[0][1]).toMatchObject({ score: "older" });
});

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
