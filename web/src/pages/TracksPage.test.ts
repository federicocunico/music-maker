import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { type App, createApp } from "vue";
import { api, type SheetSong, type SheetTrack, type TracksQuestion, type TracksValue } from "../api.ts";
import { guard } from "../common.ts";
import { broughtBack, colorOfTrack, leftOut, partners, readTuning } from "./tracks.ts";
import TracksPage from "./TracksPage.vue";

const STANDARD = [40, 45, 50, 55, 59, 64];
const DROP_D = [38, 45, 50, 55, 59, 64];
const BASS = [28, 33, 38, 43];
const track = (id: string, name: string, kind: string, staves: string[], strings: number[] | null = null): SheetTrack => ({ id, name, kind, staves, strings, capo: 0 });
const VALUE: TracksValue = {
    tempo: 120,
    tracks: [track("t1", "Guitar", "guitar", ["s1", "s2"], STANDARD), track("t2", "Piano", "piano", ["s3", "s4"]), track("t3", "Drums", "drums", ["s5"])],
};
const TUNINGS = [
    { name: "guitar-standard", kind: "guitar", strings: STANDARD },
    { name: "guitar-drop-d", kind: "guitar", strings: DROP_D },
    { name: "bass-standard", kind: "bass", strings: BASS },
];
const PROPOSAL: TracksQuestion["proposal"] = {
    value: VALUE,
    staves: [
        { id: "s1", kind: "staff", strings: null },
        { id: "s2", kind: "tab", strings: 6 },
        { id: "s3", kind: "staff", strings: null },
        { id: "s4", kind: "staff", strings: null },
        { id: "s5", kind: "drums", strings: null },
    ],
    assumed: [
        { what: "tempo", track: null, text: "No tempo is printed, so 120 was taken." },
        { what: "tuning", track: "t1", text: "No tuning is printed, so the usual one was taken." },
    ],
    picture: { page: 1, top: 100, bottom: 300, staves: { s1: [110, 130], s2: [150, 180], s3: [200, 220], s4: [230, 250], s5: [270, 290] } },
    unsure: [0, 1, 2, 3, 4],
};

vi.mock("../api.ts", () => ({
    api: {
        kinds: vi.fn(),
        question: vi.fn(),
        change: vi.fn(),
        consequences: vi.fn(async () => ({ again: null })),
        answer: vi.fn(async () => {}),
        sheetUrl: (_: string, page: number, strip: object) => `/sheet/${page}?${JSON.stringify(strip)}`,
    },
}));

/** As the server: the new value, after the commands; those about staves are enough here. */
async function changed(value: TracksValue, commands: string[]) {
    let { tracks } = value;
    for (const [what, id, more] of commands.map((c) => c.split(" "))) {
        if (what === "remove") {
            tracks = tracks.filter((t) => t.id !== id);
        } else if (what === "kind") {
            tracks = tracks.map((t) => (t.id === id ? { ...t, kind: more } : t));
        } else if (what === "split") {
            tracks = tracks.flatMap((t) => (t.id === id ? t.staves.map((s, i) => ({ ...t, id: i ? "t9" : id, name: i ? `${t.name} 2` : t.name, staves: [s] })) : [t]));
        }
    }
    if (value.tempo > 1000) {
        throw new Error("The tempo must be between 5 and 1000 quarter notes a minute.");
    }
    return { value: { ...value, tracks } };
}

let page: App;
let box: HTMLElement;
const done = vi.fn();
const settled = () => new Promise((resolve) => setTimeout(resolve));

beforeEach(async () => {
    vi.clearAllMocks();
    vi.mocked(api.kinds).mockResolvedValue({ kinds: ["guitar", "bass", "piano", "drums"].map((id) => ({ id, name: id, stem: "other", program: 0 })), tunings: TUNINGS } as never);
    const systems = PROPOSAL.unsure.map((i) => ({ page: i + 1, top: 100, bottom: 300, first: 4 * i, bars: i ? 4 : 1 }));
    vi.mocked(api.question).mockResolvedValue({ value: VALUE, proposal: PROPOSAL, confirmed: false, systems } as never);
    vi.mocked(api.change).mockImplementation((async (_: string, __: string, value: TracksValue, commands: string[]) => changed(value, commands)) as never);
    box = document.body.appendChild(document.createElement("div"));
    page = createApp(TracksPage, { song: { id: "tune", source: "sheet", pages: 5, stages: [], confirmed: [] } as unknown as SheetSong, onAnswered: done });
    page.mount(box);
    await settled();
});
afterEach(() => {
    page.unmount();
    box.remove();
});

