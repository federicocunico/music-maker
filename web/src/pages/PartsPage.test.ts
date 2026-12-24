import { afterEach, describe, expect, test, vi } from "vitest";
import { type App, createApp, nextTick, reactive, shallowRef } from "vue";
import { kinds, partsQuestion, song } from "../contract.examples.ts";
import { playerKey } from "../playback/key.ts";
import type { Player } from "../playback/player.ts";
import PartsPage from "./PartsPage.vue";

// A song with lead and rhythm apart, and a question about whose some notes are.
const asked = {
    ...partsQuestion,
    proposal: {
        ...partsQuestion.proposal,
        uncertain: [{ about: "instrument", reason: "", options: ["lead_guitar", "rhythm_guitar"], bars: [1, 8], notes: 107, from: 0, to: 8 }],
    },
};
const { peaks } = vi.hoisted(() => ({ peaks: vi.fn(async () => [0.1, 0.2]) }));
vi.mock("../api.ts", () => ({ api: { kinds: vi.fn(async () => kinds), question: vi.fn(async () => asked), peaks } }));

const state = reactive({ playing: false, position: 0, loading: [] as string[], error: null });
const player = { duration: 16, state, mix: vi.fn(), setLoop: vi.fn(), seek: vi.fn(), play: vi.fn(async () => {}), pause: vi.fn() };

let page: App;
afterEach(() => {
    page.unmount();
    document.body.innerHTML = "";
});

describe("who plays these bars", () => {
    test("each guitar is heard and shown on its own track", async () => {
        const box = document.body.appendChild(document.createElement("div"));
        page = createApp(PartsPage, { song });
        page.provide(playerKey, shallowRef(player as unknown as Player));
        page.mount(box);
        await new Promise((done) => setTimeout(done, 0));
        for (const [name, stem] of [["Lead guitar", "lead_guitar"], ["Rhythm guitar", "rhythm_guitar"]]) {
            box.querySelector<HTMLButtonElement>(`button[aria-label^="Play ${name}"]`)!.click();
            await nextTick();
            expect(player.mix).toHaveBeenLastCalledWith({ [stem]: 1 });
            expect(peaks.mock.calls.map((c) => (c as unknown[])[1])).toContain(stem);
        }
    });
});