const button = (label: string) => [...box.querySelectorAll("button")].find((b) => (b.getAttribute("aria-label") ?? b.textContent!.trim()) === label)!;
const rows = () => [...box.querySelectorAll("main li")].map((li) => li.getAttribute("aria-label"));
/** The field that a label names, in one track or on the whole page. */
function field<T extends HTMLInputElement | HTMLSelectElement = HTMLInputElement>(name: string, of?: string): T {
    const place = of ? box.querySelector(`[role="group"][aria-label="${of}"]`)! : box;
    const label = [...place.querySelectorAll("label")].find((l) => l.textContent!.trim().startsWith(name))!;
    return label.querySelector<T>("input, select")!;
}
async function set(at: HTMLInputElement | HTMLSelectElement, value: string) {
    at.value = value;
    at.dispatchEvent(new Event("change", { bubbles: true }));
    await settled();
}
const sent = () => vi.mocked(api.change).mock.lastCall!.slice(2) as [TracksValue, string[]];

test("the first line shows each track in its colour, with its name", () => {
    expect(box.querySelector<HTMLImageElement>(".picture img")!.getAttribute("src")).toBe('/sheet/1?{"top":100,"bottom":300}');
    const bands = [...box.querySelectorAll<HTMLElement>(".band")];
    expect(bands.map((b) => b.textContent)).toEqual(["Guitarstaff", "Guitartab", "Pianostaff", "Pianostaff", "Drums"]);
    const colors = bands.map((b) => b.style.getPropertyValue("--color"));
    expect(new Set(colors).size).toBe(3);
    expect(colors[0]).toBe(colors[1]);
    expect(bands[0].style.top).toBe("1%"); // eight points above its first line
});

test("each track has what suits it", () => {
    expect(rows()).toEqual(["Guitar", "Piano", "Drums"]);
    expect(field<HTMLSelectElement>("Tuning", "Guitar").selectedOptions[0].textContent).toBe("standard");
    // The tab has six strings, so four are not offered.
    expect([...field<HTMLSelectElement>("Tuning", "Guitar").options].map((o) => o.value)).toEqual([STANDARD.join(), DROP_D.join(), "other"]);
    expect([...box.querySelector('[aria-label="Piano"]')!.querySelectorAll("label")]).toHaveLength(2);
    expect(box.querySelector('[aria-label="Drums"] select')).toBeNull(); // drums stay drums
    expect(field("Tempo").value).toBe("120");
});

describe("correcting it", () => {
    test("the instrument, the tuning, the capo and the tempo are sent", async () => {
        await set(field("Instrument", "Guitar"), "bass");
        expect(sent()[1]).toEqual(["kind t1 bass"]);
        await set(field("Tuning", "Guitar"), DROP_D.join());
        expect(sent()[0].tracks[0].strings).toEqual(DROP_D);
        await set(field("Capo", "Guitar"), "2");
        expect(sent()[0].tracks[0].capo).toBe(2);
        await set(field("Tempo"), "92,5");
        expect(sent()[0].tempo).toBe(92.5);
    });

    test("strings that no list has can be written by name", async () => {
        await set(field("Tuning", "Guitar"), "other");
        await set(field("From the lowest string", "Guitar"), "D A D");
        expect(box.querySelector('li [role="alert"]')!.textContent).toBe("Write the 6 strings from the lowest, for example E A D G B E.");
        expect(api.change).not.toHaveBeenCalled();
        await set(field("From the lowest string", "Guitar"), "DADGAD");
        expect(sent()[0].tracks[0].strings).toEqual([38, 45, 50, 55, 57, 62]);
        expect(field<HTMLSelectElement>("Tuning", "Guitar").selectedOptions[0].textContent!.trim()).toBe("D A D G A D");
    });

    test("what was assumed is said until it is changed", async () => {
        const said = () => [...box.querySelectorAll("main .unsure")].map((p) => p.textContent);
        expect(said()).toEqual(["No tuning is printed, so the usual one was taken.", "No tempo is printed, so 120 was taken."]);
        await set(field("Tuning", "Guitar"), DROP_D.join());
        expect(said()).toEqual(["No tempo is printed, so 120 was taken."]);
        await set(field("Tempo"), "90");
        expect(said()).toEqual([]);
    });

    test("a value that is refused says why, and the field goes back", async () => {
        await set(field("Tempo"), "5000");
        expect(box.textContent).toContain("The tempo must be between 5 and 1000");
        expect(field("Tempo").value).toBe("120");
    });
});

describe("staves and tracks", () => {
    test("a track left out can be brought back, and the keyboard stays there", async () => {
        button("Leave out Piano").click();
        await settled();
        expect(rows()).toEqual(["Guitar", "Drums", "Piano, left out"]);
        expect([...box.querySelectorAll(".band.away")]).toHaveLength(2);
        expect(document.activeElement).toBe(button("Bring back Piano"));
        button("Bring back Piano").click();
        await settled();
        expect(sent()[0]).toEqual(VALUE);
        expect(document.activeElement).toBe(button("Leave out Piano"));
    });

    test("a track of two staves is split, and joined to one it can be with", async () => {
        expect(button("Split Drums")).toBeUndefined();
        button("Split Guitar").click();
        await settled();
        expect(sent()[1]).toEqual(["split t1"]);
        expect(rows()).toEqual(["Guitar", "Guitar 2", "Piano", "Drums"]);
        const join = box.querySelector<HTMLSelectElement>('select[aria-label="Join Guitar with"]')!;
        expect([...join.options].map((o) => o.text)).toEqual(["Join with…", "Guitar 2"]);
        await set(join, "t9");
        expect(sent()[1]).toEqual(["join t1 t9"]);
        expect(join.value).toBe("");
    });
});

test("lines that are not certain are shown, a few at first", async () => {
    const lines = () => [...box.querySelectorAll("figcaption")].map((c) => c.textContent);
    expect(lines()).toEqual(["Page 1, bar 1", "Page 2, bars 5 to 8", "Page 3, bars 9 to 12"]);
    expect(box.querySelector("figure img")!.getAttribute("loading")).toBe("lazy");
    button("Show all 5 lines").click();
    await settled();
    expect(lines()).toHaveLength(5);
});

test("the answer is saved and the run goes on", async () => {
    await set(field("Tempo"), "90");
    button("Write the tab").click();
    await settled();
    expect(api.answer).toHaveBeenCalledWith("tune", "tracks", { ...VALUE, tempo: 90 });
    expect(done).toHaveBeenCalledOnce();
});

describe("leaving with changes that are not sent", () => {
    const dialog = () => box.querySelector("dialog");
    afterEach(() => void (location.hash = ""));

    test("is asked first, and nothing is lost by staying", async () => {
        await set(field("Tempo"), "90");
        const go = async () => {
            location.hash = "#/song/tune/listen";
            await settled();
        };
        await go();
        expect(location.hash).toBe("#/");
        expect(dialog()!.textContent).toContain("Your changes to the tracks are lost.");
        button("Stay here").click();
        await settled();
        expect(dialog()).toBeNull();
        expect(field("Tempo").value).toBe("90");
        await go();
        button("Leave").click();
        await settled();
        expect(location.hash).toBe("#/song/tune/listen");
    });

    test("the browser asks too, when its window is closed", async () => {
        const closed = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
        expect(closed()).toBe(false);
        await set(field("Tempo"), "90");
        expect(closed()).toBe(true);
    });

    test("is not asked once they are sent, or taken back", async () => {
        await set(field("Tempo"), "90");
        await set(field("Tempo"), "120");
        expect(guard.leave!()).toBe(true);
        await set(field("Tempo"), "90");
        let free = false;
        done.mockImplementationOnce(() => (free = guard.leave!()));
        button("Write the tab").click();
        await settled();
        expect(free).toBe(true);
    });
});

describe("what a sheet allows", () => {
    const [guitar, piano, drums] = VALUE.tracks;

    test("drums only go with drums, and no track has two tabs or three staves", () => {
        const split = { ...VALUE, tracks: [{ ...guitar, staves: ["s1"] }, { ...guitar, id: "t9", staves: ["s2"] }, piano, drums] };
        expect(partners(PROPOSAL, split, split.tracks[1]).map((t) => t.id)).toEqual(["t1", "t2"]);
        expect(partners(PROPOSAL, split, piano).map((t) => t.id)).toEqual(["t9"]);
        expect(partners(PROPOSAL, split, drums)).toEqual([]);
    });

    test("a staff that was in a joined track comes back as a track of its own", () => {
        const value = { ...VALUE, tracks: [{ ...guitar, staves: ["s1"] }, drums] };
        const away = leftOut(PROPOSAL, value, TUNINGS);
        expect(away.map((t) => [t.id, t.staves])).toEqual([
            ["t4", ["s2"]], // the first free name: "t1" is in use
            ["t2", ["s3", "s4"]],
        ]);
        expect(broughtBack(PROPOSAL, value, away[1]).tracks.map((t) => t.id)).toEqual(["t1", "t2", "t3"]);
    });

    test("a colour stays with its track", () => {
        const before = VALUE.tracks.map((t) => colorOfTrack(PROPOSAL, t));
        expect(new Set(before).size).toBe(3);
        expect(colorOfTrack(PROPOSAL, { ...drums, name: "Kit" })).toBe(before[2]);
        expect(before).not.toContain(colorOfTrack(PROPOSAL, { ...guitar, id: "t9", staves: ["s2"] }));
    });

    test("names of strings are the pitches closest to those of now", () => {
        expect(readTuning("E♭ A♭ D♭ G♭ B♭ E♭", STANDARD)).toEqual([39, 44, 49, 54, 58, 63]);
        expect(readTuning("d a d g b e", STANDARD)).toEqual(DROP_D);
        expect(readTuning("BEADG", [23, ...BASS])).toEqual([23, ...BASS]);
        expect(readTuning("H A D G B E", STANDARD)).toBeNull();
        expect(readTuning("", STANDARD)).toBeNull();
    });
});
